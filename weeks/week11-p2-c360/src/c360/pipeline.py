"""The whole pipeline: extract -> resolve -> dbt build. Safe to run again at any time.

uv run python -m c360.pipeline            # everything changed since last time
uv run python -m c360.pipeline --full     # forget the watermarks, reload all
"""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass

import httpx
import psycopg
from relay import ApiClient, RetryPolicy

from c360 import extract, resolve
from c360.config import Settings
from c360.transform import run_dbt

log = logging.getLogger("c360")


@dataclass
class ApiKey:
    """relay's TokenProvider for a static API key."""

    key: str

    def token(self) -> str:
        return self.key

    def invalidate(self) -> None:  # a static key cannot be refreshed
        pass


def run(settings: Settings, *, full: bool = False, http: httpx.Client | None = None) -> dict:
    started = time.monotonic()
    report: dict = {}
    con = extract.connect(settings.warehouse)
    try:
        if full:
            con.execute("DELETE FROM meta.watermarks")
        report["crm_customers"] = extract.load_crm(con, settings.landing / "crm_customers.csv")

        with psycopg.connect(settings.pg_dsn) as pg:
            report["accounts"] = extract.upsert(con, "accounts", extract.fetch_accounts(pg))
            since = extract.get_watermark(con, "shipments")
            report["shipments"] = extract.sync_incremental(
                con, "shipments", "shipments", extract.fetch_shipments(pg, since)
            )

        own_http = http is None
        http = http or httpx.Client()
        try:
            client = ApiClient(
                settings.helpdesk_url,
                http,
                auth=ApiKey(settings.helpdesk_key),
                policy=RetryPolicy(max_attempts=5),
            )
            since = extract.get_watermark(con, "tickets")
            report["tickets"] = extract.sync_incremental(
                con, "tickets", "tickets", extract.fetch_tickets(client, since)
            )
        finally:
            if own_http:
                http.close()

        report["resolve"] = resolve.run(con)
    finally:
        con.close()  # dbt opens the file next; DuckDB allows one writer at a time

    run_dbt("build", warehouse=settings.warehouse)
    report["seconds"] = round(time.monotonic() - started, 1)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="ignore watermarks, reload all")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    for key, value in run(Settings.from_env(), full=args.full).items():
        print(f"{key:>14}: {value}")


if __name__ == "__main__":
    main()
