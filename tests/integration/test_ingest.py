"""Ingestion of artificial files through the real DuckDB and Pandera engines."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS, Dataset
from bankguard.data.ingest import ingest
from bankguard.data.store import open_store

pytestmark = pytest.mark.integration


def edit(raw: Path, table: str, change: Callable[[pd.DataFrame], pd.DataFrame]) -> None:
    path = raw / f"{table}.csv"
    change(pd.read_csv(path)).to_csv(path, index=False)


def test_ingested_tables_keep_every_row_and_value(
    raw_files: Path, small_dataset: Dataset, ingested: Path
) -> None:
    manifest = json.loads((ingested / "manifest.json").read_text(encoding="utf-8"))
    original = pd.read_csv(raw_files / "train_transaction.csv")
    with open_store(small_dataset, ingested) as connection:
        stored = connection.execute("FROM train_transaction").df()
        identity = connection.execute("SELECT id_01, DeviceInfo FROM test_identity").df()

    # Pandas represents a missing text in several ways; what matters is that it is missing.
    pd.testing.assert_frame_equal(stored.isna(), original.isna())
    pd.testing.assert_frame_equal(stored.fillna(-1), original.fillna(-1), check_dtype=False)
    assert manifest["tables"]["train_transaction"]["rows"] == len(original)
    assert identity["DeviceInfo"].iloc[0] == 'Quoted, "device"'


def test_unchanged_sources_are_not_converted_again(
    raw_files: Path, small_dataset: Dataset, ingested: Path
) -> None:
    written = (ingested / "train_transaction.parquet").stat().st_mtime_ns

    first = ingest(small_dataset, raw_files, ingested)
    assert (ingested / "train_transaction.parquet").stat().st_mtime_ns == written

    edit(raw_files, "train_transaction", lambda f: f.assign(TransactionAmt=9.99))
    assert ingest(small_dataset, raw_files, ingested)["tables"] != first["tables"]


@pytest.mark.parametrize(
    ("table", "change", "message"),
    [
        ("train_transaction", lambda f: f.drop(columns="V7"), "V7"),
        ("train_transaction", lambda f: f.assign(TransactionAmt="ten"), "Cannot convert"),
        ("train_transaction", lambda f: f.assign(TransactionAmt=-1.0), "TransactionAmt"),
        ("train_transaction", lambda f: f.assign(ProductCD="Z"), "ProductCD"),
        ("train_transaction", lambda f: f.assign(isFraud=2), "isFraud"),
        ("train_transaction", lambda f: f.assign(TransactionID=1), "TransactionID"),
        ("train_transaction", lambda f: f.iloc[50:], "without a transaction"),
        ("test_transaction", lambda f: f.assign(TransactionDT=5), "do not come after train"),
        ("train_identity", lambda f: f.assign(id_12=None), "id_12"),
    ],
)
def test_invalid_data_is_rejected_and_the_previous_output_survives(
    raw_files: Path,
    small_dataset: Dataset,
    ingested: Path,
    table: str,
    change: Callable[[pd.DataFrame], pd.DataFrame],
    message: str,
) -> None:
    before = {path.name: path.read_bytes() for path in ingested.iterdir()}

    edit(raw_files, table, change)
    with pytest.raises(DataError, match=message):
        ingest(small_dataset, raw_files, ingested)

    assert {path.name: path.read_bytes() for path in ingested.iterdir()} == before


def test_transactions_shared_by_train_and_test_are_rejected(
    raw_files: Path, small_dataset: Dataset, tmp_path: Path
) -> None:
    shift = 10_000
    for table in ("test_transaction", "test_identity"):
        edit(raw_files, table, lambda f: f.assign(TransactionID=f["TransactionID"] - shift))

    with pytest.raises(DataError, match="both train and test"):
        ingest(small_dataset, raw_files, tmp_path / "out")


def test_truncated_download_is_rejected(raw_files: Path, tmp_path: Path) -> None:
    with pytest.raises(DataError, match="download may be incomplete"):
        ingest(IEEE_CIS, raw_files, tmp_path / "out")


def test_interrupted_ingestion_is_repeated(
    raw_files: Path, small_dataset: Dataset, ingested: Path
) -> None:
    (ingested / "manifest.json").unlink()
    with pytest.raises(DataError, match="not ingested"):
        open_store(small_dataset, ingested)

    ingest(small_dataset, raw_files, ingested)

    open_store(small_dataset, ingested).close()


def test_catalog_changes_invalidate_the_output(
    raw_files: Path, small_dataset: Dataset, ingested: Path
) -> None:
    first = json.loads((ingested / "manifest.json").read_text(encoding="utf-8"))
    counted = replace(
        small_dataset,
        tables=(replace(small_dataset.tables[0], expected_rows=240), *small_dataset.tables[1:]),
    )

    assert ingest(counted, raw_files, ingested)["catalog_sha256"] != first["catalog_sha256"]
