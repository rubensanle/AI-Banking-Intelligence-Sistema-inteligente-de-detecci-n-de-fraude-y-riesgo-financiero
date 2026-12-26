"""Train the optimised models, and the best one with other training strategies."""

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.pipeline import Pipeline

from bankguard.core.exceptions import DataError
from bankguard.data.ingest import MANIFEST
from bankguard.features.build import FEATURES_FILE
from bankguard.features.preprocess import Selection
from bankguard.models import baselines, metrics
from bankguard.models.baselines import PREDICTIONS_FILE, score
from bankguard.models.tuning import build, read_parameters
from bankguard.models.validation import FOLDS, VALIDATION, Fold, Sample, load_sample

logger = logging.getLogger(__name__)

TUNED = ("lightgbm", "xgboost")
STRATEGIES = ("recent", "decay", "weights", "undersampling")
RECENT_WEEKS = 8
HALF_LIFE_WEEKS = 6
EXTRA_SEEDS = 2


@dataclass(frozen=True)
class Candidate:
    """An optimised model, how it learns and the folds where it is judged."""

    model: str
    strategy: str = "all"
    seed_shift: int = 0
    folds: tuple[str, ...] = tuple(fold.name for fold in FOLDS)

    @property
    def name(self) -> str:
        """Identifier used in files and results."""
        parts = [self.model]
        if self.strategy != "all":
            parts.append(self.strategy)
        if self.seed_shift:
            parts.append(f"seed{self.seed_shift}")
        return "+".join(parts)


def learning_rows(
    strategy: str, sample: Sample, fold: Fold, seed: int
) -> tuple[NDArray[np.int64], NDArray[np.float64] | None]:
    """Return the rows that a strategy learns from, and their weights if they differ."""
    week = sample.week.to_numpy()
    chosen = fold.learnt(sample.week)
    if strategy == "recent":
        chosen = chosen & (week > fold.last_learnt - RECENT_WEEKS)
    rows = np.flatnonzero(chosen)
    is_fraud = sample.is_fraud.to_numpy()[rows] == 1
    if strategy == "undersampling":
        legitimate = rows[~is_fraud]
        size = min(len(legitimate), baselines.LEGITIMATE_PER_FRAUD * int(is_fraud.sum()))
        kept = np.random.default_rng(seed).choice(legitimate, size, replace=False)
        return np.sort(np.concatenate([rows[is_fraud], kept])), None
    if strategy == "decay":
        return rows, 0.5 ** ((fold.last_learnt - week[rows]) / HALF_LIFE_WEEKS)
    if strategy == "weights":
        # The square root is a compromise: the full ratio distorts the scores much more.
        return rows, np.where(is_fraud, np.sqrt((~is_fraud).sum() / is_fraud.sum()), 1.0)
    return rows, None


def fit(
    candidate: Candidate, sample: Sample, fold: Fold, parameters: dict[str, Any], seed: int
) -> Pipeline:
    """Train a candidate with the learning period of a fold."""
    rows, weights = learning_rows(candidate.strategy, sample, fold, seed)
    pipeline = build(candidate.model, parameters, sample.selection, seed + candidate.seed_shift)
    arguments = {} if weights is None else {"model__sample_weight": weights}
    return pipeline.fit(sample.features.iloc[rows], sample.is_fraud.to_numpy()[rows], **arguments)


def _inputs(fingerprint: str, selection: Selection, parameters: Any, seed: int) -> str:  # noqa: ANN401
    libraries = {name: version(name) for name in ("scikit-learn", "lightgbm", "xgboost", "numpy")}
    code = [
        files(package).joinpath(name).read_text(encoding="utf-8")
        for package, name in (
            ("bankguard.features", "preprocess.py"),
            ("bankguard.models", "validation.py"),
            ("bankguard.models", "candidates.py"),
        )
    ]
    description = (fingerprint, selection, parameters, libraries, code, seed)
    return hashlib.sha256(repr(description).encode()).hexdigest()


def _strongest(predictions: pd.DataFrame, is_fraud: pd.Series) -> str:
    """Return the optimised model with the best mean PR-AUC before validation."""
    earlier = predictions[predictions["fold"] != VALIDATION]
    labels = is_fraud.loc[earlier["TransactionID"]].to_numpy(dtype=bool)
    by_fold = {
        keys: metrics.ranking(labels[rows], earlier["score"].to_numpy()[rows])["pr_auc"]
        for keys, rows in earlier.groupby(["candidate", "fold"]).indices.items()
    }
    return str(pd.Series(by_fold).groupby(level=0).mean().idxmax())


def train(
    features_dir: Path,
    project_root: Path,
    output_dir: Path,
    *,
    seed: int = 42,
    force: bool = False,
) -> dict[str, Any]:
    """Train every candidate and keep its predictions, or reuse them if nothing changed.

    Raises:
        DataError: If the features are not calculated or the models are not tuned.
    """
    if not (features_dir / MANIFEST).is_file():
        raise DataError("The features are not calculated. Run: bankguard features")
    parameters = read_parameters(project_root)
    selection = Selection.read(project_root)
    fingerprint = json.loads((features_dir / MANIFEST).read_text("utf-8"))["content_fingerprint"]
    inputs = _inputs(fingerprint, selection, parameters, seed)
    manifest_path = output_dir / MANIFEST
    if not force and manifest_path.is_file():
        current: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        if current["inputs_sha256"] == inputs:
            logger.info("The candidates are up to date")
            return current

    sample = load_sample(features_dir / FEATURES_FILE, selection)
    is_fraud = pd.Series(sample.is_fraud.to_numpy(), index=sample.metadata["TransactionID"])
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.unlink(missing_ok=True)  # Written last: it certifies the rest.
    predictions: list[pd.DataFrame] = []
    runs: list[dict[str, Any]] = []

    def run(candidate: Candidate) -> None:
        for fold in (fold for fold in FOLDS if fold.name in candidate.folds):
            started = time.perf_counter()
            pipeline = fit(candidate, sample, fold, parameters[candidate.model], seed)
            seconds = round(time.perf_counter() - started, 1)
            judged = fold.judged(sample.week)
            predictions.append(
                pd.DataFrame(
                    {
                        "candidate": candidate.name,
                        "fold": fold.name,
                        "TransactionID": sample.metadata.loc[judged, "TransactionID"],
                        "score": score(pipeline, sample.features[judged]),
                    }
                )
            )
            runs.append(asdict(candidate) | {"name": candidate.name, "fold": fold.name,
                                             "seconds": seconds})  # fmt: skip
            logger.info("%s, %s: %s s", candidate.name, fold.name, seconds)

    for model in TUNED:
        run(Candidate(model))
    strongest = _strongest(pd.concat(predictions), is_fraud)
    # The first fold would leave the recent window with all its history.
    later = tuple(fold.name for fold in FOLDS[1:])
    for strategy in STRATEGIES:
        run(Candidate(strongest, strategy, folds=later))
    for shift in range(1, EXTRA_SEEDS + 1):
        run(Candidate(strongest, seed_shift=shift))

    pd.concat(predictions).to_parquet(output_dir / PREDICTIONS_FILE, index=False)
    manifest = {
        "inputs_sha256": inputs,
        "features_fingerprint": fingerprint,
        "seed": seed,
        "strongest": strongest,
        "parameters": parameters,
        "runs": runs,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
