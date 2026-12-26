"""Periodic evaluation of the published model.

Each block of weeks is compared with the last period in which the quality of the model is
known: if the new data look like those, there are reasons to expect a similar result.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS, SECONDS_PER_DAY
from bankguard.data.ingest import MANIFEST
from bankguard.explain.contributions import saved
from bankguard.features.build import FEATURES_FILE
from bankguard.features.preprocess import Selection, load_partition
from bankguard.models import metrics
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.final import FraudModel, load_model
from bankguard.models.validation import VALIDATION
from bankguard.monitoring import drift, performance
from bankguard.monitoring.limits import Limits
from bankguard.services.publish import predictions

logger = logging.getLogger(__name__)

UNLABELLED = "unlabelled"
DAYS_PER_WEEK = 7
WEEKS_PER_YEAR = 52


def _read(settings: Settings, partition: str, selection: Selection) -> pd.DataFrame:
    frame = pd.read_parquet(
        settings.processed_dir / IEEE_CIS.name / FEATURES_FILE,
        columns=["TransactionID", "event_second", "is_fraud", *selection.names],
        filters=[("partition", "==", partition)],
    ).sort_values(["event_second", "TransactionID"], ignore_index=True)
    frame["day"] = frame["event_second"] // SECONDS_PER_DAY
    frame["week"] = frame["day"] // DAYS_PER_WEEK
    return frame


def _daily_missing(settings: Settings, names: list[str]) -> pd.DataFrame:
    """Return the share of missing values of each feature in each day, from the first one."""
    shares = ", ".join(f'avg(("{name}" IS NULL)::int) AS "{name}"' for name in names)
    path = settings.processed_dir / IEEE_CIS.name / FEATURES_FILE
    with duckdb.connect() as store:
        return (
            store.execute(
                f"SELECT event_second // {SECONDS_PER_DAY} AS day, {shares} "
                "FROM read_parquet(?) GROUP BY day ORDER BY day",
                [str(path)],
            )
            .df()
            .set_index("day")
        )


def _year_before(settings: Settings, weeks: list[int]) -> dict[str, float] | None:
    """Return the shares of the products 52 weeks before, if those weeks are in the data."""
    first, last = (week - WEEKS_PER_YEAR for week in weeks)
    if first < 0:
        return None
    seconds = SECONDS_PER_DAY * DAYS_PER_WEEK
    past = pd.read_parquet(
        settings.processed_dir / IEEE_CIS.name / FEATURES_FILE,
        columns=[drift.PRODUCT],
        filters=[
            ("event_second", ">=", first * seconds),
            ("event_second", "<", (last + 1) * seconds),
        ],
    )
    return drift.shares(past[drift.PRODUCT])


def _floor(settings: Settings, known: pd.DataFrame) -> float:
    """Return the PR-AUC of the logistic regression, the simplest model of the project."""
    simple = pd.read_parquet(
        settings.artifacts_dir / "baselines" / PREDICTIONS_FILE,
        filters=[("experiment", "==", "logistic"), ("fold", "==", VALIDATION)],
    )
    labels = known.set_index("TransactionID")["is_fraud"].loc[simple["TransactionID"]]
    score = simple["score"].to_numpy(dtype=np.float64)
    return metrics.ranking(labels.to_numpy(dtype=bool), score)["pr_auc"]


def _important(settings: Settings, model: FraudModel, sha256: str, limits: Limits) -> list[str]:
    path = settings.processed_dir / IEEE_CIS.name / FEATURES_FILE
    features, _, _ = load_partition(path, "test", model.selection)
    contributions = saved(model, sha256, features, settings.artifacts_dir / "explain")
    return [str(name) for name in contributions.importance().index[: limits.important_features]]


def _block(
    name: str,
    block: pd.DataFrame,
    reference: pd.DataFrame,
    quality: dict[str, float],
    context: dict[str, Any],
) -> dict[str, Any]:
    limits, important = context["limits"], context["important"]
    names = context["names"]
    data = drift.data_drift(reference[names], block[names], important, limits)
    days = set(block["day"].unique().tolist())
    incidents = [found for found in context["incidents"] if found["day"] in days]
    judged = performance.judge(
        block[["is_fraud", "probability", "day"]],
        quality,
        context["floor"],
        limits,
        context["seed"],
    )
    return {
        "name": name,
        "weeks": [int(block["week"].min()), int(block["week"].max())],
        "days": [int(block["day"].min()), int(block["day"].max())],
        "transactions": len(block),
        "data": data | {"level": drift.overall(data, incidents), "incidents": incidents},
        "prediction": drift.prediction_drift(
            reference["probability"].to_numpy(dtype=np.float64),
            block["probability"].to_numpy(dtype=np.float64),
            block["week"].to_numpy(dtype=np.int64),
            limits,
        ),
        "performance": judged,
    }


def evaluate(settings: Settings) -> dict[str, Any]:
    """Evaluate the test period and every later block of weeks.

    Raises:
        DataError: If the model was not trained with the current features.
        ConfigurationError: If the limits are not valid.
    """
    limits = Limits.read(settings.project_root)
    model, manifest = load_model(settings.artifacts_dir / "final")
    processed = settings.processed_dir / IEEE_CIS.name
    current = json.loads((processed / MANIFEST).read_text(encoding="utf-8"))
    if manifest["features_fingerprint"] != current["content_fingerprint"]:
        raise DataError("The final model is not current. Run: bankguard train-final")

    # Before the test period, the probabilities come from the same model with less history:
    # the final one learnt from the validation period, and would recognise it.
    judged = predictions(settings, manifest).set_index("TransactionID")["probability"]
    validation, test, new = (
        _read(settings, name, model.selection) for name in (VALIDATION, "test", UNLABELLED)
    )
    for frame in (validation, test):
        frame["probability"] = judged.loc[frame["TransactionID"]].to_numpy()
    new["probability"] = model.probability(new)
    logger.info("%s new transactions scored", len(new))

    names = model.selection.names
    important = _important(settings, model, manifest["model_sha256"], limits)
    incidents = drift.missing_incidents(_daily_missing(settings, names), important, limits)
    context = {
        "limits": limits,
        "names": names,
        "important": important,
        "incidents": incidents,
        "floor": _floor(settings, validation),
        "seed": manifest["seed"],
    }
    seed = manifest["seed"]
    blocks = [_block("test", test, validation, performance.measure(validation, seed), context)]
    tested = performance.measure(test, seed)
    order = (new["week"] - new["week"].min()) // limits.block_weeks
    for _, block in new.groupby(order):
        weeks = f"weeks {block['week'].min()}-{block['week'].max()}"
        blocks.append(_block(weeks, block, test, tested, context))
        blocks[-1]["data"]["products_year_before"] = _year_before(settings, blocks[-1]["weeks"])
        logger.info("%s evaluated", weeks)
    return {
        "model_sha256": manifest["model_sha256"],
        "features_fingerprint": manifest["features_fingerprint"],
        "limits": limits.model_dump(),
        "important": important,
        "floor": context["floor"],
        "reference": tested,
        # Those of the learning period show that the rule finds the known ones.
        "earlier_incidents": [found for found in incidents if found["day"] < test["day"].min()],
        "blocks": blocks,
    }


def record(settings: Settings, facts: dict[str, Any]) -> None:
    """Add the evaluation to the history, one line each. The previous ones are never changed."""
    directory = settings.artifacts_dir / "monitoring"
    directory.mkdir(parents=True, exist_ok=True)
    entry = {"evaluated_at": datetime.now(UTC).isoformat(timespec="seconds")} | facts
    with (directory / "history.jsonl").open("a", encoding="utf-8", newline="\n") as history:
        history.write(json.dumps(entry, ensure_ascii=False) + "\n")
