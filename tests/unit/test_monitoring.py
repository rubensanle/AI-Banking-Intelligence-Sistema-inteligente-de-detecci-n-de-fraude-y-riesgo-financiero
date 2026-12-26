"""The three signals of the model in use, and what each one is allowed to say."""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from bankguard.core.exceptions import ConfigurationError
from bankguard.models.metrics import SMALLEST_SHARE, stability
from bankguard.monitoring import drift, performance
from bankguard.monitoring.limits import LIMITS_FILE, Level, Limits, level, worst

ROWS = 4_000


@pytest.fixture
def limits(repository_root: Path) -> Limits:
    return Limits.read(repository_root)


@pytest.fixture
def features() -> pd.DataFrame:
    generator = np.random.default_rng(1)
    return pd.DataFrame(
        {
            "amount": generator.exponential(50, ROWS),
            "country": generator.choice(["ES", "FR"], ROWS),
            "product": np.tile(["W", "W", "W", "C"], ROWS // 4),
        }
    )


def test_the_worst_level_wins_and_lack_of_evidence_hides_nothing() -> None:
    assert worst(Level.UNKNOWN, Level.WARNING, Level.NORMAL) is Level.WARNING
    assert worst(Level.UNKNOWN, Level.NORMAL) is Level.NORMAL
    assert worst() is Level.UNKNOWN
    assert [level(value, 0.1, 0.25) for value in (0.09, 0.1, 0.25)] == [
        Level.NORMAL,
        Level.WARNING,
        Level.STOP,
    ]


@pytest.mark.parametrize(
    "change", [("psi_stop: 0.25", "psi_stop: 0.05"), ("block_weeks", "block_week"), ("0.10", "x")]
)
def test_wrong_limits_are_rejected(
    repository_root: Path, tmp_path: Path, change: tuple[str, str]
) -> None:
    text = (repository_root / LIMITS_FILE).read_text("utf-8")
    (tmp_path / "configs").mkdir()
    (tmp_path / LIMITS_FILE).write_text(text.replace(*change), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=r"monitoring\.yaml"):
        Limits.read(tmp_path)


def test_a_few_new_missing_values_are_not_an_alarm(features: pd.DataFrame) -> None:
    current = features["amount"].copy()
    current.iloc[: ROWS * 15 // 1000] = np.nan

    # With a group that was empty, the logarithm would multiply 1.5 % of the rows into a stop.
    assert drift.feature_psi(features["amount"], current) < 0.1
    assert stability(np.array([1000, 0]), np.array([985, 15])) == pytest.approx(
        (0.985 - 1) * np.log(0.985) + (0.015 - SMALLEST_SHARE) * np.log(0.015 / SMALLEST_SHARE)
    )


def test_losing_the_lowest_values_is_a_change(features: pd.DataFrame) -> None:
    before = features["amount"]
    lowest = before <= before.quantile(0.1)

    # Missing is a group of its own, not one more low value.
    assert drift.feature_psi(before, before.mask(lowest)) > 0.25


@pytest.mark.parametrize("name", ["amount", "country"])
def test_each_kind_of_change_is_noticed(features: pd.DataFrame, name: str) -> None:
    before = features[name]
    other = before * 3 if name == "amount" else before.replace("ES", "PT")

    assert drift.feature_psi(before, before) == 0
    assert drift.feature_psi(before, other) > 0.25
    assert drift.feature_psi(before, before.where(np.arange(ROWS) % 2 == 0)) > 0.25


def test_columns_without_any_value_can_be_compared() -> None:
    empty, full = pd.Series([np.nan] * 10), pd.Series(np.arange(10.0))

    assert drift.feature_psi(empty, empty) == 0
    assert drift.feature_psi(empty, full) > 0.25


def test_selling_other_products_is_told_apart_from_other_changes(limits: Limits) -> None:
    generator = np.random.default_rng(2)
    level_of = {"W": 0.0, "C": 10.0}

    def sales(share: float) -> pd.DataFrame:
        product = pd.Series(generator.choice(["C", "W"], ROWS, p=[share, 1 - share]))
        amount = product.map(level_of) + generator.normal(size=ROWS)
        return pd.DataFrame({"product": product, "amount": amount})

    before, after = sales(0.1), sales(0.5)
    found = drift.data_drift(before, after, ["amount"], limits)
    assert found["psi"]["amount"] > limits.psi_stop
    assert found["psi_same_mix"]["amount"] < limits.psi_warning
    assert found["products"]["C"] == pytest.approx(0.5, abs=0.05)

    broken = drift.data_drift(before, after.assign(amount=-5.0), ["amount"], limits)
    assert broken["psi_same_mix"]["amount"] > limits.psi_stop


def test_a_change_of_the_data_only_warns_and_only_if_it_matters(
    features: pd.DataFrame, limits: Limits
) -> None:
    changed = features.assign(amount=features["amount"] * 10)

    assert drift.data_drift(features, changed, ["amount"], limits)["level"] is Level.WARNING
    ignored = drift.data_drift(features, changed, ["country"], limits)
    assert ignored["level"] is Level.NORMAL
    assert ignored["over_stop"] == 1


def _daily(**columns: dict[int, float]) -> pd.DataFrame:
    share = pd.DataFrame(0.0, index=range(60), columns=["a", "b", "sparse"])
    share["sparse"] = 0.8 + 0.1 * np.sin(np.arange(60))
    for name, days in columns.items():
        for day, value in days.items():
            share.loc[day, name] = value
    return share


def test_a_single_day_without_a_column_is_found(limits: Limits) -> None:
    share = _daily(a={40: 0.3, 50: 0.3}, b={50: 0.2, 55: 0.05}, sparse={30: 1.0})
    found = drift.missing_incidents(share, ["a", "b"], limits)

    assert [(day["day"], day["columns"], day["level"]) for day in found] == [
        (40, ["a"], Level.WARNING),
        (50, ["a", "b"], Level.STOP),
    ]
    assert found[1]["share"] == 0.3
    # Of the mean of four weeks, only a hundredth would be left.
    assert share["a"].loc[35:62].mean() < limits.missing_jump


def test_a_day_is_compared_with_the_previous_ones_and_not_with_itself(limits: Limits) -> None:
    only_yesterday = limits.model_copy(update={"history_days": 1})
    found = drift.missing_incidents(_daily(a={40: 0.3}), ["a"], only_yesterday)

    assert [day["day"] for day in found] == [40]


def test_a_bad_day_is_a_warning_for_the_whole_period() -> None:
    serious = [{"day": 40, "level": Level.STOP}]

    assert drift.overall({"level": Level.NORMAL}, serious) is Level.WARNING
    assert drift.overall({"level": Level.NORMAL}, []) is Level.NORMAL


def test_the_first_days_are_not_judged_without_history(limits: Limits) -> None:
    assert drift.missing_incidents(_daily(a={3: 0.9}), ["a"], limits) == []


def test_the_predictions_are_compared_in_total_and_by_week(limits: Limits) -> None:
    generator = np.random.default_rng(3)
    before = generator.beta(1, 20, ROWS)
    after = np.concatenate([before, before * 4])
    week = np.repeat([30, 31], ROWS)

    found = drift.prediction_drift(before, after, week, limits)
    assert [part["psi"] < 0.01 for part in found["weeks"]] == [True, False]
    assert found["level"] is Level.STOP
    assert found["mean"] == pytest.approx(2.5 * found["reference_mean"])


@pytest.fixture
def judged() -> pd.DataFrame:
    """Return four weeks in which the model works: the probabilities are the real ones."""
    generator = np.random.default_rng(4)
    probability = generator.beta(0.15, 3, 12_000)
    return pd.DataFrame(
        {
            "probability": probability,
            "is_fraud": (generator.random(12_000) < probability).astype(float),
            "day": np.repeat(np.arange(28), 429)[:12_000],
        }
    )


def _judge(block: pd.DataFrame, reference: pd.DataFrame, limits: Limits) -> dict[str, Any]:
    return performance.judge(block, performance.measure(reference, 1), 0.1, limits, 1)


def test_a_model_that_works_as_before_is_normal(judged: pd.DataFrame, limits: Limits) -> None:
    found = _judge(judged, judged, limits)

    assert found["level"] is Level.NORMAL
    assert found["degraded"] is False
    assert found["measured"]["predicted"] == pytest.approx(found["measured"]["observed"], rel=0.1)


@pytest.mark.parametrize("labelled", [0.0, 0.5, 0.94])
def test_nothing_is_said_without_enough_labels(
    judged: pd.DataFrame, limits: Limits, labelled: float
) -> None:
    # The predictions are useless, but the labels do not allow to prove it.
    block = judged.assign(probability=1 - judged["probability"])
    block.loc[np.arange(len(block)) >= labelled * len(block), "is_fraud"] = np.nan

    found = _judge(block, judged, limits)
    assert found["level"] is Level.UNKNOWN
    assert found["measured"] is None
    assert found["degraded"] is None


def test_nothing_is_said_with_few_frauds(judged: pd.DataFrame, limits: Limits) -> None:
    frauds = judged.index[judged["is_fraud"] == 1][limits.minimum_frauds - 1 :]

    assert _judge(judged.drop(frauds), judged, limits)["level"] is Level.UNKNOWN


def test_a_model_that_fails_is_proven_to_be_worse(judged: pd.DataFrame, limits: Limits) -> None:
    generator = np.random.default_rng(5)
    block = judged.assign(probability=generator.permutation(judged["probability"]))

    found = _judge(block, judged, limits)
    assert found["level"] is Level.STOP
    assert found["signals"]["precision"] is not Level.NORMAL
    assert found["degraded"] is True


def test_a_worse_result_that_can_be_chance_is_not_a_proof(
    judged: pd.DataFrame, limits: Limits
) -> None:
    measured = performance.measure(judged, seed=1)
    # The result is under the usual range, but its own interval still reaches it.
    reference = measured | {"low": (measured["pr_auc"] + measured["high"]) / 2}
    found = performance.judge(judged, reference, floor=0.0, limits=limits, seed=1)

    assert found["signals"]["pr_auc"] is Level.WARNING
    assert found["degraded"] is False


def test_a_wrong_probability_is_noticed_even_if_the_order_is_right(
    judged: pd.DataFrame, limits: Limits
) -> None:
    found = _judge(judged.assign(probability=judged["probability"] * 0.6), judged, limits)

    assert found["signals"] == {
        "pr_auc": Level.NORMAL,
        "precision": Level.NORMAL,
        "calibration": Level.WARNING,
    }
    assert found["degraded"] is False
