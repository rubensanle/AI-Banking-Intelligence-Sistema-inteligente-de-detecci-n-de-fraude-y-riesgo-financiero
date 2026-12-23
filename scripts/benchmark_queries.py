"""Measure whether each candidate index helps the queries of BI and the services.

Every change happens inside a transaction that is rolled back, so the tables end as they were.
Requires the marts: bankguard load, bankguard transform.

Usage:
    uv run python scripts/benchmark_queries.py
"""

import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from bankguard.core.config import load_settings
from bankguard.core.exceptions import BankGuardError
from bankguard.warehouse.database import connect
from bankguard.warehouse.report import markdown_table

RUNS = 15
REPORT = Path("docs") / "reports" / "query_performance.md"
FACT = "marts.fct_transactions"


@dataclass(frozen=True)
class Case:
    """A query and the index that could speed it up."""

    name: str
    query: str
    index: str


CASES = [
    Case(
        "Últimas 20 operaciones de un cliente",
        f"SELECT * FROM {FACT} WHERE entity_key = (SELECT entity_key FROM {FACT} "  # noqa: S608
        "WHERE transaction_id = 3400000) ORDER BY event_second DESC LIMIT 20",
        "(entity_key, event_second)",
    ),
    Case(
        "50 operaciones de mayor importe de un día",
        f"SELECT * FROM {FACT} WHERE day_number = 100 ORDER BY amount DESC LIMIT 50",  # noqa: S608
        "(day_number, amount)",
    ),
    Case(
        "50 fraudes de mayor importe",
        f"SELECT * FROM {FACT} WHERE is_fraud ORDER BY amount DESC LIMIT 50",  # noqa: S608
        "(amount) WHERE is_fraud",
    ),
    Case(
        "Importe medio de un producto",
        f"SELECT avg(amount) FROM {FACT} WHERE product_code = 'W'",  # noqa: S608
        "(product_code)",
    ),
]
WEEKLY = "SELECT {week}, sum({count}), sum(amount) FROM {table} GROUP BY 1"


def measure(connection: psycopg.Connection, query: str) -> tuple[float, str]:
    """Return the median execution time in milliseconds and the way the table was read."""
    times, plan = [], {}
    for _ in range(RUNS + 1):
        row = connection.execute(f"EXPLAIN (ANALYZE, FORMAT JSON) {query}".encode()).fetchone()
        assert row is not None  # noqa: S101 - EXPLAIN always returns one row.
        plan = row[0][0]
        times.append(plan["Execution Time"])
    # The first execution only warms the cache.
    return statistics.median(times[1:]), " + ".join(sorted(_scans(plan["Plan"])))


def _scans(node: dict[str, Any]) -> set[str]:
    own = {node["Node Type"]} if "Scan" in node["Node Type"] else set()
    return own.union(*(_scans(child) for child in node.get("Plans", [])))


def run(connection: psycopg.Connection) -> str:
    """Measure every case and return the report."""
    existing = connection.execute(
        "SELECT i.indexrelid::regclass::text FROM pg_index AS i "
        "WHERE i.indrelid = %s::regclass AND NOT i.indisprimary",
        (FACT,),
    ).fetchall()
    for (name,) in existing:
        connection.execute(f"DROP INDEX {name}".encode())

    rows = []
    for case in CASES:
        before, scan_before = measure(connection, case.query)
        connection.execute(f"CREATE INDEX candidate ON {FACT} {case.index}".encode())
        size = connection.execute(
            "SELECT round(pg_relation_size('marts.candidate') / 1048576.0, 1)"
        ).fetchone()
        after, scan_after = measure(connection, case.query)
        connection.execute("DROP INDEX marts.candidate")
        rows.append(
            [
                case.name,
                f"`{case.index}`",
                f"{before:.2f}".replace(".", ","),
                f"{after:.2f}".replace(".", ","),
                f"{before / after:,.1f}".translate(str.maketrans(",.", ".,")),
                f"{scan_before} → {scan_after}",
                size[0] if size else None,
            ]
        )

    weekly = []
    for table, week, count in (
        (FACT, "day_number / 7", "1"),
        ("marts.agg_daily", "week_number", "transactions"),
    ):
        time, _ = measure(connection, WEEKLY.format(week=week, count=count, table=table))
        weekly.append([f"`{table}`", f"{time:.2f}".replace(".", ",")])

    return "\n".join(
        [
            "# Rendimiento de las consultas\n",
            "> Generado con `uv run python scripts/benchmark_queries.py`. No editar a mano.\n",
            f"Mediana de {RUNS} ejecuciones con los datos en memoria, en milisegundos. Los tiempos "
            "dependen del equipo; lo relevante es la comparación.\n",
            "## Índices sobre la tabla de hechos\n",
            markdown_table(
                ["Consulta", "Índice", "Sin (ms)", "Con (ms)", "Mejora (veces)", "Acceso", "MB"],
                rows,
            ),
            "\n## Volumen semanal: tabla de hechos o tabla agregada\n",
            markdown_table(["Origen", "Tiempo (ms)"], weekly),
            "",
        ]
    )


def main() -> int:
    """Run the command and return the process exit code."""
    try:
        settings = load_settings()
        with connect(settings.database, "etl") as connection:
            try:
                report = run(connection)
            finally:
                connection.rollback()
    except (BankGuardError, psycopg.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    (settings.project_root / REPORT).write_text(report, encoding="utf-8", newline="\n")
    print(REPORT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
