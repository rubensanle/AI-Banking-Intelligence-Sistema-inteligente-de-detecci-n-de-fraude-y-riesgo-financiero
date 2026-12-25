"""Fixtures shared by the integration tests."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bankguard.data.catalog import SECONDS_PER_DAY, Dataset
from bankguard.data.ingest import ingest
from bankguard.features.build import build_features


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
