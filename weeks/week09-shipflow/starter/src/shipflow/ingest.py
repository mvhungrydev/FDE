"""Load landing files into the warehouse's raw schema, safely re-runnable.

Idempotent: loading the same day twice leaves exactly the same rows as loading it
once, because each load first deletes that day's rows, in the same transaction.
"""

import os
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
LANDING = Path(os.environ.get("SHIPFLOW_LANDING", ROOT / "landing"))
WAREHOUSE = Path(os.environ.get("SHIPFLOW_DB", ROOT / "warehouse.duckdb"))

DDL = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.orders_feed (
    order_id     INTEGER NOT NULL,
    customer_id  INTEGER NOT NULL,
    ordered_at   TIMESTAMP NOT NULL,
    status       VARCHAR NOT NULL,
    amount       DECIMAL(10, 2) NOT NULL,
    updated_at   TIMESTAMP NOT NULL,
    _file_date   DATE NOT NULL,       -- which daily file the row came from
    _loaded_at   TIMESTAMP NOT NULL   -- when we loaded it
);
"""


def connect(path: Path = WAREHOUSE) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(path))
    con.execute(DDL)
    return con


def load_day(con: duckdb.DuckDBPyConnection, day: date, landing: Path = LANDING) -> int:
    """Replace one day's rows in raw.orders_feed with that day's file. Returns rows loaded."""
    path = landing / "orders" / f"date={day.isoformat()}" / "orders.csv"
    if not path.exists():
        raise FileNotFoundError(f"no landing file for {day}: {path}")
    # TODO (Stage 2): in ONE transaction (BEGIN / COMMIT, ROLLBACK on any error):
    #   1. DELETE this day's rows from raw.orders_feed (WHERE _file_date = ?)
    #   2. INSERT the file's rows via DuckDB's read_csv(?, header = true, columns = {...}),
    #      adding ?::DATE AS _file_date and now()::TIMESTAMP AS _loaded_at.
    #      Give read_csv explicit column types: order_id INTEGER, customer_id INTEGER,
    #      ordered_at TIMESTAMP, status VARCHAR, amount DECIMAL(10,2), updated_at TIMESTAMP.
    # Then return how many rows that day now has.
    raise NotImplementedError


def load_customers(con: duckdb.DuckDBPyConnection, landing: Path = LANDING) -> int:
    """Small reference table: replaced in full every time (also idempotent)."""
    con.execute(
        "CREATE OR REPLACE TABLE raw.customers AS SELECT * FROM read_csv(?, header = true)",
        [str(landing / "customers.csv")],
    )
    return con.execute("SELECT count(*) FROM raw.customers").fetchone()[0]


def landed_days(landing: Path = LANDING) -> list[date]:
    return sorted(
        date.fromisoformat(p.name.removeprefix("date="))
        for p in (landing / "orders").glob("date=*")
    )
