"""Construction of the dataset that the models use.

The output holds the metadata and every candidate variable of the catalog. Which
ones are used is decided later, looking only at the training partition.
"""

import hashlib
import json
import logging
from importlib.resources import files
from pathlib import Path
from typing import Any

import duckdb

from bankguard.core.exceptions import DataError
from bankguard.data.catalog import ENTITY, SECONDS_PER_DAY, Dataset
from bankguard.data.ingest import MANIFEST, quote_path
from bankguard.data.store import open_store
from bankguard.features.catalog import FEATURES

logger = logging.getLogger(__name__)

FEATURES_FILE = "features.parquet"
HISTORY_DAYS = 30

# First and last week of each partition. The weeks in between separate them: neighbouring
# transactions resemble each other, and in production labels are not known immediately.
PARTITIONS = {"train": (0, 17), "validation": (19, 21), "test": (23, 26)}


def compute(connection: duckdb.DuckDBPyConnection) -> None:
    """Calculate ``engineered`` from the relations ``transactions`` and ``identities``.

    It is the only implementation of the historical features. Whoever scores a new
    transaction must provide its last 30 days in those same relations.
    """
    sql = files("bankguard.features").joinpath("features.sql").read_text(encoding="utf-8")
    connection.execute(sql.replace("{entity}", ENTITY))


def _partition() -> str:
    cases = " ".join(
        f"WHEN week BETWEEN {first} AND {last} THEN '{name}'"
        for name, (first, last) in PARTITIONS.items()
    )
    return f"CASE WHEN is_fraud IS NULL THEN 'unlabelled' {cases} ELSE 'gap' END"


def select_features() -> str:
    """Return the query that puts the metadata and every feature together."""
    columns = ",\n".join(
        f"({feature.expression or feature.name})"
        f'{"" if feature.kind == "categorical" else "::FLOAT"} AS "{feature.name}"'
        for feature in FEATURES
    )
    return f"""
        WITH source AS (
            SELECT
                t.*, i.* EXCLUDE (TransactionID), e.* EXCLUDE (TransactionID),
                i.TransactionID IS NOT NULL AS has_identity,
                t.isFraud = 1 AS is_fraud,
                t.TransactionDT // {7 * SECONDS_PER_DAY} AS week,
                least((t.TransactionDT - min(t.TransactionDT) OVER ()) // {SECONDS_PER_DAY},
                      {HISTORY_DAYS}) AS history_days
            FROM transactions AS t
            LEFT JOIN identities AS i USING (TransactionID)
            JOIN engineered AS e USING (TransactionID)
        )
        SELECT TransactionID, client, TransactionDT AS event_second, history_days,
               {_partition()} AS partition, is_fraud,
               {columns}
        FROM source
    """


def build_features(
    dataset: Dataset, interim_dir: Path, output_dir: Path, *, force: bool = False
) -> dict[str, Any]:
    """Write the features of every transaction, or reuse them if nothing changed.

    Returns:
        The manifest, with the rows of each partition and the fingerprint of the content.

    Raises:
        DataError: If the dataset is not ingested or rows are lost or repeated.
    """
    with open_store(dataset, interim_dir) as connection:
        source = json.loads((interim_dir / MANIFEST).read_text(encoding="utf-8"))
        code = files("bankguard.features").joinpath("features.sql").read_text(encoding="utf-8")
        inputs = hashlib.sha256(
            repr(
                (source["catalog_sha256"], source["tables"], ENTITY, code, select_features())
            ).encode()
        ).hexdigest()

        target, manifest_path = output_dir / FEATURES_FILE, output_dir / MANIFEST
        if not force and target.is_file() and manifest_path.is_file():
            current: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
            if current["inputs_sha256"] == inputs:
                logger.info("The features are up to date")
                return current

        for name in ("transaction", "identity"):
            view = {"transaction": "transactions", "identity": "identities"}[name]
            connection.execute(
                f"CREATE VIEW {view} AS FROM train_{name} UNION ALL BY NAME FROM test_{name}"
            )
        logger.info("Calculating historical features")
        compute(connection)

        output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path.unlink(missing_ok=True)  # Written last: it certifies the file.
        temporary = output_dir / f".{FEATURES_FILE}"
        logger.info("Writing %s features", len(FEATURES))
        connection.execute(
            f"COPY ({select_features()} ORDER BY event_second, TransactionID) "
            f"TO {quote_path(temporary)} (FORMAT parquet, COMPRESSION zstd)"
        )
        manifest = _verify(connection, temporary) | {"inputs_sha256": inputs}
        temporary.replace(target)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _verify(connection: duckdb.DuckDBPyConnection, path: Path) -> dict[str, Any]:
    """Check that there is one row per transaction and describe the content."""
    result = connection.execute(
        f"""
        SELECT count(*), count(DISTINCT TransactionID),
               (SELECT count(*) FROM transactions), bit_xor(hash(f))::VARCHAR
        FROM {quote_path(path)} AS f
        """
    ).fetchone()
    assert result is not None  # noqa: S101 - An aggregate always returns one row.
    rows, distinct, expected, fingerprint = result
    if not rows == distinct == expected:
        raise DataError(f"{expected} transactions became {rows} rows ({distinct} distinct)")
    partitions = connection.execute(
        f"""
        SELECT partition, count(*), count(*) FILTER (is_fraud),
               min(event_second) // {SECONDS_PER_DAY}, max(event_second) // {SECONDS_PER_DAY}
        FROM {quote_path(path)} GROUP BY partition ORDER BY min(event_second)
        """
    ).fetchall()
    return {
        "rows": rows,
        "features": len(FEATURES),
        "content_fingerprint": fingerprint,
        "partitions": {
            name: {"rows": n, "frauds": frauds, "first_day": first, "last_day": last}
            for name, n, frauds, first, last in partitions
        },
    }
