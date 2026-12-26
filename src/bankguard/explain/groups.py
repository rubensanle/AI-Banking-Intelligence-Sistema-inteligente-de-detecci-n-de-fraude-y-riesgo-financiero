"""Results of the model in different groups of transactions.

The dataset has no protected attributes (age, sex, origin...), so this cannot prove that the
model is fair to people. It shows whether the mistakes concentrate on some kind of operation,
card or device, which is the question that the data can answer.
"""

from typing import Any

import numpy as np
import pandas as pd
from fairlearn.metrics import (
    MetricFrame,
    count,
    false_positive_rate,
    selection_rate,
    true_positive_rate,
)
from sklearn.metrics import precision_score

from bankguard.models.metrics import Labels, Scores

# Below these sizes, a difference is mostly noise.
MIN_TRANSACTIONS = 500
MIN_FRAUDS = 30
RARE = "Otros"
MISSING = "Sin dato"

# Column of the features and title of each comparison.
COMPARED = {
    "product": "Producto",
    "card_type": "Tipo de tarjeta",
    "card_network": "Red de la tarjeta",
    "device_type": "Dispositivo",
    "purchaser_email": "Email del comprador",
}


def group_labels(column: pd.Series) -> pd.Series:
    """Name the groups of a column, joining those that are too small to be compared."""
    labels = column.astype(object).where(column.notna(), MISSING).astype(str)
    sizes = labels.value_counts()
    small = sizes.index[sizes < MIN_TRANSACTIONS].difference([MISSING])
    return labels.where(~labels.isin(small), RARE)


def _wilson(found: float, total: float) -> tuple[float, float]:
    if not total:
        return float("nan"), float("nan")
    z, rate = 1.96, found / total
    center = (rate + z**2 / (2 * total)) / (1 + z**2 / total)
    margin = z * np.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return float(center - margin), float(center + margin)


def compare(
    labels: pd.Series, is_fraud: Labels, alert: Labels, probability: Scores
) -> dict[str, Any]:
    """Measure the alerts of each group, and the largest differences between them.

    Only the groups with enough frauds count for the differences in detection.
    """
    frame = MetricFrame(
        metrics={
            "transactions": count,
            "alert_rate": selection_rate,
            "recall": true_positive_rate,
            "false_positive_rate": false_positive_rate,
            "precision": lambda y, a: precision_score(y, a, zero_division=0),
        },
        y_true=is_fraud,
        y_pred=alert,
        sensitive_features=labels.to_numpy(),
    )
    rows: list[dict[str, Any]] = []
    for name, measured in frame.by_group.iterrows():
        chosen = (labels == name).to_numpy()
        frauds = int(is_fraud[chosen].sum())
        low, high = _wilson((alert & is_fraud)[chosen].sum(), frauds)
        rows.append(
            {
                "group": str(name),
                "frauds": frauds,
                "fraud_rate": float(is_fraud[chosen].mean()),
                "mean_probability": float(probability[chosen].mean()),
                "comparable": bool(frauds >= MIN_FRAUDS),
                "recall_low": low if frauds else None,
                "recall_high": high if frauds else None,
                **{
                    metric: int(value) if metric == "transactions" else float(value)
                    for metric, value in measured.items()
                },
            }
        )
    rows.sort(key=lambda row: -row["transactions"])
    comparable = [row for row in rows if row["comparable"]]
    return {
        "groups": rows,
        "recall_gap": _gap(comparable, "recall"),
        "false_positive_gap": _gap(comparable, "false_positive_rate"),
    }


def _gap(rows: list[dict[str, Any]], metric: str) -> float:
    values = [row[metric] for row in rows]
    return max(values) - min(values) if values else 0.0
