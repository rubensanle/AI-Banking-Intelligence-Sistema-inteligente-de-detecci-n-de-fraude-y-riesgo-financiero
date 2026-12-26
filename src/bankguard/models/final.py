"""The chosen model: trained with every label available, calibrated, saved and tested once.

``configs/final_model.json`` records the choice, made before opening the test partition.
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, ValidationError
from sklearn.pipeline import Pipeline

from bankguard.core.exceptions import ConfigurationError, DataError
from bankguard.data.ingest import MANIFEST
from bankguard.features.build import FEATURES_FILE, PARTITIONS
from bankguard.features.preprocess import Selection, load_partition
from bankguard.models.baselines import PREDICTIONS_FILE, score
from bankguard.models.calibration import Calibrator
from bankguard.models.candidates import Candidate, fit
from bankguard.models.metrics import Scores
from bankguard.models.tuning import read_parameters
from bankguard.models.validation import VALIDATION, Fold, Sample

logger = logging.getLogger(__name__)

CHOICE_FILE = Path("configs") / "final_model.json"
MODEL_FILE = "model.joblib"

# The same scheme as every other fold: all the past, a week in between and what follows.
TEST = Fold("test", PARTITIONS["validation"][1], *PARTITIONS["test"])


class Choice(BaseModel):
    """Decisions taken with the validation results."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: Literal["lightgbm", "xgboost"]
    strategy: Literal["all", "recent", "decay", "weights", "undersampling"]
    calibration: Literal["none", "sigmoid", "isotonic"]

    @property
    def candidate(self) -> Candidate:
        """The candidate whose predictions calibrate the model."""
        return Candidate(self.model, self.strategy)

    @classmethod
    def read(cls, project_root: Path) -> "Choice":
        """Read the versioned choice.

        Raises:
            ConfigurationError: If it is missing or not valid.
        """
        path = project_root / CHOICE_FILE
        try:
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            raise ConfigurationError(f"Invalid choice of model in {path}: {exc}") from exc


@dataclass(frozen=True)
class FraudModel:
    """Everything needed to turn the features of a transaction into a probability."""

    pipeline: Pipeline
    calibrator: Calibrator
    selection: Selection

    def probability(self, features: pd.DataFrame) -> Scores:
        """Return the calibrated probability of fraud."""
        return self.calibrator.apply(score(self.pipeline, features[self.selection.names]))


def load_labelled(path: Path, selection: Selection) -> Sample:
    """Read every labelled transaction, the test partition included, in chronological order."""
    parts = [load_partition(path, name, selection) for name in ("gap", *PARTITIONS)]
    features = pd.concat([part for part, _, _ in parts], ignore_index=True)
    is_fraud = pd.concat([part for _, part, _ in parts], ignore_index=True)
    metadata = pd.concat([part for _, _, part in parts], ignore_index=True)
    order = metadata.sort_values(["event_second", "TransactionID"]).index
    return Sample(
        selection,
        features.loc[order].reset_index(drop=True),
        is_fraud.loc[order].reset_index(drop=True),
        metadata.loc[order].reset_index(drop=True),
    )


def train(
    features_dir: Path,
    candidates_dir: Path,
    project_root: Path,
    output_dir: Path,
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """Train and save the chosen model, and score the test partition with it.

    It learns from everything before the test period, as the folds did. The calibration
    comes from the predictions that the same candidate made for the validation period,
    because a model must not be calibrated with the transactions it learnt from.

    Raises:
        DataError: If the candidates are not trained with the current features.
    """
    choice = Choice.read(project_root)
    fingerprint = json.loads((features_dir / MANIFEST).read_text("utf-8"))["content_fingerprint"]
    if not (candidates_dir / MANIFEST).is_file():
        raise DataError("The candidates are not trained. Run: bankguard train-candidates")
    candidates = json.loads((candidates_dir / MANIFEST).read_text(encoding="utf-8"))
    parameters = read_parameters(project_root)
    if (candidates["features_fingerprint"], candidates["parameters"]) != (fingerprint, parameters):
        raise DataError("The candidates are not current. Run: bankguard train-candidates")

    selection = Selection.read(project_root)
    sample = load_labelled(features_dir / FEATURES_FILE, selection)
    predictions = pd.read_parquet(candidates_dir / PREDICTIONS_FILE)
    earlier = predictions[
        (predictions["candidate"] == choice.candidate.name) & (predictions["fold"] == VALIDATION)
    ]
    if earlier.empty:
        raise DataError(f"'{choice.candidate.name}' was not compared: it cannot be calibrated")
    labels = pd.Series(sample.is_fraud.to_numpy() == 1, index=sample.metadata["TransactionID"])
    calibrator = Calibrator.fit(
        choice.calibration,
        labels.loc[earlier["TransactionID"]].to_numpy(),
        earlier["score"].to_numpy(dtype=np.float64),
    )
    started = time.perf_counter()
    pipeline = fit(choice.candidate, sample, TEST, parameters[choice.model], seed)
    seconds = round(time.perf_counter() - started, 1)
    model = FraudModel(pipeline, calibrator, selection)
    logger.info("%s trained in %s s", choice.candidate.name, seconds)

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / MANIFEST).unlink(missing_ok=True)  # Written last: it certifies the rest.
    joblib.dump(model, output_dir / MODEL_FILE, compress=3)
    judged = TEST.judged(sample.week)
    raw = score(pipeline, sample.features[judged])
    pd.DataFrame(
        {
            "TransactionID": sample.metadata.loc[judged, "TransactionID"],
            "score": raw,
            "probability": calibrator.apply(raw),
        }
    ).to_parquet(output_dir / PREDICTIONS_FILE, index=False)
    learnt = TEST.learnt(sample.week)
    manifest = {
        "model_sha256": hashlib.sha256((output_dir / MODEL_FILE).read_bytes()).hexdigest(),
        "features_fingerprint": fingerprint,
        "choice": choice.model_dump(),
        "parameters": parameters[choice.model],
        "features": len(selection.names),
        "seed": seed,
        "learnt": {
            "weeks": [0, TEST.last_learnt],
            "transactions": int(learnt.sum()),
            "frauds": int(sample.is_fraud[learnt].sum()),
        },
        "calibrated_with_weeks": list(PARTITIONS["validation"]),
        "tested_weeks": [TEST.first_judged, TEST.last_judged],
        "libraries": {name: version(name) for name in ("scikit-learn", choice.model, "numpy")},
        "seconds": seconds,
    }
    (output_dir / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_model(output_dir: Path) -> tuple[FraudModel, dict[str, Any]]:
    """Read the saved model and its manifest.

    The file can run code when it is opened, so only the one that was saved is accepted.

    Raises:
        DataError: If the model does not exist or its content has changed.
    """
    try:
        manifest = json.loads((output_dir / MANIFEST).read_text(encoding="utf-8"))
        content = (output_dir / MODEL_FILE).read_bytes()
    except OSError as exc:
        raise DataError("The final model does not exist. Run: bankguard train-final") from exc
    if hashlib.sha256(content).hexdigest() != manifest["model_sha256"]:
        raise DataError(f"{output_dir / MODEL_FILE} is not the model that was saved")
    model: FraudModel = joblib.load(output_dir / MODEL_FILE)
    return model, manifest
