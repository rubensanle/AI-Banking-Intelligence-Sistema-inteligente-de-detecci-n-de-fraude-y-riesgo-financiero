"""The features must be correct and may only know the past.

None of these relations contains the label: a feature that read it would fail.
"""

import re

import duckdb
import numpy as np
import pandas as pd
import pytest

from bankguard.data.catalog import IEEE_CIS
from bankguard.data.catalog import SECONDS_PER_DAY as DAY
from bankguard.features.build import compute, select_features
from bankguard.features.catalog import FEATURES, METADATA, NOT_OFFERED, ORIGINS

HOUR = 3600
START = 40 * DAY


_DEVICE = ("DeviceInfo", "id_30", "id_31", "id_33")


def engineer(transactions: pd.DataFrame, identities: pd.DataFrame | None = None) -> pd.DataFrame:
    """Calculate the historical features of some transactions, indexed by identifier."""
    if identities is None:
        identities = pd.DataFrame({"TransactionID": pd.Series(dtype="int64")})
    defaults = {
        "transactions": {
            "TransactionAmt": "10.0::DOUBLE",
            "ProductCD": "'W'",
            "card1": "1::BIGINT",
            "addr1": "10.0::DOUBLE",
            "P_emaildomain": "'a.example'",
            "R_emaildomain": "NULL::VARCHAR",
        },
        "identities": dict.fromkeys(_DEVICE, "NULL::VARCHAR"),
    }
    with duckdb.connect() as connection:
        for name, frame in {"transactions": transactions, "identities": identities}.items():
            connection.register("given", frame)
            absent = {c: value for c, value in defaults[name].items() if c not in frame}
            extra = "".join(f", {value} AS {column}" for column, value in absent.items())
            connection.execute(f"CREATE TABLE {name} AS SELECT *{extra} FROM given")
            connection.unregister("given")
        compute(connection)
        result = connection.execute("FROM engineered ORDER BY TransactionID").df()
    return result.set_index("TransactionID")


