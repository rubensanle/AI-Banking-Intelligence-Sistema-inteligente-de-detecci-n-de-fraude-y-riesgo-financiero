"""Temporal validation: every model learns from the past and is judged on what came later."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.features.build import PARTITIONS
from bankguard.features.preprocess import Selection, load_partition


@dataclass(frozen=True)
class Fold:
    """A period to learn from and a later one to judge, in weeks. Both ends are included."""

    name: str
    last_learnt: int
    first_judged: int
    last_judged: int

    def learnt(self, week: pd.Series) -> NDArray[np.bool_]:
        """Return the rows to learn from."""
        return (week <= self.last_learnt).to_numpy()

    def judged(self, week: pd.Series) -> NDArray[np.bool_]:
        """Return the rows to judge."""
        return week.between(self.first_judged, self.last_judged).to_numpy()


# The learning period grows and a whole week separates it from the three judged ones, as in
# production: labels take time to arrive. The first folds only use the training partition.
FOLDS = (
    Fold("fold_1", 7, 9, 11),
    Fold("fold_2", 10, 12, 14),
    Fold("fold_3", 13, 15, 17),
    Fold("validation", PARTITIONS["train"][1], *PARTITIONS["validation"]),
)
VALIDATION = FOLDS[-1].name
PREVIOUS = FOLDS[-2].name  # Where thresholds are learnt before applying them to validation.


@dataclass(frozen=True)
class Sample:
    """Labelled transactions available for modelling, in chronological order."""

    selection: Selection
    features: pd.DataFrame
    is_fraud: pd.Series
    metadata: pd.DataFrame

    @property
    def week(self) -> pd.Series:
        """Week of each transaction."""
        return self.metadata["event_second"] // (7 * SECONDS_PER_DAY)


def load_sample(path: Path, selection: Selection) -> Sample:
    """Read the training and validation partitions. The test partition is never opened."""
    parts = [load_partition(path, name, selection) for name in ("train", "validation")]
    return Sample(
        selection,
        pd.concat([features for features, _, _ in parts], ignore_index=True),
        pd.concat([is_fraud for _, is_fraud, _ in parts], ignore_index=True),
        pd.concat([metadata for _, _, metadata in parts], ignore_index=True),
    )
