"""Simulated cost of a set of alerts.

The dataset provides amounts and labels, not costs. Everything else is an assumption, kept
in ``configs/economics.yaml``: the results compare policies, they are not real savings.
"""

from pathlib import Path
from typing import Self

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from bankguard.core.exceptions import ConfigurationError
from bankguard.models.metrics import Labels, Scores, daily_alerts

ECONOMICS_FILE = Path("configs") / "economics.yaml"
BASE = "base"


class Economics(BaseModel):
    """Assumptions of a business scenario, in USD."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    review_cost: float = Field(ge=0)
    false_alarm_cost: float = Field(ge=0)
    fraud_fee: float = Field(ge=0)
    recovered_share: float = Field(ge=0, le=1)

    @classmethod
    def read(cls, project_root: Path) -> dict[str, Self]:
        """Read every scenario of the versioned file.

        Raises:
            ConfigurationError: If the file is not valid or lacks the base scenario.
        """
        path = project_root / ECONOMICS_FILE
        try:
            content = yaml.safe_load(path.read_text(encoding="utf-8"))
            scenarios = {name: cls(**values) for name, values in content.items()}
        except (OSError, yaml.YAMLError, ValueError, TypeError, AttributeError) as exc:
            raise ConfigurationError(f"Invalid scenarios in {path}: {exc}") from exc
        if BASE not in scenarios:
            raise ConfigurationError(f"{path} lacks the scenario '{BASE}'")
        return scenarios

    def cost(self, is_fraud: Labels, amount: Scores, alert: Labels) -> dict[str, float]:
        """Return the simulated cost of the alerts and of the frauds without one."""
        loss = np.where(is_fraud, amount + self.fraud_fee, 0.0)
        parts = {
            "review": float(self.review_cost * alert.sum()),
            "false_alarms": float(self.false_alarm_cost * (alert & ~is_fraud).sum()),
            "missed_fraud": float(loss[~alert].sum()),
            "unrecovered": float((1 - self.recovered_share) * loss[alert].sum()),
        }
        # What the frauds would cost if nobody reviewed anything.
        return parts | {"total": sum(parts.values()), "without_review": float(loss.sum())}

    def expected_benefit(self, probability: Scores, amount: Scores) -> Scores:
        """Return what reviewing each transaction is expected to avoid, minus its cost."""
        avoided = probability * self.recovered_share * (amount + self.fraud_fee)
        benefit: Scores = avoided - self.review_cost - (1 - probability) * self.false_alarm_cost
        return benefit

    def worthwhile_alerts(
        self,
        day: NDArray[np.int64],
        probability: Scores,
        amount: Scores,
        capacity: int | None = None,
    ) -> Labels:
        """Mark what is worth reviewing, from more to less benefit if the capacity is limited."""
        benefit = self.expected_benefit(probability, amount)
        alert: Labels = benefit > 0
        return alert if capacity is None else alert & daily_alerts(day, benefit, capacity)

    def cheapest_threshold(self, is_fraud: Labels, amount: Scores, score: Scores) -> float:
        """Return the threshold with the lowest cost. Apply it to other data, never the same."""
        order = np.argsort(-score, kind="stable")
        fraud, ranked = is_fraud[order], score[order]
        avoided = np.where(fraud, self.recovered_share * (amount[order] + self.fraud_fee), 0.0)
        benefit = np.cumsum(avoided - self.review_cost - np.where(fraud, 0, self.false_alarm_cost))
        # Transactions with the same score fall on the same side of any threshold.
        last_of_tie = np.append(ranked[1:] != ranked[:-1], True)
        benefit = np.where(last_of_tie, benefit, -np.inf)
        best = int(np.argmax(benefit))
        return float(ranked[best]) if benefit[best] > 0 else float(np.nextafter(ranked[0], np.inf))
