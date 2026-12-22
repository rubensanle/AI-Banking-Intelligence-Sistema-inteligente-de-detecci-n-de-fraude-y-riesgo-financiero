"""Behaviour of the logging configuration."""

import json
import logging
from collections.abc import Iterator

import pytest

from bankguard.core.logging import configure_logging


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Undo the global changes made by ``configure_logging``."""
    root, package = logging.getLogger(), logging.getLogger("bankguard")
    handlers, root_level, package_level = root.handlers[:], root.level, package.level
    yield
    root.handlers[:] = handlers
    root.setLevel(root_level)
    package.setLevel(package_level)


def test_json_records_are_parseable_and_keep_extra_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO", "json")

    logging.getLogger("bankguard.test").info(
        "importe válido: %s", 10, extra={"rows": 3, "level": "spoofed"}
    )

    captured = capsys.readouterr()
    record = json.loads(captured.err)
    assert captured.out == ""
    assert record["message"] == "importe válido: 10"
    assert record["level"] == "INFO"
    assert record["rows"] == 3
    assert record["timestamp"].endswith("+00:00")


def test_json_records_include_the_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", "json")

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logging.getLogger("bankguard.test").exception("failed")

    assert "RuntimeError: boom" in json.loads(capsys.readouterr().err)["exception"]


def test_level_applies_to_the_platform_but_not_to_third_parties(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("DEBUG", "console")

    logging.getLogger("bankguard.test").debug("ours")
    logging.getLogger("thirdparty").info("theirs")

    output = capsys.readouterr().err
    assert "ours" in output
    assert "theirs" not in output


def test_reconfiguring_does_not_duplicate_messages(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    configure_logging()

    logging.getLogger("bankguard.test").info("once")

    assert capsys.readouterr().err.count("once") == 1
