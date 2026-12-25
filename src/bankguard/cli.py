"""Command line entry point of the platform."""

import argparse
import logging
import platform
import sys
from collections.abc import Sequence

from bankguard import __version__
from bankguard.core.config import Settings, find_project_root, get_settings
from bankguard.core.env_file import create_env_file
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


def build_features(settings: Settings, *, force: bool) -> None:
    """Calculate the features of every transaction."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.features.build import build_features as build

    manifest = build(
        IEEE_CIS,
        settings.interim_dir / IEEE_CIS.name,
        settings.processed_dir / IEEE_CIS.name,
        force=force,
    )
    print(f"{manifest['features']} candidate features")
    for name, part in manifest["partitions"].items():
        days = f"days {part['first_day']}-{part['last_day']}"
        print(f"{name:<11} {part['rows']:>8,} rows  {days}")


def feature_report(settings: Settings) -> None:
    """Measure and select the features, and regenerate their dictionary and report."""
    from bankguard.eda.feature_report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def train_baselines(settings: Settings, *, force: bool) -> None:
    """Train the reference models and keep their predictions."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.models.baselines import train

    manifest = train(
        settings.processed_dir / IEEE_CIS.name,
        settings.project_root,
        settings.artifacts_dir / "baselines",
        seed=settings.random_seed,
        force=force,
    )
    for run in manifest["runs"]:
        print(f"{run['experiment']:<28} {run['fold']:<11} {run['seconds']:>6} s")


def baseline_report(settings: Settings) -> None:
    """Evaluate the reference models and regenerate their report and figures."""
    from bankguard.eda.baseline_report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def init_env() -> None:
    """Create ``.env``, or complete it with the passwords it lacks."""
    names = create_env_file(find_project_root())
    print("\n".join(["Passwords generated in .env:", *names]) if names else ".env is complete")


def load_warehouse(settings: Settings, *, force: bool) -> None:
    """Load the validated Parquet files into PostgreSQL."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.warehouse.load import load

    result = load(
        IEEE_CIS,
        settings.interim_dir / IEEE_CIS.name,
        settings.project_root / "sql" / "schema",
        settings.database,
        force=force,
    )
    print(f"raw.transactions {result.transactions:>10,} rows")
    print(f"raw.identities   {result.identities:>10,} rows")
    print("Loaded and reconciled" if result.written else "Already up to date")


def transform_warehouse(settings: Settings, arguments: Sequence[str]) -> None:
    """Build and test the analytical models with dbt."""
    from bankguard.warehouse.transform import run_dbt

    run_dbt(
        settings.project_root / "warehouse",
        settings.artifacts_dir / "dbt",
        settings.database,
        arguments or ("build",),
    )


def warehouse_report(settings: Settings) -> None:
    """Run the documented queries and regenerate their report and the table dictionary."""
    from bankguard.warehouse.report import build_report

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
    features_parser = commands.add_parser("features", help="calculate the features of the models")
    features_parser.add_argument("--force", action="store_true", help="rebuild unchanged data")
    commands.add_parser("feature-report", help="measure, select and document the features")
    train_parser = commands.add_parser("train-baselines", help="train the reference models")
    train_parser.add_argument("--force", action="store_true", help="train again without changes")
    commands.add_parser("baseline-report", help="evaluate and document the reference models")
    commands.add_parser("init-env", help="create .env with random passwords")
    load_parser = commands.add_parser("load", help="load the Parquet files into PostgreSQL")
    load_parser.add_argument("--force", action="store_true", help="reload unchanged data")
    transform_parser = commands.add_parser("transform", help="build and test the dbt models")
    transform_parser.add_argument(
        "dbt_arguments", nargs=argparse.REMAINDER, help="dbt command and options (default: build)"
    )
    commands.add_parser("warehouse-report", help="run the documented queries")
    arguments = parser.parse_args(argv)

    try:
        if arguments.command == "init-env":
            init_env()  # Before reading the settings: it creates one of their files.
            return 0
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        logger.debug("Configuration loaded from %s", settings.project_root)
        if arguments.command == "check":
            check(settings)
        elif arguments.command == "ingest":
            ingest_data(settings, force=arguments.force)
        elif arguments.command == "eda-report":
            eda_report(settings)
        elif arguments.command == "features":
            build_features(settings, force=arguments.force)
        elif arguments.command == "feature-report":
            feature_report(settings)
        elif arguments.command == "train-baselines":
            train_baselines(settings, force=arguments.force)
        elif arguments.command == "baseline-report":
            baseline_report(settings)
        elif arguments.command == "load":
            load_warehouse(settings, force=arguments.force)
        elif arguments.command == "transform":
            transform_warehouse(settings, arguments.dbt_arguments)
        else:
            warehouse_report(settings)
    except BankGuardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
