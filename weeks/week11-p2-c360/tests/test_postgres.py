"""Against the real ops database. Run tools/make_sources.py first; skipped without it."""

import psycopg
import pytest

from c360 import extract
from c360.config import Settings

pytestmark = pytest.mark.pg


@pytest.fixture(scope="module")
def pg():
    try:
        conn = psycopg.connect(Settings.from_env().pg_dsn, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc}")
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('ops.shipments')")
        if cur.fetchone()[0] is None:
            pytest.skip("ops.shipments missing: run tools/make_sources.py")
    yield conn
    conn.close()


def test_full_extract(pg):
    rows = list(extract.fetch_shipments(pg, None))
    assert len(rows) == 12636
    assert rows == sorted(rows, key=lambda r: (r["updated_at"], r["shipment_id"]))


def test_incremental_extract_sees_a_new_change(pg):
    with pg.cursor() as cur:
        cur.execute("SELECT max(updated_at) FROM ops.shipments")
        mark = cur.fetchone()[0]
        cur.execute(
            "UPDATE ops.shipments SET status = 'exception', updated_at = %s "
            "WHERE shipment_id = 'SH-0000001'",
            [mark.replace(year=mark.year + 1)],
        )
    try:
        rows = list(extract.fetch_shipments(pg, mark))
        assert "SH-0000001" in {r["shipment_id"] for r in rows}
        assert len(rows) < 20
    finally:
        pg.rollback()  # leave the customer's data as we found it


def test_accounts(pg):
    assert len(extract.fetch_accounts(pg)) == 1200
