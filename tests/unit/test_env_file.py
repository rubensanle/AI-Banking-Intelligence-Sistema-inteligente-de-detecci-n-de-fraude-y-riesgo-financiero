"""Creation of the file that holds the local passwords."""

import re
from pathlib import Path

import pytest

from bankguard.core.config import load_settings
from bankguard.core.env_file import create_env_file
from bankguard.core.exceptions import ConfigurationError

TEMPLATE = """BANKGUARD_LOG_LEVEL=DEBUG
BANKGUARD_DATABASE__PASSWORD=

# reader
BANKGUARD_DATABASE__READER_PASSWORD=
"""


@pytest.fixture
def template(project: Path) -> Path:
    (project / ".env.example").write_text(TEMPLATE, encoding="utf-8")
    return project


def test_each_password_is_random_and_the_settings_can_read_it(template: Path) -> None:
    names = create_env_file(template)
    settings = load_settings(template)

    assert names == ["BANKGUARD_DATABASE__PASSWORD", "BANKGUARD_DATABASE__READER_PASSWORD"]
    assert settings.log_level == "DEBUG"
    assert "\n\n# reader\n" in (template / ".env").read_text(encoding="utf-8")
    assert settings.database.password is not None
    assert settings.database.reader_password is not None
    assert len(settings.database.password.get_secret_value()) >= 32
    assert settings.database.password != settings.database.reader_password


def test_existing_values_are_never_replaced(template: Path) -> None:
    target = template / ".env"
    target.write_text("BANKGUARD_DATABASE__PASSWORD=mine\n# comment", encoding="utf-8")

    assert create_env_file(template) == ["BANKGUARD_DATABASE__READER_PASSWORD"]
    completed = target.read_text(encoding="utf-8")
    assert completed.startswith("BANKGUARD_DATABASE__PASSWORD=mine\n# comment\n")
    assert re.search(r"^BANKGUARD_DATABASE__READER_PASSWORD=\S{32}$", completed, re.MULTILINE)

    assert create_env_file(template) == []
    assert target.read_text(encoding="utf-8") == completed


def test_the_template_is_required(project: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"\.env\.example"):
        create_env_file(project)
