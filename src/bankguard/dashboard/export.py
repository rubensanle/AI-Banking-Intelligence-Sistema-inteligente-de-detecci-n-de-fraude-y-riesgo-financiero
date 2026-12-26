"""Files of the dashboard: the versioned project, and a copy ready to open with its data."""

import json
import logging
import shutil
import uuid
from pathlib import Path

import pandas as pd
import psycopg

from bankguard.core.config import Settings
from bankguard.core.exceptions import WarehouseError
from bankguard.dashboard import model, report
from bankguard.warehouse.database import connect

logger = logging.getLogger(__name__)

NAME = "BANKGUARD"
SOURCE = Path("dashboard")
# The versioned project does not reveal anybody's folders. The ready copy has the real one.
PLACEHOLDER = "C:\\bankguard\\data"
_SCHEMAS = "https://developer.microsoft.com/json-schemas/fabric"


def _dump(content: object) -> str:
    return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


def _platform(kind: str) -> str:
    return _dump(
        {
            "$schema": f"{_SCHEMAS}/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": NAME},
            "config": {
                "version": "2.0",
                # Always the same, so that the project does not change without reason.
                "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"bankguard/{kind}")),
            },
        }
    )


def project_files(data_folder: str = PLACEHOLDER) -> dict[str, str]:
    """Return the content of the whole Power BI project."""
    result = {
        f"{NAME}.pbip": _dump(
            {
                "$schema": f"{_SCHEMAS}/pbip/pbipProperties/1.0.0/schema.json",
                "version": "1.0",
                "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                "settings": {"enableAutoRecovery": True},
            }
        ),
        f"{NAME}.Report/.platform": _platform("Report"),
        f"{NAME}.Report/definition.pbir": _dump(
            {
                "$schema": f"{_SCHEMAS}/item/report/definitionProperties/2.0.0/schema.json",
                "version": "4.0",
                "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
            }
        ),
        f"{NAME}.SemanticModel/.platform": _platform("SemanticModel"),
        f"{NAME}.SemanticModel/definition.pbism": _dump(
            {
                "$schema": f"{_SCHEMAS}/item/semanticModel/definitionProperties/1.0.0/schema.json",
                "version": "4.2",
                "settings": {},
            }
        ),
    }
    result |= {f"{NAME}.Report/{path}": text for path, text in report.files().items()}
    result |= {
        f"{NAME}.SemanticModel/{path}": text for path, text in model.files(data_folder).items()
    }
    return result


def _write(directory: Path, data_folder: str) -> None:
    for part in (f"{NAME}.Report", f"{NAME}.SemanticModel"):
        shutil.rmtree(directory / part, ignore_errors=True)  # Pages may have disappeared.
    for name, text in project_files(data_folder).items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def export_tables(settings: Settings, directory: Path) -> dict[str, int]:
    """Save each table of the dashboard as a file, read with the read-only role.

    Raises:
        WarehouseError: If the marts are missing or a table is empty.
    """
    directory.mkdir(parents=True, exist_ok=True)
    rows = {}
    with connect(settings.database, "reader") as connection:
        for table in model.TABLES:
            try:
                cursor = connection.execute(table.query.encode())
            except psycopg.Error as exc:
                raise WarehouseError(f"Cannot read '{table.name}'. Run: transform\n{exc}") from exc
            names = [column.name for column in cursor.description or ()]
            frame = pd.DataFrame(cursor.fetchall(), columns=names)
            # By name: a query in another order would fill the wrong columns.
            frame = frame[[column.source for column in table.columns]]
            if frame.empty:
                raise WarehouseError(f"'{table.name}' is empty. Run: publish and transform")
            for column in table.columns:
                if column.kind == "int64":
                    frame[column.source] = frame[column.source].astype("Int64")
            frame.to_parquet(directory / f"{table.file}.parquet", index=False)
            rows[table.name] = len(frame)
            logger.info("%s: %s rows", table.name, len(frame))
    return rows


def build(settings: Settings) -> dict[str, int]:
    """Write the project, its data and the KPI dictionary. Return the rows of each table."""
    ready = settings.artifacts_dir / "dashboard"
    rows = export_tables(settings, ready / "data")
    _write(settings.project_root / SOURCE, PLACEHOLDER)
    _write(ready, str(ready / "data"))
    dictionary = settings.project_root / "docs" / "kpi_dictionary.md"
    dictionary.write_text(model.dictionary(), encoding="utf-8", newline="\n")
    return rows
