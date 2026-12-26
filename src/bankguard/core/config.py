"""Typed, centralised and immutable application configuration.

Values are resolved with this precedence, highest first:

1. Environment variables prefixed with ``BANKGUARD_``.
2. The ``.env`` file in the project root (local secrets, never versioned).
3. ``configs/base.yaml`` (versioned, non-secret values).
4. Defaults declared in ``Settings``.
"""

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    SettingsError,
    YamlConfigSettingsSource,
)

from bankguard.core.exceptions import ConfigurationError

PROJECT_ROOT_VARIABLE = "BANKGUARD_PROJECT_ROOT"
CONFIG_FILE = Path("configs") / "base.yaml"


class Environment(StrEnum):
    """Execution environments supported by the platform."""

    LOCAL = "local"
    TEST = "test"
    PRODUCTION = "production"


class DatabaseSettings(BaseModel):
    """Connection to PostgreSQL. Passwords come from the environment or ``.env``."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    host: str = "127.0.0.1"
    port: int = Field(default=5433, ge=1, le=65535)
    name: str = "bankguard"
    user: str = "bankguard_etl"
    password: SecretStr | None = None
    reader_user: str = "bankguard_reader"
    reader_password: SecretStr | None = None
    # Only the container needs it. Declared because .env rejects unknown names.
    admin_password: SecretStr | None = None


class AssistantSettings(BaseModel):
    """Language model of the assistant."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    # Optional: without it, the library of Anthropic looks for its own credentials.
    api_key: SecretStr | None = None
    model: str = "claude-opus-5-6"
    effort: Literal["low", "medium", "high"] = "medium"
    max_tokens: int = Field(default=16_000, ge=1_000, le=64_000)


class ApiSettings(BaseModel):
    """Address and limits of the API."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    # Required to listen beyond this computer.
    token: SecretStr | None = Field(default=None, min_length=20)
    questions_per_minute: int = Field(default=10, ge=1)


class Settings(BaseSettings):
    """Validated application settings.

    Build instances with ``load_settings``: it binds the configuration files of
    the project and converts validation problems into ``ConfigurationError``.
    """

    model_config = SettingsConfigDict(
        env_prefix="BANKGUARD_",
        env_nested_delimiter="__",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # An unfilled line of the template means "not set".
        yaml_file_encoding="utf-8",
        extra="forbid",  # A misspelt key must fail instead of being ignored.
        frozen=True,
        hide_input_in_errors=True,  # Rejected values may be secrets.
    )

    project_root: Path
    environment: Environment = Environment.LOCAL
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["console", "json"] = "console"
    random_seed: int = Field(default=42, ge=0, le=2**32 - 1)
    data_dir: Path = Path("data")
    artifacts_dir: Path = Path("artifacts")
    database: DatabaseSettings = DatabaseSettings()
    assistant: AssistantSettings = AssistantSettings()
    api: ApiSettings = ApiSettings()

    @model_validator(mode="after")
    def _anchor_relative_paths(self) -> Self:
        """Resolve relative directories against the root, not the working directory."""
        for name in ("data_dir", "artifacts_dir"):
            # Joining with an absolute path returns the absolute path unchanged.
            # The model is frozen, so the assignment has to bypass __setattr__.
            object.__setattr__(self, name, self.project_root / getattr(self, name))
        return self

    @property
    def raw_dir(self) -> Path:
        """Original files, exactly as downloaded."""
        return self.data_dir / "raw"

    @property
    def interim_dir(self) -> Path:
        """Typed and validated Parquet files."""
        return self.data_dir / "interim"

    @property
    def processed_dir(self) -> Path:
        """Tables ready for training."""
        return self.data_dir / "processed"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Declare the configuration sources, highest precedence first."""
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
        )


def find_project_root() -> Path:
    """Locate the directory that contains the project configuration.

    ``BANKGUARD_PROJECT_ROOT`` wins, which is what a container needs because the
    package is installed away from the repository. Otherwise the root is searched
    upwards from the working directory and then from this file.

    Raises:
        ConfigurationError: If no candidate contains ``configs/base.yaml``.
    """
    if override := os.environ.get(PROJECT_ROOT_VARIABLE):
        candidates = [Path(override)]
    else:
        cwd = Path.cwd()
        candidates = [cwd, *cwd.parents, *Path(__file__).resolve().parents]

    for candidate in candidates:
        if (candidate / CONFIG_FILE).is_file():
            return candidate.resolve()
    raise ConfigurationError(
        f"{CONFIG_FILE.as_posix()} not found. Run from the repository or set "
        f"{PROJECT_ROOT_VARIABLE} to its path."
    )


def load_settings(project_root: Path | None = None) -> Settings:
    """Read and validate the configuration of a project directory.

    Args:
        project_root: Directory holding ``configs/base.yaml``. Located
            automatically when omitted.

    Returns:
        Immutable settings with absolute paths.

    Raises:
        ConfigurationError: If a file is missing or unreadable, or a value is
            invalid. Messages name the offending setting but never its value.
    """
    root = project_root.resolve() if project_root else find_project_root()
    config_file = root / CONFIG_FILE
    if not config_file.is_file():
        # pydantic-settings silently skips missing YAML files.
        raise ConfigurationError(f"Configuration file not found: {config_file}")

    class ProjectSettings(Settings):
        model_config = SettingsConfigDict(yaml_file=config_file, env_file=root / ".env")

    try:
        return ProjectSettings(project_root=root)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'settings'}: {error['msg']}"
            for error in exc.errors(include_input=False, include_url=False)
        )
        raise ConfigurationError(f"Invalid configuration: {problems}") from exc
    except (yaml.YAMLError, SettingsError, TypeError, ValueError) as exc:
        raise ConfigurationError(f"Cannot parse the configuration of {root}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the settings of the running process, reading the files only once."""
    return load_settings()
