"""Registry of experiments in MLflow, kept in a local file.

The results are calculated first and registered afterwards: a failure of the registry
never invalidates a training that took an hour.
"""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import mlflow

from bankguard.models.candidates import Candidate

DATABASE = "mlflow.db"


@contextmanager
def experiment(directory: Path, name: str) -> Iterator[None]:
    """Use a local experiment, created if needed, and leave the rest of MLflow as it was."""
    directory.mkdir(parents=True, exist_ok=True)
    previous = mlflow.get_tracking_uri()
    mlflow.set_tracking_uri(tracking_uri(directory))
    try:
        if mlflow.get_experiment_by_name(name) is None:
            mlflow.create_experiment(name, artifact_location=(directory / "files" / name).as_uri())
        mlflow.set_experiment(name)
        yield
    finally:
        mlflow.set_tracking_uri(previous)


def tracking_uri(directory: Path) -> str:
    """Return the address of the registry, for ``mlflow ui --backend-store-uri``."""
    return f"sqlite:///{(directory / DATABASE).as_posix()}"


def log_search(directory: Path, found: dict[str, Any]) -> None:
    """Register a search of settings: a run with the result and one inside per trial."""
    os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
    with (
        experiment(directory, "tuning"),
        mlflow.start_run(run_name=f"{found['model']} search", tags={"model": found["model"]}),
    ):
        mlflow.log_params(found["parameters"])
        mlflow.log_metrics({"pr_auc": found["result"]["pr_auc"], "trials": len(found["trials"])})
        mlflow.log_dict(found, "search.json")
        for trial in found["trials"]:
            with mlflow.start_run(
                run_name=f"{found['model']} {trial['number']:02}",
                nested=True,
                tags={"model": found["model"], "state": trial["state"]},
            ):
                mlflow.log_params(trial["parameters"])
                if trial["pr_auc"] is not None:
                    folds = {f"pr_auc_{name}": value for name, value in trial["folds"].items()}
                    mlflow.log_metrics(folds | {"pr_auc": trial["pr_auc"], "trees": trial["trees"]})


def log_candidates(
    directory: Path, manifest: dict[str, Any], measured: dict[str, dict[str, Any]]
) -> None:
    """Register the candidates with their PR-AUC in each fold."""
    with experiment(directory, "candidates"):
        for name, result in measured.items():
            runs = [run for run in manifest["runs"] if run["name"] == name]
            if not runs:
                continue  # A combination of others: it has no training of its own.
            candidate = Candidate(runs[0]["model"], runs[0]["strategy"], runs[0]["seed_shift"])
            with mlflow.start_run(
                run_name=name,
                tags={"features_fingerprint": manifest["features_fingerprint"]},
            ):
                mlflow.log_params(manifest["parameters"][candidate.model])
                mlflow.log_params({"strategy": candidate.strategy, "seed": manifest["seed"]
                                   + candidate.seed_shift})  # fmt: skip
                mlflow.log_metrics({f"pr_auc_{f}": value for f, value in result["folds"].items()})
                mlflow.log_metric("seconds", sum(run["seconds"] for run in runs))


def log_final(directory: Path, manifest: dict[str, Any], measured: dict[str, Any]) -> None:
    """Register the final model with its result in the test partition."""
    with experiment(directory, "final"), mlflow.start_run(run_name=manifest["choice"]["model"]):
        mlflow.log_params(manifest["parameters"] | manifest["choice"])
        mlflow.set_tags(
            {name: manifest[name] for name in ("features_fingerprint", "model_sha256", "seed")}
        )
        quality = measured["calibration"]
        mlflow.log_metrics(
            {
                "test_pr_auc": measured["pr_auc"],
                "test_roc_auc": measured["roc_auc"],
                "test_brier": quality["brier"],
                "test_calibration_error": quality["calibration_error"],
            }
        )
        mlflow.log_dict(json.loads(json.dumps(manifest)), "manifest.json")


def log_monitoring(directory: Path, facts: dict[str, Any]) -> None:
    """Register an evaluation of the model in use: one run, with a step for each block."""
    with experiment(directory, "monitoring"), mlflow.start_run():
        mlflow.set_tags({"model_sha256": facts["model_sha256"]})
        for step, block in enumerate(facts["blocks"]):
            measures = {
                "score_psi": block["prediction"]["psi"],
                "mean_probability": block["prediction"]["mean"],
                "features_over_warning": block["data"]["over_warning"],
                "days_with_missing_columns": len(block["data"]["incidents"]),
            }
            if block["performance"]["measured"]:  # Without labels there is nothing to register.
                measures["pr_auc"] = block["performance"]["measured"]["pr_auc"]
            mlflow.log_metrics(measures, step=step)
        mlflow.log_dict(json.loads(json.dumps(facts)), "monitoring.json")
