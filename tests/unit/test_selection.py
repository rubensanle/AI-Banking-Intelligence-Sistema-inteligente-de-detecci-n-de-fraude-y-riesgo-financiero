"""Search of settings, calibration, economics and choice of the final model."""

from pathlib import Path

import numpy as np
import optuna
import pandas as pd
import pytest

from bankguard.core.exceptions import ConfigurationError, DataError
from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.features.preprocess import Selection
from bankguard.models import candidates, final, tuning
from bankguard.models.calibration import METHODS, Calibrator, quality, reliability
from bankguard.models.candidates import RECENT_WEEKS, Candidate, learning_rows
from bankguard.models.economics import Economics
from bankguard.models.final import TEST, Choice
from bankguard.models.metrics import daily_alerts
from bankguard.models.validation import FOLDS, VALIDATION, Sample

REPOSITORY = Path(__file__).resolve().parents[2]
BASE = Economics(review_cost=5, false_alarm_cost=10, fraud_fee=20, recovered_share=0.9)


@pytest.fixture
def sample() -> Sample:
    """Artificial transactions of weeks 0 to 21 whose fraud depends on the amount."""
    generator = np.random.default_rng(5)
    rows = 4400
    week = np.sort(np.arange(rows) % 22)
    amount = generator.exponential(100, rows).astype(np.float32)
    return Sample(
        Selection(("amount", "noise"), ("product",)),
        pd.DataFrame(
            {
                "amount": amount,
                "noise": generator.random(rows),
                "product": generator.choice(["W", "C"], rows),
            }
        ),
        pd.Series((generator.random(rows) < np.where(amount > 200, 0.4, 0.02)).astype(int)),
        pd.DataFrame({"event_second": week * 7 * SECONDS_PER_DAY}),
    )


