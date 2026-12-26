"""Publication of the final model in the warehouse, where every consumer reads it."""

import io
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError, WarehouseError
from bankguard.data.catalog import IEEE_CIS, SECONDS_PER_DAY
from bankguard.data.ingest import MANIFEST
from bankguard.explain.contributions import (
    DESCRIPTIONS,
    GROUPS,
    Contributions,
    interpretable,
    label,
    reasons,
    saved,
)
from bankguard.features.build import FEATURES_FILE
from bankguard.features.preprocess import load_partition
from bankguard.models import calibration, metrics
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.calibration import Calibrator
from bankguard.models.economics import Economics
from bankguard.models.evaluate import RESAMPLES
from bankguard.models.final import load_model
from bankguard.models.metrics import Labels, Scores
from bankguard.models.validation import FOLDS, VALIDATION
from bankguard.warehouse.database import connect

logger = logging.getLogger(__name__)

TEST = "test"
# Explained transactions: the ones that would be reviewed with this daily capacity.
EXPLAINED_PER_DAY = 400
REASONS = 5
PSI_GROUPS = 10
PERIODS = {"fold_2": "period_2", "fold_3": "period_3", VALIDATION: "validation"}
# In order: a table goes after those that it references.
TABLES = ("predictions", "reasons", "features", "model_periods", "model_weeks", "scenarios")


def psi(reference: Scores, current: Scores, groups: int = PSI_GROUPS) -> float:
    """Measure how much a distribution has moved (population stability index).

    The groups have the same number of reference values. Below 0.1 it is usually considered
    stable; above 0.25, different.
    """
    limits = np.unique(np.quantile(reference, np.linspace(0, 1, groups + 1)[1:-1]))
    shares = []
    for values in (reference, current):
        counts = np.bincount(np.searchsorted(limits, values), minlength=len(limits) + 1)
        shares.append(np.maximum(counts / len(values), 1e-6))  # An empty group has no logarithm.
    before, after = shares
    return float(np.sum((after - before) * np.log(after / before)))


def predictions(settings: Settings, manifest: dict[str, Any]) -> pd.DataFrame:
    """Return the probability of every transaction judged by a model that had not seen it.

    Before the test period they come from the same model trained with less history, and
    calibrated with the period before the judged one.
    """
    choice = manifest["choice"]
    name = choice["model"] + ("" if choice["strategy"] == "all" else f"+{choice['strategy']}")
    scored = pd.read_parquet(settings.artifacts_dir / "candidates" / PREDICTIONS_FILE)
    scored = scored[scored["candidate"] == name]
    known = pd.read_parquet(
        settings.processed_dir / IEEE_CIS.name / FEATURES_FILE,
        columns=["TransactionID", "event_second", "is_fraud"],
        filters=[("partition", "!=", "unlabelled")],
    ).set_index("TransactionID")
    parts, previous = [], None
    for fold in FOLDS:
        rows = scored[scored["fold"] == fold.name]
        if rows.empty:
            continue  # The strategies are not judged in the first fold.
        labels = known["is_fraud"].loc[rows["TransactionID"]].to_numpy(dtype=bool)
        score = rows["score"].to_numpy(dtype=np.float64)
        if previous is not None:
            fitted = Calibrator.fit(choice["calibration"], *previous)
            parts.append(
                rows[["TransactionID"]].assign(
                    period=PERIODS[fold.name], probability=fitted.apply(score)
                )
            )
        previous = labels, score
    final = pd.read_parquet(settings.artifacts_dir / "final" / PREDICTIONS_FILE)
    parts.append(final[["TransactionID", "probability"]].assign(period=TEST))
    result: pd.DataFrame = pd.concat(parts, ignore_index=True).join(known, on="TransactionID")
    result["day"] = result["event_second"] // SECONDS_PER_DAY
    return result.sort_values(["event_second", "TransactionID"], ignore_index=True)


def _periods(judged: pd.DataFrame, seed: int) -> pd.DataFrame:
    rows = []
    for period, part in judged.groupby("period"):
        is_fraud = part["is_fraud"].to_numpy(dtype=bool)
        probability = part["probability"].to_numpy(dtype=np.float64)
        draws = metrics.resampled_days(part["day"].to_numpy(), RESAMPLES, seed)
        low, high = metrics.interval(metrics.bootstrap(is_fraud, probability, draws))
        ranking = metrics.ranking(is_fraud, probability)
        brier = calibration.quality(is_fraud, probability)["brier"]
        rows.append((period, ranking["pr_auc"], low, high, ranking["roc_auc"], brier))
    return pd.DataFrame(
        rows, columns=["period", "pr_auc", "pr_auc_low", "pr_auc_high", "roc_auc", "brier"]
    )


