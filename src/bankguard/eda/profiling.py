"""Measurements of the exploratory analysis.

Every function receives the connection returned by ``prepare`` and returns data,
never text or plots, so that the notebook, the reports and the tests share them.
"""

import hashlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from bankguard.data.catalog import DELTA_COLUMNS, ENTITY, SECONDS_PER_DAY, VESTA_COLUMNS

Connection = duckdb.DuckDBPyConnection

# Floating-point sums depend on the order of the rows, which varies between parallel runs.
# The published amounts never exceed three decimals, so this conversion loses nothing.
EXACT_AMOUNT = "TransactionAmt::DECIMAL(18, 3)"
FRAUD_AMOUNT = f"(sum({EXACT_AMOUNT}) FILTER (isFraud = 1))::DOUBLE"


def prepare(connection: Connection) -> Connection:
    """Create ``labelled``: the business columns of train plus derived segments."""
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE labelled AS
        SELECT
            t.TransactionID, t.TransactionDT, t.TransactionAmt, t.isFraud, t.ProductCD,
            t.card1, t.card4, t.card6, t.addr1, t.addr2, t.D1, t.D9,
            t.P_emaildomain, t.R_emaildomain, i.DeviceType,
            i.TransactionID IS NOT NULL AS has_identity,
            t.TransactionDT // {SECONDS_PER_DAY} AS day,
            t.TransactionDT // 3600 % 24 AS hour,
            t.TransactionDT // (7 * {SECONDS_PER_DAY}) AS week,
            {ENTITY} AS entity
        FROM train_transaction AS t
        LEFT JOIN train_identity AS i USING (TransactionID)
        """
    )
    return connection


def query_row(connection: Connection, query: str) -> dict[str, Any]:
    """Return the single row of a query as a dictionary."""
    cursor = connection.execute(query)
    names = [column[0] for column in cursor.description or []]
    row = cursor.fetchone()
    if row is None:
        raise ValueError("The query returned no rows")
    return dict(zip(names, row, strict=True))


def _chunks(names: list[str], size: int) -> Iterator[list[str]]:
    for start in range(0, len(names), size):
        yield names[start : start + size]


def _numeric_arrays(connection: Connection, names: list[str]) -> dict[str, NDArray[np.float32]]:
    """Load numeric columns of train as arrays where missing values are NaN."""
    columns = ", ".join(f'"{name}"::FLOAT AS "{name}"' for name in names)
    arrays = connection.execute(f"SELECT {columns} FROM train_transaction").fetchnumpy()
    return {name: np.ma.filled(np.ma.asarray(array), np.nan) for name, array in arrays.items()}


def wilson_interval(
    successes: pd.Series, total: pd.Series, z: float = 1.96
) -> tuple[pd.Series, pd.Series]:
    """Return the 95 % Wilson interval of a proportion.

    Unlike the normal approximation it stays inside [0, 1] and behaves well with
    the low rates and small segments that are usual in fraud.
    """
    rate = successes / total
    centre = (rate + z**2 / (2 * total)) / (1 + z**2 / total)
    margin = z * np.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return centre - margin, centre + margin


def overview(connection: Connection) -> dict[str, Any]:
    """Measure volume, fraud, amounts and the period covered by each split."""
    train = query_row(
        connection,
        f"""
        SELECT count(*) AS transactions, sum(isFraud) AS frauds, avg(isFraud) AS fraud_rate,
               sum({EXACT_AMOUNT})::DOUBLE AS amount,
               {FRAUD_AMOUNT} AS fraud_amount,
               median(TransactionAmt) FILTER (isFraud = 0) AS median_legitimate,
               median(TransactionAmt) FILTER (isFraud = 1) AS median_fraud,
               max(TransactionAmt) AS max_amount,
               min(TransactionDT) AS first_second, max(TransactionDT) AS last_second,
               avg(has_identity::INT) AS identity_coverage,
               count(DISTINCT card1) AS cards
        FROM labelled
        """,
    )
    test = query_row(
        connection,
        """
        SELECT count(*) AS transactions, min(TransactionDT) AS first_second,
               max(TransactionDT) AS last_second,
               avg((card1 NOT IN (SELECT card1 FROM train_transaction))::INT) AS new_card_share
        FROM test_transaction
        """,
    )
    train["fraud_amount_share"] = train["fraud_amount"] / train["amount"]
    train["days"] = (train["last_second"] - train["first_second"]) / SECONDS_PER_DAY
    test["days"] = (test["last_second"] - test["first_second"]) / SECONDS_PER_DAY
    gap = (test["first_second"] - train["last_second"]) / SECONDS_PER_DAY
    return {"train": train, "test": test, "gap_days": gap}


def fraud_rate_by(
    connection: Connection, segment: str, *, order_by: str = "transactions DESC"
) -> pd.DataFrame:
    """Return volume, fraud rate and its 95 % interval for each value of an expression."""
    frame = connection.execute(
        f"""
        SELECT {segment} AS segment, count(*) AS transactions, sum(isFraud)::BIGINT AS frauds,
               avg(isFraud) AS fraud_rate,
               coalesce({FRAUD_AMOUNT}, 0) AS fraud_amount
        FROM labelled GROUP BY 1 ORDER BY {order_by}, segment
        """
    ).df()
    frame["share"] = frame["transactions"] / frame["transactions"].sum()
    frame["ci_low"], frame["ci_high"] = wilson_interval(frame["frauds"], frame["transactions"])
    return frame


def fraud_rate_by_amount_decile(connection: Connection) -> pd.DataFrame:
    """Return the fraud rate and the defrauded amount for ten groups of equal size."""
    frame = connection.execute(
        f"""
        WITH ranked AS (
            SELECT TransactionAmt, isFraud,
                   ntile(10) OVER (ORDER BY TransactionAmt, TransactionID) AS decile
            FROM labelled
        )
        SELECT decile, min(TransactionAmt) AS lowest, max(TransactionAmt) AS highest,
               count(*) AS transactions, sum(isFraud)::BIGINT AS frauds,
               avg(isFraud) AS fraud_rate,
               coalesce({FRAUD_AMOUNT}, 0) AS fraud_amount
        FROM ranked GROUP BY decile ORDER BY decile
        """
    ).df()
    frame["fraud_amount_share"] = frame["fraud_amount"] / frame["fraud_amount"].sum()
    frame["ci_low"], frame["ci_high"] = wilson_interval(frame["frauds"], frame["transactions"])
    return frame


def column_profile(connection: Connection, table: str) -> pd.DataFrame:
    """Return type, share of missing values and number of distinct values per column."""
    frame = connection.execute(f"DESCRIBE {table}").df()[["column_name", "column_type"]]
    frame.columns = pd.Index(["column", "type"])
    missing: dict[str, float] = {}
    distinct: dict[str, int] = {}
    # Counting distinct values of every column in one query exhausts the memory.
    for names in _chunks(frame["column"].tolist(), 32):
        shares = ", ".join(f'avg(("{name}" IS NULL)::INT) AS "{name}"' for name in names)
        counts = ", ".join(f'count(DISTINCT "{name}") AS "{name}"' for name in names)
        missing |= query_row(connection, f"SELECT {shares} FROM {table}")
        distinct |= query_row(connection, f"SELECT {counts} FROM {table}")
    frame["missing"] = frame["column"].map(missing)
    frame["distinct"] = frame["column"].map(distinct)
    return frame


def vesta_missing_blocks(connection: Connection) -> pd.DataFrame:
    """Group the V columns that are missing in exactly the same rows."""
    records = []
    for names in _chunks(VESTA_COLUMNS, 64):
        for name, values in _numeric_arrays(connection, names).items():
            mask = np.isnan(values)
            pattern = hashlib.sha256(np.packbits(mask).tobytes()).hexdigest()
            records.append((name, pattern, float(mask.mean())))
    frame = pd.DataFrame(records, columns=["column", "pattern", "missing"])
    return (
        frame.groupby("pattern", sort=False)
        .agg(columns=("column", list), size=("column", "size"), missing=("missing", "first"))
        .reset_index(drop=True)
        .sort_values("missing", ignore_index=True)
    )


def duplicates(connection: Connection) -> dict[str, int]:
    """Count repeated rows, ignoring the identifier and then also the time and the label."""
    names = [row[0] for row in connection.execute("DESCRIBE train_transaction").fetchall()]

    def fingerprint(excluded: set[str]) -> str:
        return "hash(" + ", ".join(f'"{n}"' for n in names if n not in excluded) + ")"

    return query_row(
        connection,
        f"""
        WITH hashed AS (
            SELECT isFraud, {fingerprint({"TransactionID"})} AS full_row,
                   {fingerprint({"TransactionID", "TransactionDT", "isFraud"})} AS content
            FROM train_transaction
        ), repeated AS (
            SELECT count(*) AS n, count(DISTINCT isFraud) AS labels
            FROM hashed GROUP BY content HAVING count(*) > 1
        )
        SELECT (SELECT count(*) - count(DISTINCT full_row) FROM hashed) AS exact_rows,
               count(*) AS repeated_groups, coalesce(sum(n), 0)::BIGINT AS repeated_rows,
               count(*) FILTER (labels > 1) AS conflicting_groups
        FROM repeated
        """,
    )


def anomalies(connection: Connection) -> dict[str, Any]:
    """Measure oddities that do not break the contract but affect how data is used."""
    negative = " OR ".join(f"{name} < 0" for name in DELTA_COLUMNS)
    return query_row(
        connection,
        f"""
        SELECT count(*) FILTER ({negative}) AS negative_delta_rows,
               avg((TransactionAmt <> round(TransactionAmt, 2))::INT)
                   FILTER (ProductCD = 'C') AS sub_cent_share_product_c,
               count(*) FILTER (TransactionAmt <> round(TransactionAmt, 2)
                   AND ProductCD <> 'C') AS sub_cent_rows_other_products,
               max(abs(D9 * 24 - TransactionDT // 3600 % 24)) AS max_hour_gap_with_d9,
               count(*) FILTER (D9 IS NOT NULL) AS rows_with_d9
        FROM train_transaction
        """,
    )


def entity_summary(connection: Connection) -> dict[str, Any]:
    """Measure how transactions and fraud concentrate in the approximate customer."""
    return query_row(
        connection,
        """
        WITH entities AS (
            SELECT entity, count(*) AS n, sum(isFraud) AS frauds
            FROM labelled WHERE entity IS NOT NULL GROUP BY entity
        )
        SELECT count(*) AS entities, sum(n)::BIGINT AS transactions,
               count(*) FILTER (n = 1) AS single_transaction,
               count(*) FILTER (frauds > 0) AS with_fraud,
               sum(frauds)::BIGINT AS frauds,
               coalesce(sum(frauds) FILTER (frauds >= 2), 0) / sum(frauds) AS repeated_fraud_share,
               max(frauds)::BIGINT AS max_frauds
        FROM entities
        """,
    )


def fraud_rate_after_fraud(connection: Connection, key: str = "entity") -> pd.DataFrame:
    """Return the fraud rate by time since the last labelled fraud of the same key.

    It quantifies how much a feature based on past labels would seem to know. Such
    a feature is not available in production until each label has been confirmed.
    """
    frame = connection.execute(
        f"""
        WITH history AS (
            SELECT isFraud, TransactionDT - max(TransactionDT) FILTER (isFraud = 1) OVER (
                PARTITION BY {key} ORDER BY TransactionDT, TransactionID
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ) AS elapsed
            FROM labelled WHERE {key} IS NOT NULL
        ), grouped AS (
            SELECT isFraud, CASE
                WHEN elapsed IS NULL THEN 0
                WHEN elapsed < 1 * {SECONDS_PER_DAY} THEN 1
                WHEN elapsed < 7 * {SECONDS_PER_DAY} THEN 2
                WHEN elapsed < 30 * {SECONDS_PER_DAY} THEN 3
                WHEN elapsed < 60 * {SECONDS_PER_DAY} THEN 4
                ELSE 5 END AS bucket
            FROM history
        )
        SELECT bucket, count(*) AS transactions, sum(isFraud)::BIGINT AS frauds,
               avg(isFraud) AS fraud_rate
        FROM grouped GROUP BY bucket ORDER BY bucket
        """
    ).df()
    labels = ["Sin fraude previo", "< 1 día", "1-7 días", "7-30 días", "30-60 días", "> 60 días"]
    frame["since_last_fraud"] = [labels[int(bucket)] for bucket in frame["bucket"]]
    frame["ci_low"], frame["ci_high"] = wilson_interval(frame["frauds"], frame["transactions"])
    return frame


_CARD = (
    "concat_ws('|', card1, "
    + ", ".join(f"coalesce(card{n}::VARCHAR, '?')" for n in range(2, 7))
    + ", coalesce(addr1::VARCHAR, '?'))"
)

# Ways of approximating the customer, from the simplest to the most specific.
CLIENT_KEYS = {
    "card1": "card1::VARCHAR",
    "card1-card6, addr1": _CARD,
    "card1, addr1, first day": ENTITY,
    "card1, addr1, first day, email": f"{ENTITY} || '|' || coalesce(P_emaildomain, '?')",
}


def client_agreement(connection: Connection) -> dict[str, float]:
    """Check each way of approximating the customer without using the label.

    D3 behaves like "days since the previous transaction". The better the approximation,
    the more often it equals the days since the previous transaction of the same key.
    """
    result = {}
    for name, key in CLIENT_KEYS.items():
        row = query_row(
            connection,
            f"""
            WITH keyed AS (
                SELECT TransactionID, TransactionDT, D3, {key} AS client,
                       TransactionDT // {SECONDS_PER_DAY} AS day
                FROM (FROM train_transaction UNION ALL BY NAME FROM test_transaction)
            ), compared AS (
                SELECT D3, day - lag(day) OVER (
                    PARTITION BY client ORDER BY TransactionDT, TransactionID
                ) AS days
                FROM keyed WHERE client IS NOT NULL
            )
            SELECT avg((days = D3)::INT) AS agreement FROM compared
            WHERE days IS NOT NULL AND D3 IS NOT NULL
            """,
        )
        result[name] = float(row["agreement"] or 0)
    return result


def rank_auc(values: NDArray[np.float32], is_fraud: NDArray[np.bool_]) -> float:
    """Return the probability that a fraud has a higher value than a legitimate row.

    Missing values are ignored and ties count half. 0.5 means no ordering ability;
    values far from 0.5 in either direction are informative.
    """
    present = ~np.isnan(values)
    positive, negative = values[present & is_fraud], np.sort(values[present & ~is_fraud])
    if not positive.size or not negative.size:
        return float("nan")
    below = np.searchsorted(negative, positive, side="left")
    up_to = np.searchsorted(negative, positive, side="right")
    return float((below + up_to).mean() / (2 * negative.size))


def univariate_auc(connection: Connection) -> pd.DataFrame:
    """Measure how well each numeric column orders fraud on its own.

    This describes the training period. It is not an estimate of performance.
    """
    types = connection.execute("DESCRIBE train_transaction").fetchall()
    excluded = {"TransactionID", "isFraud", "TransactionDT"}
    names = [row[0] for row in types if row[1] != "VARCHAR" and row[0] not in excluded]
    label = connection.execute("SELECT isFraud FROM train_transaction").fetchnumpy()["isFraud"]
    is_fraud = np.asarray(label) == 1

    results: list[tuple[str, float, float]] = []

    def measure(item: tuple[str, NDArray[np.float32]]) -> tuple[str, float, float]:
        name, values = item
        return name, rank_auc(values, is_fraud), float((~np.isnan(values)).mean())

    # In chunks, because the full table does not fit comfortably in a laptop's memory.
    with ThreadPoolExecutor() as pool:
        for chunk in _chunks(names, 64):
            results += pool.map(measure, _numeric_arrays(connection, chunk).items())

    frame = pd.DataFrame(results, columns=["column", "auc", "coverage"])
    frame["strength"] = (frame["auc"] - 0.5).abs()
    return frame.sort_values("strength", ascending=False, ignore_index=True)


def vesta_correlation(connection: Connection, rows: int = 50_000, seed: int = 42) -> pd.DataFrame:
    """Return the absolute Pearson correlation between V columns on a fixed sample.

    The sample is chosen by hashing the identifier, so it does not depend on the
    number of threads. Pairs with little overlap are left empty.
    """
    columns = ", ".join(f'"{name}"::FLOAT AS "{name}"' for name in VESTA_COLUMNS)
    sample = connection.execute(
        f"SELECT {columns} FROM train_transaction "
        f"ORDER BY hash(TransactionID + {seed}) LIMIT {rows}"
    ).df()
    return sample.corr(min_periods=min(500, rows // 10)).abs()


def redundant_columns(correlation: pd.DataFrame, threshold: float = 0.95) -> list[str]:
    """Return the columns that an earlier column already represents."""
    matrix = correlation.to_numpy()
    kept: list[int] = []
    redundant = []
    for index, name in enumerate(correlation.columns):
        if kept and np.nanmax(np.append(matrix[index, kept], 0.0)) > threshold:
            redundant.append(str(name))
        else:
            kept.append(index)
    return redundant
