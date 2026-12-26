"""Registry of versions and periodic evaluation, through the commands."""

import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import joblib
import mlflow
import pandas as pd
import pytest
import yaml

from bankguard.cli import main
from bankguard.core.config import get_settings
from bankguard.core.exceptions import DataError
from bankguard.data.ingest import MANIFEST
from bankguard.eda.monitoring_report import conclusion
from bankguard.features.build import FEATURES_FILE
from bankguard.models import registry, tracking
from bankguard.models.calibration import Calibrator
from bankguard.models.final import MODEL_FILE, load_model
from bankguard.monitoring.limits import LIMITS_FILE

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]
FEATURES = Path("data/processed/ieee-cis") / FEATURES_FILE


@pytest.fixture
def project(optimised: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a private copy of a project with its final model."""
    root = Path(shutil.copytree(optimised, tmp_path / "project"))
    limits = yaml.safe_load((REPOSITORY / LIMITS_FILE).read_text("utf-8"))
    # The artificial test period only has some tens of frauds.
    (root / LIMITS_FILE).write_text(yaml.safe_dump(limits | {"minimum_frauds": 10}), "utf-8")
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(root))
    get_settings.cache_clear()
    return root


def _another_model(root: Path) -> str:
    """Replace the model in use with one that predicts something else, and document it."""
    directory = root / "artifacts/final"
    model, _ = load_model(directory)
    joblib.dump(replace(model, calibrator=Calibrator("none")), directory / MODEL_FILE)
    manifest = json.loads((directory / MANIFEST).read_text("utf-8"))
    manifest["model_sha256"] = hashlib.sha256((directory / MODEL_FILE).read_bytes()).hexdigest()
    (directory / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    findings = root / "docs/reports/final_findings.json"
    facts = json.loads(findings.read_text("utf-8")) | {"model_sha256": manifest["model_sha256"]}
    findings.write_text(json.dumps(facts), encoding="utf-8")
    return str(manifest["model_sha256"])


def _sha256(root: Path) -> str:
    return str(load_model(root / "artifacts/final")[1]["model_sha256"])


def test_going_back_to_a_previous_version_restores_its_files(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, final_dir = project / "artifacts/mlflow", project / "artifacts/final"
    first = _sha256(project)
    original = {name: (final_dir / name).read_bytes() for name in registry.FILES}

    assert main(["register-model"]) == 0
    assert main(["register-model"]) == 0  # It does not create another version.
    assert [(item.number, item.in_use) for item in registry.versions(directory)] == [(1, True)]

    second = _another_model(project)
    assert main(["activate-model", "1"]) == 1  # It would lose a model that is nowhere else.
    assert "register-model" in capsys.readouterr().err
    assert _sha256(project) == second

    assert main(["register-model"]) == 0
    assert main(["activate-model", "2"]) == 0
    assert main(["activate-model", "1"]) == 0
    assert _sha256(project) == first
    assert {name: (final_dir / name).read_bytes() for name in registry.FILES} == original

    # The rest of the platform accepts it again.
    tested = json.loads((project / "docs/reports/final_findings.json").read_text("utf-8"))
    assert tested["model_sha256"] == first
    assert main(["explain-report"]) == 0
    capsys.readouterr()
    assert main(["models"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [("in use" in line, line.split()[0]) for line in lines] == [(True, "1"), (False, "2")]
    client = mlflow.MlflowClient(tracking.tracking_uri(directory))
    previous = client.get_model_version_by_alias(registry.NAME, registry.PREVIOUS)
    assert int(previous.version) == 2


def test_only_a_healthy_and_compatible_version_is_activated(project: Path) -> None:
    directory, final_dir = project / "artifacts/mlflow", project / "artifacts/final"
    assert main(["register-model"]) == 0
    fingerprint = load_model(final_dir)[1]["features_fingerprint"]
    before = _sha256(project)

    with pytest.raises(DataError, match="not registered"):
        registry.activate(directory, final_dir, 7, fingerprint)
    with pytest.raises(DataError, match="other features"):
        registry.activate(directory, final_dir, 1, "another")
    (stored,) = (project / "artifacts/mlflow").rglob(f"{registry.FOLDER}/{MODEL_FILE}")
    stored.write_bytes(b"changed")
    with pytest.raises(DataError):
        registry.activate(directory, final_dir, 1, fingerprint)
    assert _sha256(project) == before


def test_a_model_is_registered_with_its_own_evaluation(project: Path) -> None:
    with pytest.raises(DataError, match="train-final"):
        registry.register(
            project / "artifacts/mlflow", project / "artifacts/final", {"model_sha256": "other"}
        )
    (project / "docs/reports/final_findings.json").unlink()
    assert main(["register-model"]) == 1


@pytest.fixture
def explained(project: Path) -> Path:
    assert main(["explain-report"]) == 0
    return project


def _evaluated(root: Path) -> dict[str, Any]:
    text = (root / "docs/reports/monitoring_findings.json").read_text("utf-8")
    result: dict[str, Any] = json.loads(text)
    return result


def test_the_evaluation_covers_every_new_transaction_and_is_kept(
    explained: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["monitor"]) == 0
    facts = _evaluated(explained)
    tested, *new = facts["blocks"]
    features = pd.read_parquet(explained / FEATURES, columns=["partition"])["partition"]

    assert tested["transactions"] == (features == "test").sum()
    assert sum(block["transactions"] for block in new) == (features == "unlabelled").sum()
    assert [block["weeks"][0] for block in new] == list(range(30, 57, 4))
    assert tested["performance"]["measured"]["pr_auc"] == facts["reference"]["pr_auc"]
    assert {block["performance"]["level"] for block in new} == {"unknown"}
    assert {block["performance"]["degraded"] for block in new} == {None}

    report = (explained / "docs/reports/monitoring.md").read_text("utf-8")
    assert "no se puede afirmar que el modelo haya empeorado" in report
    assert "performance  unknown" in capsys.readouterr().out
    for name in ("predictions", "features"):
        assert (explained / f"docs/figures/monitoring/{name}.png").is_file()

    assert main(["monitor"]) == 0
    assert _evaluated(explained) == facts
    history = (explained / "artifacts/monitoring/history.jsonl").read_text("utf-8").splitlines()
    assert len(history) == 2
    assert len(json.loads(history[0])["blocks"][0]["data"]["psi"]) == 6

    uri = tracking.tracking_uri(explained / "artifacts/mlflow")
    client = mlflow.MlflowClient(uri)
    found = client.get_experiment_by_name("monitoring")
    assert found is not None
    run, _ = client.search_runs([found.experiment_id])
    assert len(client.get_metric_history(run.info.run_id, "score_psi")) == len(facts["blocks"])
    assert len(client.get_metric_history(run.info.run_id, "pr_auc")) == 1


def test_a_scheduler_learns_that_a_column_was_lost(explained: Path) -> None:
    """The features of the last weeks arrive empty: someone has to look at it."""
    # With so few artificial transactions, chance alone moves the predictions.
    limits = yaml.safe_load((explained / LIMITS_FILE).read_text("utf-8"))
    (explained / LIMITS_FILE).write_text(yaml.safe_dump(limits | {"psi_stop": 50.0}), "utf-8")
    assert main(["monitor", "--fail-on", "stop"]) == 0
    features = pd.read_parquet(explained / FEATURES)
    last = features["event_second"] >= features["event_second"].max() - 21 * 86_400
    features.loc[last, ["amount", "C1"]] = float("nan")
    features.loc[last, "product"] = "C"
    features.to_parquet(explained / FEATURES, index=False)

    assert main(["monitor", "--fail-on", "warning"]) == 2
    block = _evaluated(explained)["blocks"][-1]
    assert block["data"]["level"] == "warning"
    assert {"amount", "C1"} <= set(block["data"]["important_over_warning"])
    assert block["performance"]["level"] == "unknown"


def test_a_model_of_other_features_is_not_evaluated(explained: Path) -> None:
    path = explained / "data/processed/ieee-cis" / MANIFEST
    manifest = json.loads(path.read_text("utf-8")) | {"content_fingerprint": "another"}
    path.write_text(json.dumps(manifest), encoding="utf-8")

    assert main(["monitor"]) == 1


@pytest.mark.parametrize(
    ("quality", "degraded", "expected"),
    [
        ("unknown", None, "no se puede afirmar"),
        ("stop", True, "ha empeorado"),
        ("warning", False, "no demuestran"),
    ],
)
def test_the_conclusion_never_says_more_than_the_labels(
    quality: str, degraded: bool | None, expected: str
) -> None:
    block = {
        "data": {"level": "warning"},
        "prediction": {"level": "stop"},
        "performance": {"level": quality, "degraded": degraded},
    }

    text = conclusion(block)
    assert expected in text
    assert "los datos y en las predicciones" in text
