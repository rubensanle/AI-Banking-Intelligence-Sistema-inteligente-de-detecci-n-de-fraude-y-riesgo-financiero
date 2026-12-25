"""Relevance, stability and redundancy of the features.

Every decision uses the training partition only. The other partitions are compared
to report how much each feature moves, never to choose which ones stay.
"""

from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from bankguard.data.catalog import SECONDS_PER_DAY
from bankguard.data.ingest import quote_path
from bankguard.features.catalog import FEATURES, ORIGINS, Feature
from bankguard.features.preprocess import Selection, tree_transformer

# Both periods are inside the training partition. The first weeks are left out because
# their 30-day history is incomplete, and week 12 separates the two periods.
LEARN_WEEKS, JUDGE_WEEKS = (5, 11), (13, 17)

BINS = 20
MIN_COVERAGE = 0.01
MAX_SHIFT = 0.25  # Usual threshold of a "significant" population change.
MIN_AUC = 0.5  # Below it, what was learnt in one period misleads in the next.
MAX_CORRELATION = 0.95
SMOOTHING = 100  # Transactions with the average rate added to each group.

Codes = NDArray[np.int64]


def periods(path: Path) -> pd.Series:
    """Return the period of each row: learn, judge or the name of its partition."""
    week = f"event_second // {7 * SECONDS_PER_DAY}"
    with duckdb.connect() as connection:
        frame = connection.execute(
            f"""
            SELECT CASE
                WHEN partition = 'train' AND {week} BETWEEN {LEARN_WEEKS[0]} AND {LEARN_WEEKS[1]}
                    THEN 'learn'
                WHEN partition = 'train' AND {week} BETWEEN {JUDGE_WEEKS[0]} AND {JUDGE_WEEKS[1]}
                    THEN 'judge'
                ELSE partition END AS period
            FROM {quote_path(path)}
            """
        ).df()
    return frame["period"]


def read_columns(path: Path, names: Sequence[str]) -> pd.DataFrame:
    """Read some columns, in the order of the file."""
    return pd.read_parquet(path, columns=list(names))


def discretise(values: pd.Series, reference: NDArray[np.bool_]) -> Codes:
    """Turn a column into groups defined by the reference rows. Group 0 means missing.

    Numbers are cut at the quantiles of the reference. Categories that the reference
    does not contain share the last group.
    """
    known = values[reference].dropna()
    if pd.api.types.is_numeric_dtype(values):
        cuts = np.linspace(0, 1, BINS + 1)[1:-1]
        edges = np.unique(np.quantile(known, cuts)) if len(known) else np.empty(0)
        codes = np.searchsorted(edges, values.to_numpy(), side="left") + 1
    else:
        levels = known.value_counts().index[: BINS * 5]
        codes = levels.get_indexer(pd.Index(values))
        codes = np.where(codes < 0, len(levels), codes) + 1
    return np.where(values.isna(), 0, codes).astype(np.int64)


def population_shift(codes: Codes, reference: NDArray[np.bool_], other: NDArray[np.bool_]) -> float:
    """Return the population stability index between two sets of rows."""
    size = int(codes.max()) + 1
    expected, actual = (
        np.clip(np.bincount(codes[rows], minlength=size) / max(int(rows.sum()), 1), 1e-4, None)
        for rows in (reference, other)
    )
    return float(((actual - expected) * np.log(actual / expected)).sum())


def later_auc(
    codes: Codes, is_fraud: NDArray[np.bool_], learn: NDArray[np.bool_], judge: NDArray[np.bool_]
) -> float:
    """Learn the fraud rate of each group in one period and order a later one with it.

    Unlike the usual AUC of a column, it takes into account the missing values and the
    relations that go up and down, and it exposes those that do not last.
    """
    size = int(codes.max()) + 1
    total = np.bincount(codes[learn], minlength=size)
    frauds = np.bincount(codes[learn], weights=is_fraud[learn], minlength=size)
    average = is_fraud[learn].mean()
    rates = (frauds + SMOOTHING * average) / (total + SMOOTHING)
    return float(roc_auc_score(is_fraud[judge], rates[codes[judge]]))


