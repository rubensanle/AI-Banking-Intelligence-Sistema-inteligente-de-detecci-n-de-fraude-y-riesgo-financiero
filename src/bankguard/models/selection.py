"""Evidence to choose the final model: metrics, calibration, thresholds and cost.

Everything learnt (calibration and thresholds) comes from the period before the judged one.
"""

from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.models import calibration, metrics
from bankguard.models.calibration import Calibrator
from bankguard.models.candidates import TUNED
from bankguard.models.economics import Economics
from bankguard.models.evaluate import CAPACITY, RESAMPLES
from bankguard.models.metrics import Labels, Scores
from bankguard.models.validation import FOLDS, VALIDATION

BLEND = "blend"
REFERENCE = "reference"  # LightGBM with the fixed settings of the previous phase.
CAPACITIES = (25, 50, 75, 100, 150, 200, 300, 400, 600, 800)
THRESHOLDS = (0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9)


def judged_transactions(
    features: Path, candidates: Path, baselines: Path, rules: pd.DataFrame
) -> pd.DataFrame:
    """Return one row per judged transaction, with a column of scores per candidate."""
    scores = pd.read_parquet(candidates).pivot(
        index=["fold", "TransactionID"], columns="candidate", values="score"
    )
    scores[BLEND] = scores[list(TUNED)].mean(axis=1)
    before = pd.read_parquet(baselines).query("experiment == 'lightgbm'")
    scores[REFERENCE] = before.set_index(["fold", "TransactionID"])["score"]
    return describe(features, scores.reset_index(), rules)


def describe(features: Path, scores: pd.DataFrame, rules: pd.DataFrame) -> pd.DataFrame:
    """Add to some scores the label, the day, the amount and the alert of the rules."""
    labels = pd.read_parquet(
        features,
        columns=["TransactionID", "event_second", "is_fraud"],
        filters=[("partition", "!=", "unlabelled")],
    )
    frame = (
        scores.merge(labels, on="TransactionID", validate="one_to_one")
        .merge(rules, on="TransactionID", validate="one_to_one")
        .sort_values(["event_second", "TransactionID"], ignore_index=True)
    )
    frame["day"] = frame["event_second"] // SECONDS_PER_DAY
    frame["is_fraud"] = frame["is_fraud"].astype(bool)
    return frame


def _column(frame: pd.DataFrame, name: str) -> Scores:
    return frame[name].to_numpy(dtype=np.float64)


def _labels(frame: pd.DataFrame) -> Labels:
    return frame["is_fraud"].to_numpy(dtype=bool)


def compare(judged: pd.DataFrame, names: list[str], reference: str, seed: int) -> dict[str, Any]:
    """Measure candidates in every fold, and in validation against a reference."""
    validation = judged[judged["fold"] == VALIDATION]
    draws = metrics.resampled_days(validation["day"].to_numpy(), RESAMPLES, seed)

    def resampled(name: str) -> Scores:
        return metrics.bootstrap(_labels(validation), _column(validation, name), draws)

    base = resampled(reference)
    base_value = metrics.ranking(_labels(validation), _column(validation, reference))["pr_auc"]
    result: dict[str, Any] = {}
    for name in names:
        folds = {}
        for fold in FOLDS:
            rows = judged[(judged["fold"] == fold.name) & judged[name].notna()]
            if len(rows):
                folds[fold.name] = metrics.ranking(_labels(rows), _column(rows, name))["pr_auc"]
        earlier = [value for fold, value in folds.items() if fold != VALIDATION]
        values = resampled(name)
        low, high = metrics.interval(values)
        gain_low, gain_high = metrics.interval(values - base)
        day = validation["day"].to_numpy()
        alert = metrics.daily_alerts(day, _column(validation, name), CAPACITY)
        result[name] = {
            "folds": folds,
            "mean_before_validation": float(np.mean(earlier)) if earlier else None,
            "low": low,
            "high": high,
            "gain": folds[VALIDATION] - base_value,
            "gain_low": gain_low,
            "gain_high": gain_high,
            "at_capacity": metrics.at_alerts(_labels(validation), alert),
        }
    return result


