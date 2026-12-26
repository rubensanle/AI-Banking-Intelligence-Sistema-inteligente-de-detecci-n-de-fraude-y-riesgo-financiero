"""Fixtures shared by the integration tests."""

import json
import os
import shutil
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bankguard.cli import main
from bankguard.core.config import get_settings
from bankguard.data.catalog import IEEE_CIS, SECONDS_PER_DAY, Dataset
from bankguard.data.ingest import MANIFEST, ingest
from bankguard.features.build import build_features
from bankguard.features.preprocess import Selection
from bankguard.models import candidates, final, tuning

REPOSITORY = Path(__file__).resolve().parents[2]
SELECTION = Selection(("amount", "client_count_24h", "C1", "V1"), ("product", "card_type"))
CHOICE = {"strategy": "decay", "calibration": "sigmoid"}


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport() -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Fail in continuous integration if PostgreSQL is missing: skipping would look like success."""
    report = yield
    if report.skipped and os.environ.get("CI") and "PostgreSQL is not" in str(report.longrepr):
        report.outcome = "failed"
    return report


@pytest.fixture(scope="session")
def half_year(
    synthetic_frames: dict[str, pd.DataFrame],
    small_dataset: Dataset,
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    """Ingest artificial transactions that cover every partition."""
    root = tmp_path_factory.mktemp("half_year")
    (root / "raw").mkdir()
    generator = np.random.default_rng(3)
    for name, frame in synthetic_frames.items():
        # The same rows several times, with other identifiers and times.
        copies = pd.concat([frame] * 8, ignore_index=True)
        first_id = int(frame["TransactionID"].iloc[0])
        copies["TransactionID"] = np.arange(first_id, first_id + len(copies))
        if "TransactionDT" in copies:
            start = 1 if name.startswith("train") else 213
            days = np.sort(generator.uniform(start, start + 181, len(copies)))
            copies["TransactionDT"] = (days * SECONDS_PER_DAY).astype(int)
        copies.to_csv(root / "raw" / f"{name}.csv", index=False)
    ingest(small_dataset, root / "raw", root / "interim")
    build_features(small_dataset, root / "interim", root / "processed")
    return root


@pytest.fixture(scope="session")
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
        get_settings.cache_clear()
        assert main(["train-baselines"]) == 0
    return root


@pytest.fixture(scope="session")
def optimised(trained: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Run every command up to the final model over a project with artificial data."""
    root = Path(shutil.copytree(trained, tmp_path_factory.mktemp("optimised") / "project"))
    shutil.copy(REPOSITORY / "configs/economics.yaml", root / "configs")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("BANKGUARD_PROJECT_ROOT", str(root))
        get_settings.cache_clear()
        patch.setattr(tuning, "MAX_TREES", {tuning.SEARCH_RATE: 10, tuning.FINAL_RATE: 10})
        # Without the choice, or the steps before it, nothing opens the test period.
        assert main(["train-candidates"]) == 1
        assert main(["tune", "--trials", "2"]) == 0
        assert main(["train-candidates"]) == 0
        assert main(["selection-report"]) == 0
        manifest = json.loads((root / "artifacts/candidates" / MANIFEST).read_text("utf-8"))
        # The strategies are only tried with the strongest model.
        for model in sorted(candidates.TUNED, key=lambda name: name == manifest["strongest"]):
            assert main(["train-final"]) == 1
            choice = json.dumps(CHOICE | {"model": model})
            (root / final.CHOICE_FILE).write_text(choice, encoding="utf-8")
        assert main(["train-final"]) == 0
    return root
