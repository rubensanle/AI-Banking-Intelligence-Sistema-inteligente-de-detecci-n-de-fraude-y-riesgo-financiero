"""Command line entry point of the platform."""

import argparse
import logging
import platform
import sys
from collections.abc import Sequence

from bankguard import __version__
from bankguard.core.config import Settings, get_settings
from bankguard.core.exceptions import BankGuardError
from bankguard.core.logging import configure_logging

logger = logging.getLogger(__name__)


def check(settings: Settings) -> None:
    """Print a summary of the configuration that contains no secrets."""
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


def ingest_data(settings: Settings, *, force: bool) -> None:
    """Convert the original IEEE-CIS files into validated Parquet."""
    # Imported here so that `check` works without the data dependencies.
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.data.ingest import ingest

    manifest = ingest(
        IEEE_CIS,
        settings.raw_dir / IEEE_CIS.name,
        settings.interim_dir / IEEE_CIS.name,
        force=force,
    )
    for name, table in manifest["tables"].items():
        print(f"{name:<18} {table['rows']:>8,} rows  {table['columns']:>3} columns")


def eda_report(settings: Settings) -> None:
    """Regenerate the figures, findings and reports of the exploratory analysis."""
    from bankguard.eda.report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return the process exit code."""
    parser = argparse.ArgumentParser(prog="bankguard", description="BANKGUARD AI")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate the installation and its configuration")
    ingest_parser = commands.add_parser("ingest", help="convert the original CSV files to Parquet")
    ingest_parser.add_argument("--force", action="store_true", help="rebuild unchanged data")
    commands.add_parser("eda-report", help="regenerate the exploratory analysis")
    arguments = parser.parse_args(argv)

    try:
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        logger.debug("Configuration loaded from %s", settings.project_root)
        if arguments.command == "check":
            check(settings)
        elif arguments.command == "ingest":
            ingest_data(settings, force=arguments.force)
        else:
            eda_report(settings)
    except BankGuardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
