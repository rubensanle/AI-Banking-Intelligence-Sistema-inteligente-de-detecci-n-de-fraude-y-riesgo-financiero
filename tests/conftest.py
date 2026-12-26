"""Fixtures shared by the whole test suite."""

import logging
import os
import shutil
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from bankguard.core.config import get_settings
from bankguard.data.catalog import IEEE_CIS, Dataset, Table
from bankguard.data.ingest import ingest

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep the developer's own variables and cached settings out of the tests."""
    for name in os.environ:
        if name.upper().startswith("BANKGUARD_"):
            monkeypatch.delenv(name)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def isolated_logging() -> Iterator[None]:
    """Undo what the commands configure: the next test must not depend on the previous one."""
    root, package = logging.getLogger(), logging.getLogger("bankguard")
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    package.setLevel(logging.NOTSET)


@pytest.fixture
def repository_root() -> Path:
    """Return the root of the real repository."""
    return REPOSITORY_ROOT


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a minimal project with an empty configuration file."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "base.yaml").touch()
    return tmp_path


def _synthetic_table(table: Table, first_id: int, first_second: int, rows: int) -> pd.DataFrame:
    """Create artificial rows that satisfy the contract. They resemble no real data."""
    generator = np.random.default_rng(first_id)
    frame = pd.DataFrame(
        {name: generator.integers(0, 50, rows).astype(float) for name in table.columns}
    )
    frame["TransactionID"] = np.arange(first_id, first_id + rows)
    found = generator.choice(["Found", "NotFound"], rows)
    domains: dict[str, Any] = {
        "isFraud": (np.arange(rows) % 8 == 0).astype(int),
        "TransactionDT": first_second + np.arange(rows) * 7200,
        "TransactionAmt": generator.uniform(1, 500, rows).round(2),
        "ProductCD": generator.choice(["W", "C", "R", "H", "S"], rows),
        "card1": generator.integers(1000, 1010, rows),
        "card4": generator.choice(["visa", "mastercard"], rows),
        "card6": generator.choice(["debit", "credit"], rows),
        "P_emaildomain": generator.choice(["a.example", "b.example"], rows),
        "R_emaildomain": None,
        "DeviceType": generator.choice(["desktop", "mobile"], rows),
        "DeviceInfo": 'Quoted, "device"',
        **{f"M{number}": "T" for number in range(1, 10)},
        "M4": "M0",
        "id_12": found,
        "id_15": "New",
        "id_16": found,
        "id_28": "New",
        "id_29": found,
    }
    for name, values in domains.items():
        if name in frame:
            frame[name] = values
    if "V1" in frame:
        frame.loc[::3, ["V1", "V2"]] = np.nan
        frame.loc[::10, "addr1"] = np.nan
    return frame


@pytest.fixture(scope="session")
def synthetic_frames() -> dict[str, pd.DataFrame]:
    """Artificial version of the four tables, small but with every column."""
    starts = {"train": (1, 86_400), "test": (10_001, 10_000_000)}
    return {
        table.name: _synthetic_table(
            table,
            *starts[table.name.split("_")[0]],
            rows=240 if table.name.endswith("transaction") else 120,
        )
        for table in IEEE_CIS.tables
    }


@pytest.fixture(scope="session")
def small_dataset() -> Dataset:
    """Return the catalog without the row counts of the published files."""
    return replace(
        IEEE_CIS, tables=tuple(replace(table, expected_rows=None) for table in IEEE_CIS.tables)
    )


@pytest.fixture(scope="session")
def ingested_template(
    synthetic_frames: dict[str, pd.DataFrame],
    small_dataset: Dataset,
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    """Write and ingest the artificial files once; the tests work on copies."""
    template = tmp_path_factory.mktemp("template")
    (template / "raw").mkdir()
    for name, frame in synthetic_frames.items():
        # Same naming mismatch as in the originals.
        renamed = (
            frame.rename(columns=lambda column: column.replace("id_", "id-"))
            if name == "test_identity"
            else frame
        )
        renamed.to_csv(template / "raw" / f"{name}.csv", index=False)
    ingest(small_dataset, template / "raw", template / "out")
    return template


@pytest.fixture
def raw_files(ingested_template: Path, tmp_path: Path) -> Path:
    """Return a private copy of the artificial CSV files."""
    return Path(shutil.copytree(ingested_template / "raw", tmp_path / "raw"))


@pytest.fixture
def ingested(ingested_template: Path, tmp_path: Path) -> Path:
    """Return a private copy of the output that corresponds to ``raw_files``."""
    return Path(shutil.copytree(ingested_template / "out", tmp_path / "out"))
