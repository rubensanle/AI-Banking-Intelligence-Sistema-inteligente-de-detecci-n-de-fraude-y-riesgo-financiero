"""Versions of the final model, in the MLflow registry.

``artifacts/final`` holds the model in use. The registry keeps every version, so that going
back to a previous one takes a command and not a new training. Nothing is activated without
a person asking for it, except the first version, which is the one already in use.
"""

import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mlflow
from mlflow import MlflowClient
from mlflow.entities.model_registry import ModelVersion
from mlflow.exceptions import MlflowException

from bankguard.core.exceptions import DataError
from bankguard.data.ingest import MANIFEST
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.final import MODEL_FILE, load_model
from bankguard.models.tracking import experiment, tracking_uri

NAME = "bankguard-fraud"
IN_USE, PREVIOUS = "champion", "previous"
FILES = (MODEL_FILE, PREDICTIONS_FILE, MANIFEST)  # The manifest goes last: it certifies the rest.
FOLDER = "model"


@dataclass(frozen=True)
class Version:
    """A registered model."""

    number: int
    model_sha256: str
    test_pr_auc: float
    in_use: bool


def _client(directory: Path) -> MlflowClient:
    directory.mkdir(parents=True, exist_ok=True)
    uri = tracking_uri(directory)
    return MlflowClient(tracking_uri=uri, registry_uri=uri)


def _number_in_use(client: MlflowClient, alias: str = IN_USE) -> int | None:
    try:
        return int(client.get_model_version_by_alias(NAME, alias).version)
    except MlflowException:
        return None


def _describe(found: ModelVersion, in_use: int | None) -> Version:
    return Version(
        int(found.version),
        found.tags["model_sha256"],
        float(found.tags["test_pr_auc"]),
        int(found.version) == in_use,
    )


def versions(directory: Path) -> list[Version]:
    """Return the registered models, from the first to the last."""
    client = _client(directory)
    in_use = _number_in_use(client)
    found = client.search_model_versions(f"name = '{NAME}'")
    return sorted((_describe(item, in_use) for item in found), key=lambda item: item.number)


def register(directory: Path, final_dir: Path, tested: dict[str, Any]) -> Version:
    """Register the model of ``final_dir``. Repeating it returns the version that exists.

    Args:
        directory: Folder of the MLflow registry.
        final_dir: Folder of the trained model.
        tested: Published evaluation of the model, with its fingerprint.

    Raises:
        DataError: If the model has changed or its evaluation is of another one.
    """
    _, manifest = load_model(final_dir)
    sha256 = manifest["model_sha256"]
    if tested.get("model_sha256") != sha256:
        raise DataError("The evaluation is not of this model. Run: bankguard train-final")
    for existing in versions(directory):
        if existing.model_sha256 == sha256:
            return existing

    client = _client(directory)
    with experiment(directory, "registry"), mlflow.start_run(run_name=sha256[:12]) as run:
        for name in FILES:
            mlflow.log_artifact(str(final_dir / name), FOLDER)
        source = f"{run.info.artifact_uri}/{FOLDER}"
    try:
        client.create_registered_model(NAME, description="Probability of fraud, calibrated.")
    except MlflowException:
        client.get_registered_model(NAME)  # It existed. Any other problem is raised here.
    created = client.create_model_version(
        NAME,
        source,
        run.info.run_id,
        tags={
            "model_sha256": sha256,
            "features_fingerprint": manifest["features_fingerprint"],
            "test_pr_auc": str(tested["test"]["pr_auc"]),
            "libraries": json.dumps(manifest["libraries"]),
        },
    )
    if _number_in_use(client) is None:
        client.set_registered_model_alias(NAME, IN_USE, created.version)
    return _describe(created, _number_in_use(client))


def activate(directory: Path, final_dir: Path, number: int, fingerprint: str) -> Version:
    """Put a registered version in ``final_dir``, to use a new model or to go back.

    Args:
        directory: Folder of the MLflow registry.
        final_dir: Folder of the model in use, which is replaced.
        number: Version to use.
        fingerprint: Fingerprint of the current features.

    Raises:
        DataError: If the version does not exist, has changed or needs other features.
    """
    client = _client(directory)
    try:
        chosen = client.get_model_version(NAME, str(number))
    except MlflowException as exc:
        raise DataError(f"Version {number} is not registered") from exc
    if chosen.tags["features_fingerprint"] != fingerprint:
        raise DataError(f"Version {number} was trained with other features")
    registered = {version.model_sha256 for version in versions(directory)}
    if (final_dir / MANIFEST).is_file():
        _, current = load_model(final_dir)
        if current["model_sha256"] not in registered:
            raise DataError("The model in use is not registered. Run: bankguard register-model")

    with tempfile.TemporaryDirectory() as temporary:
        previous_uri = mlflow.get_tracking_uri()
        mlflow.set_tracking_uri(tracking_uri(directory))
        try:
            local = Path(
                mlflow.artifacts.download_artifacts(artifact_uri=chosen.source, dst_path=temporary)
            )
        finally:
            mlflow.set_tracking_uri(previous_uri)
        _, manifest = load_model(local)  # It checks that the file has not changed.
        if manifest["model_sha256"] != chosen.tags["model_sha256"]:
            raise DataError(f"The files of version {number} are not the registered ones")
        final_dir.mkdir(parents=True, exist_ok=True)
        (final_dir / MANIFEST).unlink(missing_ok=True)
        for name in FILES:
            shutil.copyfile(local / name, final_dir / name)

    before = _number_in_use(client)
    if before is not None and before != number:
        client.set_registered_model_alias(NAME, PREVIOUS, str(before))
    client.set_registered_model_alias(NAME, IN_USE, str(number))
    return _describe(chosen, number)
