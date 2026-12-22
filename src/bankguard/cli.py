"""Command line entry point of the platform."""

import argparse
import logging
import platform
import sys
from collections.abc import Sequence

from bankguard import __version__
from bankguard.core.config import get_settings
from bankguard.core.exceptions import BankGuardError
from bankguard.core.logging import configure_logging

logger = logging.getLogger(__name__)


def check() -> None:
    """Load the configuration and print a summary that contains no secrets."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    logger.debug("Configuration loaded from %s", settings.project_root)
    summary = {
        "bankguard": __version__,
        "python": platform.python_version(),
        "environment": settings.environment,
        "project root": settings.project_root,
        "data": settings.data_dir,
        "artifacts": settings.artifacts_dir,
        "log level": settings.log_level,
        "random seed": settings.random_seed,
    }
    for name, value in summary.items():
        print(f"{name:<13} {value}")
    print("Configuration OK")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return the process exit code."""
    parser = argparse.ArgumentParser(prog="bankguard", description="BANKGUARD AI")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate the installation and its configuration")
    parser.parse_args(argv)

    try:
        check()
    except BankGuardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
