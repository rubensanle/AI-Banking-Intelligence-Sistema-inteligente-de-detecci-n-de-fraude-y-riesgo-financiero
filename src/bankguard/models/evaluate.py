"""Evaluation of the predictions of the reference models.

Every threshold is learnt in one period and applied to the next one. The model whose
errors are studied is chosen with the folds that precede the validation period.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.models import metrics
from bankguard.models.baselines import EXPERIMENTS, MODELS
from bankguard.models.validation import FOLDS, PREVIOUS, VALIDATION

# Transactions that the team can review in a day. An assumption: the data do not say it.
CAPACITIES = (50, 100, 200)
CAPACITY = 100
RESAMPLES = 500

# Each model against a simpler or older one, to see whether the complexity pays off.
COMPARED_WITH = {
    "random_forest": "logistic",
    "lightgbm": "random_forest",
    "xgboost": "lightgbm",
}


def judged_transactions(features: Path, predictions: Path, rules: pd.DataFrame) -> pd.DataFrame:
    """Return one row per judged transaction, with a column of scores per experiment."""
    scores = pd.read_parquet(predictions).pivot(
        index=["fold", "TransactionID"], columns="experiment", values="score"
    )
    described = pd.read_parquet(
        features,
        columns=["TransactionID", "client", "event_second", "product", "has_identity", "is_fraud"],
        filters=[("partition", "in", ["train", "validation"])],
    )
    frame = (
        scores.reset_index()
        .merge(described, on="TransactionID", validate="one_to_one")
        .merge(rules, on="TransactionID", validate="one_to_one")
        .sort_values(["event_second", "TransactionID"], ignore_index=True)
    )
    frame["day"] = frame["event_second"] // SECONDS_PER_DAY
    frame["is_fraud"] = frame["is_fraud"].astype(bool)
    return frame


def _arrays(frame: pd.DataFrame, name: str) -> tuple[metrics.Labels, metrics.Scores]:
    return frame["is_fraud"].to_numpy(dtype=bool), frame[name].to_numpy(dtype=np.float64)


def compare_models(judged: pd.DataFrame, seed: int) -> dict[str, Any]:
    """Measure every model in each fold, and with intervals in validation."""
    folds = {fold.name: judged[judged["fold"] == fold.name] for fold in FOLDS}
    validation = folds[VALIDATION]
    draws = metrics.resampled_days(validation["day"].to_numpy(), RESAMPLES, seed)
    resampled = {
        name: metrics.bootstrap(*_arrays(validation, name), draws=draws) for name in MODELS
    }
    result = {}
    for name in MODELS:
        by_fold = {fold: metrics.ranking(*_arrays(rows, name)) for fold, rows in folds.items()}
        low, high = metrics.interval(resampled[name])
        result[name] = {"folds": by_fold, "pr_auc_low": low, "pr_auc_high": high}
        if reference := COMPARED_WITH.get(name):
            gain = metrics.interval(resampled[name] - resampled[reference])
            result[name] |= {"gain_low": gain[0], "gain_high": gain[1]}
    return result


def strongest(models: dict[str, Any]) -> str:
    """Return the model with the best mean PR-AUC before the validation period."""
    earlier = [fold.name for fold in FOLDS if fold.name != VALIDATION]
    return max(
        models, key=lambda name: np.mean([models[name]["folds"][f]["pr_auc"] for f in earlier])
    )


def decisions(judged: pd.DataFrame) -> dict[str, Any]:
    """Turn the scores into alerts in the three ways a team could do it."""
    previous = judged[judged["fold"] == PREVIOUS]
    validation = judged[judged["fold"] == VALIDATION]
    is_fraud = validation["is_fraud"].to_numpy(dtype=bool)
    amount = validation["amount"].to_numpy(dtype=np.float64)
    day = validation["day"].to_numpy()
    rule_alert = validation["rule_alert"].to_numpy(dtype=bool)

    def measured(alert: metrics.Labels) -> dict[str, Any]:
        found = amount[alert & is_fraud].sum() / amount[is_fraud].sum()
        return metrics.at_alerts(is_fraud, alert) | {"amount_recall": float(found)}

    result: dict[str, Any] = {
        "rules": measured(rule_alert),
        "threshold": {},
        "capacity": {},
        "as_many_as_rules": {},
    }
    for name in MODELS:
        score = validation[name].to_numpy(dtype=np.float64)
        threshold = metrics.best_f1_threshold(*_arrays(previous, name))
        result["threshold"][name] = {"value": threshold} | measured(score >= threshold)
        result["capacity"][name] = {
            str(capacity): measured(metrics.daily_alerts(day, score, capacity))
            for capacity in CAPACITIES
        }
        result["as_many_as_rules"][name] = measured(
            metrics.top_alerts(score, int(rule_alert.sum()))
        )
    return result


def variants(judged: pd.DataFrame, seed: int) -> dict[str, Any]:
    """Compare each way of treating the imbalance, or the history, with the plain model."""
    result: dict[str, Any] = {}
    validation = judged[judged["fold"] == VALIDATION]
    draws = metrics.resampled_days(validation["day"].to_numpy(), RESAMPLES, seed)
    plain = {name: metrics.bootstrap(*_arrays(validation, name), draws=draws) for name in MODELS}
    for experiment in EXPERIMENTS:
        is_fraud, score = _arrays(validation, experiment.name)
        gain = metrics.interval(metrics.bootstrap(is_fraud, score, draws) - plain[experiment.model])
        result[experiment.name] = {
            "model": experiment.model,
            "imbalance": experiment.imbalance,
            "full_history": experiment.full_history,
            "pr_auc": {
                fold: metrics.ranking(*_arrays(judged[judged["fold"] == fold], experiment.name))[
                    "pr_auc"
                ]
                for fold in experiment.folds
            },
            "gain_low": gain[0],
            "gain_high": gain[1],
            "mean_score": float(score.mean()),
            "at_half": metrics.at_alerts(is_fraud, score >= 0.5),
        }
    return result


_AMOUNTS = ((50, "Menos de 50"), (200, "50 a 200"), (500, "200 a 500"), (np.inf, "500 o más"))


def _segments(judged: pd.DataFrame, features: Path) -> dict[str, pd.Series]:
    """Label the validation transactions by what may explain the errors."""
    learnt = pd.read_parquet(
        features, columns=["client", "is_fraud"], filters=[("partition", "==", "train")]
    ).dropna(subset=["client"])
    known = set(learnt["client"])
    defrauded = set(learnt.loc[learnt["is_fraud"].astype(bool), "client"])
    client = judged["client"]
    limits = [-np.inf, *(limit for limit, _ in _AMOUNTS)]
    return {
        "Producto": judged["product"],
        "Importe": pd.cut(
            judged["amount"], limits, right=False, labels=[label for _, label in _AMOUNTS]
        ).astype(str),
        "Cliente en el entrenamiento": pd.Series(
            np.select(
                [client.isna(), client.isin(defrauded), client.isin(known)],
                ["Sin identificar", "Conocido, con fraude", "Conocido, sin fraude"],
                "Nuevo",
            ),
            index=judged.index,
        ),
        "Datos del dispositivo": judged["has_identity"].map({0: "No", 1: "Sí"}),
    }


def _segment_rows(
    labels: pd.Series, is_fraud: metrics.Labels, alert: metrics.Labels, order: Sequence[str]
) -> list[dict[str, Any]]:
    rows = []
    for label in order:
        chosen = (labels == label).to_numpy()
        if chosen.any():
            measured = metrics.at_alerts(is_fraud[chosen], alert[chosen])
            rows.append(
                {
                    "segment": label,
                    "transactions": int(chosen.sum()),
                    "frauds": int(is_fraud[chosen].sum()),
                    "alerts": measured["alerts"],
                    "precision": measured["precision"],
                    "recall": measured["recall"],
                }
            )
    return rows


def errors(judged: pd.DataFrame, features: Path, model: str) -> dict[str, Any]:
    """Study what a model misses and what it marks by mistake with the daily capacity."""
    validation = judged[judged["fold"] == VALIDATION].reset_index(drop=True)
    is_fraud, score = _arrays(validation, model)
    day = validation["day"].to_numpy()
    alert = metrics.daily_alerts(day, score, CAPACITY)
    orders = {"Importe": [label for _, label in _AMOUNTS]}
    segments = {
        title: _segment_rows(
            labels, is_fraud, alert, orders.get(title, sorted(labels.dropna().unique()))
        )
        for title, labels in _segments(validation, features).items()
    }

    found: NDArray[np.int64] = np.zeros(len(validation), dtype=np.int64)
    for name in MODELS:
        found += metrics.daily_alerts(day, validation[name].to_numpy(dtype=np.float64), CAPACITY)
    missed = is_fraud & ~alert
    false_alarm = alert & ~is_fraud
    labelled = judged[judged["is_fraud"] & judged["client"].notna()]
    defrauded = validation["client"].isin(set(labelled["client"])).to_numpy()
    rank = pd.Series(score).rank(pct=True).to_numpy()
    return {
        "model": model,
        "capacity": CAPACITY,
        "segments": segments,
        "frauds_found_by_models": {
            str(count): int((found[is_fraud] == count).sum()) for count in range(len(MODELS) + 1)
        },
        "false_alarms": int(false_alarm.sum()),
        "false_alarms_of_clients_with_fraud": int((false_alarm & defrauded).sum()),
        "missed": int(missed.sum()),
        "missed_below_median_score": int((missed & (rank < 0.5)).sum()),
        "daily_recall_limit": float(
            np.minimum(np.bincount(day[is_fraud] - day.min()), CAPACITY).sum() / is_fraud.sum()
        ),
    }
