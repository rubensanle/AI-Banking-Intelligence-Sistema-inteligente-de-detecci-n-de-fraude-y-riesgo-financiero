"""Contrast of the method with two independent datasets.

Nothing here changes the final model. The credit card dataset repeats the comparison of the
reference models, with the same code and settings. PaySim is synthetic, so no model learns
from it: what is measured is how far a single condition goes.
"""

import logging
from dataclasses import replace
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from bankguard.data.catalog import CREDIT_CARD, PAYSIM, SECONDS_PER_DAY
from bankguard.features.preprocess import Selection
from bankguard.models import metrics
from bankguard.models.baselines import MODELS, Experiment, build, fit, score
from bankguard.models.validation import Fold, Sample

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3_600
TREATMENTS = ("none", "weights", "undersampling")
SHUFFLES = 5  # Random splits of the same size as the temporal one.
RESAMPLES = 1_000
CAPACITY = 100
LEAF_WEIGHT = 1.0  # Default of XGBoost. LightGBM allows leaves a thousand times lighter.
SECOND_DAY = Fold("second_day", last_learnt=0, first_judged=1, last_judged=1)


class DailySample(Sample):
    """Sample whose folds count days instead of weeks: there are only two."""

    @property
    def week(self) -> pd.Series:
        """Day of each transaction."""
        return self.metadata["day"]