def _weeks(judged: pd.DataFrame) -> pd.DataFrame:
    reference = judged.loc[judged["period"] == "validation", "probability"].to_numpy()
    rows = []
    for week, part in judged.groupby(judged["day"] // 7):
        probability = part["probability"].to_numpy(dtype=np.float64)
        is_fraud = part["is_fraud"].to_numpy(dtype=bool)
        if is_fraud.any():
            pr_auc = metrics.ranking(is_fraud, probability)["pr_auc"]
            rows.append((week, pr_auc, psi(reference, probability)))
    return pd.DataFrame(rows, columns=["week_number", "pr_auc", "psi"])


def _reasons(
    contributions: Contributions, features: pd.DataFrame, identifiers: pd.Series, chosen: Labels
) -> pd.DataFrame:
    rows = [
        (identifiers.iloc[row], position, reason["feature"], reason["value"],
         reason["contribution"])
        for row in np.flatnonzero(chosen).tolist()
        for position, reason in enumerate(reasons(contributions, row, features, REASONS), start=1)
    ]  # fmt: skip
    return pd.DataFrame(
        rows, columns=["transaction_id", "position", "feature", "value", "contribution"]
    )


def collect(settings: Settings) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Gather what is published, one frame per table of ``raw``.

    Raises:
        DataError: If the model does not correspond to the current features.
    """
    model, manifest = load_model(settings.artifacts_dir / "final")
    processed = settings.processed_dir / IEEE_CIS.name
    current = json.loads((processed / MANIFEST).read_text(encoding="utf-8"))
    if manifest["features_fingerprint"] != current["content_fingerprint"]:
        raise DataError("The final model is not current. Run: bankguard train-final")
    judged = predictions(settings, manifest)
    features, _, metadata = load_partition(processed / FEATURES_FILE, TEST, model.selection)
    contributions = saved(
        model, manifest["model_sha256"], features, settings.artifacts_dir / "explain"
    )
    chosen = metrics.daily_alerts(
        (metadata["event_second"] // SECONDS_PER_DAY).to_numpy(),
        model.probability(features),
        EXPLAINED_PER_DAY,
    )
    importance = contributions.importance()
    names = [str(name) for name in importance.index]
    weights = (importance / importance.sum()).to_numpy()
    scenarios = Economics.read(settings.project_root)
    return {
        "predictions": judged[["TransactionID", "period", "probability"]].rename(
            columns={"TransactionID": "transaction_id"}
        ),
        "reasons": _reasons(contributions, features, metadata["TransactionID"], chosen),
        "features": pd.DataFrame(
            {
                "feature": names,
                "label": [label(name) for name in names],
                "description": [DESCRIPTIONS[name] for name in names],
                "feature_group": [GROUPS[name] for name in names],
                "interpretable": [interpretable(name) for name in names],
                "weight": weights,
            }
        ),
        "model_periods": _periods(judged, manifest["seed"]),
        "model_weeks": _weeks(judged),
        "scenarios": pd.DataFrame(
            [{"scenario": name} | values.model_dump() for name, values in scenarios.items()]
        ),
    }, manifest


def publish(settings: Settings, schema_dir: Path) -> dict[str, int]:
    """Replace the published model in one transaction. Return the rows of each table.

    Raises:
        DataError: If the model is not current.
        WarehouseError: If a transaction is unknown to the warehouse, or the copy fails.
    """
    frames, manifest = collect(settings)
    with connect(settings.database, "etl") as target:
        try:
            for script in sorted(schema_dir.glob("*.sql")):
                target.execute(script.read_bytes())
            target.execute(b"TRUNCATE " + ", ".join(f"raw.{name}" for name in TABLES).encode())
            for name in TABLES:
                _copy(target, name, frames[name])
            unknown = target.execute(
                "SELECT count(*) FROM raw.predictions AS p "
                "LEFT JOIN raw.transactions AS t USING (transaction_id) "
                "WHERE t.is_fraud IS NULL"
            ).fetchone()
            if unknown and unknown[0]:
                raise WarehouseError(
                    f"{unknown[0]} predictions are not of labelled transactions of the warehouse. "
                    "Run: bankguard load"
                )
            target.execute(
                "INSERT INTO raw.publications (model_sha256, predictions, reasons) "
                "VALUES (%s, %s, %s)",
                (manifest["model_sha256"], len(frames["predictions"]), len(frames["reasons"])),
            )
        except psycopg.Error as exc:
            raise WarehouseError(f"The publication failed and was undone: {exc}") from exc
    return {name: len(frames[name]) for name in TABLES}


def _copy(target: psycopg.Connection, name: str, frame: pd.DataFrame) -> None:
    text = io.StringIO()
    # Seventeen digits keep the exact value of every number.
    frame.to_csv(text, index=False, header=False, na_rep="\\N", float_format="%.17g")
    columns = ", ".join(frame.columns)
    statement = f"COPY raw.{name} ({columns}) FROM STDIN (FORMAT csv, NULL '\\N')"
    with target.cursor() as cursor, cursor.copy(statement.encode()) as copy:
        copy.write(text.getvalue())
    target.execute(f"ANALYZE raw.{name}".encode())
