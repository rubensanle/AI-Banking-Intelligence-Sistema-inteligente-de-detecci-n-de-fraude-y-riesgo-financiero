"""Reference models with fixed settings.

Nothing is optimised here: the settings are common starting values, and only the size of
the forest is limited by its training time. Tuning belongs to the next phase, which must
improve on these results.
"""

import hashlib
import json
import logging
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numpy.typing import NDArray
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from xgboost.sklearn import XGBClassifier

from bankguard.core.exceptions import DataError
from bankguard.data.ingest import MANIFEST
from bankguard.features.build import FEATURES_FILE, HISTORY_DAYS, PARTITIONS
from bankguard.features.preprocess import Selection, linear_transformer, tree_transformer
from bankguard.models.validation import FOLDS, VALIDATION, Fold, Sample, load_sample

logger = logging.getLogger(__name__)

PREDICTIONS_FILE = "predictions.parquet"
LEGITIMATE_PER_FRAUD = 5  # After undersampling. There are about 27 in the data.


def _logistic(seed: int) -> LogisticRegression:
    # This solver reaches the exact optimum; the default one stopped before converging.
    return LogisticRegression(alpha=1.0, solver="newton-cholesky", random_state=seed)


def _forest(seed: int) -> RandomForestClassifier:
    return RandomForestClassifier(
        n_estimators=200, min_samples_leaf=5, max_samples=0.5, n_jobs=-1, random_state=seed
    )


def _lightgbm(seed: int) -> LGBMClassifier:
    return LGBMClassifier(
        n_estimators=300,
        learning_rate=0.05,
        random_state=seed,
        n_jobs=-1,
        deterministic=True,
        force_row_wise=True,
        verbose=-1,
    )


def _xgboost(seed: int) -> XGBClassifier:
    return XGBClassifier(
        n_estimators=300, learning_rate=0.05, tree_method="hist", n_jobs=-1, random_state=seed
    )


MODELS: dict[str, Callable[[int], Any]] = {
    "logistic": _logistic,
    "random_forest": _forest,
    "lightgbm": _lightgbm,
    "xgboost": _xgboost,
}


def build(model: str, selection: Selection, seed: int) -> Pipeline:
    """Join a model with its transformations, so that both are fitted with the same rows."""
    if model != "logistic":
        return Pipeline([("prepare", tree_transformer(selection)), ("model", MODELS[model](seed))])
    # Some columns are almost a combination of others, such as those that mark a missing
    # value. In single precision the solver cannot tell them apart and does not converge.
    double = FunctionTransformer(np.asarray, kw_args={"dtype": np.float64})
    return Pipeline(
        [
            ("prepare", linear_transformer(selection)),
            ("double", double),
            ("model", MODELS[model](seed)),
        ]
    )


@dataclass(frozen=True)
class Experiment:
    """A model, a way of treating the imbalance and the folds where it is judged."""

    model: str
    imbalance: str = "none"
    full_history: bool = False
    folds: tuple[str, ...] = tuple(fold.name for fold in FOLDS)

    @property
    def name(self) -> str:
        """Identifier used in files and results."""
        parts = [self.model]
        if self.imbalance != "none":
            parts.append(self.imbalance)
        if self.full_history:
            parts.append("full_history")
        return "+".join(parts)


EXPERIMENTS = (
    *(Experiment(model) for model in MODELS),
    *(
        Experiment(model, imbalance=imbalance, folds=(VALIDATION,))
        for model in MODELS
        for imbalance in ("weights", "undersampling")
    ),
    # Later folds only: in the first one, it would leave less than four weeks to learn.
    *(
        Experiment(model, full_history=True, folds=("fold_2", "fold_3", VALIDATION))
        for model in ("logistic", "lightgbm")
    ),
)


def rows_to_learn(
    experiment: Experiment, sample: Sample, fold: Fold, seed: int
) -> NDArray[np.int64]:
    """Return the positions of the rows that an experiment learns from in a fold."""
    chosen = fold.learnt(sample.week)
    if experiment.full_history:
        chosen = chosen & (sample.metadata["history_days"] == HISTORY_DAYS).to_numpy()
    rows = np.flatnonzero(chosen)
    if experiment.imbalance == "undersampling":
        is_fraud = sample.is_fraud.to_numpy()[rows] == 1
        frauds, legitimate = rows[is_fraud], rows[~is_fraud]
        size = min(len(legitimate), LEGITIMATE_PER_FRAUD * len(frauds))
        kept = np.random.default_rng(seed).choice(legitimate, size, replace=False)
        rows = np.sort(np.concatenate([frauds, kept]))
    return rows


