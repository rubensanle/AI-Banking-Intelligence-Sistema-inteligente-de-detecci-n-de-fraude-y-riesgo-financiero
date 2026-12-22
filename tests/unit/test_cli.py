"""Behaviour of the command line interface."""

from pathlib import Path

import pytest

from bankguard import __version__
from bankguard.cli import main


def test_check_succeeds_on_the_real_repository(
    repository_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(repository_root))

    assert main(["check"]) == 0

    output = capsys.readouterr().out
    assert __version__ in output
    assert "Configuration OK" in output


def test_expected_failures_return_an_exit_code_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(tmp_path))

    assert main(["check"]) == 1
    assert capsys.readouterr().err.startswith("error: ")


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit) as caught:
        main([])

    assert caught.value.code == 2
