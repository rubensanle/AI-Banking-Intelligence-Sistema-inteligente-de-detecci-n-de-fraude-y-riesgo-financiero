"""The alert rules of the warehouse, needed as a reference without PostgreSQL.

The thresholds repeat the variables of ``warehouse/dbt_project.yml``. A test checks that
both are equal and that they mark the same transactions.
"""

import duckdb
import pandas as pd

from bankguard.data.catalog import ENTITY

HIGH_AMOUNT = 500
NEW_CLIENT_HIGH_AMOUNT = 200
VELOCITY_WINDOW_SECONDS = 3600
VELOCITY_PREVIOUS_TRANSACTIONS = 2


def rule_alerts(connection: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Return, for each labelled transaction, its amount and whether any rule marks it."""
    return connection.execute(
        f"""
        WITH history AS (
            SELECT TransactionID, TransactionAmt, D1, addr1, {ENTITY} AS client,
                   count(*) OVER (
                       PARTITION BY {ENTITY} ORDER BY TransactionDT
                       RANGE BETWEEN {VELOCITY_WINDOW_SECONDS} PRECEDING AND 1 PRECEDING
                   ) AS previous
            FROM train_transaction
        )
        SELECT TransactionID, TransactionAmt::DOUBLE AS amount,
               TransactionAmt >= {HIGH_AMOUNT}
               OR (client IS NOT NULL AND previous >= {VELOCITY_PREVIOUS_TRANSACTIONS})
               OR (coalesce(D1 = 0, false) AND TransactionAmt >= {NEW_CLIENT_HIGH_AMOUNT})
               OR addr1 IS NULL AS rule_alert
        FROM history
        """
    ).df()
