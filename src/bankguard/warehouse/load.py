"""Load of the business columns from Parquet into the ``raw`` schema."""

import hashlib
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import psycopg

from bankguard.core.config import DatabaseSettings
from bankguard.core.exceptions import WarehouseError
from bankguard.data.catalog import Dataset
from bankguard.data.ingest import MANIFEST, quote_path
from bankguard.data.store import open_store
from bankguard.warehouse.database import connect

logger = logging.getLogger(__name__)

_BUSINESS_COLUMNS = """
    TransactionID AS transaction_id, '{split}' AS split, {label} AS is_fraud,
    TransactionDT AS transaction_dt, TransactionAmt::DECIMAL(12, 3) AS transaction_amt,
    ProductCD AS product_cd, card1, card4, card6, addr1::INTEGER AS addr1, D1::INTEGER AS d1,
    P_emaildomain AS p_emaildomain, R_emaildomain AS r_emaildomain
"""
_PROJECTIONS = {
    "transactions": " UNION ALL ".join(
        f"SELECT {_BUSINESS_COLUMNS.format(split=split, label=label)} FROM {split}_transaction"
        for split, label in (("train", "isFraud"), ("test", "NULL"))
    ),
    "identities": " UNION ALL ".join(
        "SELECT TransactionID AS transaction_id, DeviceType AS devicetype, id_30, id_31 "
        f"FROM {split}_identity"
        for split in ("train", "test")
    ),
}
# Valid in both engines, so that their answers can be compared.
_CONTROL_TOTALS = {
    "transactions": """
        SELECT split, count(*), sum(is_fraud), sum(transaction_amt),
               min(transaction_dt), max(transaction_dt),
               count(DISTINCT card1), count(card4), count(card6), count(addr1), count(d1),
               count(p_emaildomain), count(r_emaildomain)
        FROM {schema}.transactions GROUP BY split ORDER BY split
    """,
    "identities": """
        SELECT count(*), sum(transaction_id), count(devicetype), count(id_30), count(id_31)
        FROM {schema}.identities
    """,
}


@dataclass(frozen=True)
class LoadResult:
    """Rows available in ``raw`` and whether this run had to write them."""

    transactions: int
    identities: int
    written: bool


def load(
    dataset: Dataset,
    parquet_dir: Path,
    schema_dir: Path,
    database: DatabaseSettings,
    *,
    force: bool = False,
) -> LoadResult:
    """Replace the content of ``raw`` with the validated Parquet files.

    Everything happens in one transaction: if the control totals of both engines
    differ, or anything else fails, the previous data stay in place.

    Raises:
        DataError: If the dataset has not been ingested.
        WarehouseError: If the load fails or does not reconcile.
    """
    with open_store(dataset, parquet_dir) as source:
        fingerprint = _fingerprint(parquet_dir, schema_dir)
        with connect(database, "etl") as target:
            try:
                for script in sorted(schema_dir.glob("*.sql")):
                    target.execute(script.read_bytes())
                last = target.execute(
                    "SELECT source_sha256, transactions, identities FROM raw.loads "
                    "ORDER BY load_id DESC LIMIT 1"
                ).fetchone()
                if last and last[0] == fingerprint and not force:
                    logger.info("The warehouse is up to date")
                    return LoadResult(last[1], last[2], written=False)
                counts = _copy(source, target)
                target.execute(
                    "INSERT INTO raw.loads (source_sha256, transactions, identities) "
                    "VALUES (%s, %s, %s)",
                    (fingerprint, counts["transactions"], counts["identities"]),
                )
            except (psycopg.Error, duckdb.Error) as exc:
                raise WarehouseError(f"The load failed and was undone: {exc}") from exc
    return LoadResult(counts["transactions"], counts["identities"], written=True)


def _fingerprint(parquet_dir: Path, schema_dir: Path) -> str:
    """Identify the source files, the table definitions and the projection."""
    digest = hashlib.sha256((parquet_dir / MANIFEST).read_bytes())
    for script in sorted(schema_dir.glob("*.sql")):
        digest.update(script.read_bytes())
    digest.update(repr(_PROJECTIONS).encode())
    return digest.hexdigest()


def _copy(source: duckdb.DuckDBPyConnection, target: psycopg.Connection) -> dict[str, int]:
    """Copy both tables and compare them with their origin. Return the rows of each."""
    target.execute("TRUNCATE raw.identities, raw.transactions")
    source.execute("CREATE SCHEMA projected")
    counts = {}
    with tempfile.TemporaryDirectory(prefix="bankguard-") as directory:
        for table, projection in _PROJECTIONS.items():
            logger.info("Loading raw.%s", table)
            source.execute(f"CREATE VIEW projected.{table} AS {projection}")
            columns = ", ".join(
                row[0] for row in source.execute(f"DESCRIBE projected.{table}").fetchall()
            )
            path = Path(directory) / f"{table}.csv"
            source.execute(
                f"COPY projected.{table} TO {quote_path(path)} "
                "(FORMAT csv, HEADER false, NULLSTR '\\N')"
            )
            with (
                path.open("rb") as file,
                target.cursor() as cursor,
                cursor.copy(
                    f"COPY raw.{table} ({columns}) FROM STDIN (FORMAT csv, NULL '\\N')"
                ) as copy,
            ):
                while block := file.read(1 << 20):
                    copy.write(block)
            counts[table] = _reconcile(source, target, table)
    target.execute("ANALYZE raw.transactions, raw.identities")
    return counts


def _reconcile(source: duckdb.DuckDBPyConnection, target: psycopg.Connection, table: str) -> int:
    query = _CONTROL_TOTALS[table]
    expected: list[tuple[Any, ...]] = source.execute(query.format(schema="projected")).fetchall()
    loaded = target.execute(query.format(schema="raw").encode()).fetchall()
    if loaded != expected:
        raise WarehouseError(
            f"raw.{table} does not match its source, so the load was undone. "
            f"Expected {expected}, loaded {loaded}"
        )
    return int(sum(row[1] for row in loaded) if table == "transactions" else loaded[0][0])
