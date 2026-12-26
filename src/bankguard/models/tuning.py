"""Search for the settings of the boosted trees with Optuna.

Only the folds that precede the validation period take part. Each trial is a set of
settings; its result is the mean PR-AUC of the folds, with the number of trees that suits
all of them best.
"""

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import optuna
from lightgbm import LGBMClassifier, early_stopping
from numpy.typing import NDArray
from optuna.trial import TrialState
from sklearn.pipeline import Pipeline
from xgboost.sklearn import XGBClassifier

from bankguard.core.exceptions import DataError
from bankguard.features.build import FEATURES_FILE
from bankguard.features.preprocess import Selection, tree_transformer
from bankguard.models.validation import FOLDS, VALIDATION, Fold, Sample, load_sample

logger = logging.getLogger(__name__)

PARAMETERS_FILE = Path("configs") / "tuned_parameters.json"

TRIALS = 30
SEARCH_RATE = 0.1  # Large steps while searching: fewer trees and a faster comparison.
FINAL_RATE = 0.03  # Small steps with the chosen settings: more trees, each one weighs less.
PATIENCE = 50
MAX_TREES = {SEARCH_RATE: 600, FINAL_RATE: 2000}
# Fixed, because the number of threads may change the last digits. Two searches fit at once.
THREADS = 8

SEARCH_FOLDS = tuple(fold for fold in FOLDS if fold.name != VALIDATION)


def _lightgbm_space(trial: optuna.Trial) -> dict[str, Any]:
    return {
        "num_leaves": trial.suggest_int("num_leaves", 15, 255, log=True),
        "min_child_samples": trial.suggest_int("min_child_samples", 20, 500, log=True),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.1, 1.0),
        "subsample": trial.suggest_float("subsample", 0.5, 1.0),
        "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 100, log=True),
    }


def _xgboost_space(trial: optuna.Trial) -> dict[str, Any]:
    return {
        "max_depth": trial.suggest_int("max_depth", 4, 10),
        "min_child_weight": trial.suggest_float("min_child_weight", 1, 100, log=True),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.1, 1.0),
        "subsample": trial.suggest_float("subsample", 0.5, 1.0),
        "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 100, log=True),
    }


SPACES: dict[str, Callable[[optuna.Trial], dict[str, Any]]] = {
    "lightgbm": _lightgbm_space,
    "xgboost": _xgboost_space,
}
# The settings of the reference models. They are the first trial, so the search is measured
# against them in the same conditions.
REFERENCE: dict[str, dict[str, Any]] = {
    "lightgbm": {
        "num_leaves": 31,
        "min_child_samples": 20,
        "colsample_bytree": 1.0,
        "subsample": 1.0,
        "reg_lambda": 1e-3,
    },
    "xgboost": {
        "max_depth": 6,
        "min_child_weight": 1.0,
        "colsample_bytree": 1.0,
        "subsample": 1.0,
        "reg_lambda": 1.0,
    },
}


def estimator(model: str, parameters: dict[str, Any], seed: int, **extra: Any) -> Any:  # noqa: ANN401
    """Return an untrained model with the given settings."""
    fixed: dict[str, Any]
    if model == "lightgbm":
        fixed = {
            "subsample_freq": 1,
            "deterministic": True,
            "force_row_wise": True,
            "verbose": -1,
            "n_jobs": THREADS,
            "random_state": seed,
        }
        return LGBMClassifier(**fixed | parameters | extra)
    fixed = {"tree_method": "hist", "n_jobs": THREADS, "random_state": seed}
    return XGBClassifier(**fixed | parameters | extra)


def build(model: str, parameters: dict[str, Any], selection: Selection, seed: int) -> Pipeline:
    """Join the transformations with a model that has the given settings."""
    return Pipeline(
        [("prepare", tree_transformer(selection)), ("model", estimator(model, parameters, seed))]
    )


@dataclass(frozen=True)
class _Prepared:
    """A fold already transformed. The transformations do not depend on the settings."""

    learnt: NDArray[np.float32]
    learnt_target: NDArray[np.int64]
    judged: NDArray[np.float32]
    judged_target: NDArray[np.int64]


def _prepare(sample: Sample, fold: Fold) -> _Prepared:
    learnt, judged = fold.learnt(sample.week), fold.judged(sample.week)
    target = sample.is_fraud.to_numpy()
    transformer = tree_transformer(sample.selection).fit(sample.features[learnt])
    return _Prepared(
        np.asarray(transformer.transform(sample.features[learnt]), dtype=np.float32),
        target[learnt],
        np.asarray(transformer.transform(sample.features[judged]), dtype=np.float32),
        target[judged],
    )


def learning_curve(
    model: str, parameters: dict[str, Any], rate: float, fold: _Prepared, seed: int
) -> NDArray[np.float64]:
    """Return the PR-AUC in the judged period after each tree, until it stops improving."""
    settings = parameters | {"learning_rate": rate, "n_estimators": MAX_TREES[rate]}
    if model == "lightgbm":
        fitted = estimator(model, settings, seed, metric="average_precision").fit(
            fold.learnt,
            fold.learnt_target,
            eval_X=fold.judged,
            eval_y=fold.judged_target,
            callbacks=[early_stopping(PATIENCE, verbose=False)],
        )
        curve = fitted.evals_result_["valid_0"]["average_precision"]
    else:
        fitted = estimator(
            model, settings, seed, eval_metric="aucpr", early_stopping_rounds=PATIENCE
        ).fit(
            fold.learnt,
            fold.learnt_target,
            eval_set=[(fold.judged, fold.judged_target)],
            verbose=False,
        )
        curve = fitted.evals_result()["validation_0"]["aucpr"]
    return np.asarray(curve, dtype=np.float64)


