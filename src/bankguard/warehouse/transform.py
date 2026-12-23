"""Execution of the dbt project with the configuration of the platform."""

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from bankguard.core.config import DatabaseSettings
from bankguard.core.exceptions import WarehouseError
from bankguard.warehouse.database import credentials


def run_dbt(
    project_dir: Path,
    output_dir: Path,
    database: DatabaseSettings,
    arguments: Sequence[str] = ("build",),
) -> None:
    """Run dbt in its own process, which prints its progress directly.

    Args:
        project_dir: Directory with ``dbt_project.yml`` and ``profiles.yml``.
        output_dir: Destination of compiled SQL, artifacts and logs.
        database: Connection used to fill the profile. It is never written to disk.
        arguments: dbt command and options.

    Raises:
        WarehouseError: If dbt is not installed, or a model or test fails.
    """
    executable = shutil.which("dbt", path=str(Path(sys.executable).parent))
    if executable is None:
        raise WarehouseError("dbt is not installed. Run: uv sync --locked")
    user, password = credentials(database, "etl")
    environment = os.environ | {
        "BANKGUARD_DBT_HOST": database.host,
        "BANKGUARD_DBT_PORT": str(database.port),
        "BANKGUARD_DBT_NAME": database.name,
        "BANKGUARD_DBT_USER": user,
        "BANKGUARD_DBT_READER": database.reader_user,
        "DBT_ENV_SECRET_PASSWORD": password,  # dbt hides this prefix in its logs.
        "DBT_PROJECT_DIR": str(project_dir),
        "DBT_PROFILES_DIR": str(project_dir),
        "DBT_TARGET_PATH": str(output_dir / "target"),
        "DBT_LOG_PATH": str(output_dir / "logs"),
    }
    result = subprocess.run([executable, *arguments], env=environment, check=False)  # noqa: S603
    if result.returncode != 0:
        raise WarehouseError(f"dbt failed. Details above and in {output_dir}")
