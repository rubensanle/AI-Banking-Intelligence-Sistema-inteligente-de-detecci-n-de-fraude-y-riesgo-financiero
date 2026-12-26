"""Changes in what enters the model and in what comes out. None of them needs labels.

A change does not mean that the model is worse: it means that the conditions in which it was
tested may no longer hold.
"""

from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from bankguard.models.metrics import PSI_GROUPS, Scores, psi, stability
from bankguard.monitoring.limits import Level, Limits, level, worst

PRODUCT = "product"


def _groups(
    reference: pd.Series, current: pd.Series, groups: int
) -> tuple[NDArray[np.intp], NDArray[np.intp]]:
    """Give a group to each value: tenths of the reference, or categories, and the missing ones."""
    if not pd.api.types.is_numeric_dtype(reference):
        both = pd.concat([values.astype(object) for values in (reference, current)])
        codes = pd.factorize(both, use_na_sentinel=False)[0]
        return codes[: len(reference)], codes[len(reference) :]
    before, after = (values.to_numpy(dtype=np.float64) for values in (reference, current))
    known = before[~np.isnan(before)]
    cuts = np.linspace(0, 1, groups + 1)[1:-1]
    limits = np.unique(np.quantile(known, cuts)) if len(known) else np.zeros(1)
    first, second = (
        np.where(np.isnan(values), len(limits) + 1, np.searchsorted(limits, values))
        for values in (before, after)
    )
    return first, second


def feature_psi(
    reference: pd.Series,
    current: pd.Series,
    weights: Scores | None = None,
    groups: int = PSI_GROUPS,
) -> float:
    """Measure how much a feature has moved, counting the missing values as one more group.

    Args:
        reference: Values of the period to compare with.
        current: Values of the period that is evaluated.
        weights: Weight of each row of the reference. By default all count the same.
        groups: Groups of a numeric feature.
    """
    before, after = _groups(reference, current, groups)
    size = int(max(before.max(), after.max())) + 1
    return stability(
        np.bincount(before, weights, minlength=size), np.bincount(after, minlength=size)
    )


def shares(values: pd.Series) -> dict[str, float]:
    """Return the share of each category, in alphabetical order."""
    counts = values.astype(object).value_counts(normalize=True).sort_index()
    return {str(name): float(value) for name, value in counts.items()}


def same_mix(reference: pd.Series, current: pd.Series) -> Scores:
    """Return the weights that give the reference the shares of each category of ``current``."""
    before, after = (values.value_counts(normalize=True) for values in (reference, current))
    weights = reference.astype(object).map((after / before).to_dict()).fillna(0)
    return np.asarray(weights, dtype=np.float64)


def data_drift(
    reference: pd.DataFrame, current: pd.DataFrame, important: list[str], limits: Limits
) -> dict[str, Any]:
    """Compare every feature with the reference period. ``important`` goes from more to less.

    The level is a warning at most: that the inputs change is a reason to look, but not to stop
    a model whose predictions may be the same as always.

    Selling other products changes almost every feature. The same comparison is repeated as if
    the products had been sold in the current proportions: what is left has another cause.
    """
    moved = pd.Series(
        {name: feature_psi(reference[name], current[name]) for name in reference.columns}
    ).sort_values(ascending=False, kind="stable")
    weights = same_mix(reference[PRODUCT], current[PRODUCT])
    unexplained = pd.Series(
        {name: feature_psi(reference[name], current[name], weights) for name in moved.index}
    )
    watched = [name for name in important if name in moved.index]
    return {
        "level": Level.WARNING if moved[watched].max() >= limits.psi_warning else Level.NORMAL,
        "features": len(moved),
        "over_warning": int((moved >= limits.psi_warning).sum()),
        "over_stop": int((moved >= limits.psi_stop).sum()),
        "over_stop_same_mix": int((unexplained >= limits.psi_stop).sum()),
        "important_over_warning": [n for n in watched if moved[n] >= limits.psi_warning],
        "products": shares(current[PRODUCT]),
        "psi": {str(name): float(value) for name, value in moved.items()},
        "psi_same_mix": {str(name): float(value) for name, value in unexplained.items()},
        "missing": {
            str(name): [float(frame[name].isna().mean()) for frame in (reference, current)]
            for name in moved.index
        },
    }


def missing_incidents(
    share: pd.DataFrame, important: list[str], limits: Limits
) -> list[dict[str, Any]]:
    """Find the days on which columns that are always complete arrive empty.

    A mean of several weeks would hide them. Each day is compared with the median of the
    days before it, so a single bad day does not change what is considered usual.

    Args:
        share: Share of missing values of each feature (columns) in each day (index, in order).
        important: Features with most weight, from more to less.
        limits: Limits of the signals.
    """
    usual = share.rolling(limits.history_days, min_periods=min(7, limits.history_days)).median()
    usual = usual.shift(1)
    sudden = (usual < limits.usually_missing) & (share - usual >= limits.missing_jump)
    found = []
    for moment in sudden.index[sudden.any(axis=1)]:
        columns = share.columns[sudden.loc[moment]].tolist()
        serious = [name for name in important if name in columns]
        found.append(
            {
                "day": int(moment),
                "columns": columns,
                "important": serious,
                "share": float(share.loc[moment, columns].max()),
                "level": Level.STOP if len(serious) > 1 else Level.WARNING,
            }
        )
    return found


def prediction_drift(
    reference: Scores, current: Scores, week: NDArray[np.int64], limits: Limits
) -> dict[str, Any]:
    """Compare the probabilities with those of the reference period, in total and by week."""
    total = psi(reference, current)
    return {
        "level": level(total, limits.psi_warning, limits.psi_stop),
        "psi": total,
        "mean": float(current.mean()),
        "reference_mean": float(reference.mean()),
        "weeks": [
            {
                "week": int(value),
                "transactions": int((week == value).sum()),
                "psi": psi(reference, current[week == value]),
                "mean": float(current[week == value].mean()),
            }
            for value in np.unique(week)
        ],
    }


def overall(drift: dict[str, Any], incidents: list[dict[str, Any]]) -> Level:
    """Join the level of the features with the days in which columns were missing.

    A bad day is serious for its own transactions, but it does not disqualify several weeks.
    """
    return worst(drift["level"], Level.WARNING if incidents else Level.NORMAL)
