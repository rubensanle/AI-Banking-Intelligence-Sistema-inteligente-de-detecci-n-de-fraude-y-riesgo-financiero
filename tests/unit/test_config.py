"""Behaviour of the configuration layer."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from bankguard.core.config import Environment, find_project_root, get_settings, load_settings
from bankguard.core.exceptions import ConfigurationError


def write_yaml(project: Path, content: str) -> None:
    (project / "configs" / "base.yaml").write_text(content, encoding="utf-8")


def write_env(project: Path, content: str) -> None:
    (project / ".env").write_text(content, encoding="utf-8")


def test_defaults_apply_when_no_source_defines_a_value(project: Path) -> None:
    settings = load_settings(project)

    assert settings.environment is Environment.LOCAL
    assert settings.random_seed == 42


def test_each_source_overrides_the_one_below(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_yaml(project, "random_seed: 1")
    assert load_settings(project).random_seed == 1

    write_env(project, "BANKGUARD_RANDOM_SEED=2")
    assert load_settings(project).random_seed == 2

    monkeypatch.setenv("BANKGUARD_RANDOM_SEED", "3")
    assert load_settings(project).random_seed == 3


def test_relative_paths_are_anchored_to_the_project_root(
    project: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))

    assert load_settings(project).data_dir == project.resolve() / "data"


def test_absolute_paths_are_respected(
    project: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    external = tmp_path_factory.mktemp("datasets")
    monkeypatch.setenv("BANKGUARD_DATA_DIR", str(external))

    assert load_settings(project).data_dir == external


def test_settings_are_immutable(project: Path) -> None:
    settings = load_settings(project)

    with pytest.raises(ValidationError):
        settings.random_seed = 7  # type: ignore[misc]


@pytest.mark.parametrize("line", ["BANKGUARD_LOG_LEVEL=s3cret", "BANKGUARD_LOG_LEVLE=s3cret"])
def test_invalid_or_misspelt_settings_fail_without_revealing_the_value(
    project: Path, line: str
) -> None:
    write_env(project, line)

    with pytest.raises(ConfigurationError) as caught:
        load_settings(project)

    assert "log_lev" in str(caught.value)
    assert "s3cret" not in str(caught.value)
    assert "s3cret" not in str(caught.value.__cause__)


@pytest.mark.parametrize("content", ["log_level: [unclosed", "- a\n- list"])
def test_malformed_yaml_is_reported_as_a_configuration_error(project: Path, content: str) -> None:
    write_yaml(project, content)

    with pytest.raises(ConfigurationError):
        load_settings(project)


def test_missing_configuration_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found"):
        load_settings(tmp_path)


def test_project_root_is_found_from_a_subdirectory(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nested = project / "notebooks" / "eda"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)

    assert find_project_root() == project.resolve()


def test_project_root_variable_has_no_silent_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(tmp_path))

    with pytest.raises(ConfigurationError, match="BANKGUARD_PROJECT_ROOT"):
        find_project_root()


def test_get_settings_reads_the_files_once(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))

    assert get_settings() is get_settings()
