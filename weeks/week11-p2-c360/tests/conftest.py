import os
from pathlib import Path

import httpx
import pytest
from relay import ApiClient, RetryPolicy

from c360 import extract, resolve
from c360.helpdesk import TicketStore, transport
from c360.pipeline import ApiKey
from c360.sources import make_world
from c360.transform import run_dbt

os.environ.setdefault("DO_NOT_TRACK", "1")
API_KEY = "test-key"


@pytest.fixture(scope="session")
def world():
    return make_world()


def helpdesk_client(store: TicketStore, *, fail_rate: float = 0.0) -> ApiClient:
    http = httpx.Client(transport=transport(store, API_KEY, fail_rate=fail_rate, seed=1))
    return ApiClient(
        "http://helpdesk.test",
        http,
        auth=ApiKey(API_KEY),
        policy=RetryPolicy(max_attempts=8),
        sleep=lambda _: None,
    )


@pytest.fixture(scope="session")
def built_warehouse(world, tmp_path_factory) -> Path:
    """A fully built warehouse, the way the pipeline builds it (Postgres rows come
    straight from the generator, so these tests need no database server)."""
    path = tmp_path_factory.mktemp("wh") / "warehouse.duckdb"
    con = extract.connect(path)
    extract.upsert(con, "crm_customers", world.crm_customers)
    extract.upsert(con, "accounts", world.accounts)
    extract.sync_incremental(con, "shipments", "shipments", world.shipments)
    client = helpdesk_client(TicketStore(world.tickets), fail_rate=0.2)
    extract.sync_incremental(con, "tickets", "tickets", extract.fetch_tickets(client, None))
    resolve.run(con)
    con.close()
    run_dbt("build", warehouse=path)
    return path


@pytest.fixture(scope="session")
def freshness_output(built_warehouse) -> str:
    """Runs straight after the build, before anything opens the warehouse read-only:
    dbt needs the write lock."""
    return run_dbt("source", "freshness", warehouse=built_warehouse)


@pytest.fixture(scope="session")
def warehouse(built_warehouse, freshness_output) -> Path:
    return built_warehouse
