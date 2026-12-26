"""Semantic contracts of the tables.

Types and column names are enforced while reading the CSV files. These contracts
cover meaning: keys, domains and ranges. They only include rules whose violation
makes the data unusable; oddities worth knowing are reported by the EDA instead.
"""

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from bankguard.core.exceptions import DataError
from bankguard.data.catalog import MATCH_COLUMNS

_FOUND = ["Found", "NotFound"]


def _category(values: list[str], *, nullable: bool = True) -> pa.Column:
    return pa.Column(checks=pa.Check.isin(values), nullable=nullable)


_TRANSACTION_COLUMNS = {
    "TransactionID": pa.Column("int64", unique=True),
    "TransactionDT": pa.Column("int64", pa.Check.gt(0)),
    "TransactionAmt": pa.Column("float64", pa.Check.gt(0)),
    "ProductCD": _category(["W", "C", "R", "H", "S"], nullable=False),
    "card1": pa.Column("int64"),
    "card4": _category(["visa", "mastercard", "american express", "discover"]),
    "card6": _category(["debit", "credit", "debit or credit", "charge card"]),
    **{
        name: _category(["M0", "M1", "M2"] if name == "M4" else ["T", "F"])
        for name in MATCH_COLUMNS
    },
}
_IDENTITY_COLUMNS = {
    "TransactionID": pa.Column("int64", unique=True),
    "id_12": _category(_FOUND, nullable=False),
    "id_15": _category(["New", "Found", "Unknown"]),
    "id_16": _category(_FOUND),
    "id_28": _category(["New", "Found"]),
    "id_29": _category(_FOUND),
    "DeviceType": _category(["desktop", "mobile"]),
}

_LABEL = pa.Column("int64", pa.Check.isin([0, 1]))

CONTRACTS: dict[str, pa.DataFrameSchema] = {
    "train_transaction": pa.DataFrameSchema({**_TRANSACTION_COLUMNS, "isFraud": _LABEL}),
    "test_transaction": pa.DataFrameSchema(_TRANSACTION_COLUMNS),
    "train_identity": pa.DataFrameSchema(_IDENTITY_COLUMNS),
    "test_identity": pa.DataFrameSchema(_IDENTITY_COLUMNS),
    "creditcard": pa.DataFrameSchema(
        {
            "Time": pa.Column("int64", pa.Check.ge(0)),
            "Amount": pa.Column("float64", pa.Check.ge(0)),
            "Class": _LABEL,
        }
    ),
    "PS_20174392719_1491204439457_log": pa.DataFrameSchema(
        {
            "step": pa.Column("int64", pa.Check.ge(1)),
            "type": _category(
                ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"], nullable=False
            ),
            "amount": pa.Column("float64", pa.Check.ge(0)),
            "oldbalanceOrg": pa.Column("float64", pa.Check.ge(0)),
            "isFraud": _LABEL,
        }
    ),
}


def validate(table: str, frame: pd.DataFrame) -> None:
    """Check every rule of a table and report all the violations at once.

    Raises:
        DataError: With the broken rules and how many rows break each one.
    """
    try:
        CONTRACTS[table].validate(frame, lazy=True)
    except SchemaErrors as exc:
        broken = exc.failure_cases.groupby(["column", "check"], dropna=False).size()
        detail = "; ".join(f"{column}: {check} ({n} rows)" for (column, check), n in broken.items())
        raise DataError(f"{table} breaks its contract: {detail}") from exc
