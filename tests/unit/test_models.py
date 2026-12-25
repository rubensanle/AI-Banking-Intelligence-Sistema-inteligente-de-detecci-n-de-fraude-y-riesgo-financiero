"""Temporal validation, metrics and training of the reference models."""

import numpy as np
import pandas as pd
import pytest
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score

from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.features.build import HISTORY_DAYS, PARTITIONS
from bankguard.features.preprocess import Selection
from bankguard.models import baselines, metrics
from bankguard.models.baselines import LEGITIMATE_PER_FRAUD, MODELS, Experiment
from bankguard.models.evaluate import decisions
from bankguard.models.validation import FOLDS, PREVIOUS, VALIDATION, Sample

SELECTION = Selection(("amount", "count"), ("product",))


@pytest.fixture
def sample() -> Sample:
    """Artificial transactions of weeks 0 to 21 whose fraud depends on the amount."""
    generator = np.random.default_rng(5)
    rows = 4400
    week = np.sort(np.arange(rows) % 22)
    amount = generator.exponential(100, rows).astype(np.float32)
    probability = np.where(amount > 200, 0.4, 0.02)
    return Sample(
        SELECTION,
        pd.DataFrame(
            {
                "amount": amount,
                "count": np.where(generator.random(rows) < 0.2, np.nan, generator.random(rows)),
                "product": generator.choice(["W", "C"], rows),
            }
        ),
        pd.Series((generator.random(rows) < probability).astype(int)),
        pd.DataFrame(
            {
                "event_second": week * 7 * SECONDS_PER_DAY,
                "history_days": np.minimum(week * 7, HISTORY_DAYS),
            }
        ),
    )


def test_every_fold_learns_from_the_past_and_leaves_a_week_in_between() -> None:
    weeks = pd.Series(range(30))
    for fold in FOLDS:
        learnt, judged = weeks[fold.learnt(weeks)], weeks[fold.judged(weeks)]
        assert judged.min() - learnt.max() == 2
        assert len(judged) == 3
        assert judged.max() < PARTITIONS["test"][0]
    assert FOLDS[-1].name == VALIDATION
    assert weeks[FOLDS[-1].learnt(weeks)].max() == PARTITIONS["train"][1]
    assert max(fold.last_judged for fold in FOLDS[:-1]) <= PARTITIONS["train"][1]


@pytest.mark.parametrize("model", MODELS)
def test_what_happens_later_does_not_change_the_model(sample: Sample, model: str) -> None:
    fold, experiment = FOLDS[0], Experiment(model)
    judged = fold.judged(sample.week)
    expected = baselines.score(baselines.fit(experiment, sample, fold, 1), sample.features[judged])

    later = ~fold.learnt(sample.week)
    features, is_fraud = sample.features.copy(), sample.is_fraud.copy()
    features.loc[later, "amount"] = 1e6
    features.loc[later, "product"] = "never seen"
    is_fraud[later] = 1 - is_fraud[later]
    altered = Sample(SELECTION, features, is_fraud, sample.metadata)
    actual = baselines.score(baselines.fit(experiment, altered, fold, 1), sample.features[judged])

    assert np.array_equal(actual, expected)
    assert np.unique(expected).size > 10


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("imbalance", ["weights", "undersampling"])
def test_treating_the_imbalance_raises_the_scores(
    sample: Sample, model: str, imbalance: str
) -> None:
    fold = FOLDS[0]
    judged = sample.features[fold.judged(sample.week)]
    plain, treated = (
        baselines.score(baselines.fit(Experiment(model, name), sample, fold, 1), judged).mean()
        for name in ("none", imbalance)
    )

    assert treated > plain * 1.2


def test_undersampling_keeps_every_fraud_and_never_looks_ahead(sample: Sample) -> None:
    fold = FOLDS[1]
    # Rare enough to have something to discard.
    rare = Sample(
        SELECTION,
        sample.features,
        pd.Series((np.arange(len(sample.week)) % 20 == 0).astype(int)),
        sample.metadata,
    )
    rows = baselines.rows_to_learn(Experiment("logistic", "undersampling"), rare, fold, 1)

    learnt = fold.learnt(rare.week)
    frauds = int(rare.is_fraud[learnt].sum())
    assert learnt[rows].all()
    assert np.unique(rows).size == len(rows) == frauds * (1 + LEGITIMATE_PER_FRAUD)
    assert rare.is_fraud.iloc[rows].sum() == frauds


