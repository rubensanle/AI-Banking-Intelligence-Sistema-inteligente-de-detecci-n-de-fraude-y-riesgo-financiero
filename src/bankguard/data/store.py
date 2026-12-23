"""Read access to the validated Parquet files through DuckDB."""

from pathlib import Path

import duckdb

from bankguard.core.exceptions import DataError
from bankguard.data.catalog import Dataset
from bankguard.data.ingest import MANIFEST, quote_path


def open_store(dataset: Dataset, directory: Path) -> duckdb.DuckDBPyConnection:
    """Open an in-memory database with one view per table.

    Raises:
        DataError: If the dataset has not been ingested.
    """
    if not (directory / MANIFEST).is_file():
        raise DataError(f"{dataset.name} is not ingested. Run: bankguard ingest")
    connection = duckdb.connect()
    for table in dataset.tables:
        path = quote_path(directory / f"{table.name}.parquet")
        connection.execute(f"CREATE VIEW {table.name} AS FROM {path}")
    return connection
