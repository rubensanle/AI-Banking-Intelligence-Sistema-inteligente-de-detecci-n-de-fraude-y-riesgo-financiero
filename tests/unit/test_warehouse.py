"""Parts of the warehouse that do not need a database."""

import re
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import SecretStr

from bankguard.core.config import DatabaseSettings
from bankguard.core.exceptions import ConfigurationError, WarehouseError
from bankguard.warehouse.database import connect
from bankguard.warehouse.report import markdown_table
from bankguard.warehouse.transform import run_dbt


def test_missing_password_explains_how_to_create_it() -> None:
    with pytest.raises(ConfigurationError, match="init-env"):
        connect(DatabaseSettings(), "etl")


def test_unreachable_server_is_reported_without_the_password() -> None:
    database = DatabaseSettings(port=1, reader_password=SecretStr("top-secret"))

    with pytest.raises(WarehouseError, match="docker compose up") as caught:
        connect(database, "reader")
    assert "top-secret" not in str(caught.value)


def test_missing_dbt_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))

    with pytest.raises(WarehouseError, match="uv sync"):
        run_dbt(tmp_path, tmp_path, DatabaseSettings(password=SecretStr("x")))


def test_tables_use_the_spanish_format_and_align_numbers() -> None:
    table = markdown_table(["a", "b"], [("x", None), ("y", Decimal("-1234.50")), ("z", 1000)])

    assert table.splitlines() == [
        "| a | b |",
        "| --- | ---: |",
        "| x |  |",
        "| y | -1.234,50 |",
        "| z | 1.000 |",
    ]


def test_every_query_is_documented_and_only_reads_the_marts(repository_root: Path) -> None:
    queries = sorted((repository_root / "sql" / "analytics").glob("*.sql"))

    assert queries
    for path in queries:
        text = path.read_text(encoding="utf-8")
        assert re.match(r"-- title: .+\n-- question: ¿.+\?\n", text), path.name
        schemas = set(re.findall(r"\b(raw|staging|intermediate|marts)\.\w+", text))
        assert schemas == {"marts"}, path.name


def test_container_and_application_share_the_default_port(repository_root: Path) -> None:
    compose = (repository_root / "docker-compose.yml").read_text(encoding="utf-8")

    assert f"127.0.0.1:${{BANKGUARD_DATABASE__PORT:-{DatabaseSettings().port}}}:5432" in compose


def test_documentation_quotes_the_current_results(repository_root: Path) -> None:
    """Each table row and key figure of the prose must come from the generated reports."""
    docs = repository_root / "docs"
    chapter = (docs / "BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md").read_text(encoding="utf-8")
    report = (docs / "reports" / "sql_analytics.md").read_text(encoding="utf-8")
    names = {
        "missing address": "Sin dirección",
        "velocity": "Velocidad",
        "new client": "Cliente nuevo",
        "high amount": "Importe alto",
        "any rule": "Alguna regla",
    }
    for rule, name in names.items():
        found = re.search(rf"^\| {rule} \| (.+) \|$", report, re.MULTILINE)
        assert found, rule
        alerts, _, precision, recall, amount = found[1].split(" | ")
        row = f"| {name} | {alerts} | {precision} % | {recall} % | {amount} % |"
        assert row in chapter, row

    for source, quote in {
        "| 1 | 111.380 | 18,86 | 9.504 | 8,53 |": "8,53 % con una regla",
        "| 2 | 30.804 | 5,22 | 2.170 | 7,04 |": "7,04 % con dos",
        "| 3 | 1.107 | 0,19 | 63 | 5,69 |": "5,69 % con tres",
        "| C | 68.519 | 95,0 |": "el 95,0 % de sus operaciones",
        "| W | 439.670 | 0,1 |": "0,1 % del producto W",
        "| any rule | 143.293 | 24,26 |": "el 24,26 % de las operaciones",
        "| 2,04 | 3,05 | 2.054.325 |": "2.054.325 de los 3.083.845",
    }.items():
        assert source in report, source
        assert quote in chapter, quote