def test_the_search_never_sees_the_validation_period(
    sample: Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert VALIDATION not in {fold.name for fold in tuning.SEARCH_FOLDS}
    monkeypatch.setattr(tuning, "MAX_TREES", {tuning.SEARCH_RATE: 15, tuning.FINAL_RATE: 15})
    expected = tuning.search("lightgbm", sample, 1, trials=3)

    later = (sample.week > FOLDS[-2].last_judged).to_numpy()
    features, is_fraud = sample.features.copy(), sample.is_fraud.copy()
    features.loc[later, "amount"] = 1e6
    is_fraud[later] = 1 - is_fraud[later]
    altered = Sample(sample.selection, features, is_fraud, sample.metadata)
    actual = tuning.search("lightgbm", altered, 1, trials=3)

    assert actual["result"] == expected["result"]
    assert actual["parameters"] == expected["parameters"]
    assert [t["parameters"] for t in actual["trials"]] == [
        t["parameters"] for t in expected["trials"]
    ]


@pytest.mark.parametrize("model", tuning.SPACES)
def test_the_first_trial_is_the_reference_and_the_best_one_wins(
    sample: Sample, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    monkeypatch.setattr(tuning, "MAX_TREES", {tuning.SEARCH_RATE: 10, tuning.FINAL_RATE: 10})
    found = tuning.search(model, sample, 1, trials=3)

    assert found["trials"][0]["parameters"] == tuning.REFERENCE[model]
    best = max(trial["pr_auc"] for trial in found["trials"] if trial["pr_auc"])
    assert found["rates"][str(tuning.SEARCH_RATE)]["pr_auc"] == best
    assert found["result"]["pr_auc"] == max(rate["pr_auc"] for rate in found["rates"].values())
    assert found["result"]["pr_auc"] == pytest.approx(
        np.mean(list(found["result"]["folds"].values()))
    )
    assert found["parameters"]["n_estimators"] == found["result"]["trees"]


def test_an_interrupted_search_continues(
    sample: Sample, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(tuning, "MAX_TREES", {tuning.SEARCH_RATE: 5, tuning.FINAL_RATE: 5})
    storage = f"sqlite:///{(tmp_path / 'search.db').as_posix()}"
    first = tuning.search("lightgbm", sample, 1, trials=2, storage=storage)
    second = tuning.search("lightgbm", sample, 1, trials=3, storage=storage)

    assert second["trials"][:2] == first["trials"]
    assert len(second["trials"]) == 3


def test_the_number_of_trees_suits_every_fold() -> None:
    curves = [np.array([0.1, 0.5, 0.2, 0.9]), np.array([0.1, 0.3, 0.7])]

    trees, value = tuning.best_trees(curves)

    assert trees == 3
    assert value == pytest.approx(0.45)


def test_published_settings_belong_to_the_search_space() -> None:
    for model, parameters in tuning.read_parameters(REPOSITORY).items():
        trial = optuna.trial.FixedTrial(parameters)
        assert tuning.SPACES[model](trial).items() <= parameters.items()  # type: ignore[arg-type]


def test_missing_settings_are_reported(tmp_path: Path) -> None:
    (tmp_path / "configs").mkdir()
    tuning.write_parameters(tmp_path, "lightgbm", {"reg_lambda": 0.123456789, "num_leaves": 31})

    with pytest.raises(DataError, match="xgboost"):
        tuning.read_parameters(tmp_path)
    tuning.write_parameters(tmp_path, "xgboost", {"max_depth": 6})
    assert tuning.read_parameters(tmp_path)["lightgbm"] == {
        "reg_lambda": 0.123457,
        "num_leaves": 31,
    }


@pytest.mark.parametrize("strategy", ["all", *candidates.STRATEGIES])
def test_strategies_only_learn_from_the_past(sample: Sample, strategy: str) -> None:
    fold = FOLDS[2]
    rows, weights = learning_rows(strategy, sample, fold, 1)
    week = sample.week.to_numpy()[rows]
    everything, _ = learning_rows("all", sample, fold, 1)

    assert week.max() == fold.last_learnt
    assert set(rows) <= set(everything)
    if strategy == "recent":
        assert week.min() == fold.last_learnt - RECENT_WEEKS + 1
    if strategy == "decay":
        assert weights is not None
        assert weights[week == fold.last_learnt] == pytest.approx(1)
        assert weights[week == fold.last_learnt - 6] == pytest.approx(0.5)
    if strategy == "weights":
        assert weights is not None
        is_fraud = sample.is_fraud.to_numpy()[rows] == 1
        ratio = (~is_fraud).sum() / is_fraud.sum()
        assert weights[is_fraud] == pytest.approx(np.sqrt(ratio))
        assert weights[~is_fraud] == pytest.approx(1)
    if strategy == "undersampling":
        is_fraud = sample.is_fraud.to_numpy()[rows]
        assert is_fraud.sum() == sample.is_fraud.to_numpy()[everything].sum()
        assert (is_fraud == 0).sum() == 5 * is_fraud.sum()


def test_candidates_have_different_names() -> None:
    names = [
        Candidate("lightgbm"),
        Candidate("lightgbm", "recent"),
        Candidate("lightgbm", seed_shift=1),
    ]

    assert [candidate.name for candidate in names] == [
        "lightgbm",
        "lightgbm+recent",
        "lightgbm+seed1",
    ]


@pytest.mark.parametrize("method", ["sigmoid", "isotonic"])
def test_calibration_corrects_inflated_scores_without_changing_the_order(method: str) -> None:
    generator = np.random.default_rng(1)
    probability = generator.beta(0.5, 8, 40_000)
    is_fraud = generator.random(40_000) < probability
    inflated = np.sqrt(probability)
    learnt, applied = slice(0, 20_000), slice(20_000, None)

    corrected = Calibrator.fit(method, is_fraud[learnt], inflated[learnt]).apply(inflated[applied])

    before, after = (
        quality(is_fraud[applied], values) for values in (inflated[applied], corrected)
    )
    for metric in ("brier", "log_loss", "calibration_error"):
        assert after[metric] < before[metric]
    assert after["mean_predicted"] == pytest.approx(after["mean_observed"], abs=0.005)
    order = np.argsort(inflated[applied])
    assert (np.diff(corrected[order]) >= 0).all()
    assert ((corrected > 0) & (corrected < 1)).all()


def test_sigmoid_is_the_best_fit_and_nothing_pulls_it_towards_zero() -> None:
    generator = np.random.default_rng(3)
    score = generator.beta(0.5, 8, 300)
    is_fraud = generator.random(300) < np.sqrt(score)

    error = Calibrator.fit("sigmoid", is_fraud, score).apply(score) - is_fraud

    # At the maximum likelihood, the errors cancel out and do not depend on the score.
    logit = np.log(score.clip(1e-6) / (1 - score.clip(1e-6)))
    assert error.mean() == pytest.approx(0, abs=1e-4)
    assert (error * logit).mean() == pytest.approx(0, abs=1e-3)


def test_no_calibration_returns_the_same_scores() -> None:
    score = np.array([0.0, 0.2, 1.0])

    assert Calibrator.fit("none", score > 0.1, score).apply(score) is score
    assert METHODS[0] == "none"
    with pytest.raises(ValueError, match="other"):
        Calibrator.fit("other", score > 0.1, score)


def test_reliability_groups_cover_every_transaction() -> None:
    generator = np.random.default_rng(2)
    probability = generator.beta(0.3, 8, 5000)
    groups = reliability(generator.random(5000) < probability, probability)

    assert sum(group["transactions"] for group in groups) == 5000
    predicted = [group["predicted"] for group in groups]
    assert predicted == sorted(predicted)


def test_cost_adds_up_by_hand() -> None:
    is_fraud = np.array([True, True, False, False])
    amount = np.array([100.0, 300.0, 50.0, 60.0])
    alert = np.array([True, False, True, False])

    cost = BASE.cost(is_fraud, amount, alert)

    assert cost["review"] == 2 * 5
    assert cost["false_alarms"] == 10
    assert cost["missed_fraud"] == 300 + 20
    assert cost["unrecovered"] == pytest.approx(0.1 * (100 + 20))
    assert cost["total"] == pytest.approx(10 + 10 + 320 + 12)
    assert cost["without_review"] == 100 + 20 + 300 + 20


def test_expected_benefit_is_the_average_of_what_really_happens() -> None:
    generator = np.random.default_rng(3)
    probability = generator.uniform(0, 1, 100_000)
    amount = generator.exponential(100, 100_000)
    is_fraud = generator.random(100_000) < probability
    everything, nothing = np.ones(100_000, bool), np.zeros(100_000, bool)

    saved = (
        BASE.cost(is_fraud, amount, nothing)["total"]
        - BASE.cost(is_fraud, amount, everything)["total"]
    )

    assert BASE.expected_benefit(probability, amount).sum() == pytest.approx(saved, rel=0.01)


def test_worthwhile_alerts_respect_the_capacity_and_leave_losses_out() -> None:
    day = np.array([0, 0, 0, 1, 1])
    probability = np.array([0.5, 0.5, 0.5, 0.001, 0.9])
    amount = np.array([100.0, 500.0, 300.0, 10.0, 50.0])

    assert BASE.worthwhile_alerts(day, probability, amount).tolist() == [1, 1, 1, 0, 1]
    assert BASE.worthwhile_alerts(day, probability, amount, 2).tolist() == [0, 1, 1, 0, 1]


def test_cheapest_threshold_beats_every_other() -> None:
    generator = np.random.default_rng(4)
    score = generator.beta(0.5, 5, 3000).round(2)  # Rounded to have ties.
    is_fraud = generator.random(3000) < score
    amount = generator.exponential(100, 3000)

    threshold = BASE.cheapest_threshold(is_fraud, amount, score)

    cheapest = BASE.cost(is_fraud, amount, score >= threshold)["total"]
    others = [BASE.cost(is_fraud, amount, score >= value)["total"] for value in np.unique(score)]
    assert cheapest == pytest.approx(min(others))


def test_threshold_marks_nothing_when_reviewing_never_pays_off() -> None:
    expensive = BASE.model_copy(update={"review_cost": 1e6})
    score = np.array([0.2, 0.9])

    threshold = expensive.cheapest_threshold(np.array([True, True]), np.array([5.0, 5.0]), score)

    assert not (score >= threshold).any()


def test_scenarios_are_read_and_validated(tmp_path: Path) -> None:
    assert Economics.read(REPOSITORY)["base"] == BASE
    (tmp_path / "configs").mkdir()
    path = tmp_path / "configs" / "economics.yaml"
    values = "{review_cost: 5, false_alarm_cost: 1, fraud_fee: 2, recovered_share: %s}"
    for content in ("", "base: 3", "base: " + values % "1.2", "other: " + values % "0.2"):
        path.write_text(content, encoding="utf-8")
        with pytest.raises(ConfigurationError):
            Economics.read(tmp_path)


def test_the_test_period_starts_after_everything_used_to_decide() -> None:
    assert TEST.last_learnt == FOLDS[-1].last_judged
    assert TEST.first_judged - TEST.last_learnt == 2
    assert not any(fold.last_judged >= TEST.first_judged for fold in FOLDS)


def test_the_choice_is_validated(tmp_path: Path) -> None:
    assert Choice.read(REPOSITORY).candidate.name in {"lightgbm", "xgboost"}
    (tmp_path / "configs").mkdir()
    with pytest.raises(ConfigurationError):
        Choice.read(tmp_path)
    path = tmp_path / final.CHOICE_FILE
    path.write_text('{"model": "other", "strategy": "all", "calibration": "none"}', "utf-8")
    with pytest.raises(ConfigurationError):
        Choice.read(tmp_path)


def test_daily_alerts_and_benefit_agree_when_every_amount_is_the_same() -> None:
    generator = np.random.default_rng(6)
    day = np.repeat(np.arange(5), 100)
    probability = generator.uniform(0.3, 1, 500)
    amount = np.full(500, 100.0)

    assert np.array_equal(
        BASE.worthwhile_alerts(day, probability, amount, 10), daily_alerts(day, probability, 10)
    )