def best_trees(curves: list[NDArray[np.float64]]) -> tuple[int, float]:
    """Return the number of trees with the best mean, and that mean."""
    shortest = min(map(len, curves))
    mean = np.mean([curve[:shortest] for curve in curves], axis=0)
    best = int(np.argmax(mean))
    return best + 1, float(mean[best])


def _result(curves: list[NDArray[np.float64]]) -> dict[str, Any]:
    trees, value = best_trees(curves)
    return {
        "pr_auc": value,
        "trees": trees,
        "folds": {
            fold.name: float(curve[trees - 1])
            for fold, curve in zip(SEARCH_FOLDS, curves, strict=True)
        },
    }


def search(
    model: str, sample: Sample, seed: int, *, trials: int = TRIALS, storage: str | None = None
) -> dict[str, Any]:
    """Look for the best settings of a model, and return them with every trial.

    A trial stops early when its first folds are worse than the median of the others. With a
    ``storage``, an interrupted search continues where it was.
    """
    folds = [_prepare(sample, fold) for fold in SEARCH_FOLDS]

    def objective(trial: optuna.Trial) -> float:
        started = time.perf_counter()
        parameters = SPACES[model](trial)
        curves: list[NDArray[np.float64]] = []
        for step, fold in enumerate(folds):
            curves.append(learning_curve(model, parameters, SEARCH_RATE, fold, seed))
            trial.report(best_trees(curves)[1], step)
            if step < len(folds) - 1 and trial.should_prune():
                raise optuna.TrialPruned
        result = _result(curves)
        trial.set_user_attr("trees", result["trees"])
        trial.set_user_attr("folds", result["folds"])
        logger.info(
            "%s, trial %s: %.4f in %.0f s",
            model,
            trial.number,
            result["pr_auc"],
            time.perf_counter() - started,
        )
        value: float = result["pr_auc"]
        return value

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(
        study_name=model,
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=seed),
        pruner=optuna.pruners.MedianPruner(n_startup_trials=6),
        storage=storage,
        load_if_exists=True,
    )
    if not study.trials:
        study.enqueue_trial(REFERENCE[model])
    finished = sum(trial.state.is_finished() for trial in study.trials)
    study.optimize(objective, n_trials=max(trials - finished, 0))

    chosen = SPACES[model](optuna.trial.FixedTrial(study.best_params))  # type: ignore[arg-type]
    slower = _result([learning_curve(model, chosen, FINAL_RATE, fold, seed) for fold in folds])
    fast = {
        "pr_auc": study.best_value,
        "trees": study.best_trial.user_attrs["trees"],
        "folds": study.best_trial.user_attrs["folds"],
    }
    rate, result = max(
        ((SEARCH_RATE, fast), (FINAL_RATE, slower)), key=lambda pair: pair[1]["pr_auc"]
    )
    return {
        "model": model,
        "parameters": chosen | {"learning_rate": rate, "n_estimators": result["trees"]},
        "result": result,
        "rates": {str(SEARCH_RATE): fast, str(FINAL_RATE): slower},
        "trials": [
            {
                "number": trial.number,
                "state": trial.state.name.lower(),
                "pr_auc": trial.value if trial.state == TrialState.COMPLETE else None,
                "trees": trial.user_attrs.get("trees"),
                "folds": trial.user_attrs.get("folds"),
                "parameters": trial.params,
                "seconds": round(trial.duration.total_seconds(), 1) if trial.duration else None,
            }
            for trial in study.trials
            if trial.state in (TrialState.COMPLETE, TrialState.PRUNED)
        ],
    }


def tune(
    model: str,
    features_dir: Path,
    project_root: Path,
    output_dir: Path,
    *,
    seed: int = 42,
    trials: int = TRIALS,
) -> dict[str, Any]:
    """Search the settings of a model and save the result.

    Raises:
        DataError: If the features have not been calculated.
    """
    if not (features_dir / FEATURES_FILE).is_file():
        raise DataError("The features are not calculated. Run: bankguard features")
    sample = load_sample(features_dir / FEATURES_FILE, Selection.read(project_root))
    output_dir.mkdir(parents=True, exist_ok=True)
    storage = f"sqlite:///{(output_dir / f'{model}.db').as_posix()}"
    found = search(model, sample, seed, trials=trials, storage=storage)
    (output_dir / f"{model}.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
    write_parameters(project_root, model, found["parameters"])
    return found


def write_parameters(project_root: Path, model: str, parameters: dict[str, Any]) -> None:
    """Add the chosen settings of a model to the versioned file."""
    path = project_root / PARAMETERS_FILE
    content = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    content[model] = {
        name: float(f"{value:.6g}") if isinstance(value, float) else value
        for name, value in parameters.items()
    }
    text = json.dumps(dict(sorted(content.items())), indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def read_parameters(project_root: Path) -> dict[str, dict[str, Any]]:
    """Read the settings chosen for each model.

    Raises:
        DataError: If a model has not been tuned.
    """
    path = project_root / PARAMETERS_FILE
    content: dict[str, dict[str, Any]] = (
        json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    )
    if missing := [model for model in SPACES if model not in content]:
        raise DataError(f"Not tuned: {', '.join(missing)}. Run: bankguard tune")
    return content