def same_client(seconds: list[int], **columns: object) -> pd.DataFrame:
    """Create transactions of one client, whose first day of activity is constant."""
    frame = pd.DataFrame({"TransactionDT": seconds, **columns})
    frame["TransactionID"] = np.arange(1, len(frame) + 1)
    frame["D1"] = (frame["TransactionDT"] // DAY - START // DAY).astype(float)
    return frame


@pytest.fixture(scope="module")
def random_history() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create artificial transactions with few cards, so that they repeat and coincide."""
    generator = np.random.default_rng(7)
    rows = 400
    seconds = np.sort(START + generator.integers(0, 45 * 24, rows) * HOUR)
    transactions = pd.DataFrame(
        {
            "TransactionID": np.arange(1, rows + 1),
            "TransactionDT": seconds,
            "TransactionAmt": generator.choice([5.0, 20.5, 33.123, 100.0], rows),
            "ProductCD": generator.choice(["W", "C"], rows),
            "card1": generator.integers(1, 5, rows),
            "addr1": generator.choice([10.0, 20.0, np.nan], rows),
            "D1": seconds // DAY - 40.0 - generator.integers(0, 2, rows),
            "P_emaildomain": generator.choice(["gmail", "gmail.com", "b.example"], rows),
        }
    )
    transactions.loc[::25, "D1"] = np.nan
    identities = transactions.loc[::2, ["TransactionID"]].copy()
    identities["DeviceInfo"] = generator.choice(["x", "y", "z"], len(identities))
    return transactions, identities


def test_history_of_a_client_solved_by_hand() -> None:
    transactions = same_client(
        [START, START + 1800, START + 2 * HOUR, START + 3 * DAY, START + 34 * DAY],
        TransactionAmt=[10.0, 30.0, 30.0, 70.0, 5.0],
        ProductCD=["W", "W", "C", "W", "W"],
    )

    result = engineer(transactions)

    assert result["client"].nunique() == 1
    assert result["client_count_1h"].tolist() == [0, 1, 0, 0, 0]
    assert result["client_count_24h"].tolist() == [0, 1, 2, 0, 0]
    assert result["client_count_30d"].tolist() == [0, 1, 2, 3, 0]  # The last one is too late.
    assert result["client_amount_24h"].tolist() == [0, 10, 40, 0, 0]
    assert result["client_hours_since_previous"].tolist()[1:4] == [0.5, 1.5, 70.0]
    assert result["client_same_amount_30d"].tolist() == [0, 0, 1, 0, 0]
    assert result["client_new_product"].tolist()[1:4] == [0, 1, 0]
    assert result["client_amount_ratio_30d"].tolist()[1:4] == pytest.approx([3, 1.5, 3])
    # Earlier amounts 10, 30 and 30: mean 23.33 and deviation 9.43.
    assert result.loc[4, "client_amount_deviation_30d"] == pytest.approx(46.667 / 10.428, abs=1e-3)
    unknown = ["client_hours_since_previous", "client_amount_ratio_30d", "client_new_product"]
    assert result.loc[[1, 5], unknown].isna().all(axis=None)


def test_transactions_of_the_same_second_do_not_see_each_other() -> None:
    result = engineer(same_client([START, START, START + 1]))

    assert result["client_count_1h"].tolist() == [0, 0, 2]
    assert result["card_count_1h"].tolist() == [0, 0, 2]


def test_every_window_matches_its_definition(
    random_history: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    """Compare the SQL with a slow and literal calculation that shares no code with it."""
    transactions, identities = random_history
    result = engineer(transactions, identities)
    numbers = result.select_dtypes("number").astype("float64")
    data = transactions.merge(identities, how="left").set_index("TransactionID")
    data["email"] = data["P_emaildomain"].replace("gmail", "gmail.com")
    first_day = data["TransactionDT"] // DAY - data["D1"]
    data["client"] = [
        None if pd.isna(first) else f"{card} {address} {first}"
        for card, address, first in zip(data["card1"], data["addr1"], first_day, strict=True)
    ]

    for key, row in zip(data.index.tolist(), data.to_dict("records"), strict=True):
        elapsed = row["TransactionDT"] - data["TransactionDT"]
        past = data[(elapsed >= 1) & (elapsed <= 30 * DAY)]
        day = past[elapsed[past.index] <= DAY]
        card, card_day = past[past["card1"] == row["card1"]], day[day["card1"] == row["card1"]]
        expected = {
            "card_count_24h": len(card_day),
            "card_clients_24h": card_day["client"].nunique(),
            "card_share_30d": len(card) / len(past) if len(past) else np.nan,
            "email_share_30d": (past["email"] == row["email"]).mean() if len(past) else np.nan,
        }
        if not pd.isna(row["addr1"]):
            known = card["addr1"].dropna()
            expected["card_new_address"] = (
                float(row["addr1"] not in set(known)) if len(known) else np.nan
            )
        if not pd.isna(row["client"]):
            client = past[past["client"] == row["client"]]
            expected["client_count_30d"] = len(client)
            expected["client_amount_mean_30d"] = client["TransactionAmt"].mean()
            expected["client_new_email"] = (
                float(row["email"] not in set(client["email"])) if len(client) else np.nan
            )
            devices = client["DeviceInfo"].dropna()
            if not pd.isna(row["DeviceInfo"]):
                expected["client_new_device"] = (
                    float(row["DeviceInfo"] not in set(devices)) if len(devices) else np.nan
                )
        if not pd.isna(row["DeviceInfo"]):
            same_device = day[day["DeviceInfo"] == row["DeviceInfo"]]
            expected["device_count_24h"] = len(same_device)
            expected["device_cards_24h"] = same_device["card1"].nunique()
        actual = numbers.loc[key, list(expected)].to_dict()
        assert actual == pytest.approx(expected, nan_ok=True), key


@pytest.mark.parametrize("change", ["removed", "altered"])
def test_the_future_does_not_change_the_past(
    random_history: tuple[pd.DataFrame, pd.DataFrame], change: str
) -> None:
    transactions, identities = random_history
    original = engineer(transactions, identities)

    for cut in transactions["TransactionDT"].quantile([0.2, 0.5, 0.8]).astype(int):
        future = transactions["TransactionDT"] > cut
        if change == "removed":
            other = transactions[~future]
        else:
            other = transactions.copy()
            other.loc[future, "TransactionAmt"] = 9999.0
            other.loc[future, "card1"] = 1
            other.loc[future, "addr1"] = 10.0
            other.loc[future, "P_emaildomain"] = "future.example"
        devices = identities[identities["TransactionID"].isin(other["TransactionID"])]
        past = transactions.loc[~future, "TransactionID"]

        # Identical and not just similar: the sums are exact.
        pd.testing.assert_frame_equal(
            engineer(other, devices).loc[past], original.loc[past], check_exact=True
        )


def test_every_source_column_is_offered_or_its_absence_explained() -> None:
    query = select_features()
    source = {name for table in IEEE_CIS.tables for name in table.columns}
    engineered = {"P_emaildomain", "R_emaildomain"}  # Cleaned in features.sql.

    unused = {name for name in source if not re.search(rf"\b{name}\b", query)}
    assert unused - engineered <= NOT_OFFERED.keys()


def test_identifiers_and_label_are_not_features() -> None:
    names = [feature.name for feature in FEATURES]

    assert len(names) == len(set(names))
    assert not set(names) & {*METADATA, *NOT_OFFERED}
    assert not any("isFraud" in f.expression or "is_fraud" in f.expression for f in FEATURES)
    assert {feature.group for feature in FEATURES} == ORIGINS.keys()
