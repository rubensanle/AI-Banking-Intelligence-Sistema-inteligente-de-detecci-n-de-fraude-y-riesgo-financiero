"""Turn scores into probabilities, and measure how far they are from being so."""

from dataclasses import dataclass
from typing import Any, Self

import numpy as np
from numpy.typing import NDArray
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from bankguard.models.metrics import Labels, Scores

METHODS = ("none", "sigmoid", "isotonic")
BINS = 10
_EDGE = 1e-6  # Keeps the logarithms finite.


def _logit(score: Scores) -> NDArray[np.float64]:
    clipped = np.clip(score, _EDGE, 1 - _EDGE)
    logit: NDArray[np.float64] = np.log(clipped / (1 - clipped))
    return logit.reshape(-1, 1)


@dataclass(frozen=True)
class Calibrator:
    """A correction learnt with the predictions of a period and applied to later ones."""

    method: str
    fitted: Any = None

    @classmethod
    def fit(cls, method: str, is_fraud: Labels, score: Scores) -> Self:
        """Learn the correction. The model must not have learnt from these transactions."""
        if method == "none":
            return cls(method)
        if method == "sigmoid":  # Two numbers: it cannot follow the noise.
            return cls(method, LogisticRegression(alpha=0).fit(_logit(score), is_fraud))
        if method == "isotonic":  # Any increasing function: more flexible, needs more data.
            isotonic = IsotonicRegression(y_min=_EDGE, y_max=1 - _EDGE, out_of_bounds="clip")
            return cls(method, isotonic.fit(score, is_fraud))
        raise ValueError(f"Unknown method: {method}")

    def apply(self, score: Scores) -> Scores:
        """Return the corrected probabilities."""
        if self.method == "none":
            return score
        if self.method == "sigmoid":
            probability: Scores = self.fitted.predict_proba(_logit(score))[:, 1]
            return probability
        corrected: Scores = self.fitted.predict(score)
        return corrected


def reliability(is_fraud: Labels, probability: Scores, bins: int = BINS) -> list[dict[str, float]]:
    """Compare the predicted probability with the real rate, in groups of increasing risk.

    Fraud is rare and most probabilities are tiny, so groups of the same size would hide the
    risky ones. Each group holds the same share of the *predicted* fraud instead.
    """
    order = np.argsort(probability, kind="stable")
    accumulated = np.cumsum(probability[order])
    group = np.minimum((accumulated / accumulated[-1] * bins).astype(int), bins - 1)
    return [
        {
            "transactions": int(chosen.sum()),
            "predicted": float(probability[order][chosen].mean()),
            "observed": float(is_fraud[order][chosen].mean()),
        }
        for value in range(bins)
        if (chosen := group == value).any()
    ]


def quality(is_fraud: Labels, probability: Scores) -> dict[str, float]:
    """Measure the probabilities. In every metric except the means, lower is better."""
    groups = reliability(is_fraud, probability)
    return {
        "brier": float(brier_score_loss(is_fraud, probability)),
        "log_loss": float(log_loss(is_fraud, np.clip(probability, _EDGE, 1 - _EDGE))),
        # Mean distance between predicted and real rate, weighted by transactions.
        "calibration_error": float(
            sum(g["transactions"] * abs(g["predicted"] - g["observed"]) for g in groups)
            / len(is_fraud)
        ),
        "mean_predicted": float(probability.mean()),
        "mean_observed": float(is_fraud.mean()),
    }
