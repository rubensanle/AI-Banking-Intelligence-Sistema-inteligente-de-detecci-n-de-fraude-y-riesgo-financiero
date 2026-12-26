"""Load, transformation and permissions on a real PostgreSQL.

The artificial data go to ``bankguard_test``. The real database is only read.
"""

import json
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg
import pytest

from bankguard.core.config import DatabaseSettings, Settings, load_settings
from bankguard.core.exceptions import BankGuardError, WarehouseError
from bankguard.data.catalog import Dataset
from bankguard.warehouse import load as load_module
from bankguard.warehouse.database import Role, connect
from bankguard.warehouse.load import LoadResult, load
from bankguard.warehouse.report import build_report
from bankguard.warehouse.transform import run_dbt

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]
SCHEMA_DIR = REPOSITORY / "sql" / "schema"


def fetch(database: DatabaseSettings, query: str, role: Role = "reader") -> list[tuple[Any, ...]]:
    with connect(database, role) as connection:
        return connection.execute(query.encode()).fetchall()


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Return the settings of the repository, or skip if PostgreSQL is not running."""
    settings = load_settings(REPOSITORY)
    try:
        connect(settings.database, "etl").close()
    except BankGuardError as exc:
        pytest.skip(f"PostgreSQL is not available: {str(exc).splitlines()[0]}")
    return settings


@pytest.fixture(scope="session")
def database(settings: Settings) -> DatabaseSettings:
    """Return an empty test database."""
    database = settings.database.model_copy(update={"name": "bankguard_test"})
    with connect(database, "etl") as connection:
        connection.execute("DROP SCHEMA IF EXISTS raw, staging, intermediate, marts CASCADE")
    return database


@pytest.fixture(scope="session")
def loaded(
    database: DatabaseSettings, small_dataset: Dataset, ingested_template: Path
) -> LoadResult:
    return load(small_dataset, ingested_template / "out", SCHEMA_DIR, database)


@pytest.fixture(scope="session")
def marts(
    loaded: LoadResult, database: DatabaseSettings, tmp_path_factory: pytest.TempPathFactory
) -> DatabaseSettings:
    """Build the models. dbt also runs its own tests, so a broken rule fails here."""
    run_dbt(REPOSITORY / "warehouse", tmp_path_factory.mktemp("dbt"), database)
    return database


def test_load_is_complete_and_is_not_repeated(
    loaded: LoadResult, database: DatabaseSettings, small_dataset: Dataset, ingested_template: Path
) -> None:
    assert loaded == LoadResult(transactions=480, identities=240, written=True)

    arguments = (small_dataset, ingested_template / "out", SCHEMA_DIR, database)
    assert load(*arguments) == LoadResult(480, 240, written=False)
    assert load(*arguments, force=True) == LoadResult(480, 240, written=True)


def test_a_load_that_does_not_reconcile_is_undone(
    loaded: LoadResult,
    database: DatabaseSettings,
    small_dataset: Dataset,
    ingested_template: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Each engine answers with its own version, so the totals can never agree.
    monkeypatch.setitem(load_module._CONTROL_TOTALS, "transactions", "SELECT version(), 1")
    count = "SELECT count(*), (SELECT count(*) FROM raw.loads) FROM raw.transactions"
    before = fetch(database, count, "etl")

    with pytest.raises(WarehouseError, match="does not match its source"):
        load(small_dataset, ingested_template / "out", SCHEMA_DIR, database, force=True)

    assert fetch(database, count, "etl") == before


def test_marts_agree_with_an_independent_calculation(
    marts: DatabaseSettings, synthetic_frames: dict[str, pd.DataFrame]
) -> None:
    train = synthetic_frames["train_transaction"]
    expected = {
        product: (len(group), int(group["isFraud"].sum()))
        for product, group in train.groupby("ProductCD")
    }
    actual = fetch(
        marts,
        "SELECT category, transactions, frauds FROM marts.agg_segments WHERE segment = 'product'",
    )

    assert {category: (n, frauds) for category, n, frauds in actual} == expected
    assert fetch(marts, "SELECT count(*) FROM marts.fct_transactions") == [(480,)]


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT 1 FROM raw.transactions",
        "SELECT 1 FROM intermediate.int_transactions",
        "DELETE FROM marts.agg_rules",
        "CREATE TABLE marts.intruder (a int)",
        "CREATE TABLE public.intruder (a int)",
        "CREATE SCHEMA intruder",
    ],
)
def test_reader_only_sees_the_marts_and_cannot_write(
    marts: DatabaseSettings, statement: str
) -> None:
    connection = connect(marts, "reader")
    connection.autocommit = True
    with connection:
        # A session can turn this protection off, so the privileges must hold on their own.
        connection.execute("SET default_transaction_read_only = off")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(statement.encode())


def test_report_runs_every_query_and_describes_every_column(
    marts: DatabaseSettings, settings: Settings, tmp_path: Path
) -> None:
    shutil.copytree(REPOSITORY / "sql", tmp_path / "sql")
    build_report(settings.model_copy(update={"project_root": tmp_path, "database": marts}))

    report = (tmp_path / "docs" / "reports" / "sql_analytics.md").read_text(encoding="utf-8")
    dictionary = (tmp_path / "docs" / "warehouse_dictionary.md").read_text(encoding="utf-8")
    assert report.count("Consulta: ") == len(list((REPOSITORY / "sql" / "analytics").iterdir()))
    models = list((REPOSITORY / "warehouse" / "models" / "marts").glob("*.sql"))
    assert dictionary.count("\n## ") == len(models)
    assert "| None |" not in dictionary


def test_report_requires_the_marts(database: DatabaseSettings, settings: Settings) -> None:
    missing = settings.database.model_copy(update={"name": "postgres"})

    with pytest.raises(WarehouseError):
        build_report(settings.model_copy(update={"database": missing}))


def test_a_failed_dbt_run_is_an_error(database: DatabaseSettings, tmp_path: Path) -> None:
    with pytest.raises(WarehouseError, match="dbt failed"):
        run_dbt(REPOSITORY / "warehouse", tmp_path, database, ["build", "--unknown-option"])


@pytest.mark.data
def test_real_warehouse_agrees_with_the_exploratory_analysis(settings: Settings) -> None:
    """PostgreSQL and DuckDB must give the same answer through independent code."""
    findings = json.loads(
        (REPOSITORY / "docs" / "reports" / "eda_findings.json").read_text(encoding="utf-8")
    )
    try:
        totals = fetch(
            settings.database,
            "SELECT count(*), count(*) FILTER (WHERE is_fraud), sum(amount), "
            "count(DISTINCT entity_key) FROM marts.fct_transactions WHERE split = 'train'",
        )
    except psycopg.Error:
        pytest.skip("The real data are not loaded")
    segments = fetch(
        settings.database,
        "SELECT segment, category, fraud_rate FROM marts.agg_segments "
        "WHERE segment IN ('product', 'hour of day')",
    )

    train, rates = findings["overview"]["train"], findings["fraud_rate"]
    assert totals == [
        (
            train["transactions"],
            train["frauds"],
            Decimal(str(train["amount"])),
            findings["entities"]["entities"],
        )
    ]
    actual = {(segment, category): float(rate) for segment, category, rate in segments}
    expected = {("product", name): rate for name, rate in rates["product"].items()}
    expected |= {("hour of day", f"{int(hour):02}"): rate for hour, rate in rates["hour"].items()}
    assert actual == pytest.approx(expected, abs=1e-6)
