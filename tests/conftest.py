"""Fixtures shared by the whole test suite."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from bankguard.core.config import get_settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep the developer's own variables and cached settings out of the tests."""
    for name in os.environ:
        if name.upper().startswith("BANKGUARD_"):
            monkeypatch.delenv(name)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def repository_root() -> Path:
    """Return the root of the real repository."""
    return REPOSITORY_ROOT


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a minimal project with an empty configuration file."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "base.yaml").touch()
    return tmp_path
