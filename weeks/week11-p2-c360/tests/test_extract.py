from datetime import datetime, timedelta

import duckdb
import pytest

from c360 import extract
from c360.helpdesk import TicketStore
from tests.conftest import helpdesk_client


@pytest.fixture
def con():
    connection = extract.connect(":memory:")
    yield connection
    connection.close()


def count(con, table):
    return con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]


def test_upsert_twice_changes_nothing(con, world):
    extract.upsert(con, "shipments", world.shipments[:500])
    extract.upsert(con, "shipments", world.shipments[:500])
    assert count(con, "shipments") == 500


def test_upsert_replaces_changed_rows(con, world):
    rows = world.shipments[:10]
    extract.upsert(con, "shipments", rows)
    changed = {**rows[0], "status": "exception"}
    extract.upsert(con, "shipments", [changed])
    status = con.execute(
        "SELECT status FROM raw.shipments WHERE shipment_id = ?", [changed["shipment_id"]]
    ).fetchall()
    assert status == [("exception",)] and count(con, "shipments") == 10


def test_a_bad_row_rolls_back_the_whole_batch(con, world):
    extract.upsert(con, "shipments", world.shipments[:5])
    bad = [
        {**world.shipments[0], "status": "exception"},
        {**world.shipments[1], "created_at": "not a timestamp"},
    ]
    with pytest.raises(duckdb.Error):
        extract.upsert(con, "shipments", bad)
    assert count(con, "shipments") == 5
    status = con.execute(
        "SELECT status FROM raw.shipments WHERE shipment_id = ?",
        [world.shipments[0]["shipment_id"]],
    ).fetchone()[0]
    assert status == world.shipments[0]["status"]


def test_watermark_follows_committed_batches(con, world):
    rows = sorted(world.shipments[:1000], key=lambda r: r["updated_at"])
    extract.sync_incremental(con, "shipments", "shipments", rows, batch_size=300)
    assert extract.get_watermark(con, "shipments") == datetime.fromisoformat(rows[-1]["updated_at"])


def test_watermark_never_moves_backwards(con):
    extract.set_watermark(con, "x", datetime(2026, 9, 1))
    extract._commit_batch(
        con,
        "x",
        "tickets",
        [
            {
                "ticket_id": "T-1",
                "requester_email": "a@b.com",
                "subject": "s",
                "topic": "t",
                "shipment_id": None,
                "status": "open",
                "priority": "low",
                "created_at": "2026-01-01T00:00:00",
                "updated_at": "2026-01-01T00:00:00",
            }
        ],
    )
    assert extract.get_watermark(con, "x") == datetime(2026, 9, 1)


def test_tickets_survive_a_flaky_api(con, world):
    client = helpdesk_client(TicketStore(world.tickets), fail_rate=0.3)
    n = extract.sync_incremental(con, "tickets", "tickets", extract.fetch_tickets(client, None))
    assert n == 2500 and count(con, "tickets") == 2500


def test_incremental_tickets_fetch_only_recent_changes(con, world):
    store = TicketStore(world.tickets)
    extract.sync_incremental(
        con, "tickets", "tickets", extract.fetch_tickets(helpdesk_client(store), None)
    )
    mark = extract.get_watermark(con, "tickets")
    changed = {
        **world.tickets[0],
        "status": "solved",
        "updated_at": (mark + timedelta(hours=1)).isoformat(),
    }
    store.upsert(changed)
    fetched = list(extract.fetch_tickets(helpdesk_client(store), mark))
    assert changed["ticket_id"] in {t["ticket_id"] for t in fetched}
    assert len(fetched) < 10  # the new change plus whatever sits inside the overlap


def test_load_crm_from_csv(con, world, tmp_path):
    import csv

    path = tmp_path / "crm.csv"
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(world.crm_customers[0]))
        writer.writeheader()
        writer.writerows(world.crm_customers)
    assert extract.load_crm(con, path) == 1200
    assert extract.load_crm(con, path) == 1200
    assert count(con, "crm_customers") == 1200
