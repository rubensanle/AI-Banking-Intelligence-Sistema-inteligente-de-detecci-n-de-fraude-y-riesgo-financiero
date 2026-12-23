"""Reports generated from the marts with the read-only role."""

import re
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from bankguard.core.config import Settings
from bankguard.core.exceptions import WarehouseError
from bankguard.warehouse.database import connect

_HEADER = re.compile(r"^-- (title|question|note): (.+)$", re.MULTILINE)
_NOTICE = "> Generado con `uv run bankguard warehouse-report`. No editar a mano.\n"
_DICTIONARY = """
    SELECT c.relname, obj_description(c.oid, 'pg_class'), a.attname,
           format_type(a.atttypid, a.atttypmod), col_description(c.oid, a.attnum)
    FROM pg_class AS c
    INNER JOIN pg_attribute AS a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    WHERE c.relnamespace = 'marts'::regnamespace AND c.relkind = 'r'
    ORDER BY c.relname, a.attnum
"""


def build_report(settings: Settings) -> list[Path]:
    """Run every documented query and describe the tables. Return the files written.

    Raises:
        WarehouseError: If a query fails, for instance because the marts do not exist.
    """
    queries = sorted((settings.project_root / "sql" / "analytics").glob("*.sql"))
    with connect(settings.database, "reader") as connection:
        try:
            sections = [_query_section(connection, path) for path in queries]
            dictionary = _dictionary(connection)
        except psycopg.Error as exc:
            raise WarehouseError(
                f"Cannot query the marts. Run: bankguard transform\n{exc}"
            ) from exc

    reports = settings.project_root / "docs" / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    contents = {
        reports / "sql_analytics.md": "\n".join(["# Consultas analíticas\n", _NOTICE, *sections]),
        settings.project_root / "docs" / "warehouse_dictionary.md": dictionary,
    }
    for path, content in contents.items():
        path.write_text(content, encoding="utf-8", newline="\n")
    return list(contents)


def _query_section(connection: psycopg.Connection, path: Path) -> str:
    """Execute one file and return its question, notes and result as Markdown."""
    text = path.read_text(encoding="utf-8")
    header = dict(_HEADER.findall(text))
    cursor = connection.execute(text.encode())
    names = [column.name for column in cursor.description or []]
    lines = [f"## {header['title']}\n", f"**{header['question']}**\n"]
    if note := header.get("note"):
        lines.append(f"{note}\n")
    lines += [
        markdown_table(names, cursor.fetchall()),
        f"\nConsulta: [{path.name}](../../sql/analytics/{path.name})\n",
    ]
    return "\n".join(lines)


def _dictionary(connection: psycopg.Connection) -> str:
    tables: dict[tuple[str, str], list[tuple[str, ...]]] = {}
    for table, description, *column in connection.execute(_DICTIONARY).fetchall():
        name, data_type, meaning = column
        tables.setdefault((table, description), []).append((f"`{name}`", data_type, meaning))
    sections = [
        f"## {table}\n\n{description}\n\n"
        + markdown_table(["Columna", "Tipo", "Descripción"], columns)
        + "\n"
        for (table, description), columns in tables.items()
    ]
    introduction = "Tablas de la capa `marts`, la única visible para BI y los servicios.\n"
    return "\n".join(["# Diccionario del almacén analítico\n", _NOTICE, introduction, *sections])


def markdown_table(names: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Format rows as Markdown, with numbers aligned to the right."""
    numeric = [any(isinstance(row[i], int | Decimal) for row in rows) for i in range(len(names))]
    lines = [
        "| " + " | ".join(names) + " |",
        "| " + " | ".join("---:" if number else "---" for number in numeric) + " |",
        *("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows),
    ]
    return "\n".join(lines)


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, int | Decimal):  # Spanish format: 1.234,56
        return f"{value:,}".translate(str.maketrans(",.", ".,"))
    return str(value)
