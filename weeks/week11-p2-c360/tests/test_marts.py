from datetime import date, datetime

import duckdb
import pytest


@pytest.fixture(scope="module")
def wh(warehouse):
    con = duckdb.connect(str(warehouse), read_only=True)
    yield con
    con.close()


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_every_crm_customer_once_plus_billing_only(wh, world):
    assert one(wh, "SELECT count(*) FROM marts.dim_customers WHERE source = 'crm'") == 1200
    billing_only = one(wh, "SELECT count(*) FROM marts.dim_customers WHERE source='billing_only'")
    linked = one(wh, "SELECT count(*) FROM resolved.customer_links")
    assert billing_only == len(world.accounts) - linked


def test_every_shipment_has_a_customer(wh):
    assert one(wh, "SELECT count(*) FROM marts.fct_shipments WHERE customer_key IS NULL") == 0
    assert one(wh, "SELECT count(*) FROM marts.fct_shipments") == 12636


def test_late_flag_matches_the_definition(wh, world):
    as_of = max(datetime.fromisoformat(s["created_at"]) for s in world.shipments).date()
    expected = 0
    for s in world.shipments:
        promised = date.fromisoformat(s["promised_date"])
        if s["status"] == "cancelled":
            continue
        if s["delivered_at"]:
            expected += datetime.fromisoformat(s["delivered_at"]).date() > promised
        else:
            expected += as_of > promised
    assert one(wh, "SELECT count(*) FROM marts.fct_shipments WHERE is_late") == expected


def test_customer_360_adds_up(wh):
    total_open = one(wh, "SELECT sum(open_shipments) FROM marts.customer_360")
    assert total_open == one(wh, "SELECT count(*) FROM marts.fct_shipments WHERE is_open")


def test_sources_are_fresh(freshness_output):
    assert freshness_output.count("PASS freshness of raw.") == 4