def calibrations(judged: pd.DataFrame, name: str) -> dict[str, Any]:
    """Compare the ways of calibrating a model, each learnt in the fold before."""
    result: dict[str, Any] = {method: {} for method in calibration.METHODS}
    for before, after in pairwise(FOLDS):
        learnt = judged[judged["fold"] == before.name]
        applied = judged[judged["fold"] == after.name]
        for method in calibration.METHODS:
            fitted = Calibrator.fit(method, _labels(learnt), _column(learnt, name))
            probability = fitted.apply(_column(applied, name))
            result[method][after.name] = calibration.quality(_labels(applied), probability) | {
                "pr_auc": metrics.ranking(_labels(applied), probability)["pr_auc"]
            }
            if after.name == VALIDATION:
                result[method]["reliability"] = calibration.reliability(
                    _labels(applied), probability
                )
    return result


def _measured(frame: pd.DataFrame, alert: Labels) -> dict[str, Any]:
    is_fraud, amount = _labels(frame), _column(frame, "amount")
    return metrics.at_alerts(is_fraud, alert) | {
        "alerts_per_day": float(alert.sum() / frame["day"].nunique()),
        "amount_recall": float(amount[alert & is_fraud].sum() / amount[is_fraud].sum()),
    }


def thresholds(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Measure the alerts with several fixed thresholds of probability."""
    probability = _column(frame, "probability")
    return [{"threshold": t} | _measured(frame, probability >= t) for t in THRESHOLDS]


def capacities(frame: pd.DataFrame, scenarios: dict[str, Economics]) -> list[dict[str, Any]]:
    """Measure the alerts, and their cost in each scenario, with several daily capacities."""
    day, probability = frame["day"].to_numpy(), _column(frame, "probability")
    rows = []
    for capacity in CAPACITIES:
        alert = metrics.daily_alerts(day, probability, capacity)
        cost = {
            name: scenario.cost(_labels(frame), _column(frame, "amount"), alert)["total"]
            for name, scenario in scenarios.items()
        }
        rows.append({"capacity": capacity} | _measured(frame, alert) | {"cost": cost})
    return rows


def policies(
    previous: pd.DataFrame, frame: pd.DataFrame, scenarios: dict[str, Economics]
) -> dict[str, Any]:
    """Compare the cost of several ways of turning probabilities into alerts.

    ``previous`` is the period where the thresholds are learnt.
    """
    day, probability = frame["day"].to_numpy(), _column(frame, "probability")
    is_fraud, amount = _labels(frame), _column(frame, "amount")
    before = _labels(previous), _column(previous, "amount"), _column(previous, "probability")
    result: dict[str, Any] = {}
    for name, scenario in scenarios.items():
        threshold = scenario.cheapest_threshold(*before)
        alerts = {
            "none": np.zeros(len(frame), dtype=bool),
            "rules": frame["rule_alert"].to_numpy(dtype=bool),
            "threshold": probability >= threshold,
            "benefit": scenario.worthwhile_alerts(day, probability, amount),
            "capacity_by_probability": metrics.daily_alerts(day, probability, CAPACITY),
            "capacity_by_benefit": scenario.worthwhile_alerts(day, probability, amount, CAPACITY),
        }
        result[name] = {
            "threshold": threshold,
            "policies": {
                policy: _measured(frame, alert) | {"cost": scenario.cost(is_fraud, amount, alert)}
                for policy, alert in alerts.items()
            },
        }
    return result


def with_probability(judged: pd.DataFrame, name: str, method: str) -> dict[str, pd.DataFrame]:
    """Return each fold, except the first, with probabilities calibrated in the one before."""
    result = {}
    for before, after in pairwise(FOLDS):
        learnt = judged[judged["fold"] == before.name]
        applied = judged[judged["fold"] == after.name]
        if learnt.empty:
            continue  # The strategies are not judged in the first fold.
        fitted = Calibrator.fit(method, _labels(learnt), _column(learnt, name))
        result[after.name] = applied.assign(probability=fitted.apply(_column(applied, name)))
    return result


def summary(frame: pd.DataFrame, seed: int) -> dict[str, Any]:
    """Measure the probabilities of a period, with intervals, for the final evaluation."""
    is_fraud, probability = _labels(frame), _column(frame, "probability")
    draws = metrics.resampled_days(frame["day"].to_numpy(), RESAMPLES, seed)
    values = metrics.bootstrap(is_fraud, probability, draws)
    low, high = metrics.interval(values)
    return {
        "transactions": len(frame),
        "frauds": int(is_fraud.sum()),
        "days": int(frame["day"].nunique()),
        **metrics.ranking(is_fraud, probability),
        "low": low,
        "high": high,
        "calibration": calibration.quality(is_fraud, probability),
        "reliability": calibration.reliability(is_fraud, probability),
    }
