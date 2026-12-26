"""Command line entry point of the platform."""

import argparse
import json
import logging
import os
import platform
import subprocess
import sys
from collections.abc import Callable, Sequence

from bankguard import __version__
from bankguard.core.config import Settings, find_project_root, get_settings
from bankguard.core.env_file import create_env_file
from bankguard.core.exceptions import BankGuardError, DataError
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


def benchmark(settings: Settings) -> None:
    """Repeat the comparison of the reference models with independent data."""
    from bankguard.eda.benchmark_report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def tune_models(settings: Settings, *, trials: int | None) -> None:
    """Search the settings of the boosted trees and register every trial."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.models import tracking, tuning

    for model in tuning.SPACES:
        found = tuning.tune(
            model,
            settings.processed_dir / IEEE_CIS.name,
            settings.project_root,
            settings.artifacts_dir / "tuning",
            seed=settings.random_seed,
            trials=trials or tuning.TRIALS,
        )
        tracking.log_search(settings.artifacts_dir / "mlflow", found)
        print(f"{model:<11} {found['result']['pr_auc']:.4f}  {found['parameters']}")


def train_candidates(settings: Settings, *, force: bool) -> None:
    """Train the optimised models and their training strategies."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.models.candidates import train

    manifest = train(
        settings.processed_dir / IEEE_CIS.name,
        settings.project_root,
        settings.artifacts_dir / "candidates",
        seed=settings.random_seed,
        force=force,
    )
    for run in manifest["runs"]:
        print(f"{run['name']:<24} {run['fold']:<11} {run['seconds']:>6} s")


def selection_report(settings: Settings) -> None:
    """Document the evidence to choose the final model and register the candidates."""
    from bankguard.eda.selection_report import build_report, measured_candidates
    from bankguard.models.tracking import log_candidates

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))
    log_candidates(settings.artifacts_dir / "mlflow", *measured_candidates(settings))


