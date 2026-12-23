"""The complete analysis on artificial data, and its agreement with the documentation."""

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from bankguard.core.config import load_settings
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.store import open_store
from bankguard.eda import profiling, report

pytestmark = pytest.mark.integration


def test_report_is_complete_and_reproducible(ingested_template: Path, project: Path) -> None:
    settings = load_settings(project)
    shutil.copytree(ingested_template / "out", settings.interim_dir / IEEE_CIS.name)

    written = report.build_report(settings)
    first = {path: path.read_bytes() for path in written}
    report.build_report(settings)

    assert {path: path.read_bytes() for path in written} == first
    assert sum(path.suffix == ".png" for path in written) == 9
    findings = json.loads((project / "docs/reports/eda_findings.json").read_text("utf-8"))
    assert findings["overview"]["train"]["transactions"] == 240
    assert findings["overview"]["train"]["frauds"] == 30
    dictionary = pd.read_csv(project / "docs/data_dictionary.csv")
    assert len(dictionary) == 394 + 40  # The key of the identity table is not repeated.
    assert dictionary["description"].notna().all()


@pytest.fixture
def findings(repository_root: Path) -> dict[str, Any]:
    path = repository_root / "docs" / "reports" / "eda_findings.json"
    content: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return content


@pytest.mark.data
def test_published_findings_match_the_real_data(findings: dict[str, Any]) -> None:
    settings = load_settings()
    directory = settings.interim_dir / IEEE_CIS.name
    if not (directory / "manifest.json").is_file():
        pytest.skip("IEEE-CIS is not available on this machine")

    with open_store(IEEE_CIS, directory) as connection:
        profiling.prepare(connection)
        overview = profiling.overview(connection)
        after_fraud = profiling.fraud_rate_after_fraud(connection)

    assert overview["train"] == pytest.approx(findings["overview"]["train"])
    assert after_fraud["fraud_rate"].tolist() == pytest.approx(
        list(findings["fraud_rate"]["after_fraud"].values()), abs=1e-6
    )


def _spanish(value: float, decimals: int = 0) -> str:
    text = f"{value:,.{decimals}f}"
    return text.translate(str.maketrans(",.", ".,"))


def test_documentation_quotes_the_current_findings(
    findings: dict[str, Any], repository_root: Path
) -> None:
    """Every key figure of the prose must be the one in the generated findings."""
    train, test = findings["overview"]["train"], findings["overview"]["test"]
    rates, auc = findings["fraud_rate"], findings["strongest_columns"]

    def percent(value: float) -> str:
        return f"{_spanish(value * 100, 1)} %"

    quoted = {
        "transactions": _spanish(train["transactions"]),
        "test transactions": _spanish(test["transactions"]),
        "frauds": _spanish(train["frauds"]),
        "fraud rate": percent(train["fraud_rate"]),
        "useless accuracy": percent(1 - train["fraud_rate"]),
        "fraud amount": percent(train["fraud_amount_share"]),
        "identity coverage": percent(train["identity_coverage"]),
        "missing": f"{findings['missing']['over_half']} de 394",
        "blocks": f"{findings['missing']['vesta_blocks']} bloques exactos",
        "shift D13": f"{_spanish(findings['missing']['largest_shift']['D13'] * 100, 1)} puntos",
        "repeated groups": _spanish(findings["duplicates"]["repeated_groups"]),
        "D9 rows": _spanish(findings["anomalies"]["rows_with_d9"]),
        "lowest decile": percent(rates["amount_decile"]["1"]),
        "top decile amount": percent(findings["top_decile_fraud_amount_share"]),
        "product C": percent(rates["product"]["C"]),
        "product W": percent(rates["product"]["W"]),
        "credit": percent(rates["card_type"]["credit"]),
        "debit": percent(rates["card_type"]["debit"]),
        "best hour": f"{percent(min(rates['hour'].values()))} a las 13 h",
        "worst hour": f"{percent(max(rates['hour'].values()))} a las 7 h",
        "best week": percent(min(rates["week"].values())),
        "worst week": percent(max(rates["week"].values())),
        "entities": _spanish(findings["entities"]["entities"]),
        "entities with fraud": _spanish(findings["entities"]["with_fraud"]),
        "repeated fraud": percent(findings["entities"]["repeated_fraud_share"]),
        "no previous fraud": percent(rates["after_fraud"]["Sin fraude previo"]),
        "after fraud": percent(rates["after_fraud"]["1-7 días"]),
        "after fraud, same card": percent(rates["after_fraud_same_card"]["1-7 días"]),
        "D5": f"`D5` llega a {_spanish(auc['D5'], 2)}",
        "V258": f"`V258` a {_spanish(auc['V258'], 2)}",
        "redundant": f"{findings['vesta_redundant']} de las 339",
    }
    text = (repository_root / "docs" / "BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md").read_text("utf-8")

    assert {name: value for name, value in quoted.items() if value not in text} == {}
