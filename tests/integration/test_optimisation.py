"""Search, comparison, choice and final evaluation of the model, through the commands."""

import json
import shutil
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
import pytest

from bankguard.core.config import Settings, load_settings
from bankguard.core.exceptions import DataError
from bankguard.data.ingest import MANIFEST
from bankguard.features.build import FEATURES_FILE, PARTITIONS
from bankguard.features.preprocess import Selection
from bankguard.models import candidates, final, tracking, tuning
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.validation import VALIDATION

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]


def _labels(root: Path) -> pd.DataFrame:
    return pd.read_parquet(
        root / "data/processed/ieee-cis" / FEATURES_FILE,
        columns=["TransactionID", "partition", "event_second", "is_fraud"],
    ).set_index("TransactionID")


def test_candidates_are_judged_before_the_test_period(optimised: Path) -> None:
    predictions = pd.read_parquet(optimised / "artifacts/candidates" / PREDICTIONS_FILE)
    manifest = json.loads((optimised / "artifacts/candidates" / MANIFEST).read_text("utf-8"))
    partition = _labels(optimised)["partition"].loc[predictions["TransactionID"]]

    assert set(partition) == {"train", "validation"}
    assert predictions["score"].between(0, 1).all()
    strongest = manifest["strongest"]
    assert set(predictions["candidate"]) == {
        *candidates.TUNED,
        *(f"{strongest}+{strategy}" for strategy in candidates.STRATEGIES),
        *(f"{strongest}+seed{n}" for n in range(1, candidates.EXTRA_SEEDS + 1)),
    }


def test_candidates_are_reused_until_something_changes(optimised: Path, tmp_path: Path) -> None:
    root = Path(shutil.copytree(optimised, tmp_path / "copy"))
    arguments = (root / "data/processed/ieee-cis", root, root / "artifacts/candidates")
    path = root / "artifacts/candidates" / PREDICTIONS_FILE
    before, first = path.stat().st_mtime_ns, pd.read_parquet(path)

    candidates.train(*arguments)
    assert path.stat().st_mtime_ns == before
    candidates.train(*arguments, force=True)
    pd.testing.assert_frame_equal(pd.read_parquet(path), first)

    changed = path.stat().st_mtime_ns
    parameters = tuning.read_parameters(root)["lightgbm"] | {"num_leaves": 3}
    tuning.write_parameters(root, "lightgbm", parameters)
    with pytest.raises(DataError, match="train-candidates"):
        final.train(arguments[0], arguments[2], root, root / "artifacts/final")
    candidates.train(*arguments)
    assert path.stat().st_mtime_ns > changed


def test_final_model_scores_the_whole_test_period_and_nothing_else(optimised: Path) -> None:
    scored = pd.read_parquet(optimised / "artifacts/final" / PREDICTIONS_FILE)
    labels = _labels(optimised)
    manifest = json.loads((optimised / "artifacts/final" / MANIFEST).read_text("utf-8"))

    expected = labels.index[labels["partition"] == "test"]
    assert set(scored["TransactionID"]) == set(expected)
    assert scored["probability"].between(0, 1).all()
    week = labels["event_second"] // (7 * 86_400)
    learnt = labels[(week <= PARTITIONS["validation"][1]) & labels["is_fraud"].notna()]
    assert manifest["learnt"]["transactions"] == len(learnt)
    assert manifest["learnt"]["frauds"] == learnt["is_fraud"].sum()


def test_labels_of_the_test_period_do_not_change_the_model(optimised: Path, tmp_path: Path) -> None:
    root = Path(shutil.copytree(optimised, tmp_path / "copy"))
    path = root / "data/processed/ieee-cis" / FEATURES_FILE
    frame = pd.read_parquet(path)
    test = frame["partition"] == "test"
    frame.loc[test, "is_fraud"] = ~frame.loc[test, "is_fraud"].astype(bool)
    frame.to_parquet(path, index=False)

    final.train(path.parent, root / "artifacts/candidates", root, root / "artifacts/final")

    pd.testing.assert_frame_equal(
        pd.read_parquet(root / "artifacts/final" / PREDICTIONS_FILE),
        pd.read_parquet(optimised / "artifacts/final" / PREDICTIONS_FILE),
    )


