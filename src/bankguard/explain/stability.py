"""Whether the explanations hold when the model is trained again."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from bankguard.explain.contributions import Contributions
from bankguard.models.candidates import fit
from bankguard.models.final import TEST, Choice, FraudModel, load_labelled
from bankguard.models.tuning import read_parameters
from bankguard.models.validation import FOLDS

TOP_FEATURES = 20
TOP_REASONS = 5
TOP_GROUPS = 3
VARIANTS = ("seed", "earlier")


def retrained(
    model: FraudModel, sha256: str, features: Path, project_root: Path, directory: Path, seed: int
) -> dict[str, FraudModel]:
    """Return the same model trained with another seed, and with four fewer weeks.

    They are kept until the final model changes.
    """
    path = directory / f"variants-{sha256[:16]}.joblib"
    if path.is_file():
        saved: dict[str, FraudModel] = joblib.load(path)
        return saved
    choice = Choice.read(project_root)
    parameters = read_parameters(project_root)[choice.model]
    sample = load_labelled(features, model.selection)
    settings = {
        "seed": (replace(choice.candidate, seed_shift=1), TEST),
        "earlier": (choice.candidate, FOLDS[-1]),
    }
    variants = {
        name: replace(model, pipeline=fit(candidate, sample, fold, parameters, seed))
        for name, (candidate, fold) in settings.items()
    }
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob("variants-*.joblib"):
        old.unlink()
    joblib.dump(variants, path, compress=3)
    return variants


def _shared(first: np.ndarray, second: np.ndarray, count: int) -> float:
    """Return the mean share of columns that both have among their ``count`` largest."""
    count = min(count, first.shape[1])
    tops = [np.argsort(-np.abs(values), axis=1, kind="stable")[:, :count]
            for values in (first, second)]  # fmt: skip
    return float(np.mean([len(set(a) & set(b)) / count for a, b in zip(*tops, strict=True)]))


def compare(reference: Contributions, other: Contributions) -> dict[str, float]:
    """Compare the explanations that two models give to the same transactions."""
    first, second = reference.importance(), other.importance()
    return {
        "importance_correlation": float(first.corr(second[first.index], method="spearman")),
        "shared_top_features": len(
            set(first.index[:TOP_FEATURES]) & set(second.index[:TOP_FEATURES])
        )
        / TOP_FEATURES,
        "shared_reasons": _shared(reference.values, other.values, TOP_REASONS),
        "shared_groups": _shared(
            reference.by_group().to_numpy(), other.by_group().to_numpy(), TOP_GROUPS
        ),
        "same_main_group": _shared(reference.by_group().to_numpy(), other.by_group().to_numpy(), 1),
        "median_probability_change": float(
            np.median(np.abs(reference.probability - other.probability))
        ),
    }


def over_time(contributions: Contributions, week: pd.Series) -> dict[str, Any]:
    """Compare the importance of the features in each week with that of the whole period."""
    whole = contributions.importance()
    result = {}
    for value in sorted(week.unique()):
        part = Contributions(
            contributions.values[(week == value).to_numpy()], contributions.base,
            contributions.names,
        ).importance()  # fmt: skip
        result[str(value)] = float(whole.corr(part[whole.index], method="spearman"))
    return result
