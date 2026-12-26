"""Conversion of the original CSV files into typed and validated Parquet.

The originals are never modified. The output appears only when every table has
passed validation, together with a manifest that records where it comes from.
"""

import csv
import hashlib
import json
import logging
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS, Dataset, Table, normalise_column
from bankguard.data.contracts import CONTRACTS, validate

logger = logging.getLogger(__name__)

MANIFEST = "manifest.json"
Manifest = dict[str, Any]


def quote_path(path: Path) -> str:
    """Return a path as a SQL string literal."""
    return "'" + path.as_posix().replace("'", "''") + "'"


def ingest(dataset: Dataset, raw_dir: Path, output_dir: Path, *, force: bool = False) -> Manifest:
    """Convert a dataset into Parquet, or reuse the output if nothing changed.

    Args:
        dataset: Description of the expected files.
        raw_dir: Directory with the original CSV files.
        output_dir: Destination of the Parquet files and the manifest.
        force: Rebuild even when the sources and the catalog are unchanged.

    Returns:
        The manifest, with the hash, size and row count of each source.

    Raises:
        DataError: If a file is missing or malformed, or breaks its contract. The
            previous output, if any, is left untouched.
    """
    missing = [t.filename for t in dataset.tables if not (raw_dir / t.filename).is_file()]
    if missing:
        raise DataError(f"Missing in {raw_dir}: {', '.join(missing)}. See data/README.md")

    with ThreadPoolExecutor() as pool:
        hashes = list(pool.map(lambda t: _sha256(raw_dir / t.filename), dataset.tables))
    sources = {t.name: digest for t, digest in zip(dataset.tables, hashes, strict=True)}
    catalog = hashlib.sha256(repr(dataset).encode()).hexdigest()

    current = _read_manifest(output_dir)
    is_complete = all((output_dir / f"{t.name}.parquet").is_file() for t in dataset.tables)
    if (
        not force
        and is_complete
        and current.get("catalog_sha256") == catalog
        and {name: t["sha256"] for name, t in current["tables"].items()} == sources
    ):
        logger.info("%s is up to date", dataset.name)
        return current

    output_dir.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=output_dir, prefix=".staging-") as name,
        duckdb.connect() as connection,
    ):
        staging = Path(name)
        tables = {}
        for table in dataset.tables:
            source = raw_dir / table.filename
            rows = _convert(connection, table, source, staging / f"{table.name}.parquet")
            tables[table.name] = {
                "source": table.filename,
                "sha256": sources[table.name],
                "source_bytes": source.stat().st_size,
                "rows": rows,
                "columns": len(table.columns),
            }
        if dataset.name == IEEE_CIS.name:  # The only one with more than one table.
            _check_relations(connection, staging)
        for table in dataset.tables:
            (staging / f"{table.name}.parquet").replace(output_dir / f"{table.name}.parquet")

    manifest: Manifest = {
        "dataset": dataset.name,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "catalog_sha256": catalog,
        "tables": tables,
    }
    # Written last: without it, an interrupted run is repeated instead of trusted.
    (output_dir / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _read_manifest(output_dir: Path) -> Manifest:
    path = output_dir / MANIFEST
    if not path.is_file():
        return {}
    manifest: Manifest = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def _convert(
    connection: duckdb.DuckDBPyConnection, table: Table, source: Path, target: Path
) -> int:
    """Convert one file, check its contract and return its number of rows."""
    with source.open(encoding="utf-8", newline="") as file:
        header = [normalise_column(name) for name in next(csv.reader(file), [])]
    if header != list(table.columns):
        absent = sorted(set(table.columns) - set(header))
        extra = sorted(set(header) - set(table.columns))
        raise DataError(
            f"Unexpected columns in {source.name}. Absent: {absent or 'none'}. "
            f"Extra: {extra or 'none'}. The order must also match."
        )

    logger.info("Converting %s", source.name)
    try:
        connection.execute(
            f"COPY (FROM read_csv({quote_path(source)}, header = true, auto_detect = false, "
            f"delim = ',', quote = '\"', escape = '\"', columns = {table.columns})) "
            f"TO {quote_path(target)} (FORMAT parquet, COMPRESSION zstd)"
        )
        columns = ", ".join(f'"{name}"' for name in CONTRACTS[table.name].columns)
        frame = connection.execute(f"SELECT {columns} FROM {quote_path(target)}").df()
    except duckdb.Error as exc:
        raise DataError(f"Cannot convert {source.name}: {exc}") from exc

    if table.expected_rows is not None and len(frame) != table.expected_rows:
        raise DataError(
            f"{source.name} has {len(frame)} rows instead of {table.expected_rows}. "
            "The download may be incomplete."
        )
    validate(table.name, frame)
    return len(frame)


def _check_relations(connection: duckdb.DuckDBPyConnection, directory: Path) -> None:
    """Check the rules of IEEE-CIS that involve more than one table."""
    paths = {t.name: quote_path(directory / f"{t.name}.parquet") for t in IEEE_CIS.tables}
    train, test = paths["train_transaction"], paths["test_transaction"]
    rules = {
        f"{split}: identity rows without a transaction": (
            f"SELECT count(*) FROM {paths[f'{split}_identity']} "
            f"ANTI JOIN {paths[f'{split}_transaction']} USING (TransactionID)"
        )
        for split in ("train", "test")
    }
    rules["transactions present in both train and test"] = (
        f"SELECT count(*) FROM {train} SEMI JOIN {test} USING (TransactionID)"
    )
    rules["test transactions that do not come after train"] = (
        f"SELECT count(*) FROM {test} "
        f"WHERE TransactionDT <= (SELECT max(TransactionDT) FROM {train})"
    )
    broken = []
    for rule, query in rules.items():
        row = connection.execute(query).fetchone()
        if row and row[0]:
            broken.append(f"{rule} ({row[0]})")
    if broken:
        raise DataError(f"Broken relations: {'; '.join(broken)}")
