"""Explanation of a single transaction, calculated with the saved model when it is asked."""

from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

from bankguard.core.config import Settings
from bankguard.core.exceptions import NotFoundError
from bankguard.data.catalog import IEEE_CIS
from bankguard.explain.contributions import Explainer, reasons
from bankguard.features.build import FEATURES_FILE
from bankguard.models.final import FraudModel, load_model


class Explanations:
    """The model and its explainer. They are loaded once, the first time they are needed."""

    def __init__(self, settings: Settings) -> None:
        """Keep the places of the files."""
        self._model_dir: Path = settings.artifacts_dir / "final"
        self._features: Path = settings.processed_dir / IEEE_CIS.name / FEATURES_FILE
        self._loaded: tuple[FraudModel, Explainer, str] | None = None
        self._lock = Lock()

    def _load(self) -> tuple[FraudModel, Explainer, str]:
        with self._lock:  # Two requests at once must not load it twice.
            if self._loaded is None:
                model, manifest = load_model(self._model_dir)
                self._loaded = model, Explainer(model), manifest["model_sha256"]
            return self._loaded

    def explain(self, transaction_id: int, count: int) -> dict[str, Any]:
        """Predict and explain a transaction of the test period.

        Raises:
            NotFoundError: If it is not in the test period, the only one that the final model
                had not seen.
        """
        model, explainer, sha256 = self._load()
        features = pd.read_parquet(
            self._features,
            columns=["TransactionID", *model.selection.names],
            filters=[("TransactionID", "==", transaction_id), ("partition", "==", "test")],
        )
        if features.empty:
            raise NotFoundError(f"The transaction {transaction_id} is not in the test period")
        contributions = explainer.explain(features)
        return {
            "model": sha256[:16],
            "probability_percent": round(100 * float(model.probability(features)[0]), 1),
            "reasons": [
                {name: value for name, value in reason.items() if name != "feature"}
                for reason in reasons(contributions, 0, features, count)
            ],
        }
