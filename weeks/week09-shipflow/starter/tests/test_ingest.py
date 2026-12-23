"""The loader must be safe to re-run, and must never leave a half-loaded day."""

from datetime import date

import pytest

from shipflow.ingest import connect, landed_days, load_customers, load_day

DAY = date(2026, 6, 3)


def count(con, day=None):
    if day is None:
        return con.execute("SELECT count(*) FROM raw.orders_feed").fetchone()[0]
    return con.execute(
        "SELECT count(*) FROM raw.orders_feed WHERE _file_date = ?", [day]
    ).fetchone()[0]


def test_fourteen_days_landed():
    assert len(landed_days()) == 14


def test_loading_a_day_twice_changes_nothing(warehouse, landing):
    con = connect(warehouse)
    first = load_day(con, DAY, landing)
    second = load_day(con, DAY, landing)
    assert first == second == count(con)


def test_days_accumulate(warehouse, landing):
    con = connect(warehouse)
    a = load_day(con, date(2026, 6, 1), landing)
    b = load_day(con, date(2026, 6, 2), landing)
    assert count(con) == a + b


def test_missing_day_is_a_clear_error(warehouse, landing):
    with pytest.raises(FileNotFoundError, match="2026-07-01"):
        load_day(connect(warehouse), date(2026, 7, 1), landing)


def test_a_broken_file_leaves_the_previous_load_untouched(warehouse, landing):
    con = connect(warehouse)
    before = load_day(con, DAY, landing)
    path = landing / "orders" / f"date={DAY}" / "orders.csv"
    path.write_text(path.read_text() + "not,a,valid,row,at,all\n")
    with pytest.raises(Exception):  # noqa: B017  (DuckDB raises a conversion error)
        load_day(con, DAY, landing)
    assert count(con, DAY) == before  # the DELETE was rolled back with the failed INSERT


def test_customers_full_refresh_is_idempotent(warehouse, landing):
    con = connect(warehouse)
    assert load_customers(con, landing) == load_customers(con, landing) == 800
