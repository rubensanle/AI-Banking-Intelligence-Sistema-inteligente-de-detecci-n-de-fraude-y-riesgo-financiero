"""Declarative description of the datasets the platform understands.

The catalog states what a file must look like. Types are declared instead of
inferred so that a malformed value fails instead of silently changing a column.
"""

import re
from dataclasses import dataclass
from typing import Literal

ColumnType = Literal["BIGINT", "DOUBLE", "VARCHAR"]

_HYPHENATED_ID = re.compile(r"^id-(\d{2})$")


@dataclass(frozen=True)
class Table:
    """One source file and the columns it must contain, in order."""

    name: str
    columns: dict[str, ColumnType]
    expected_rows: int | None = None

    @property
    def filename(self) -> str:
        """Name of the original CSV file."""
        return f"{self.name}.csv"


@dataclass(frozen=True)
class Dataset:
    """A group of tables that are ingested and validated together."""

    name: str
    tables: tuple[Table, ...]


def normalise_column(name: str) -> str:
    """Undo the naming mismatch between train (``id_01``) and test (``id-01``)."""
    return _HYPHENATED_ID.sub(r"id_\1", name)


def _numbered(prefix: str, last: int, width: int = 1) -> list[str]:
    return [f"{prefix}{number:0{width}d}" for number in range(1, last + 1)]


CARD_COLUMNS = _numbered("card", 6)
COUNT_COLUMNS = _numbered("C", 14)
DELTA_COLUMNS = _numbered("D", 15)
MATCH_COLUMNS = _numbered("M", 9)
VESTA_COLUMNS = _numbered("V", 339)
IDENTITY_COLUMNS = _numbered("id_", 38, width=2)

SECONDS_PER_DAY = 86_400

# Approximation of a customer: same card, same address and same first day of activity.
# D1 behaves like "days since the first transaction", so day - D1 is constant per customer.
ENTITY = (
    f"card1 || '|' || coalesce(addr1::VARCHAR, '?') || '|' || "
    f"(TransactionDT // {SECONDS_PER_DAY} - D1)::VARCHAR"
)

_TEXT = {
    "ProductCD",
    "card4",
    "card6",
    "P_emaildomain",
    "R_emaildomain",
    "DeviceType",
    "DeviceInfo",
    *MATCH_COLUMNS,
    *(f"id_{number}" for number in (12, 15, 16, 23, *range(27, 32), *range(33, 39))),
}
_INTEGER = {"TransactionID", "TransactionDT", "isFraud", "card1"}


def _typed(columns: list[str]) -> dict[str, ColumnType]:
    return {
        name: "VARCHAR" if name in _TEXT else "BIGINT" if name in _INTEGER else "DOUBLE"
        for name in columns
    }


_TRANSACTION = [
    "TransactionDT",
    "TransactionAmt",
    "ProductCD",
    *CARD_COLUMNS,
    "addr1",
    "addr2",
    "dist1",
    "dist2",
    "P_emaildomain",
    "R_emaildomain",
    *COUNT_COLUMNS,
    *DELTA_COLUMNS,
    *MATCH_COLUMNS,
    *VESTA_COLUMNS,
]
_IDENTITY = ["TransactionID", *IDENTITY_COLUMNS, "DeviceType", "DeviceInfo"]

# Row counts are those of the files published by Kaggle: a truncated download fails.
IEEE_CIS = Dataset(
    name="ieee-cis",
    tables=(
        Table("train_transaction", _typed(["TransactionID", "isFraud", *_TRANSACTION]), 590_540),
        Table("train_identity", _typed(_IDENTITY), 144_233),
        Table("test_transaction", _typed(["TransactionID", *_TRANSACTION]), 506_691),
        Table("test_identity", _typed(_IDENTITY), 141_907),
    ),
)

# The two datasets below never mix with the main one: their columns mean other things.
CREDIT_CARD = Dataset(
    name="credit-card-fraud",
    tables=(
        Table(
            "creditcard",
            {
                "Time": "BIGINT",
                **dict.fromkeys([*_numbered("V", 28), "Amount"], "DOUBLE"),
                "Class": "BIGINT",
            },
            284_807,
        ),
    ),
)
# Synthetic: a simulator wrote every row.
PAYSIM = Dataset(
    name="paysim",
    tables=(
        Table(
            "PS_20174392719_1491204439457_log",
            {
                "step": "BIGINT",
                "type": "VARCHAR",
                "amount": "DOUBLE",
                "nameOrig": "VARCHAR",
                "oldbalanceOrg": "DOUBLE",
                "newbalanceOrig": "DOUBLE",
                "nameDest": "VARCHAR",
                "oldbalanceDest": "DOUBLE",
                "newbalanceDest": "DOUBLE",
                "isFraud": "BIGINT",
                "isFlaggedFraud": "BIGINT",
            },
            6_362_620,
        ),
    ),
)
