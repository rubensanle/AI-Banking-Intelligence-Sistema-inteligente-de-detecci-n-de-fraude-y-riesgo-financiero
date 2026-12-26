"""Behaviour of the command line interface."""

import re
import shutil
from pathlib import Path

import pytest

from bankguard import __version__
from bankguard.cli import ACTIONS, main
from bankguard.data.catalog import Dataset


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


def test_every_command_has_an_action(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])

    offered = re.search(r"\{([^}]+)\}", capsys.readouterr().out)
    assert offered
    names = {name.strip() for name in offered[1].split(",")}
    assert names == {*ACTIONS, "init-env"}


def test_ingest_without_the_files_explains_what_is_missing(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))

    assert main(["ingest"]) == 1
    assert "train_transaction.csv" in capsys.readouterr().err


def test_eda_report_requires_the_ingestion(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))

    assert main(["eda-report"]) == 1
    assert "bankguard ingest" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "needed"),
    [("features", "bankguard ingest"), ("feature-report", "bankguard features")],
)
def test_feature_commands_say_which_step_is_missing(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    needed: str,
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))

    assert main([command]) == 1
    assert needed in capsys.readouterr().err


def test_ingest_reports_the_rows_of_each_table(
    project: Path,
    raw_files: Path,
    small_dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))
    monkeypatch.setattr("bankguard.data.catalog.IEEE_CIS", small_dataset)
    shutil.copytree(raw_files, project / "data" / "raw" / small_dataset.name)

    assert main(["ingest"]) == 0
    assert "240 rows  394 columns" in capsys.readouterr().out


def test_init_env_creates_the_passwords_without_showing_them(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))
    (project / ".env.example").write_text("BANKGUARD_DATABASE__PASSWORD=\n", encoding="utf-8")

    assert main(["init-env"]) == 0

    secret = (project / ".env").read_text(encoding="utf-8").split("=", 1)[1].strip()
    output = capsys.readouterr().out
    assert "BANKGUARD_DATABASE__PASSWORD" in output
    assert secret not in output


@pytest.mark.parametrize("command", ["load", "transform", "warehouse-report"])
def test_warehouse_commands_require_a_password(
    project: Path,
    ingested_template: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    monkeypatch.setenv("BANKGUARD_PROJECT_ROOT", str(project))
    shutil.copytree(ingested_template / "out", project / "data" / "interim" / "ieee-cis")

    assert main([command]) == 1
    assert "bankguard init-env" in capsys.readouterr().err
