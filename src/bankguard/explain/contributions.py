"""How much each feature adds to, or takes from, the risk of a transaction.

SHAP values split a prediction among its features. They are measured in log-odds, where the
trees add up. The sigmoid calibration is a straight line on that scale, so the values can be
adjusted to explain exactly the probability that is shown, not the previous score.
"""

import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from numpy.typing import NDArray

from bankguard.core.exceptions import DataError
from bankguard.features.catalog import FEATURES, ORIGINS
from bankguard.models.final import FraudModel

Matrix = NDArray[np.float64]

# Short names for charts and answers. The rest use the name of their column.
LABELS = {
    "amount": "Importe",
    "amount_cents": "Parte decimal del importe",
    "amount_sub_cent": "Importe con más de dos decimales",
    "hour": "Hora del día",
    "hour_sin": "Hora (seno)",
    "hour_cos": "Hora (coseno)",
    "client_count_1h": "Operaciones del cliente en 1 h",
    "client_count_24h": "Operaciones del cliente en 24 h",
    "client_count_7d": "Operaciones del cliente en 7 días",
    "client_count_30d": "Operaciones del cliente en 30 días",
    "client_hours_since_previous": "Horas desde la operación anterior del cliente",
    "client_amount_mean_30d": "Importe medio del cliente",
    "client_amount_max_30d": "Importe máximo del cliente",
    "client_amount_ratio_30d": "Importe frente a la media del cliente",
    "client_amount_deviation_30d": "Desviación respecto al cliente",
    "client_same_amount_30d": "Repeticiones del mismo importe",
    "client_new_product": "Producto nuevo para el cliente",
    "client_new_device": "Dispositivo nuevo para el cliente",
    "client_new_email": "Email nuevo para el cliente",
    "card_count_1h": "Operaciones de la tarjeta en 1 h",
    "card_count_24h": "Operaciones de la tarjeta en 24 h",
    "card_hours_since_previous": "Horas desde la operación anterior de la tarjeta",
    "card_amount_ratio_30d": "Importe frente a la media de la tarjeta",
    "card_new_address": "Dirección nueva para la tarjeta",
    "device_count_24h": "Operaciones del dispositivo en 24 h",
    "card_share_30d": "Frecuencia de la tarjeta",
    "device_share_30d": "Frecuencia del dispositivo",
    "emails_match": "Mismo dominio en ambos emails",
    "purchaser_email": "Email del comprador",
    "recipient_email": "Email del destinatario",
    "product": "Producto",
    "card_type": "Tipo de tarjeta",
    "dist1": "Distancia 1 (significado atribuido)",
    "dist2": "Distancia 2 (significado atribuido)",
    "card_network": "Red de la tarjeta",
    "country_code": "País (codificado)",
    "device_type": "Tipo de dispositivo",
    "os_family": "Sistema operativo",
    "browser_family": "Navegador",
    "screen_pixels": "Píxeles de la pantalla",
    "has_identity": "Hay datos del dispositivo",
    "missing_deltas": "Columnas D ausentes",
}

DESCRIPTIONS = {feature.name: feature.description for feature in FEATURES}
GROUPS = {feature.name: feature.group for feature in FEATURES}


def interpretable(name: str) -> bool:
    """Say whether the meaning of a feature is known: some have only an anonymous code."""
    return ORIGINS[GROUPS[name]] != "provider" and "anonimizado" not in DESCRIPTIONS[name]


def label(name: str) -> str:
    """Return the name of a feature for a person."""
    if name in LABELS:
        return LABELS[name]
    return f"{name} ({'anónima' if GROUPS[name] == 'Operación' else GROUPS[name]})"