def load_credit_card(store: duckdb.DuckDBPyConnection) -> tuple[DailySample, int]:
    """Read the transactions in order, and how many exact copies have been left out.

    A copy that falls on both sides of a random split would be a leak.
    """
    source = CREDIT_CARD.tables[0]
    everything = store.execute(f"FROM {source.name}").df()
    rows = everything.drop_duplicates().sort_values("Time", kind="stable", ignore_index=True)
    # The time is not a feature: with a single day to learn from, it would only be a clock.
    features = rows.drop(columns=["Time", "Class"])
    metadata = pd.DataFrame(
        {"day": rows["Time"] // SECONDS_PER_DAY, "hour": rows["Time"] // SECONDS_PER_HOUR}
    )
    selection = Selection(numeric=tuple(features.columns), categorical=())
    return DailySample(selection, features, rows["Class"], metadata), len(everything) - len(rows)


def _shuffled(sample: DailySample, seed: int) -> DailySample:
    """Deal the transactions at random between two groups with the size of each day."""
    day = np.random.default_rng(seed).permutation(sample.metadata["day"].to_numpy())
    return replace(sample, metadata=sample.metadata.assign(day=day))


def _judge(experiment: Experiment, sample: DailySample, seed: int) -> metrics.Scores:
    pipeline = fit(experiment, sample, SECOND_DAY, seed)
    return score(pipeline, sample.features[SECOND_DAY.judged(sample.week)])


def compare_methods(sample: DailySample, seed: int, *, shuffles: int = SHUFFLES) -> dict[str, Any]:
    """Learn from the first day and judge the second, with each model and treatment."""
    judged = SECOND_DAY.judged(sample.week)
    is_fraud = sample.is_fraud.to_numpy()[judged] == 1
    # A single day is judged, so the draws take whole hours.
    draws = metrics.resampled_days(sample.metadata["hour"].to_numpy()[judged], RESAMPLES, seed)
    models: dict[str, Any] = {}
    for name in MODELS:
        logger.info("Credit card dataset: %s", name)
        plain = np.empty(0)
        treatments = {}
        for treatment in TREATMENTS:
            scores = _judge(Experiment(name, imbalance=treatment), sample, seed)
            values = metrics.bootstrap(is_fraud, scores, draws)
            if treatment == "none":
                plain = values
            low, high = metrics.interval(values)
            gain_low, gain_high = metrics.interval(values - plain)
            treatments[treatment] = {
                **metrics.ranking(is_fraud, scores),
                "pr_auc_low": low,
                "pr_auc_high": high,
                "gain_low": gain_low,
                "gain_high": gain_high,
                "mean_score": float(scores.mean()),
                "at_half": metrics.at_alerts(is_fraud, scores >= 0.5),
                "at_capacity": metrics.at_alerts(is_fraud, metrics.top_alerts(scores, CAPACITY)),
            }
        at_random = []
        for turn in range(shuffles):
            mixed = _shuffled(sample, seed + turn)
            labels = mixed.is_fraud.to_numpy()[SECOND_DAY.judged(mixed.week)] == 1
            ranked = metrics.ranking(labels, _judge(Experiment(name), mixed, seed))
            at_random.append(ranked["pr_auc"])
        models[name] = {"treatments": treatments, "random_split_pr_auc": at_random}
    return models


def explain_lightgbm(sample: DailySample, seed: int) -> dict[str, Any]:
    """Repeat the plain LightGBM without almost empty leaves, and compare it with balancing.

    It was measured after seeing the comparison: it explains a result, it is not a candidate.
    """
    learnt, judged = SECOND_DAY.learnt(sample.week), SECOND_DAY.judged(sample.week)
    is_fraud = sample.is_fraud.to_numpy() == 1
    draws = metrics.resampled_days(sample.metadata["hour"].to_numpy()[judged], RESAMPLES, seed)
    pipeline = build("lightgbm", sample.selection, seed)
    pipeline.set_params(model__min_child_weight=LEAF_WEIGHT)
    pipeline.fit(sample.features[learnt], is_fraud[learnt])
    scores = score(pipeline, sample.features[judged])
    values = metrics.bootstrap(is_fraud[judged], scores, draws)
    result: dict[str, Any] = metrics.ranking(is_fraud[judged], scores)
    for treatment in TREATMENTS[1:]:
        balanced = _judge(Experiment("lightgbm", imbalance=treatment), sample, seed)
        gain = metrics.interval(metrics.bootstrap(is_fraud[judged], balanced, draws) - values)
        result[treatment] = {"gain_low": gain[0], "gain_high": gain[1]}
    return result


def describe_credit_card(sample: DailySample, copies: int) -> dict[str, Any]:
    """Count what each day contains."""
    judged = SECOND_DAY.judged(sample.week)
    is_fraud = sample.is_fraud.to_numpy() == 1
    return {
        "transactions": len(is_fraud) + copies,
        "copies": copies,
        "frauds": int(is_fraud.sum()),
        "fraud_rate": float(is_fraud.mean()),
        "learnt": {"transactions": int((~judged).sum()), "frauds": int(is_fraud[~judged].sum())},
        "judged": {"transactions": int(judged.sum()), "frauds": int(is_fraud[judged].sum())},
    }


def describe_paysim(store: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Measure the marks that the simulator leaves in its frauds."""
    source = PAYSIM.tables[0].name
    totals = store.execute(
        f"""
        SELECT count(*) AS transactions,
               sum(isFraud) AS frauds,
               count(*) FILTER (type IN ('TRANSFER', 'CASH_OUT')) AS possible,
               coalesce(sum(isFraud) FILTER (type NOT IN ('TRANSFER', 'CASH_OUT')), 0)
                   AS frauds_elsewhere,
               count(*) FILTER (amount = oldbalanceOrg AND type IN ('TRANSFER', 'CASH_OUT'))
                   AS emptied,
               coalesce(sum(isFraud) FILTER (
                   amount = oldbalanceOrg AND type IN ('TRANSFER', 'CASH_OUT')), 0)
                   AS emptied_frauds
        FROM {source}
        """
    ).df()
    # Step 1 is the first hour, so the first day goes from 1 to 24.
    daily = store.execute(
        f"""
        SELECT (step - 1) // 24 + 1 AS day, count(*) AS transactions, sum(isFraud) AS frauds
        FROM {source} GROUP BY 1 ORDER BY 1
        """
    ).df()
    counts = {str(name): int(totals[name].iloc[0]) for name in totals}
    ordered = daily.astype(int).sort_values("transactions", kind="stable").to_dict("records")
    return {
        **counts,
        "fraud_rate": counts["frauds"] / counts["transactions"],
        "rule_precision": counts["emptied_frauds"] / max(counts["emptied"], 1),
        "rule_recall": counts["emptied_frauds"] / max(counts["frauds"], 1),
        "days": len(daily),
        "daily_frauds": [int(daily["frauds"].min()), int(daily["frauds"].max())],
        "quietest_day": ordered[0],
        "busiest_day": ordered[-1],
    }
