"""Metrics for a rare event that a team with limited capacity has to review.

Accuracy is left out on purpose: approving every transaction would score above 96 %.
"""

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

Labels = NDArray[np.bool_]
Scores = NDArray[np.float64]
PSI_GROUPS = 10
# A group below this share counts as if it had it. With a smaller one, a group that was empty
# would dominate the index: 1.5 % of new missing values would already be an alarm.
SMALLEST_SHARE = 0.001


def ranking(is_fraud: Labels, score: Scores) -> dict[str, float]:
    """Measure how well the score orders the transactions, without any threshold."""
    return {
        "pr_auc": float(average_precision_score(is_fraud, score)),
        "roc_auc": float(roc_auc_score(is_fraud, score)),
    }


def at_alerts(is_fraud: Labels, alert: Labels) -> dict[str, Any]:
    """Measure a set of alerts, with its confusion matrix."""
    true_positives = int((alert & is_fraud).sum())
    false_positives = int((alert & ~is_fraud).sum())
    false_negatives = int((~alert & is_fraud).sum())
    true_negatives = int((~alert & ~is_fraud).sum())
    alerts, frauds = true_positives + false_positives, true_positives + false_negatives
    return {
        "alerts": alerts,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "true_negatives": true_negatives,
        "precision": true_positives / alerts if alerts else 0.0,
        "recall": true_positives / frauds if frauds else 0.0,
        "f1": 2 * true_positives / (alerts + frauds) if alerts + frauds else 0.0,
        "false_positive_rate": false_positives / max(false_positives + true_negatives, 1),
    }


def best_f1_threshold(is_fraud: Labels, score: Scores) -> float:
    """Return the threshold with the best F1. Apply it to other data, never to the same."""
    precision, recall, thresholds = precision_recall_curve(is_fraud, score)
    total = precision + recall
    f1 = np.divide(2 * precision * recall, total, out=np.zeros_like(total), where=total > 0)
    return float(thresholds[np.argmax(f1[:-1])])


def daily_alerts(day: NDArray[np.int64], score: Scores, capacity: int) -> Labels:
    """Mark the ``capacity`` transactions with the highest score of each day.

    The first ones of the day win the ties, so the result does not depend on chance.
    """
    order = np.lexsort((np.arange(len(score)), -score, day))
    position = pd.Series(day[order]).groupby(day[order]).cumcount().to_numpy()
    alert = np.zeros(len(score), dtype=bool)
    alert[order[position < capacity]] = True
    return alert


def top_alerts(score: Scores, count: int) -> Labels:
    """Mark the ``count`` transactions with the highest score of the whole period."""
    alert = np.zeros(len(score), dtype=bool)
    alert[np.argsort(-score, kind="stable")[:count]] = True
    return alert


def resampled_days(day: NDArray[np.int64], resamples: int, seed: int) -> list[NDArray[np.int64]]:
    """Draw whole days with replacement: the transactions of a day are not independent."""
    rows_of_day = [np.flatnonzero(day == value) for value in np.unique(day)]
    generator = np.random.default_rng(seed)
    return [
        np.concatenate(
            [rows_of_day[i] for i in generator.integers(0, len(rows_of_day), len(rows_of_day))]
        )
        for _ in range(resamples)
    ]


def bootstrap(
    is_fraud: Labels,
    score: Scores,
    draws: Sequence[NDArray[np.int64]],
    metric: Callable[[Labels, Scores], float] = average_precision_score,
) -> Scores:
    """Return the metric in each draw. The same draws make two models comparable."""
    with ThreadPoolExecutor() as pool:
        return np.array(list(pool.map(lambda rows: metric(is_fraud[rows], score[rows]), draws)))


def interval(values: Scores) -> tuple[float, float]:
    """Return the central 95 % of the values."""
    low, high = np.quantile(values, [0.025, 0.975])
    return float(low), float(high)


def stability(before: NDArray[Any], after: NDArray[Any]) -> float:
    """Return the population stability index (PSI) between the counts of the same groups.

    Below 0.1 a distribution is usually considered stable; above 0.25, different.
    """
    first, second = (
        np.maximum(counts / counts.sum(), SMALLEST_SHARE) for counts in (before, after)
    )
    return float(np.sum((second - first) * np.log(second / first)))


def psi(reference: Scores, current: Scores, groups: int = PSI_GROUPS) -> float:
    """Measure how much a distribution has moved, in groups of equal size of the reference."""
    limits = np.unique(np.quantile(reference, np.linspace(0, 1, groups + 1)[1:-1]))
    counts = [
        np.bincount(np.searchsorted(limits, values), minlength=len(limits) + 1)
        for values in (reference, current)
    ]
    return stability(*counts)