def train_final(settings: Settings) -> None:
    """Train the chosen model, test it with the reserved period and document the result."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.eda.final_report import build_report, measured_final
    from bankguard.models.final import train
    from bankguard.models.tracking import log_final

    train(
        settings.processed_dir / IEEE_CIS.name,
        settings.artifacts_dir / "candidates",
        settings.project_root,
        settings.artifacts_dir / "final",
        seed=settings.random_seed,
    )
    for path in build_report(settings):
        print(path.relative_to(settings.project_root))
    log_final(settings.artifacts_dir / "mlflow", *measured_final(settings))


def explain_report(settings: Settings) -> None:
    """Explain the final model and regenerate its Model Card."""
    from bankguard.eda.explain_report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def register_model(settings: Settings) -> None:
    """Add the final model to the registry of versions."""
    from bankguard.models.registry import register

    findings = settings.project_root / "docs" / "reports" / "final_findings.json"
    if not findings.is_file():
        raise DataError("The model is not evaluated. Run: bankguard train-final")
    version = register(
        settings.artifacts_dir / "mlflow",
        settings.artifacts_dir / "final",
        json.loads(findings.read_text(encoding="utf-8")),
    )
    print(f"Version {version.number}{' (in use)' if version.in_use else ''}")


def list_models(settings: Settings) -> None:
    """Show the registered versions of the model."""
    from bankguard.models.registry import versions

    for version in versions(settings.artifacts_dir / "mlflow"):
        state = "in use" if version.in_use else ""
        print(
            f"{version.number:>3}  {version.model_sha256[:12]}  "
            f"PR-AUC {version.test_pr_auc:.4f}  {state}".rstrip()
        )


def activate_model(settings: Settings, number: int) -> None:
    """Use a registered version: a new one, or a previous one to go back."""
    from bankguard.data.catalog import IEEE_CIS
    from bankguard.data.ingest import MANIFEST
    from bankguard.eda.final_report import build_report
    from bankguard.models.registry import activate

    manifest = settings.processed_dir / IEEE_CIS.name / MANIFEST
    if not manifest.is_file():
        raise DataError("The features are not calculated. Run: bankguard features")
    version = activate(
        settings.artifacts_dir / "mlflow",
        settings.artifacts_dir / "final",
        number,
        json.loads(manifest.read_text(encoding="utf-8"))["content_fingerprint"],
    )
    # Its evaluation goes with it: what is explained and published has to be of the same model.
    for path in build_report(settings):
        print(path.relative_to(settings.project_root))
    print(f"Version {version.number} in use")
    print("Next: bankguard explain-report, publish and transform")


def monitor(settings: Settings, *, fail_on: str | None) -> int:
    """Evaluate the model in use. The exit code is 2 if the last block reaches ``fail_on``."""
    from bankguard.eda.monitoring_report import build_report
    from bankguard.models.tracking import log_monitoring
    from bankguard.monitoring.limits import Level, worst

    paths, level, facts = build_report(settings)
    for path in paths:
        print(path.relative_to(settings.project_root))
    log_monitoring(settings.artifacts_dir / "mlflow", facts)
    last = facts["blocks"][-1]
    for name in ("data", "prediction", "performance"):
        print(f"{name:<12} {last[name]['level']}")
    return 2 if fail_on and worst(level, Level(fail_on)) is level else 0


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


def publish_model(settings: Settings) -> None:
    """Publish the predictions and explanations of the final model in PostgreSQL."""
    from bankguard.services.publish import publish

    rows = publish(settings, settings.project_root / "sql" / "schema")
    for name, count in rows.items():
        print(f"raw.{name:<14} {count:>8,} rows")


def transform_warehouse(settings: Settings, arguments: Sequence[str]) -> None:
    """Build and test the analytical models with dbt."""
    from bankguard.warehouse.transform import run_dbt

    run_dbt(
        settings.project_root / "warehouse",
        settings.artifacts_dir / "dbt",
        settings.database,
        arguments or ("build",),
    )


def build_dashboard(settings: Settings) -> None:
    """Write the Power BI project, its data and the KPI dictionary."""
    from bankguard.dashboard.export import build

    for name, count in build(settings).items():
        print(f"{name:<12} {count:>8,} rows")
    print(f"Open {settings.artifacts_dir / 'dashboard' / 'BANKGUARD.pbip'}")


def serve(settings: Settings) -> None:
    """Start the API, until it is interrupted."""
    import uvicorn

    from bankguard.api.main import create_app

    uvicorn.run(
        create_app(settings), host=settings.api.host, port=settings.api.port, log_config=None
    )


def run_app(settings: Settings) -> None:
    """Start the web interface, until it is interrupted. It needs the API running."""
    import bankguard.app.main as interface

    environment = {"BANKGUARD_API_URL": f"http://{settings.api.host}:{settings.api.port}"}
    if settings.api.token:
        environment["BANKGUARD_API__TOKEN"] = settings.api.token.get_secret_value()
    # Only on this computer, and without sending usage statistics.
    options = [
        "--server.address=127.0.0.1",
        "--browser.gatherUsageStats=false",
        "--client.toolbarMode=viewer",
        "--theme.primaryColor=#257de0",
    ]
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "streamlit", "run", str(interface.__file__), *options],
        env=os.environ | environment,
        check=False,
    )


def evaluate_assistant(settings: Settings, *, live: bool) -> None:
    """Measure the check of figures and, if asked, the answers of the language model."""
    from bankguard.assistant.evaluation import evaluate

    print(f"Written {evaluate(settings, live=live)}")


def warehouse_report(settings: Settings) -> None:
    """Run the documented queries and regenerate their report and the table dictionary."""
    from bankguard.warehouse.report import build_report

    for path in build_report(settings):
        print(path.relative_to(settings.project_root))


def _parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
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
    commands.add_parser("benchmark", help="contrast the method with two other datasets")
    tune_parser = commands.add_parser("tune", help="search the settings of the boosted trees")
    tune_parser.add_argument("--trials", type=int, help="settings to try with each model")
    candidates_parser = commands.add_parser(
        "train-candidates", help="train the optimised models and their variants"
    )
    candidates_parser.add_argument(
        "--force", action="store_true", help="train again without changes"
    )
    commands.add_parser("selection-report", help="document the evidence to choose the model")
    commands.add_parser("train-final", help="train, test and document the chosen model")
    commands.add_parser("explain-report", help="explain the final model and its mistakes")
    commands.add_parser("register-model", help="add the final model to the registry of versions")
    commands.add_parser("models", help="show the registered versions of the model")
    activate_parser = commands.add_parser("activate-model", help="use a registered version")
    activate_parser.add_argument("number", type=int, help="version to use")
    monitor_parser = commands.add_parser("monitor", help="evaluate the model in use")
    monitor_parser.add_argument(
        "--fail-on", choices=("warning", "stop"), help="exit with code 2 from this level"
    )
    commands.add_parser("init-env", help="create .env with random passwords")
    load_parser = commands.add_parser("load", help="load the Parquet files into PostgreSQL")
    load_parser.add_argument("--force", action="store_true", help="reload unchanged data")
    commands.add_parser("publish", help="publish the final model in PostgreSQL")
    transform_parser = commands.add_parser("transform", help="build and test the dbt models")
    transform_parser.add_argument(
        "dbt_arguments", nargs=argparse.REMAINDER, help="dbt command and options (default: build)"
    )
    commands.add_parser("dashboard", help="write the Power BI project and its data")
    commands.add_parser("serve", help="start the API")
    commands.add_parser("app", help="start the web interface (it needs the API)")
    evaluate_parser = commands.add_parser("evaluate-assistant", help="evaluate the assistant")
    evaluate_parser.add_argument(
        "--live", action="store_true", help="also ask the language model (it costs money)"
    )
    commands.add_parser("warehouse-report", help="run the documented queries")
    return parser


# What each command does. The value that it returns, if any, is the exit code.
ACTIONS: dict[str, Callable[[Settings, argparse.Namespace], int | None]] = {
    "check": lambda settings, _: check(settings),
    "ingest": lambda settings, given: ingest_data(settings, force=given.force),
    "eda-report": lambda settings, _: eda_report(settings),
    "features": lambda settings, given: build_features(settings, force=given.force),
    "feature-report": lambda settings, _: feature_report(settings),
    "train-baselines": lambda settings, given: train_baselines(settings, force=given.force),
    "baseline-report": lambda settings, _: baseline_report(settings),
    "benchmark": lambda settings, _: benchmark(settings),
    "tune": lambda settings, given: tune_models(settings, trials=given.trials),
    "train-candidates": lambda settings, given: train_candidates(settings, force=given.force),
    "selection-report": lambda settings, _: selection_report(settings),
    "train-final": lambda settings, _: train_final(settings),
    "explain-report": lambda settings, _: explain_report(settings),
    "register-model": lambda settings, _: register_model(settings),
    "models": lambda settings, _: list_models(settings),
    "activate-model": lambda settings, given: activate_model(settings, given.number),
    "monitor": lambda settings, given: monitor(settings, fail_on=given.fail_on),
    "load": lambda settings, given: load_warehouse(settings, force=given.force),
    "publish": lambda settings, _: publish_model(settings),
    "transform": lambda settings, given: transform_warehouse(settings, given.dbt_arguments),
    "dashboard": lambda settings, _: build_dashboard(settings),
    "serve": lambda settings, _: serve(settings),
    "app": lambda settings, _: run_app(settings),
    "evaluate-assistant": lambda settings, given: evaluate_assistant(settings, live=given.live),
    "warehouse-report": lambda settings, _: warehouse_report(settings),
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return the process exit code."""
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "init-env":
            init_env()  # Before reading the settings: it creates one of their files.
            return 0
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
        logger.debug("Configuration loaded from %s", settings.project_root)
        return ACTIONS[arguments.command](settings, arguments) or 0
    except BankGuardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