@dataclass(frozen=True)
class Contributions:
    """SHAP values of several transactions, one column per feature."""

    values: Matrix
    base: float
    names: list[str]

    @property
    def log_odds(self) -> NDArray[np.float64]:
        """The prediction that the values explain."""
        total: NDArray[np.float64] = self.base + self.values.sum(axis=1)
        return total

    @property
    def probability(self) -> NDArray[np.float64]:
        """The calibrated probability that the values explain."""
        result: NDArray[np.float64] = 1 / (1 + np.exp(-self.log_odds))
        return result

    def importance(self) -> pd.Series:
        """Return the mean size of the contribution of each feature, from more to less."""
        return pd.Series(np.abs(self.values).mean(axis=0), index=self.names).sort_values(
            ascending=False, kind="stable"
        )

    def by_group(self) -> pd.DataFrame:
        """Add the values of the features of the same group.

        Similar features share the credit at random; their sum is steadier than each one.
        """
        groups = pd.Index([GROUPS[name] for name in self.names])
        return pd.DataFrame(self.values, columns=groups).T.groupby(level=0, sort=True).sum().T


class Explainer:
    """Calculate the contributions of a model."""

    def __init__(self, model: FraudModel) -> None:
        """Prepare the model.

        Raises:
            DataError: If its calibration is not a line in log-odds.
        """
        if model.calibrator.method == "isotonic":
            raise DataError("SHAP values cannot explain an isotonic calibration exactly")
        self._model = model
        self._slope, self._intercept = 1.0, 0.0
        if model.calibrator.method == "sigmoid":
            self._slope = float(model.calibrator.fitted.coef_[0, 0])
            self._intercept = float(model.calibrator.fitted.intercept_[0])
        self._explainer: Any = shap.TreeExplainer(model.pipeline.named_steps["model"])

    def explain(self, features: pd.DataFrame) -> Contributions:
        """Return the contributions of some transactions."""
        names = self._model.selection.names
        prepared = np.asarray(
            self._model.pipeline.named_steps["prepare"].transform(features[names]),
            dtype=np.float32,
        )
        with warnings.catch_warnings():
            # SHAP announces a change of format in LightGBM that happened several versions ago.
            warnings.filterwarnings("ignore", "LightGBM binary classifier", UserWarning)
            values = np.asarray(self._explainer.shap_values(prepared), dtype=np.float64)
        if values.shape != prepared.shape:
            raise DataError(f"Unexpected SHAP values: {values.shape} for {prepared.shape}")
        base = float(np.ravel(self._explainer.expected_value)[-1])
        return Contributions(self._slope * values, self._slope * base + self._intercept, names)


def _shown(value: Any) -> str | float | None:  # noqa: ANN401
    if pd.isna(value):
        return None
    return value if isinstance(value, str) else round(float(value), 4)


def reasons(
    contributions: Contributions, row: int, features: pd.DataFrame, count: int = 5
) -> list[dict[str, Any]]:
    """Return the features that weigh most in a prediction, with their meaning.

    ``features`` are the original values of the same transactions, in the same order.
    """
    values = contributions.values[row]
    order = np.argsort(-np.abs(values), kind="stable")[:count]
    return [
        {
            "feature": name,
            "label": label(name),
            "description": DESCRIPTIONS[name],
            "group": GROUPS[name],
            "interpretable": interpretable(name),
            "value": _shown(features.iloc[row][name]),
            "contribution": round(float(values[position]), 4),
            "effect": "sube" if values[position] > 0 else "baja",
        }
        for position in order
        for name in [contributions.names[position]]
    ]


def saved(model: FraudModel, sha256: str, features: pd.DataFrame, directory: Path) -> Contributions:
    """Explain a whole period once and keep the result until the final model changes."""
    path = directory / f"contributions-{sha256[:16]}.joblib"
    if path.is_file():
        kept: Contributions = joblib.load(path)
        if len(kept.values) == len(features):
            return kept
    contributions = Explainer(model).explain(features)
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob("contributions-*.joblib"):
        old.unlink()
    joblib.dump(contributions, path, compress=3)
    return contributions
