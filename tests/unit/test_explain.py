"""Contributions, errors, groups and stability of the explanations, with artificial data."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from lightgbm import LGBMClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from xgboost.sklearn import XGBClassifier

from bankguard.core.exceptions import DataError
from bankguard.explain import errors, groups, stability
from bankguard.explain.contributions import (
    LABELS,
    Contributions,
    Explainer,
    interpretable,
    label,
    reasons,
    saved,
)
from bankguard.features.preprocess import Selection
from bankguard.models.calibration import Calibrator
from bankguard.models.final import FraudModel

REPOSITORY = Path(__file__).resolve().parents[2]
SELECTION = Selection(("amount", "client_count_24h", "C1"), ())
RNG = np.random.default_rng(5)
FEATURES = pd.DataFrame(RNG.normal(size=(600, 3)), columns=SELECTION.names).astype("float32")
# Only the amount and the count matter.
LABEL = (FEATURES["amount"] + FEATURES["client_count_24h"] > 1).to_numpy()
MODELS = {
    "lightgbm": LGBMClassifier(n_estimators=20, num_leaves=7, verbose=-1, random_state=0),
    "xgboost": XGBClassifier(n_estimators=20, max_depth=3, random_state=0),
}


def _model(name: str, method: str) -> FraudModel:
    pipeline = Pipeline([("prepare", FunctionTransformer()), ("model", MODELS[name])])
    pipeline.fit(FEATURES, LABEL)
    scores = pipeline.predict_proba(FEATURES)[:, 1].astype(np.float64)
    # Other labels, so that the calibration changes the scores.
    labels = LABEL & (RNG.random(len(LABEL)) < 0.5)
    return FraudModel(pipeline, Calibrator.fit(method, labels, scores), SELECTION)


@pytest.mark.parametrize("name", MODELS)
@pytest.mark.parametrize("method", ["none", "sigmoid"])
def test_contributions_add_up_to_the_probability(name: str, method: str) -> None:
    model = _model(name, method)
    contributions = Explainer(model).explain(FEATURES)

    np.testing.assert_allclose(contributions.probability, model.probability(FEATURES), atol=1e-5)
    assert contributions.importance().index[-1] == "C1"
    np.testing.assert_allclose(
        contributions.by_group().sum(axis=1), contributions.values.sum(axis=1), atol=1e-9
    )


def test_isotonic_calibration_is_rejected() -> None:
    with pytest.raises(DataError, match="isotonic"):
        Explainer(_model("lightgbm", "isotonic"))


def test_reasons_are_the_largest_contributions_with_their_direction() -> None:
    contributions = Contributions(np.array([[0.2, -1.5, 0.6]]), -3.0, SELECTION.names)
    features = pd.DataFrame({"amount": [10.0], "client_count_24h": [np.nan], "C1": [2.0]})

    first, second = reasons(contributions, 0, features, 2)

    assert (first["feature"], first["effect"], first["value"]) == ("client_count_24h", "baja", None)
    assert (second["feature"], second["effect"], second["value"]) == ("C1", "sube", 2.0)
    assert first["interpretable"]
    assert not second["interpretable"]


def test_every_known_feature_has_a_readable_name() -> None:
    selected = Selection.read(REPOSITORY).names

    assert {name for name in selected if interpretable(name)} <= set(LABELS)
    assert not interpretable("card2")
    assert label("card2") == "card2 (anónima)"
    assert label("V258") == "V258 (Vesta V)"


def test_contributions_are_calculated_once_per_model(tmp_path: Path) -> None:
    model = _model("xgboost", "sigmoid")
    first = saved(model, "a" * 64, FEATURES, tmp_path)
    (path,) = tmp_path.iterdir()
    before = path.stat().st_mtime_ns

    np.testing.assert_array_equal(saved(model, "a" * 64, FEATURES, tmp_path).values, first.values)
    assert path.stat().st_mtime_ns == before
    saved(model, "b" * 64, FEATURES, tmp_path)
    assert [file.name for file in tmp_path.iterdir()] == [f"contributions-{'b' * 16}.joblib"]


def test_each_transaction_has_one_outcome() -> None:
    fraud = np.array([True, True, False, False])
    alert = np.array([True, False, True, False])
    assert list(errors.outcomes(fraud, alert)) == list(errors.OUTCOMES)

    facts = errors.describe(
        fraud,
        alert,
        np.array([True, True, True, False]),
        np.array([5.0, 7.0, 9.0, 1.0]),
        np.array([0.9, 0.1, 0.8, 0.2]),
    )
    assert facts["missed"] == {
        "transactions": 1,
        "amount": 7.0,
        "median_amount": 7.0,
        "median_probability": 0.1,
        "below_median_risk": 1,
        "found_with_double_capacity": 1,
    }
    assert facts["false_alarm"]["amount"] == 9.0


def test_amount_bands_include_their_lower_limit() -> None:
    bands = errors.amount_bands(np.array([0.5, 49.9, 50.0, 200.0, 499.9, 500.0]))
    assert list(bands) == [
        "Menos de 50",
        "Menos de 50",
        "50 a 200",
        "200 a 500",
        "200 a 500",
        "500 o más",
    ]


def test_small_groups_are_joined_and_missing_values_kept() -> None:
    column = pd.Series(["a"] * 600 + ["b"] * 3 + ["c"] * 4 + [None] * 5)
    assert groups.group_labels(column).value_counts().to_dict() == {
        "a": 600,
        groups.RARE: 7,
        groups.MISSING: 5,
    }


def test_group_differences_ignore_groups_with_few_frauds() -> None:
    labels = pd.Series(["a"] * 100 + ["b"] * 100 + ["c"] * 10)
    fraud = np.zeros(210, dtype=bool)
    fraud[[*range(40), *range(100, 140), 200]] = True
    alert = np.zeros(210, dtype=bool)
    alert[[*range(30), *range(40, 46), *range(100, 110)]] = True

    result = groups.compare(labels, fraud, alert, fraud.astype(float))
    rows = {row["group"]: row for row in result["groups"]}

    assert (rows["a"]["recall"], rows["b"]["recall"]) == (0.75, 0.25)
    assert not rows["c"]["comparable"]
    assert result["recall_gap"] == pytest.approx(0.5)
    assert result["false_positive_gap"] == pytest.approx(0.1)
    # Wilson interval of 30 out of 40, as published in any calculator.
    assert rows["a"]["recall_low"] == pytest.approx(0.598, abs=1e-3)
    assert rows["a"]["recall_high"] == pytest.approx(0.858, abs=1e-3)


def test_stability_is_total_with_the_same_model_and_low_with_the_opposite() -> None:
    names = [f"V{n}" for n in range(1, 31)]
    size = np.arange(1.0, 31.0)
    first = Contributions(np.tile(size, (10, 1)), 0.0, names)
    second = Contributions(np.tile(size[::-1], (10, 1)), 0.0, names)

    same = stability.compare(first, first)
    assert same.pop("median_probability_change") == 0
    assert set(same.values()) == {1.0}
    other = stability.compare(first, second)
    assert other["importance_correlation"] == pytest.approx(-1)
    assert other["shared_reasons"] == 0
    assert other["shared_top_features"] == 0.5

    assert stability.over_time(first, pd.Series([1] * 5 + [2] * 5)) == {"1": 1.0, "2": 1.0}
