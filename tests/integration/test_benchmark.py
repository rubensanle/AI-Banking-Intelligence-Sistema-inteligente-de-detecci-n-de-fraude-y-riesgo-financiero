"""Contrast with other datasets, over artificial files with their same columns."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bankguard.cli import main
from bankguard.core.config import get_settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import CREDIT_CARD, IEEE_CIS, PAYSIM, SECONDS_PER_DAY, Dataset
from bankguard.data.ingest import ingest
from bankguard.data.store import open_store
from bankguard.eda import benchmark_report
from bankguard.eda.benchmark_report import verdict
from bankguard.models import baselines, benchmark

REPOSITORY = Path(__file__).resolve().parents[2]
CARD = replace(CREDIT_CARD, tables=(replace(CREDIT_CARD.tables[0], expected_rows=None),))
MOBILE = replace(PAYSIM, tables=(replace(PAYSIM.tables[0], expected_rows=None),))

pytestmark = pytest.mark.integration


def card_payments() -> pd.DataFrame:
    generator = np.random.default_rng(5)
    rows = 2_000
    frame = pd.DataFrame({"Time": np.sort(generator.integers(0, 2 * SECONDS_PER_DAY, rows))})
    fraud = generator.random(rows) < 0.05
    for number in range(1, 29):
        frame[f"V{number}"] = generator.normal(size=rows) + (2 * fraud if number == 1 else 0)
    return frame.assign(Amount=generator.uniform(0, 100, rows), Class=fraud.astype(int))


def mobile_payments() -> pd.DataFrame:
    # Day 1: two emptied accounts, only one of them fraud. Day 2: a fraud that empties nothing.
    rows = [
        (1, "TRANSFER", 100.0, 100.0, 1),
        (2, "CASH_OUT", 50.0, 50.0, 0),
        (24, "PAYMENT", 30.0, 30.0, 0),
        (25, "CASH_OUT", 10.0, 90.0, 1),
    ]
    frame = pd.DataFrame(rows, columns=["step", "type", "amount", "oldbalanceOrg", "isFraud"])
    return frame.assign(
        nameOrig="C1", nameDest="C2", newbalanceOrig=0.0, oldbalanceDest=0.0,
        newbalanceDest=0.0, isFlaggedFraud=0,
    )[list(MOBILE.tables[0].columns)]  # fmt: skip


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a project with the two artificial datasets and the real reference results."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs/base.yaml").touch()
    (tmp_path / "docs/reports").mkdir(parents=True)
    shutil.copy(REPOSITORY / "docs/reports/baseline_findings.json", tmp_path / "docs/reports")
    for dataset, frame in ((CARD, card_payments()), (MOBILE, mobile_payments())):
        raw = tmp_path / "data/raw" / dataset.name
        raw.mkdir(parents=True)
        frame.to_csv(raw / dataset.tables[0].filename, index=False)
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(tmp_path))
    get_settings.cache_clear()
    monkeypatch.setattr(benchmark_report, "CREDIT_CARD", CARD)
    monkeypatch.setattr(benchmark_report, "PAYSIM", MOBILE)
    monkeypatch.setattr(benchmark, "RESAMPLES", 20)
    return tmp_path


def sample_of(project: Path, frame: pd.DataFrame) -> tuple[benchmark.DailySample, int]:
    raw, output = project / "raw", project / "out"
    raw.mkdir(exist_ok=True)
    frame.to_csv(raw / "creditcard.csv", index=False)
    ingest(CARD, raw, output)
    with open_store(CARD, output) as store:
        return benchmark.load_credit_card(store)


def test_the_command_writes_the_contrast(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["benchmark"]) == 0

    report = (project / "docs/reports/benchmark.md").read_text(encoding="utf-8")
    facts = json.loads((project / "docs/reports/benchmark_findings.json").read_text("utf-8"))
    assert "benchmark.md" in capsys.readouterr().out
    assert list(facts["models"]) == list(baselines.MODELS)
    # The artificial fraud can be learnt, so any model must beat the share of fraud by far.
    for measured in facts["models"].values():
        assert measured["treatments"]["none"]["pr_auc"] > 5 * facts["credit_card"]["fraud_rate"]
        assert len(measured["random_split_pr_auc"]) == benchmark.SHUFFLES
    assert "Datos sintéticos" in report
    assert "nan" not in report


def test_the_mark_of_the_simulator_is_counted_by_hand(project: Path) -> None:
    ingest(MOBILE, project / "data/raw/paysim", project / "out")
    with open_store(MOBILE, project / "out") as store:
        facts = benchmark.describe_paysim(store)

    assert (facts["emptied"], facts["emptied_frauds"]) == (2, 1)
    assert (facts["rule_precision"], facts["rule_recall"]) == (0.5, 0.5)
    assert facts["frauds_elsewhere"] == 0
    assert facts["busiest_day"] == {"day": 1, "transactions": 3, "frauds": 1}
    assert facts["quietest_day"] == {"day": 2, "transactions": 1, "frauds": 1}


def test_copies_are_left_out_and_the_time_is_not_a_feature(project: Path) -> None:
    frame = card_payments()
    sample, copies = sample_of(project, pd.concat([frame, frame.iloc[:7]]))

    assert copies == 7
    assert len(sample.features) == len(frame)
    assert "Time" not in sample.features
    assert set(sample.week) == {0, 1}


def test_what_happens_on_the_second_day_does_not_change_the_model(project: Path) -> None:
    frame = card_payments()
    second = frame["Time"] >= SECONDS_PER_DAY
    changed = frame.assign(Class=frame["Class"].where(~second, 1 - frame["Class"]))
    experiment = baselines.Experiment("logistic")
    scores = [
        benchmark._judge(experiment, sample_of(project, rows)[0], seed=1)
        for rows in (frame, changed)
    ]

    assert np.array_equal(scores[0], scores[1])


def test_a_random_split_keeps_the_sizes_of_the_days(project: Path) -> None:
    sample, _ = sample_of(project, card_payments())
    mixed = benchmark._shuffled(sample, seed=1)

    assert mixed.week.value_counts().to_dict() == sample.week.value_counts().to_dict()
    assert not mixed.week.equals(sample.week)


@pytest.mark.parametrize(
    ("dataset", "column", "value"),
    [(CARD, "Class", 2), (CARD, "Amount", -1.0), (MOBILE, "type", "GIFT"), (MOBILE, "step", 0)],
)
def test_broken_contracts_are_rejected(
    project: Path, dataset: Dataset, column: str, value: float | str
) -> None:
    path = project / "data/raw" / dataset.name / dataset.tables[0].filename
    frame = pd.read_csv(path)
    frame[column] = value
    frame.to_csv(path, index=False)

    with pytest.raises(DataError, match=column):
        ingest(dataset, path.parent, project / "out")


def test_the_reference_results_are_required(project: Path) -> None:
    (project / "docs/reports/baseline_findings.json").unlink()

    assert main(["benchmark"]) == 1


def test_an_interval_that_includes_zero_proves_nothing() -> None:
    assert verdict(0.01, 0.02) == "Mejora"
    assert verdict(-0.02, -0.01) == "Empeora"
    assert verdict(-0.01, 0.02) == "No se distingue"


def test_the_three_datasets_have_different_names() -> None:
    assert len({dataset.name for dataset in (IEEE_CIS, CREDIT_CARD, PAYSIM)}) == 3