def test_full_history_leaves_out_the_first_days(sample: Sample) -> None:
    rows = baselines.rows_to_learn(Experiment("logistic", full_history=True), sample, FOLDS[1], 1)

    assert sample.metadata["history_days"].iloc[rows].min() == HISTORY_DAYS
    assert sample.week.iloc[rows].max() == FOLDS[1].last_learnt


def test_a_model_that_does_not_converge_is_an_error(
    sample: Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        MODELS, "logistic", lambda seed: LogisticRegression(max_iter=1, random_state=seed)
    )

    with pytest.raises(ConvergenceWarning):
        baselines.fit(Experiment("logistic"), sample, FOLDS[0], 1)


def test_alert_metrics_agree_with_an_independent_implementation() -> None:
    generator = np.random.default_rng(0)
    is_fraud, alert = generator.random(500) < 0.1, generator.random(500) < 0.3
    measured = metrics.at_alerts(is_fraud, alert)

    assert measured["precision"] == pytest.approx(precision_score(is_fraud, alert))
    assert measured["recall"] == pytest.approx(recall_score(is_fraud, alert))
    assert measured["f1"] == pytest.approx(f1_score(is_fraud, alert))
    assert measured["false_positive_rate"] == pytest.approx(alert[~is_fraud].mean())
    assert measured["alerts"] == alert.sum()


def test_no_alerts_give_zero_instead_of_failing() -> None:
    measured = metrics.at_alerts(np.array([True, False]), np.array([False, False]))
    assert (measured["precision"], measured["recall"], measured["f1"]) == (0, 0, 0)


def test_the_capacity_applies_to_each_day_and_the_first_wins_the_ties() -> None:
    day = np.array([1, 1, 1, 2, 2, 3])
    score = np.array([0.5, 0.9, 0.5, 0.1, 0.2, 0.0])

    assert metrics.daily_alerts(day, score, 2).tolist() == [True, True, False, True, True, True]
    assert metrics.daily_alerts(day, score, 1).tolist() == [False, True, False, False, True, True]
    assert metrics.top_alerts(score, 2).tolist() == [True, True, False, False, False, False]


def test_the_threshold_gives_the_best_f1() -> None:
    generator = np.random.default_rng(2)
    is_fraud = generator.random(300) < 0.2
    score = np.round(is_fraud * 0.3 + generator.random(300), 2)

    threshold = metrics.best_f1_threshold(is_fraud, score)

    best = max(f1_score(is_fraud, score >= value) for value in np.unique(score))
    assert f1_score(is_fraud, score >= threshold) == pytest.approx(best)


def test_the_bootstrap_draws_whole_days() -> None:
    day = np.repeat([4, 5, 6], [2, 3, 4])
    size = {4: 2, 5: 3, 6: 4}
    draws = metrics.resampled_days(day, 20, seed=1)

    for rows in draws:
        days, counts = np.unique(day[rows], return_counts=True)
        assert all(count % size[value] == 0 for value, count in zip(days, counts, strict=True))
    assert len({len(rows) for rows in draws}) > 1


def test_the_threshold_is_learnt_before_the_period_where_it_is_applied() -> None:
    generator = np.random.default_rng(4)
    rows = 600
    judged = pd.DataFrame(
        {
            "fold": np.repeat([PREVIOUS, VALIDATION], rows),
            "day": np.tile(np.arange(rows) // 100, 2),
            "is_fraud": generator.random(2 * rows) < 0.2,
            "amount": 10.0,
            "rule_alert": generator.random(2 * rows) < 0.3,
        }
    )
    for name in MODELS:
        judged[name] = judged["is_fraud"] * 0.3 + generator.random(2 * rows)
    expected = {name: cell["value"] for name, cell in decisions(judged)["threshold"].items()}

    # Other labels in validation change the results, but not the threshold.
    later = judged["fold"] == VALIDATION
    judged.loc[later, "is_fraud"] = ~judged.loc[later, "is_fraud"]
    actual = {name: cell["value"] for name, cell in decisions(judged)["threshold"].items()}

    assert actual == expected
