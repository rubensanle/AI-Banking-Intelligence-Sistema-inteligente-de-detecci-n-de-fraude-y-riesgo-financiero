"""Publication of the final model and export of the dashboard, on a real PostgreSQL.

Everything goes to ``bankguard_test``. The project and its data are artificial.
"""

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from bankguard.assistant.tools import Services, execute
from bankguard.cli import main
from bankguard.core.config import DatabaseSettings, Settings, get_settings, load_settings
from bankguard.core.exceptions import BankGuardError, WarehouseError
from bankguard.dashboard import model
from bankguard.dashboard.export import export_tables
from bankguard.data.catalog import IEEE_CIS, Dataset
from bankguard.models.economics import Economics
from bankguard.services.publish import EXPLAINED_PER_DAY, REASONS, TABLES, publish
from bankguard.services.queries import SEGMENTS
from bankguard.warehouse.database import connect
from bankguard.warehouse.load import load
from bankguard.warehouse.transform import run_dbt

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]
SCHEMA_DIR = REPOSITORY / "sql" / "schema"
NAME = "bankguard_test"


def _rows(database: DatabaseSettings, query: str) -> list[tuple[object, ...]]:
    with connect(database, "etl") as connection:
        return connection.execute(query.encode()).fetchall()


@pytest.fixture(scope="module")
def project(optimised: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Settings]:
    """Return the settings of an artificial project over the empty test database."""
    root = Path(shutil.copytree(optimised, tmp_path_factory.mktemp("published") / "project"))
    database = load_settings(REPOSITORY).database.model_copy(update={"name": NAME})
    try:
        with connect(database, "etl") as connection:
            connection.execute("DROP SCHEMA IF EXISTS raw, staging, intermediate, marts CASCADE")
    except BankGuardError as exc:
        pytest.skip(f"PostgreSQL is not available: {str(exc).splitlines()[0]}")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("BANKGUARD_PROJECT_ROOT", str(root))
        get_settings.cache_clear()
        yield get_settings().model_copy(update={"database": database})
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def published(project: Settings, small_dataset: Dataset) -> dict[str, int]:
    # The model cannot be published before its transactions are in the warehouse.
    with pytest.raises(WarehouseError):
        publish(project, SCHEMA_DIR)
    load(small_dataset, project.interim_dir / IEEE_CIS.name, SCHEMA_DIR, project.database)
    return publish(project, SCHEMA_DIR)


@pytest.fixture(scope="module")
def marts(
    project: Settings, published: dict[str, int], tmp_path_factory: pytest.TempPathFactory
) -> Settings:
    folder = tmp_path_factory.mktemp("marts")
    assert published["predictions"]
    with pytest.raises(WarehouseError):  # There is nothing to export before dbt.
        export_tables(project, folder / "early")
    run_dbt(REPOSITORY / "warehouse", folder / "dbt", project.database)
    return project


def test_publication_is_complete_and_repeating_it_replaces_it(
    project: Settings, published: dict[str, int]
) -> None:
    counts = {
        name: _rows(project.database, f"SELECT count(*) FROM raw.{name}")[0][0] for name in TABLES
    }
    assert counts == published
    assert publish(project, SCHEMA_DIR) == published
    assert _rows(project.database, "SELECT count(*) FROM raw.predictions") == [
        (published["predictions"],)
    ]
    assert _rows(project.database, "SELECT count(*) FROM raw.publications") == [(2,)]


def test_only_transactions_judged_by_a_model_that_had_not_seen_them(
    project: Settings, published: dict[str, int]
) -> None:
    weeks = _rows(
        project.database,
        "SELECT DISTINCT p.period, t.transaction_dt / 604800 "
        "FROM raw.predictions AS p JOIN raw.transactions AS t USING (transaction_id)",
    )
    assert {week for period, week in weeks if period == "validation"} <= {19, 20, 21}
    assert {week for period, week in weeks if period == "test"} <= {23, 24, 25, 26}
    explained = _rows(project.database, "SELECT count(DISTINCT transaction_id) FROM raw.reasons")
    test = _rows(project.database, "SELECT count(*) FROM raw.predictions WHERE period = 'test'")
    assert EXPLAINED_PER_DAY > 100
    assert explained == test  # So few artificial transactions are all explained.
    assert published["reasons"] % min(REASONS, 6) == 0


