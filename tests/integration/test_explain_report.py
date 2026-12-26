"""Explanations and Model Card of the final model, through the command."""

import json
import re
import shutil
from pathlib import Path

import pandas as pd
import pytest

from bankguard.cli import main
from bankguard.core.config import get_settings, load_settings
from bankguard.core.exceptions import DataError
from bankguard.eda import explain_report
from bankguard.eda.explain_report import build_report
from bankguard.models.baselines import PREDICTIONS_FILE

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def explained(optimised: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = Path(shutil.copytree(optimised, tmp_path_factory.mktemp("explained") / "project"))
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("BANKGUARD_PROJECT_ROOT", str(root))
        # So few artificial transactions would all be reviewed.
        patch.setattr(explain_report, "CAPACITY", 2)
        get_settings.cache_clear()
        assert main(["explain-report"]) == 0
    return root


def _facts(root: Path) -> dict[str, object]:
    path = root / "docs/reports/explain_findings.json"
    return json.loads(path.read_text("utf-8"))  # type: ignore[no-any-return]


def test_documents_are_complete(explained: Path) -> None:
    for name in ("docs/reports/explainability.md", "docs/MODEL_CARD.md"):
        path = explained / name
        content = path.read_text("utf-8")
        assert "nan" not in re.findall(r"\w+", content)
        for figure in re.findall(r"!\[.*?\]\((.*?)\)", content):
            assert (path.parent / figure).is_file()


def test_errors_and_groups_count_every_transaction(explained: Path) -> None:
    facts = _facts(explained)
    tested = json.loads((explained / "docs/reports/final_findings.json").read_text("utf-8"))["test"]

    wrong = facts["errors"]
    assert sum(cell["transactions"] for cell in wrong.values()) == tested["transactions"]  # type: ignore[attr-defined]
    assert (
        wrong["found"]["transactions"] + wrong["missed"]["transactions"]  # type: ignore[index]
        == tested["frauds"]
    )
    for result in facts["fairness"].values():  # type: ignore[attr-defined]
        assert sum(row["transactions"] for row in result["groups"]) == tested["transactions"]
        assert sum(row["frauds"] for row in result["groups"]) == tested["frauds"]


def test_examples_are_the_published_predictions(explained: Path) -> None:
    scored = pd.read_parquet(explained / "artifacts/final" / PREDICTIONS_FILE).set_index(
        "TransactionID"
    )["probability"]
    for example in _facts(explained)["examples"].values():  # type: ignore[attr-defined]
        assert example["probability"] == pytest.approx(scored[example["transaction_id"]], abs=1e-4)


def test_retrained_models_are_reused(
    explained: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(shutil.copytree(explained, tmp_path / "copy"))
    files = sorted((root / "artifacts/explain").glob("*.joblib"))
    before, first = [path.stat().st_mtime_ns for path in files], _facts(root)

    monkeypatch.setattr(explain_report, "CAPACITY", 2)
    build_report(load_settings(root))

    assert len(files) == 2
    assert [path.stat().st_mtime_ns for path in files] == before
    assert _facts(root) == first


def test_report_requires_the_published_model(explained: Path, tmp_path: Path) -> None:
    root = Path(shutil.copytree(explained, tmp_path / "copy"))
    path = root / "docs/reports/final_findings.json"
    path.write_text(json.dumps({"model_sha256": "other"}), encoding="utf-8")
    with pytest.raises(DataError, match="train-final"):
        build_report(load_settings(root))
