"""Measurements checked against cases that can be solved by hand."""

from collections.abc import Iterator

import duckdb
import numpy as np
import pandas as pd
import pytest

from bankguard.data.catalog import SECONDS_PER_DAY as DAY
from bankguard.eda import profiling


@pytest.fixture
def connection() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as database:
        yield database


def test_wilson_interval_matches_a_known_value_and_never_leaves_the_range() -> None:
    low, high = profiling.wilson_interval(pd.Series([10, 0]), pd.Series([100, 5]))

    # Reference: Wilson interval for 10/100 at 95 %.
    assert low[0] == pytest.approx(0.0552, abs=1e-4)
    assert high[0] == pytest.approx(0.1744, abs=1e-4)
    assert low[1] == pytest.approx(0, abs=1e-12)
    assert high[1] < 1


def test_rank_auc_equals_the_definition_with_ties_and_missing_values() -> None:
    generator = np.random.default_rng(0)
    values = generator.integers(0, 6, 300).astype(np.float32)
    values[::7] = np.nan
    is_fraud = generator.random(300) < 0.3

    fraud = values[is_fraud & ~np.isnan(values)][:, None]
    legitimate = values[~is_fraud & ~np.isnan(values)][None, :]
    expected = ((fraud > legitimate) + 0.5 * (fraud == legitimate)).mean()

    assert profiling.rank_auc(values, is_fraud) == pytest.approx(expected)


def test_rank_auc_is_undefined_with_a_single_class() -> None:
    assert np.isnan(profiling.rank_auc(np.ones(3, dtype=np.float32), np.ones(3, dtype=bool)))


def test_rate_after_fraud_only_looks_at_the_past(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        f"""
        CREATE TABLE labelled AS FROM (VALUES
            (1, 0, 0, 'a'),               -- before any fraud
            (2, {DAY}, 1, 'a'),           -- first fraud: no previous one
            (3, {DAY} + 60, 1, 'a'),      -- one minute later
            (4, {DAY * 11}, 0, 'a'),      -- ten days later
            (5, {DAY * 11}, 0, 'b'),      -- another customer
            (6, {DAY * 12}, 1, NULL)      -- unknown customer: ignored
        ) AS t(TransactionID, TransactionDT, isFraud, entity)
        """
    )

    frame = profiling.fraud_rate_after_fraud(connection).set_index("since_last_fraud")

    assert frame["transactions"].to_dict() == {
        "Sin fraude previo": 3,
        "< 1 día": 1,
        "7-30 días": 1,
    }
    assert frame.loc["< 1 día", "fraud_rate"] == 1
    assert frame.loc["Sin fraude previo", "fraud_rate"] == pytest.approx(1 / 3)


def test_duplicates_separate_exact_rows_from_contradictory_labels(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    connection.execute(
        """
        CREATE TABLE train_transaction AS FROM (VALUES
            (1, 0, 100, 5.0), (2, 0, 100, 5.0),   -- identical except for the key
            (3, 1, 200, 5.0),                     -- same content, other label
            (4, 0, 300, 8.0)
        ) AS t(TransactionID, isFraud, TransactionDT, TransactionAmt)
        """
    )

    assert profiling.duplicates(connection) == {
        "exact_rows": 1,
        "repeated_groups": 1,
        "repeated_rows": 3,
        "conflicting_groups": 1,
    }


def test_redundant_columns_keep_one_representative_per_group() -> None:
    names = ["a", "b", "c"]
    correlation = pd.DataFrame(
        [[1, 0.99, np.nan], [0.99, 1, 0.1], [np.nan, 0.1, 1]], index=names, columns=names
    )

    assert profiling.redundant_columns(correlation) == ["b"]


def test_query_without_rows_is_an_error(connection: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(ValueError, match="no rows"):
        profiling.query_row(connection, "SELECT 1 WHERE false")


def test_amounts_are_added_exactly(connection: duckdb.DuckDBPyConnection) -> None:
    """A floating-point sum depends on the order, which changes between parallel runs."""
    connection.execute(
        "CREATE TABLE labelled AS SELECT 'x' AS card, 0.1::DOUBLE AS TransactionAmt, 1 AS isFraud, "
        "range AS TransactionID FROM range(10)"
    )

    plain = connection.execute("SELECT sum(TransactionAmt) FROM labelled").fetchall()
    assert plain != [(1.0,)]  # Reason for the exact arithmetic.
    assert profiling.fraud_rate_by(connection, "card")["fraud_amount"].tolist() == [1.0]


def test_segments_of_equal_size_have_a_fixed_order(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        "CREATE TABLE labelled AS SELECT md5(range::VARCHAR) AS card, "
        "5.0 AS TransactionAmt, 0 AS isFraud FROM range(1000)"
    )

    assert profiling.fraud_rate_by(connection, "card")["segment"].is_monotonic_increasing


def test_client_agreement_prefers_the_key_that_separates_two_people(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    # Two people share card and address, and take turns. D3 follows each one of them.
    connection.execute(
        f"""
        CREATE TABLE train_transaction AS
        SELECT i AS TransactionID, (10 + i) * {DAY} AS TransactionDT, 1 AS card1, 5.0 AS addr1,
               (i - i % 2)::DOUBLE AS D1, CASE WHEN i >= 2 THEN 2.0 END AS D3,
               'a.example' AS P_emaildomain,
               {", ".join(f"NULL::VARCHAR AS card{n}" for n in range(2, 7))}
        FROM range(8) AS t(i)
        """
    )
    connection.execute("CREATE TABLE test_transaction AS FROM train_transaction LIMIT 0")

    agreement = profiling.client_agreement(connection)

    assert agreement["card1"] == 0
    assert agreement["card1, addr1, first day"] == 1