def test_marts_and_dashboard_agree_with_the_predictions(
    marts: Settings, published: dict[str, int], tmp_path: Path
) -> None:
    rows = export_tables(marts, tmp_path / "data")

    facts = pd.read_parquet(tmp_path / "data" / "operaciones.parquet")
    assert facts["transaction_id"].is_unique
    assert len(facts) == rows[model.FACT]
    assert facts["probability"].notna().sum() == published["predictions"]
    assert (facts["period"] == model.NOT_JUDGED).sum() == facts["probability"].isna().sum()
    judged = facts.dropna(subset=["probability"])
    first = judged[judged["daily_rank"] == 1]
    assert len(first) == judged["day_number"].nunique()
    best = judged.groupby("day_number")["probability"].max()
    assert (first.set_index("day_number")["probability"].sort_index() == best).all()
    # Every key of the facts has its row in the other tables.
    for many, key, one, other in model.RELATIONSHIPS:
        tables = {table.name: table for table in model.TABLES}
        source = next(c.source for c in tables[many].columns if c.name == key)
        target = next(c.source for c in tables[one].columns if c.name == other)
        keys = pd.read_parquet(tmp_path / "data" / f"{tables[one].file}.parquet")[target]
        values = pd.read_parquet(tmp_path / "data" / f"{tables[many].file}.parquet")[source]
        assert keys.is_unique
        assert set(values) <= set(keys)


@pytest.fixture(scope="module")
def judged(marts: Settings, tmp_path_factory: pytest.TempPathFactory) -> pd.DataFrame:
    """Return the transactions of the test period, to repeat the calculations with pandas."""
    folder = tmp_path_factory.mktemp("facts")
    export_tables(marts, folder)
    facts = pd.read_parquet(folder / "operaciones.parquet")
    return facts[facts["period"] == "test"]


def ask(settings: Settings, tool: str, **arguments: object) -> dict[str, Any]:
    outcome = execute(Services(settings), tool, arguments)
    assert outcome.data is not None, outcome.content
    return outcome.data


def test_every_general_tool_answers_with_the_figures_of_the_warehouse(marts: Settings) -> None:
    fraud, labelled = _rows(
        marts.database,
        "SELECT count(*) FILTER (WHERE is_fraud), count(is_fraud) FROM marts.fct_transactions",
    )[0]

    overview = ask(marts, "platform_overview")
    assert (overview["frauds"], overview["transactions"]) == (fraud, labelled)
    for segment in SEGMENTS:
        categories = ask(marts, "fraud_by_segment", segment=segment)["categories"]
        # The query lists 30 categories: the artificial data have fewer.
        assert sum(row["transactions"] for row in categories) == labelled, segment
        assert sum(row["frauds"] for row in categories) == fraud, segment
    weights = [
        row["weight_percent"] for row in ask(marts, "important_features", count=5)["features"]
    ]
    assert weights == sorted(weights, reverse=True)
    performance = ask(marts, "model_performance")
    assert {row["period"] for row in performance["periods"]} >= {"validation", "test"}
    assert performance["weeks"]


def test_transactions_are_listed_and_explained(marts: Settings, judged: pd.DataFrame) -> None:
    listed = ask(marts, "riskiest_transactions", count=5, day=None, status="any")["transactions"]
    best = judged.sort_values(["probability", "transaction_id"], ascending=[False, True])
    assert [row["transaction_id"] for row in listed] == best["transaction_id"].head(5).tolist()
    day = int(best["day_number"].iloc[0])
    of_day = ask(marts, "riskiest_transactions", count=20, day=day, status="any")["transactions"]
    assert {row["day"] for row in of_day} == {day}

    chosen = int(best["transaction_id"].iloc[0])
    stored = ask(marts, "explain_transaction", transaction_id=chosen)
    assert stored["probability_percent"] == pytest.approx(
        100 * best["probability"].iloc[0], abs=0.06
    )
    # What is calculated at the moment is what was published.
    now = Services(marts).explanations.explain(chosen, 5)
    assert now["probability_percent"] == stored["probability_percent"]
    assert [row["label"] for row in now["reasons"]] == [r["label"] for r in stored["reasons"]]
    unknown = execute(Services(marts), "explain_transaction", {"transaction_id": 999_999_999})
    assert unknown.is_error


def test_simulations_repeat_the_calculation_of_the_economic_analysis(
    marts: Settings, judged: pd.DataFrame
) -> None:
    is_fraud = judged["is_fraud"].to_numpy(dtype=bool)
    amount = judged["amount"].to_numpy(dtype=float)
    scenarios = Economics.read(marts.project_root)
    for tool, arguments, alert in (
        ("simulate_threshold", {"threshold_percent": 20.0}, judged["probability"] >= 0.2),
        ("simulate_capacity", {"daily_reviews": 2}, judged["daily_rank"] <= 2),
    ):
        chosen = alert.to_numpy(dtype=bool)
        result = ask(marts, tool, **arguments)["result"]

        assert result["alerts"] == chosen.sum()
        assert 0 < chosen.sum() < len(judged)
        costs = sorted(row["relative_cost_percent"] for row in result["simulated_costs"])
        parts = [scenario.cost(is_fraud, amount, chosen) for scenario in scenarios.values()]
        expected = sorted(100 * part["total"] / part["without_review"] for part in parts)
        assert costs == pytest.approx(expected, abs=0.01)


def test_commands_need_a_trained_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "base.yaml").touch()
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(tmp_path))
    get_settings.cache_clear()
    assert main(["publish"]) == 1
