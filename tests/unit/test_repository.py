"""Rules of the repository that a reviewer would otherwise check by hand."""

import ast
import subprocess
from pathlib import Path

import pytest

from bankguard.core.config import (
    PROJECT_ROOT_VARIABLE,
    ApiSettings,
    AssistantSettings,
    DatabaseSettings,
    Settings,
)


def is_ignored(root: Path, path: str) -> bool:
    """Ask Git (read-only) whether a path would be ignored."""
    result = subprocess.run(  # noqa: S603
        ["git", "check-ignore", "--quiet", "--no-index", path],  # noqa: S607
        cwd=root,
        check=False,
    )
    assert result.returncode in (0, 1), "git check-ignore failed"
    return result.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.local",
        "kaggle.json",
        "data/raw/ieee/train_transaction.csv",
        "notebooks/sample.parquet",
        "artifacts/model.joblib",
        "mlruns/0/meta.yaml",
    ],
)
def test_secrets_and_data_are_never_versioned(repository_root: Path, path: str) -> None:
    assert is_ignored(repository_root, path)


@pytest.mark.parametrize("path", [".env.example", "data/README.md", "src/bankguard/data/x.py"])
def test_ignore_rules_do_not_hide_source_files(repository_root: Path, path: str) -> None:
    assert not is_ignored(repository_root, path)


def test_env_example_only_documents_existing_settings(repository_root: Path) -> None:
    lines = (repository_root / ".env.example").read_text(encoding="utf-8").splitlines()
    names = {line.lstrip("# ").split("=")[0] for line in lines if "BANKGUARD_" in line}

    settings = {f"BANKGUARD_{field}".upper() for field in Settings.model_fields}
    settings |= {
        f"BANKGUARD_{group}__{field}".upper()
        for group, model in (
            ("database", DatabaseSettings),
            ("assistant", AssistantSettings),
            ("api", ApiSettings),
        )
        for field in model.model_fields
    }

    assert names
    assert names <= settings
    assert PROJECT_ROOT_VARIABLE not in names  # Read before .env is located.


def test_core_does_not_depend_on_other_modules(repository_root: Path) -> None:
    offenders = []
    for path in (repository_root / "src" / "bankguard" / "core").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"relative import in {path.name}"
                modules = [node.module or ""]
            else:
                continue
            offenders += [
                f"{path.name}: {module}"
                for module in modules
                if module.split(".")[0] == "bankguard" and not module.startswith("bankguard.core")
            ]

    assert offenders == []