def fit(experiment: Experiment, sample: Sample, fold: Fold, seed: int) -> Pipeline:
    """Train an experiment with the learning period of a fold."""
    rows = rows_to_learn(experiment, sample, fold, seed)
    target = sample.is_fraud.to_numpy()[rows]
    arguments = {}
    if experiment.imbalance == "weights":
        # All the frauds together weigh as much as all the legitimate transactions.
        arguments["model__sample_weight"] = np.where(
            target == 1, (target == 0).sum() / (target == 1).sum(), 1.0
        )
    pipeline = build(experiment.model, sample.selection, seed)
    with warnings.catch_warnings():
        # A model that did not converge must not become the reference unnoticed.
        warnings.simplefilter("error", ConvergenceWarning)
        return pipeline.fit(sample.features.iloc[rows], target, **arguments)


def score(pipeline: Pipeline, features: pd.DataFrame) -> NDArray[np.float64]:
    """Return the score of fraud, from 0 to 1.

    The forest adds its trees in the order in which the threads finish, which changes the
    last digits. Rounding makes the result, and the ties, the same in every run.
    """
    result: NDArray[np.float64] = pipeline.predict_proba(features)[:, 1].astype(np.float64)
    return result.round(10)


def _inputs(features_manifest: dict[str, Any], selection: Selection, seed: int) -> str:
    libraries = {name: version(name) for name in ("scikit-learn", "lightgbm", "xgboost", "numpy")}
    code = [
        files(package).joinpath(name).read_text(encoding="utf-8")
        for package, name in (
            ("bankguard.features", "preprocess.py"),
            ("bankguard.models", "validation.py"),
            ("bankguard.models", "baselines.py"),
        )
    ]
    description = (
        features_manifest["content_fingerprint"],
        selection,
        libraries,
        code,
        PARTITIONS,
        seed,
    )
    return hashlib.sha256(repr(description).encode()).hexdigest()


def train(
    features_dir: Path,
    project_root: Path,
    output_dir: Path,
    *,
    seed: int = 42,
    force: bool = False,
    experiments: tuple[Experiment, ...] = EXPERIMENTS,
) -> dict[str, Any]:
    """Run every experiment and keep its predictions, or reuse them if nothing changed.

    The models trained with the whole training partition are saved too.

    Raises:
        DataError: If the features have not been calculated.
    """
    if not (features_dir / MANIFEST).is_file():
        raise DataError("The features are not calculated. Run: bankguard features")
    features_manifest = json.loads((features_dir / MANIFEST).read_text(encoding="utf-8"))
    selection = Selection.read(project_root)
    inputs = _inputs(features_manifest, selection, seed)
    manifest_path = output_dir / MANIFEST
    if not force and manifest_path.is_file():
        current: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        if current["inputs_sha256"] == inputs:
            logger.info("The models are up to date")
            return current

    sample = load_sample(features_dir / FEATURES_FILE, selection)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.unlink(missing_ok=True)  # Written last: it certifies the rest.
    predictions, runs = [], []
    for experiment in experiments:
        for fold in (fold for fold in FOLDS if fold.name in experiment.folds):
            started = time.perf_counter()
            pipeline = fit(experiment, sample, fold, seed)
            seconds = round(time.perf_counter() - started, 1)
            judged = fold.judged(sample.week)
            predictions.append(
                pd.DataFrame(
                    {
                        "experiment": experiment.name,
                        "fold": fold.name,
                        "TransactionID": sample.metadata.loc[judged, "TransactionID"],
                        "score": score(pipeline, sample.features[judged]),
                    }
                )
            )
            runs.append({"experiment": experiment.name, "fold": fold.name, "seconds": seconds})
            logger.info("%s, %s: %s s", experiment.name, fold.name, seconds)
            if fold.name == VALIDATION and experiment.name in MODELS:
                joblib.dump(pipeline, output_dir / f"{experiment.name}.joblib", compress=3)

    pd.concat(predictions).to_parquet(output_dir / PREDICTIONS_FILE, index=False)
    manifest = {
        "inputs_sha256": inputs,
        "features_fingerprint": features_manifest["content_fingerprint"],
        "seed": seed,
        "features": len(selection.names),
        "runs": runs,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