def _chunks(items: Sequence[Feature], size: int) -> Iterator[Sequence[Feature]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def measure(path: Path, features: Sequence[Feature] = FEATURES) -> pd.DataFrame:
    """Measure coverage, relevance and stability of every feature."""
    period = periods(path)
    rows = {name: (period == name).to_numpy() for name in period.unique()}
    is_fraud = read_columns(path, ["is_fraud"])["is_fraud"].fillna(False).to_numpy(dtype=bool)
    learn, judge = rows["learn"], rows["judge"]

    def one(feature: Feature, values: pd.Series) -> dict[str, Any]:
        codes = discretise(values, learn)
        return {
            "feature": feature.name,
            "group": feature.group,
            "kind": feature.kind,
            "coverage": float((codes[learn | judge] > 0).mean()),
            "later_auc": later_auc(codes, is_fraud, learn, judge),
            "shift_train": population_shift(codes, learn, judge),
            "shift_validation": population_shift(codes, learn | judge, rows["validation"]),
            "shift_unlabelled": population_shift(codes, learn | judge, rows["unlabelled"]),
        }

    records: list[dict[str, Any]] = []
    with ThreadPoolExecutor() as pool:
        for chunk in _chunks(features, 48):
            frame = read_columns(path, [feature.name for feature in chunk])
            records += pool.map(one, chunk, [frame[feature.name] for feature in chunk])
    return pd.DataFrame(records)


def equivalents(
    path: Path, ordered: Sequence[str], *, rows: int = 50_000, seed: int = 42
) -> dict[str, str]:
    """Return the numeric features that an earlier one replaces, and which one it is.

    Two features are equivalent if they order the transactions in the same way and are
    missing in the same ones. Ranks are compared instead of values: with counts, a few
    extreme values are enough to give a high linear correlation to different columns.
    """
    columns = ", ".join(f'"{name}"' for name in ordered)
    with duckdb.connect() as connection:
        # Chosen by hashing the identifier, so it does not depend on the number of threads.
        sample = connection.execute(
            f"SELECT {columns} FROM {quote_path(path)} WHERE partition = 'train' "
            f"ORDER BY hash(TransactionID + {seed}) LIMIT {rows}"
        ).df()
    correlation = sample.rank().corr(min_periods=min(500, rows // 10)).abs().to_numpy()
    present = sample.notna().to_numpy(dtype=np.float32)
    both = present.T @ present / len(sample)
    share = np.diag(both)
    differently_missing = share[:, None] + share[None, :] - 2 * both

    kept: list[int] = []
    replaced = {}
    for index, name in enumerate(ordered):
        similar = [
            other
            for other in kept
            if correlation[index, other] > MAX_CORRELATION
            and differently_missing[index, other] < 1 - MAX_CORRELATION
        ]
        if similar:
            replaced[name] = ordered[similar[0]]
        else:
            kept.append(index)
    return replaced


def select(measures: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Decide which features stay. Adds ``selected`` and the ``reason`` to leave one out."""
    result = measures.copy()
    reasons = pd.Series("", index=result.index)
    reasons[result["later_auc"] <= MIN_AUC] = "no ordena el periodo siguiente"
    reasons[result["shift_train"] > MAX_SHIFT] = "cambia demasiado dentro de train"
    reasons[result["coverage"] < MIN_COVERAGE] = "casi siempre ausente"

    # Of two equivalent features stays the one that is explained; among the V, the strongest.
    candidates = result[(reasons == "") & (result["kind"] == "numeric")].copy()
    candidates["opaque"] = candidates["group"] == "Vesta V"
    candidates["position"] = np.where(candidates["opaque"], -candidates["later_auc"], 0)
    ordered = candidates.sort_values(["opaque", "position"], kind="stable")["feature"].tolist()
    for name, other in equivalents(path, ordered).items():
        reasons[result["feature"] == name] = f"equivale a {other}"

    result["reason"] = reasons
    result["selected"] = reasons == ""
    return result


def as_selection(measures: pd.DataFrame) -> Selection:
    """Return the features of a table of measures, by type."""
    names = measures.groupby("kind")["feature"].apply(tuple)
    return Selection(names.get("numeric", ()), names.get("categorical", ()))


# Set whose features each one extends. "selected" must not lose against every candidate.
COMPARED_WITH = {
    "basic + own": "basic",
    "basic + provider": "basic",
    "selected": "basic + provider",
    "every candidate": "selected",
}


def feature_sets(selected: pd.DataFrame) -> dict[str, Selection]:
    """Return the sets whose contribution is compared."""
    origin = selected["group"].map(ORIGINS)
    chosen = selected["selected"]
    return {
        "basic": as_selection(selected[chosen & (origin == "basic")]),
        "basic + own": as_selection(selected[chosen & (origin != "provider")]),
        "basic + provider": as_selection(selected[chosen & (origin != "own")]),
        "selected": as_selection(selected[chosen]),
        "every candidate": as_selection(selected),
    }


def contribution(
    path: Path, sets: dict[str, Selection], *, seed: int = 42, resamples: int = 200
) -> pd.DataFrame:
    """Measure what each set of features achieves with the same algorithm.

    The algorithm is a measuring instrument with fixed settings, not a candidate model. It
    learns from the first weeks of the training partition and is judged on the last ones. The
    interval resamples whole days, because the transactions of a day are not independent.
    """
    names = list(dict.fromkeys(name for selection in sets.values() for name in selection.names))
    frame = pd.read_parquet(
        path,
        columns=["event_second", "is_fraud", *names],
        filters=[("partition", "==", "train")],
    )
    week = frame["event_second"] // (7 * SECONDS_PER_DAY)
    learn, judge = frame[week <= LEARN_WEEKS[1]], frame[week.between(*JUDGE_WEEKS)]
    target = judge["is_fraud"].to_numpy(dtype=bool)
    scores = {}
    for name, selection in sets.items():
        transformer = tree_transformer(selection)
        model = HistGradientBoostingClassifier(
            max_iter=150,
            learning_rate=0.1,
            max_leaf_nodes=31,
            min_samples_leaf=100,
            early_stopping=False,
            random_state=seed,
        )
        model.fit(transformer.fit_transform(learn), learn["is_fraud"].to_numpy(dtype=bool))
        scores[name] = model.predict_proba(transformer.transform(judge))[:, 1]

    day = (judge["event_second"] // SECONDS_PER_DAY).to_numpy()
    rows_of_day = [np.flatnonzero(day == value) for value in np.unique(day)]
    generator = np.random.default_rng(seed)
    drawn = [
        np.concatenate(
            [rows_of_day[i] for i in generator.integers(0, len(rows_of_day), len(rows_of_day))]
        )
        for _ in range(resamples)
    ]

    # The same days for every set, so that the differences between sets are paired.
    def resampled(score: NDArray[np.float64]) -> NDArray[np.float64]:
        with ThreadPoolExecutor() as pool:
            values = pool.map(
                lambda rows: average_precision_score(target[rows], score[rows]), drawn
            )
            return np.array(list(values))

    draws = {name: resampled(score) for name, score in scores.items()}
    records = []
    for name, score in scores.items():
        reference = COMPARED_WITH.get(name)
        gain = draws[name] - draws[reference] if reference else np.zeros(resamples)
        records.append(
            {
                "set": name,
                "features": len(sets[name].names),
                "pr_auc": float(average_precision_score(target, score)),
                "pr_auc_low": float(np.quantile(draws[name], 0.025)),
                "pr_auc_high": float(np.quantile(draws[name], 0.975)),
                "roc_auc": float(roc_auc_score(target, score)),
                "compared_with": reference or "",
                "gain_low": float(np.quantile(gain, 0.025)),
                "gain_high": float(np.quantile(gain, 0.975)),
            }
        )
    return pd.DataFrame(records)
