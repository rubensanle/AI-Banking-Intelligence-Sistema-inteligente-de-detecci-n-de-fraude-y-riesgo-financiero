"""Training, evaluation and documentation of the reference models."""

import json
import shutil
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import yaml

from bankguard.cli import main
from bankguard.core.config import Settings, load_settings
from bankguard.core.exceptions import BankGuardError, DataError
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.ingest import MANIFEST
from bankguard.data.store import open_store
from bankguard.eda.baseline_report import MODEL_NAMES, build_report
from bankguard.eda.markdown import number, percent
from bankguard.features.build import FEATURES_FILE, PARTITIONS
from bankguard.features.preprocess import Selection
from bankguard.models import baselines, rules
from bankguard.models.validation import FOLDS, VALIDATION, load_sample
from bankguard.warehouse.database import connect

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]
SELECTION = Selection(("amount", "client_count_24h", "C1", "V1"), ("product", "card_type"))


@pytest.fixture(scope="module")
def trained(half_year: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create a project with artificial data and train every experiment through the command."""
    root = tmp_path_factory.mktemp("trained")
    (root / "configs").mkdir()
    (root / "configs" / "base.yaml").touch()
    SELECTION.write(root)
    for stage in ("interim", "processed"):
        shutil.copytree(half_year / stage, root / "data" / stage / IEEE_CIS.name)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("BANKGUARD_PROJECT_ROOT", str(root))
        assert main(["train-baselines"]) == 0
    return root


def test_every_experiment_has_a_score_for_each_judged_transaction(trained: Path) -> None:
    predictions = pd.read_parquet(trained / "artifacts/baselines" / baselines.PREDICTIONS_FILE)
    sample = load_sample(trained / "data/processed/ieee-cis" / FEATURES_FILE, SELECTION)

    assert sample.week.max() <= PARTITIONS["validation"][1]
    assert predictions["score"].between(0, 1).all()
    for experiment in baselines.EXPERIMENTS:
        for fold in FOLDS:
            rows = predictions.query("experiment == @experiment.name and fold == @fold.name")
            expected = sample.metadata.loc[fold.judged(sample.week), "TransactionID"]
            if fold.name in experiment.folds:
                assert rows["TransactionID"].tolist() == expected.tolist()
            else:
                assert rows.empty


def test_saved_models_repeat_their_predictions(trained: Path) -> None:
    directory = trained / "artifacts/baselines"
    predictions = pd.read_parquet(directory / baselines.PREDICTIONS_FILE)
    sample = load_sample(trained / "data/processed/ieee-cis" / FEATURES_FILE, SELECTION)
    judged = sample.features[FOLDS[-1].judged(sample.week)]

    for name in baselines.MODELS:
        pipeline = joblib.load(directory / f"{name}.joblib")
        expected = predictions.query("experiment == @name and fold == @VALIDATION")["score"]
        assert np.array_equal(baselines.score(pipeline, judged), expected)


def test_training_is_reused_and_reproducible(trained: Path, tmp_path: Path) -> None:
    root = Path(shutil.copytree(trained, tmp_path / "copy"))
    arguments = (root / "data/processed/ieee-cis", root, root / "artifacts/baselines")
    path = root / "artifacts/baselines" / baselines.PREDICTIONS_FILE
    before, first = path.stat().st_mtime_ns, pd.read_parquet(path)

    baselines.train(*arguments)
    assert path.stat().st_mtime_ns == before

    baselines.train(*arguments, force=True)
    assert path.stat().st_mtime_ns > before
    pd.testing.assert_frame_equal(pd.read_parquet(path), first)

    Selection(("amount",), ("product",)).write(root)
    assert baselines.train(*arguments)["features"] == 2


def test_report_is_complete_and_requires_current_models(trained: Path, tmp_path: Path) -> None:
    root = Path(shutil.copytree(trained, tmp_path / "copy"))
    settings = load_settings(root)

    written = build_report(settings)

    assert all(path.is_file() for path in written)
    findings = json.loads((root / "docs/reports/baseline_findings.json").read_text("utf-8"))
    assert set(findings["models"]) == set(baselines.MODELS)
    for title, rows in findings["errors"]["segments"].items():
        total = findings["folds"][VALIDATION]["transactions"]
        assert sum(row["transactions"] for row in rows) == total, title
    rules_alerts = findings["decisions"]["rules"]["alerts"]
    assert {cell["alerts"] for cell in findings["decisions"]["as_many_as_rules"].values()} == {
        rules_alerts
    }

    manifest = root / "data/processed/ieee-cis" / MANIFEST
    manifest.write_text(
        json.dumps(json.loads(manifest.read_text("utf-8")) | {"content_fingerprint": "other"}),
        encoding="utf-8",
    )
    with pytest.raises(DataError, match="train-baselines"):
        build_report(settings)


def test_documentation_quotes_the_current_findings() -> None:
    """Every key figure of the prose must be the one in the generated findings."""
    facts = json.loads((REPOSITORY / "docs/reports/baseline_findings.json").read_text("utf-8"))
    text = (REPOSITORY / "docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md").read_text("utf-8")
    chapter = text[text.index("\n# FASE 4") : text.index("\n# Conclusiones")]
    readme = (REPOSITORY / "README.md").read_text("utf-8")
    models, decided, studied = facts["models"], facts["decisions"], facts["errors"]
    rules_cell, equal = decided["rules"], decided["as_many_as_rules"]["lightgbm"]
    segment = {row["segment"]: row for rows in studied["segments"].values() for row in rows}
    repeated = segment["Conocido, con fraude"]
    quoted = [
        *(
            "| "
            + " | ".join(
                [
                    MODEL_NAMES[name],
                    *(number(model["folds"][fold.name]["pr_auc"], 3) for fold in FOLDS),
                    f"{number(model['pr_auc_low'], 3)} a {number(model['pr_auc_high'], 3)}",
                    number(model["folds"][VALIDATION]["roc_auc"], 3),
                ]
            )
            for name, model in models.items()
        ),
        *(
            f"| {capacity} | {percent(cell['precision'])} | {percent(cell['recall'])} "
            f"| {percent(cell['amount_recall'])} |"
            for capacity, cell in decided["capacity"]["lightgbm"].items()
        ),
        *(
            f"| {number(cell['value'], 3)} | {number(cell['alerts'])} "
            f"| {percent(cell['precision'])} | {percent(cell['recall'])} "
            f"| {percent(cell['false_positive_rate'])} | {number(cell['f1'], 3)} |"
            for cell in decided["threshold"].values()
        ),
        *(
            f"| {number(row['pr_auc'][VALIDATION], 3)} | {percent(row['mean_score'])} "
            f"| {number(row['at_half']['alerts'])} | {percent(row['at_half']['precision'])} |"
            for name, row in facts["variants"].items()
            if name in ("lightgbm", "lightgbm+weights", "lightgbm+undersampling")
        ),
        f"{number(rules_cell['alerts'])} alertas, con una precisión del "
        f"{percent(rules_cell['precision'])}, y detectan el {percent(rules_cell['recall'])}",
        f"LightGBM detecta el {percent(equal['recall'])}",
        f"solo se detecta el {percent(segment['W']['recall'])}, frente al "
        f"{percent(segment['C']['recall'])} del producto C",
        f"sin ellos se detecta el {percent(segment['No']['recall'])}; con ellos, el "
        f"{percent(segment['Sí']['recall'])}",
        f"({studied['frauds_found_by_models']['0']}) no los detecta ninguno",
        f"{number(repeated['transactions'])} operaciones, de las que {repeated['frauds']} son "
        f"fraude, pero solo se detecta el {percent(repeated['recall'])}",
    ]

    assert [text for text in quoted if text not in chapter] == []
    assert studied["model"] == "lightgbm"
    for value in (decided["capacity"]["lightgbm"]["100"], equal, rules_cell):
        assert percent(value["recall"]) in readme


def test_rules_use_the_thresholds_of_the_warehouse() -> None:
    project = yaml.safe_load((REPOSITORY / "warehouse/dbt_project.yml").read_text("utf-8"))

    assert project["vars"] == {
        "high_amount": rules.HIGH_AMOUNT,
        "new_client_high_amount": rules.NEW_CLIENT_HIGH_AMOUNT,
        "velocity_window_seconds": rules.VELOCITY_WINDOW_SECONDS,
        "velocity_previous_transactions": rules.VELOCITY_PREVIOUS_TRANSACTIONS,
    }


@pytest.fixture
def real() -> Settings:
    settings = load_settings(REPOSITORY)
    if not (settings.artifacts_dir / "baselines" / MANIFEST).is_file():
        pytest.skip("The real models are not trained on this machine")
    return settings


@pytest.mark.data
def test_published_findings_belong_to_the_current_models(real: Settings) -> None:
    manifest = json.loads((real.artifacts_dir / "baselines" / MANIFEST).read_text("utf-8"))
    findings = json.loads((REPOSITORY / "docs/reports/baseline_findings.json").read_text("utf-8"))
    published = json.loads((REPOSITORY / "docs/reports/feature_findings.json").read_text("utf-8"))

    assert findings["features_fingerprint"] == manifest["features_fingerprint"]
    assert findings["features_fingerprint"] == published["content_fingerprint"]
    assert findings["features"] == manifest["features"] == published["selected"]
    judged, expected = findings["folds"][VALIDATION], published["partitions"][VALIDATION]
    assert (judged["transactions"], judged["frauds"]) == (expected["rows"], expected["frauds"])


@pytest.mark.data
def test_rules_mark_the_same_transactions_as_the_warehouse(real: Settings) -> None:
    query = (
        "SELECT transaction_id FROM marts.fct_transactions "
        "WHERE is_suspicious AND is_fraud IS NOT NULL"
    )
    try:
        with connect(real.database, "reader") as connection:
            expected = {row[0] for row in connection.execute(query)}
    except BankGuardError as exc:
        pytest.skip(f"PostgreSQL is not available: {str(exc).splitlines()[0]}")
    with open_store(IEEE_CIS, real.interim_dir / IEEE_CIS.name) as store:
        marked = rules.rule_alerts(store)

    assert set(marked.loc[marked["rule_alert"], "TransactionID"]) == expected
