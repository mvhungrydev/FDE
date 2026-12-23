"""End to end: ingest + dbt. Incremental runs must give the same answer as a full rebuild."""

import duckdb

from shipflow.ingest import connect, landed_days, load_customers, load_day
from shipflow.transform import run_dbt


def snapshot(path):
    with duckdb.connect(str(path)) as con:
        return {
            "fct": con.execute(
                "SELECT order_id, status, amount FROM main.fct_orders ORDER BY order_id"
            ).fetchall(),
            "daily": con.execute("SELECT * FROM main.daily_revenue ORDER BY order_date").fetchall(),
        }


def ingest(path, days):
    with connect(path) as con:
        load_customers(con)
        for day in days:
            load_day(con, day)


def test_incremental_equals_full_refresh(warehouse):
    days = landed_days()
    ingest(warehouse, days[:7])
    run_dbt("build", db=warehouse)  # first run: builds everything
    ingest(warehouse, days[7:])
    run_dbt("build", db=warehouse)  # second run: incremental
    incremental = snapshot(warehouse)
    run_dbt("build", "--full-refresh", db=warehouse)
    assert snapshot(warehouse) == incremental


def test_late_updates_reach_old_orders(warehouse):
    days = landed_days()
    ingest(warehouse, days[:3])
    run_dbt("build", db=warehouse)
    with duckdb.connect(str(warehouse)) as con:
        placed_early = con.execute(
            "SELECT count(*) FROM main.fct_orders WHERE status = 'placed'"
        ).fetchone()[0]
    ingest(warehouse, days[3:])
    run_dbt("build", db=warehouse)
    with duckdb.connect(str(warehouse)) as con:
        still_placed_from_day_1 = con.execute(
            "SELECT count(*) FROM main.fct_orders WHERE status = 'placed' "
            "AND order_date = DATE '2026-06-01'"
        ).fetchone()[0]
    assert placed_early > 0
    assert still_placed_from_day_1 < 5  # nearly every day-1 order has moved on since


def test_running_everything_twice_changes_nothing(warehouse):
    ingest(warehouse, landed_days())
    run_dbt("build", db=warehouse)
    once = snapshot(warehouse)
    ingest(warehouse, landed_days())
    run_dbt("build", db=warehouse)
    assert snapshot(warehouse) == once


def test_one_row_per_order_with_the_latest_status(warehouse):
    ingest(warehouse, landed_days())
    run_dbt("build", db=warehouse)
    with duckdb.connect(str(warehouse)) as con:
        raw_orders = con.execute("SELECT count(DISTINCT order_id) FROM raw.orders_feed").fetchone()[
            0
        ]
        mismatches = con.execute(
            """
            SELECT count(*) FROM main.fct_orders f
            JOIN (SELECT order_id, arg_max(status, updated_at) AS latest
                  FROM raw.orders_feed GROUP BY order_id) r USING (order_id)
            WHERE f.status <> r.latest
            """
        ).fetchone()[0]
        rows = con.execute("SELECT count(*) FROM main.fct_orders").fetchone()[0]
    assert rows == raw_orders == 2613
    assert mismatches == 0
