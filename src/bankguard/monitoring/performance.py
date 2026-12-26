"""Quality of the model with recent transactions. It only speaks when there are labels.

Fraud is confirmed weeks later, so for a while nobody knows whether the model is failing.
Saying "unknown" is the right answer then: a drift is a reason to look, not a proof.
"""

from typing import Any

import numpy as np
import pandas as pd

from bankguard.models import metrics
from bankguard.models.evaluate import CAPACITY, RESAMPLES
from bankguard.monitoring.limits import Level, Limits, level, worst


def measure(block: pd.DataFrame, seed: int) -> dict[str, float]:
    """Measure the quality in a period in which every transaction has its label."""
    is_fraud = block["is_fraud"].to_numpy(dtype=bool)
    probability = block["probability"].to_numpy(dtype=np.float64)
    day = block["day"].to_numpy(dtype=np.int64)
    draws = metrics.resampled_days(day, RESAMPLES, seed)
    low, high = metrics.interval(metrics.bootstrap(is_fraud, probability, draws))
    alerts = metrics.at_alerts(is_fraud, metrics.daily_alerts(day, probability, CAPACITY))
    return {
        "pr_auc": metrics.ranking(is_fraud, probability)["pr_auc"],
        "low": low,
        "high": high,
        "precision": alerts["precision"],
        "recall": alerts["recall"],
        "predicted": float(probability.mean()),
        "observed": float(is_fraud.mean()),
    }


def judge(
    block: pd.DataFrame, reference: dict[str, float], floor: float, limits: Limits, seed: int
) -> dict[str, Any]:
    """Compare a period with the last one whose quality is known.

    Args:
        block: Probabilities, days and labels, some of which may be missing.
        reference: Result of ``measure`` in the reference period.
        floor: PR-AUC of a simple model. Below it, the complex one is not worth using.
        limits: Limits of each signal, and the evidence that is required.
        seed: Seed of the resampling.
    """
    labelled = float(block["is_fraud"].notna().mean())
    frauds = int(block["is_fraud"].fillna(0).sum())
    evidence = {"labelled": labelled, "frauds": frauds}
    if labelled < limits.minimum_labelled or frauds < limits.minimum_frauds:
        # The labels that arrive first are not a sample of the rest: they are not enough.
        return evidence | {"level": Level.UNKNOWN, "measured": None, "degraded": None}

    measured = measure(block.dropna(subset=["is_fraud"]), seed)
    if measured["pr_auc"] < floor:
        ordering = Level.STOP
    else:
        ordering = Level.WARNING if measured["pr_auc"] < reference["low"] else Level.NORMAL
    precision = level(
        reference["precision"] - measured["precision"],
        limits.precision_warning,
        limits.precision_stop,
    )
    calibration = level(
        abs(measured["predicted"] / measured["observed"] - 1),
        limits.calibration_warning,
        limits.calibration_stop,
    )
    return evidence | {
        "level": worst(ordering, precision, calibration),
        "signals": {"pr_auc": ordering, "precision": precision, "calibration": calibration},
        "measured": measured,
        # A low value can be chance. It is only proven if not even the best case reaches.
        "degraded": measured["high"] < reference["low"],
    }
