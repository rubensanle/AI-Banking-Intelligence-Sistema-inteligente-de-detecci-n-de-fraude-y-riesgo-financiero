"""Measures, selection and transformations of the features."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from bankguard.core.exceptions import DataError
from bankguard.features import evaluate
from bankguard.features.preprocess import (
    MIN_CATEGORY,
    SELECTION_FILE,
    Selection,
    linear_transformer,
    tree_transformer,
)


def test_groups_are_defined_only_by_the_reference_rows() -> None:
    reference = np.array([True] * 100 + [False] * 3)
    values = pd.Series([*range(100), 1e9, -5.0, np.nan], dtype=float)
    codes = evaluate.discretise(values, reference)

    altered = values.copy()
    altered.iloc[100:] = [7.0, 8.0, 9.0]
    assert (evaluate.discretise(altered, reference)[:100] == codes[:100]).all()
    assert codes[-3:].tolist() == [codes.max(), 1, 0]


def test_unknown_categories_share_a_group() -> None:
    values = pd.Series(["a", "b", "a", "new", "other", None])
    codes = evaluate.discretise(values, np.array([True] * 3 + [False] * 3))

    assert codes[3] == codes[4]
    assert len(set(codes[:4])) == 3
    assert codes[5] == 0


def test_population_shift_is_zero_without_changes_and_large_with_them() -> None:
    codes = np.tile([0, 1], 100)
    first = np.arange(200) < 100

    assert evaluate.population_shift(codes, first, ~first) == pytest.approx(0)
    moved = np.where(first, codes, 1)
    # Shares go from 0.5 and 0.5 to 0.0001 and 1: value of the published formula.
    expected = (1e-4 - 0.5) * np.log(1e-4 / 0.5) + 0.5 * np.log(2)
    assert evaluate.population_shift(moved, first, ~first) == pytest.approx(expected)


def test_later_auc_exposes_a_relation_that_reverses() -> None:
    codes = np.tile([0, 1], 2000)
    learn = np.arange(4000) < 2000
    stable = codes == 1
    reversed_later = np.where(learn, stable, ~stable)

    assert evaluate.later_auc(codes, stable, learn, ~learn) == 1
    assert evaluate.later_auc(codes, reversed_later, learn, ~learn) == 0


@pytest.fixture
def features_file(tmp_path: Path) -> Path:
    generator = np.random.default_rng(1)
    base = generator.normal(size=4000)
    # Unrelated except for a few extreme values that coincide.
    extremes = generator.random(4000) < 0.005
    other = np.where(extremes, 1000.0, generator.normal(size=4000))
    frame = pd.DataFrame(
        {
            "TransactionID": np.arange(4000),
            "partition": "train",
            "base": base,
            "monotone": np.exp(base),
            "sometimes": np.where(generator.random(4000) < 0.5, np.nan, base),
            "count_a": np.where(extremes, 1000.0, base),
            "count_b": other,
        }
    )
    path = tmp_path / "features.parquet"
    frame.to_parquet(path)
    return path


def test_equivalents_need_the_same_order_and_the_same_missing_rows(features_file: Path) -> None:
    replaced = evaluate.equivalents(features_file, ["base", "monotone", "sometimes"])
    assert replaced == {"monotone": "base"}


def test_extreme_values_do_not_make_two_columns_equivalent(features_file: Path) -> None:
    frame = pd.read_parquet(features_file)

    assert frame["count_a"].corr(frame["count_b"]) > evaluate.MAX_CORRELATION
    assert evaluate.equivalents(features_file, ["count_a", "count_b"]) == {}


def test_selection_gives_the_reason_of_each_exclusion(features_file: Path) -> None:
    measures = pd.DataFrame(
        {
            "feature": ["base", "monotone", "count_a", "count_b", "sometimes"],
            "group": "Cliente",
            "kind": "numeric",
            "coverage": [1, 1, 1, 0.001, 1],
            "later_auc": [0.6, 0.7, 0.49, 0.6, 0.6],
            "shift_train": [0, 0, 0, 0, 0.3],
        }
    )

    result = evaluate.select(measures, features_file)

    assert result["selected"].tolist() == [True, False, False, False, False]
    assert result["reason"].tolist() == [
        "",
        "equivale a base",
        "no ordena el periodo siguiente",
        "casi siempre ausente",
        "cambia demasiado dentro de train",
    ]


SELECTION = Selection(("amount", "C1"), ("product",))


def example(rows: int) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": np.linspace(1, 100, rows),
            "C1": np.where(np.arange(rows) % 4 == 0, np.nan, np.arange(rows)),
            "product": np.where(np.arange(rows) % 2 == 0, "W", "C"),
        }
    )


def test_trees_receive_the_numbers_untouched_and_a_code_for_the_unknown() -> None:
    train = example(4 * MIN_CATEGORY)
    train.loc[0, "product"] = "rare"
    train.loc[1:3, "product"] = None
    transformer = tree_transformer(SELECTION).fit(train)
    new = pd.DataFrame(
        {
            "amount": [5.0] * 4,
            "C1": [np.nan] * 4,
            "product": pd.Series(["W", "rare", "never seen", None], dtype=train["product"].dtype),
        }
    )

    result = transformer.transform(new)

    assert np.isnan(result[:, 1].astype(float)).all()
    assert len(set(result[:, 2])) == 4
    assert result[2:, 2].tolist() == [-1, -2]


def test_linear_input_is_complete_and_does_not_depend_on_other_rows() -> None:
    train = example(4 * MIN_CATEGORY)
    transformer = linear_transformer(SELECTION).fit(train)
    new = pd.DataFrame({"amount": [1e9, 5.0], "C1": [np.nan, 3.0], "product": ["never seen", "W"]})

    together = transformer.transform(new)

    assert np.isfinite(together).all()
    np.testing.assert_array_equal(together[1:], transformer.transform(new[1:]))
    names = transformer.get_feature_names_out().tolist()
    assert together[:, names.index("missingindicator_C1")].argmax() == 0
    LogisticRegression().fit(transformer.transform(train), np.arange(len(train)) % 2)


@pytest.mark.parametrize("name", ["isFraud", "is_fraud", "client", "TransactionID", "product"])
def test_the_selection_only_admits_features_of_the_catalog(project: Path, name: str) -> None:
    # "product" exists, but it is not a number.
    content = {"numeric": ["amount", name], "categorical": []}
    (project / SELECTION_FILE).write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(DataError, match=name):
        Selection.read(project)


def test_the_versioned_selection_is_valid(repository_root: Path) -> None:
    selection = Selection.read(repository_root)

    assert len(selection.names) == len(set(selection.names)) > 0


def test_a_day_without_a_reliable_field_does_not_dominate_the_linear_model() -> None:
    """It happened: a field that is never missing was missing during a whole day."""
    train = example(4 * MIN_CATEGORY)
    train["amount"] = train["amount"].astype(float)
    train.loc[0, "amount"] = np.nan
    broken_day = train.tail(50).assign(amount=np.nan)

    prepared = linear_transformer(SELECTION).fit(train).transform(broken_day)

    assert np.abs(prepared).max() < 5
