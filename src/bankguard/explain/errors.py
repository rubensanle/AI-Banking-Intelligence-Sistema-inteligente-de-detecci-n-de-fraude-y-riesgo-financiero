"""What the final model misses, what it marks by mistake and why."""

from typing import Any

import numpy as np
import pandas as pd

from bankguard.explain.contributions import Contributions
from bankguard.models.metrics import Labels, Scores

OUTCOMES = ("found", "missed", "false_alarm", "legitimate")
AMOUNTS = ((0, "Menos de 50"), (50, "50 a 200"), (200, "200 a 500"), (500, "500 o más"))


def outcomes(is_fraud: Labels, alert: Labels) -> pd.Series:
    """Name what happened with each transaction."""
    return pd.Series(
        np.select([is_fraud & alert, is_fraud, alert], OUTCOMES[:3], OUTCOMES[3]), dtype=str
    )


def average_reasons(contributions: Contributions, outcome: pd.Series) -> pd.DataFrame:
    """Return the mean contribution of each group of features for each outcome."""
    table = contributions.by_group().groupby(outcome.to_numpy()).mean().T
    return table.reindex(columns=[name for name in OUTCOMES if name in table])


def amount_bands(amount: Scores) -> pd.Series:
    """Name the band of each amount."""
    limits = [limit for limit, _ in AMOUNTS]
    names = np.array([name for _, name in AMOUNTS])
    return pd.Series(names[np.searchsorted(limits, amount, side="right") - 1])


def describe(
    is_fraud: Labels, alert: Labels, doubled: Labels, amount: Scores, probability: Scores
) -> dict[str, Any]:
    """Summarise both kinds of error. ``doubled`` are the alerts with twice the capacity."""
    outcome = outcomes(is_fraud, alert)
    rank = pd.Series(probability).rank(pct=True).to_numpy()
    result: dict[str, Any] = {}
    for name in OUTCOMES:
        chosen = (outcome == name).to_numpy()
        result[name] = {
            "transactions": int(chosen.sum()),
            "amount": float(amount[chosen].sum()),
            "median_amount": float(np.median(amount[chosen])) if chosen.any() else None,
            "median_probability": float(np.median(probability[chosen])) if chosen.any() else None,
        }
    missed = (outcome == "missed").to_numpy()
    # They look like any other transaction: no threshold would find them.
    result["missed"]["below_median_risk"] = int((missed & (rank < 0.5)).sum())
    # They only lacked capacity.
    result["missed"]["found_with_double_capacity"] = int((missed & doubled).sum())
    return result
