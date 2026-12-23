"""Get all three sources into the DuckDB warehouse's `raw` schema, incrementally.

Every load is an upsert keyed on the source's id, inside one transaction, and
moves a watermark only after the rows are safely in. Run it twice, get the same
warehouse. Kill it halfway, and the next run picks up where the last good one ended.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
from relay import ApiClient

OVERLAP = timedelta(minutes=10)  # re-read a little: clocks and commits are never exact

COLUMNS = {
    "crm_customers": {
        "crm_id": "VARCHAR",
        "company": "VARCHAR",
        "contact_email": "VARCHAR",
        "city": "VARCHAR",
        "tier": "VARCHAR",
        "updated_at": "TIMESTAMP",
    },
    "accounts": {
        "account_no": "VARCHAR",
        "account_name": "VARCHAR",
        "billing_email": "VARCHAR",
        "city": "VARCHAR",
    },
    "shipments": {
        "shipment_id": "VARCHAR",
        "account_no": "VARCHAR",
        "origin": "VARCHAR",
        "destination": "VARCHAR",
        "carrier": "VARCHAR",
        "status": "VARCHAR",
        "promised_date": "DATE",
        "created_at": "TIMESTAMP",
        "delivered_at": "TIMESTAMP",
        "updated_at": "TIMESTAMP",
    },
    "tickets": {
        "ticket_id": "VARCHAR",
        "requester_email": "VARCHAR",
        "subject": "VARCHAR",
        "topic": "VARCHAR",
        "shipment_id": "VARCHAR",
        "status": "VARCHAR",
        "priority": "VARCHAR",
        "created_at": "TIMESTAMP",
        "updated_at": "TIMESTAMP",
    },
}
KEYS = {
    "crm_customers": "crm_id",
    "accounts": "account_no",
    "shipments": "shipment_id",
    "tickets": "ticket_id",
}


def connect(path: str | Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute("CREATE SCHEMA IF NOT EXISTS meta")
    for table, columns in COLUMNS.items():
        cols = ", ".join(f"{name} {kind}" for name, kind in columns.items())
        con.execute(f"CREATE TABLE IF NOT EXISTS raw.{table} ({cols}, _loaded_at TIMESTAMPTZ)")
    con.execute(
        "CREATE TABLE IF NOT EXISTS meta.watermarks (source VARCHAR PRIMARY KEY, value TIMESTAMP)"
    )
    return con


def upsert(con: duckdb.DuckDBPyConnection, table: str, rows: Iterable[dict[str, Any]]) -> int:
    """Replace any existing rows with the same key, add the rest. All or nothing."""
    rows = list(rows)
    if not rows:
        return 0
    columns = list(COLUMNS[table])
    key = KEYS[table]
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(
            f"DELETE FROM raw.{table} WHERE {key} IN (SELECT unnest(?))", [[r[key] for r in rows]]
        )
        row_sql = "(" + ", ".join("?" for _ in columns) + ", now())"
        for start in range(0, len(rows), 500):  # many rows per INSERT: far faster than one each
            chunk = rows[start : start + 500]
            con.execute(
                f"INSERT INTO raw.{table} ({', '.join(columns)}, _loaded_at) VALUES "
                + ", ".join([row_sql] * len(chunk)),
                [r.get(c) for r in chunk for c in columns],
            )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return len(rows)


def get_watermark(con: duckdb.DuckDBPyConnection, source: str) -> datetime | None:
    row = con.execute("SELECT value FROM meta.watermarks WHERE source = ?", [source]).fetchone()
    return None if row is None else row[0]


def set_watermark(con: duckdb.DuckDBPyConnection, source: str, value: datetime) -> None:
    con.execute(
        "INSERT INTO meta.watermarks VALUES (?, ?) "
        "ON CONFLICT (source) DO UPDATE SET value = excluded.value",
        [source, value],
    )


def _max_updated(rows: list[dict[str, Any]]) -> datetime | None:
    values = [r["updated_at"] for r in rows]
    if not values:
        return None
    latest = max(values)
    return latest if isinstance(latest, datetime) else datetime.fromisoformat(latest)


# --- CRM: a nightly CSV export, small enough to reload whole ----------------------
def load_crm(con: duckdb.DuckDBPyConnection, path: str | Path) -> int:
    with open(path, newline="", encoding="utf-8") as handle:
        return upsert(con, "crm_customers", csv.DictReader(handle))


# --- Ops database: PostgreSQL, read-only, no CDC, so we poll updated_at -----------
SHIPMENTS_SQL = """
    SELECT shipment_id, account_no, origin, destination, carrier, status,
           promised_date, created_at, delivered_at, updated_at
    FROM ops.shipments
    WHERE updated_at > %(since)s
    ORDER BY updated_at, shipment_id
"""


def fetch_shipments(pg_conn: Any, since: datetime | None) -> Iterator[dict[str, Any]]:
    """Stream changed shipments from Postgres in batches (a server-side cursor)."""
    start = (since - OVERLAP) if since else datetime(1970, 1, 1)
    with pg_conn.cursor(name="shipments_since") as cur:
        cur.itersize = 2000
        cur.execute(SHIPMENTS_SQL, {"since": start})
        columns = [d.name for d in cur.description]
        for record in cur:
            yield dict(zip(columns, record, strict=True))


def fetch_accounts(pg_conn: Any) -> list[dict[str, Any]]:
    with pg_conn.cursor() as cur:
        cur.execute("SELECT account_no, account_name, billing_email, city FROM ops.accounts")
        columns = [d.name for d in cur.description]
        return [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]


# --- Helpdesk: REST API through relay (P1), cursor-paginated ------------------------
def fetch_tickets(client: ApiClient, since: datetime | None) -> Iterator[dict[str, Any]]:
    params: dict[str, Any] = {"limit": 200}
    if since is not None:
        params["updated_since"] = (since - OVERLAP).isoformat()
    yield from client.paginate("/v1/tickets", params)


def sync_incremental(
    con: duckdb.DuckDBPyConnection,
    source: str,
    table: str,
    rows: Iterable[dict[str, Any]],
    batch_size: int = 2000,
) -> int:
    """Upsert in batches, moving the watermark after each committed batch."""
    total, batch = 0, []
    for row in rows:
        batch.append(row)
        if len(batch) >= batch_size:
            total += _commit_batch(con, source, table, batch)
            batch = []
    total += _commit_batch(con, source, table, batch)
    return total


def _commit_batch(con, source: str, table: str, batch: list[dict[str, Any]]) -> int:
    if not batch:
        return 0
    count = upsert(con, table, batch)
    latest = _max_updated(batch)
    current = get_watermark(con, source)
    if latest and (current is None or latest > current):
        set_watermark(con, source, latest)
    return count
