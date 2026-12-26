"""Levels of alarm, and the limits that separate them."""

from enum import StrEnum
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from bankguard.core.exceptions import ConfigurationError

LIMITS_FILE = Path("configs") / "monitoring.yaml"


class Level(StrEnum):
    """What a signal says. ``unknown`` is not good news: there is no evidence."""

    UNKNOWN = "unknown"
    NORMAL = "normal"
    WARNING = "warning"
    STOP = "stop"


_SEVERITY = (Level.UNKNOWN, Level.NORMAL, Level.WARNING, Level.STOP)


def worst(*levels: Level) -> Level:
    """Return the most serious level. The unknown ones do not hide the others."""
    return max(levels, key=_SEVERITY.index, default=Level.UNKNOWN)


class Limits(BaseModel):
    """Limits of every signal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    psi_warning: float = Field(gt=0)
    psi_stop: float = Field(gt=0)
    important_features: int = Field(ge=1)
    usually_missing: float = Field(ge=0, lt=1)
    missing_jump: float = Field(gt=0, le=1)
    history_days: int = Field(ge=1)
    precision_warning: float = Field(gt=0, le=1)
    precision_stop: float = Field(gt=0, le=1)
    calibration_warning: float = Field(gt=0)
    calibration_stop: float = Field(gt=0)
    minimum_labelled: float = Field(gt=0, le=1)
    minimum_frauds: int = Field(ge=1)
    block_weeks: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        for name in ("psi", "precision", "calibration"):
            if getattr(self, f"{name}_warning") >= getattr(self, f"{name}_stop"):
                raise ValueError(f"{name}_warning must be lower than {name}_stop")
        return self

    @classmethod
    def read(cls, project_root: Path) -> Self:
        """Read the versioned limits.

        Raises:
            ConfigurationError: If the file is missing or not valid.
        """
        path = project_root / LIMITS_FILE
        try:
            return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (OSError, yaml.YAMLError, ValueError) as exc:
            raise ConfigurationError(f"Invalid limits in {path}: {exc}") from exc


def level(value: float, warning: float, stop: float) -> Level:
    """Compare a value that is worse the higher it is."""
    if value >= stop:
        return Level.STOP
    return Level.WARNING if value >= warning else Level.NORMAL