def test_saved_model_repeats_its_predictions_and_rejects_changes(
    optimised: Path, tmp_path: Path
) -> None:
    directory = Path(shutil.copytree(optimised / "artifacts/final", tmp_path / "final"))
    model, _ = final.load_model(directory)
    frame = pd.read_parquet(optimised / "data/processed/ieee-cis" / FEATURES_FILE)
    scored = pd.read_parquet(directory / PREDICTIONS_FILE)
    rows = frame.set_index("TransactionID").loc[scored["TransactionID"]]

    assert np.array_equal(model.probability(rows), scored["probability"])

    joblib.dump({"other": 1}, directory / final.MODEL_FILE)
    with pytest.raises(DataError, match="not the model"):
        final.load_model(directory)
    with pytest.raises(DataError, match="train-final"):
        final.load_model(tmp_path)


def test_reports_are_complete_and_consistent(optimised: Path) -> None:
    reports = optimised / "docs/reports"
    chosen = json.loads((reports / "selection_findings.json").read_text("utf-8"))
    tested = json.loads((reports / "final_findings.json").read_text("utf-8"))

    for text in ("model_selection.md", "final_model.md"):
        content = (reports / text).read_text("utf-8")
        for figure in (line for line in content.splitlines() if line.startswith("![")):
            assert (reports / figure.split("](")[1].rstrip(")")).is_file()
        assert "nan" not in content
    for facts, period in ((chosen, None), (tested, tested["test"])):
        for scenario in facts["policies"].values():
            costs = {name: cell["cost"] for name, cell in scenario["policies"].items()}
            assert costs["none"]["total"] == costs["none"]["without_review"]
            assert len({cost["without_review"] for cost in costs.values()}) == 1
        found = [row["recall"] for row in facts["capacities"]]
        assert found == sorted(found)
        if period:
            none = facts["policies"]["base"]["policies"]["none"]
            assert none["false_negatives"] == period["frauds"]


def test_reports_require_current_features(optimised: Path, tmp_path: Path) -> None:
    from bankguard.eda import final_report, selection_report

    root = Path(shutil.copytree(optimised, tmp_path / "copy"))
    settings = load_settings(root)
    path = root / "data/processed/ieee-cis" / MANIFEST
    content = json.loads(path.read_text("utf-8")) | {"content_fingerprint": "other"}
    path.write_text(json.dumps(content), encoding="utf-8")
    for module in (selection_report, final_report):
        with pytest.raises(DataError, match="features have changed"):
            module.build_report(settings)
    shutil.rmtree(root / "artifacts")
    for module in (selection_report, final_report):
        with pytest.raises(DataError, match="Run"):
            module.build_report(settings)


def test_every_experiment_is_registered(optimised: Path) -> None:
    client = mlflow.MlflowClient(tracking.tracking_uri(optimised / "artifacts/mlflow"))
    runs = {
        experiment.name: client.search_runs([experiment.experiment_id])
        for experiment in client.search_experiments()
        if experiment.name != "Default"
    }

    assert {name: len(found) for name, found in runs.items()} == {
        "tuning": 2 * (1 + 2),  # Each model: the search and its two trials.
        "candidates": 2 + len(candidates.STRATEGIES) + candidates.EXTRA_SEEDS,
        "final": 1,
    }
    (tested,) = runs["final"]
    facts = json.loads((optimised / "docs/reports/final_findings.json").read_text("utf-8"))
    assert tested.data.metrics["test_pr_auc"] == facts["test"]["pr_auc"]
    judged = {run.info.run_name: run.data.metrics for run in runs["candidates"]}
    assert f"pr_auc_{VALIDATION}" in judged["lightgbm"]


@pytest.fixture
def real() -> Settings:
    settings = load_settings(REPOSITORY)
    if not (settings.artifacts_dir / "final" / MANIFEST).is_file():
        pytest.skip("The final model is not trained on this machine")
    return settings


@pytest.mark.data
def test_published_result_belongs_to_the_saved_model(real: Settings) -> None:
    model, manifest = final.load_model(real.artifacts_dir / "final")
    facts = json.loads((REPOSITORY / "docs/reports/final_findings.json").read_text("utf-8"))

    assert facts["model_sha256"] == manifest["model_sha256"]
    assert facts["choice"] == final.Choice.read(REPOSITORY).model_dump()
    # The report rounds to four decimals.
    parameters = tuning.read_parameters(REPOSITORY)[facts["choice"]["model"]]
    assert facts["parameters"] == pytest.approx(parameters, abs=5e-5)
    assert model.selection == Selection.read(REPOSITORY)
