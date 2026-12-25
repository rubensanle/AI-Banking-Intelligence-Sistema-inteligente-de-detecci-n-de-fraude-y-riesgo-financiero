"""Transformations that turn the features into the input of a model.

They learn medians, scales and categories, so they are fitted with the training
partition only and then applied unchanged to any other transaction.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Self

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import MissingIndicator, SimpleImputer
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, OrdinalEncoder, StandardScaler

from bankguard.core.exceptions import DataError
from bankguard.features.catalog import FEATURES

SELECTION_FILE = Path("configs") / "selected_features.json"

# Categories with fewer training transactions share one group, like those never seen.
MIN_CATEGORY = 200


@dataclass(frozen=True)
class Selection:
    """Features that the models use, by type."""

    numeric: tuple[str, ...]
    categorical: tuple[str, ...]

    @property
    def names(self) -> list[str]:
        """Every feature, in a fixed order."""
        return [*self.numeric, *self.categorical]

    @classmethod
    def read(cls, project_root: Path) -> Self:
        """Read the versioned selection.

        Raises:
            DataError: If it names something that is not a feature of the catalog, such
                as an identifier or the label.
        """
        content = json.loads((project_root / SELECTION_FILE).read_text(encoding="utf-8"))
        selection = cls(tuple(content["numeric"]), tuple(content["categorical"]))
        kinds = {feature.name: feature.kind for feature in FEATURES}
        wrong = [name for name in selection.numeric if kinds.get(name) != "numeric"]
        wrong += [name for name in selection.categorical if kinds.get(name) != "categorical"]
        if wrong:
            raise DataError(f"Not features of the catalog: {', '.join(wrong)}")
        return selection

    def write(self, project_root: Path) -> Path:
        """Write the selection where ``read`` expects it."""
        path = project_root / SELECTION_FILE
        content = {"numeric": list(self.numeric), "categorical": list(self.categorical)}
        path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8", newline="\n")
        return path


def load_partition(
    path: Path, partition: str, selection: Selection
) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """Return the features, the label and the metadata of a labelled partition.

    The metadata serve to analyse the results. They must not reach the model.
    """
    metadata = ["TransactionID", "client", "event_second", "history_days"]
    frame = pd.read_parquet(
        path,
        columns=[*metadata, "is_fraud", *selection.names],
        filters=[("partition", "==", partition)],
    )
    if frame.empty or frame["is_fraud"].isna().any():
        raise DataError(f"'{partition}' is not a labelled partition")
    return frame[selection.names], frame["is_fraud"].astype(int), frame[metadata]


def tree_transformer(selection: Selection) -> ColumnTransformer:
    """Prepare the features for decision trees.

    Numbers stay as they are, because trees only use their order and handle missing
    values. Rare and unknown categories share a code.
    """
    encoder = OrdinalEncoder(
        min_frequency=MIN_CATEGORY,
        handle_unknown="use_encoded_value",
        unknown_value=-1,
        encoded_missing_value=-2,
        dtype=np.float32,
    )
    return ColumnTransformer(
        [
            ("numeric", "passthrough", list(selection.numeric)),
            ("categorical", encoder, list(selection.categorical)),
        ],
        verbose_feature_names_out=False,
    )


def _signed_log(values: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(np.sign(values) * np.log1p(np.abs(values)), columns=values.columns)


def linear_transformer(selection: Selection) -> ColumnTransformer:
    """Prepare the features for a linear model.

    The logarithm tames amounts and counts. A missing number becomes the median, and
    an extra column keeps the fact that it was missing, which is informative here. That
    mark is not scaled: a column that is almost never missing has a tiny deviation, and one
    bad day would turn its marks into values hundreds of times larger than the rest.
    """
    numeric: Pipeline = make_pipeline(
        FunctionTransformer(_signed_log, feature_names_out="one-to-one"),
        SimpleImputer(strategy="median"),
        StandardScaler(),
    )
    encoder = OneHotEncoder(
        min_frequency=MIN_CATEGORY,
        handle_unknown="infrequent_if_exist",
        sparse_output=False,
        dtype=np.float32,
    )
    return ColumnTransformer(
        [
            ("numeric", numeric, list(selection.numeric)),
            ("missing", MissingIndicator(error_on_new=False), list(selection.numeric)),
            ("categorical", encoder, list(selection.categorical)),
        ],
        verbose_feature_names_out=False,
    )
