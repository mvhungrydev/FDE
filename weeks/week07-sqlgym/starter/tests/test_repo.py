"""Tests for sqlgym.repo (Stage 6). They run against the loaded database."""

from decimal import Decimal

from sqlgym.repo import customers_in_city, top_customers, total_spend


def test_customers_in_city_ignores_case(conn):
    upper = customers_in_city(conn, "AUSTIN")
    lower = customers_in_city(conn, "austin")
    assert upper == lower
    assert len(upper) > 100
    assert {"customer_id", "name", "segment", "signup_date"} <= set(upper[0])


def test_customers_in_city_is_injection_safe(conn):
    hostile = "Dallas' OR '1'='1"
    assert customers_in_city(conn, hostile) == []
    assert conn.execute("SELECT count(*) FROM customers").fetchone()[0] == 5000


def test_top_customers_matches_problem_03(engine, conn):
    rows = top_customers(engine, limit=3)
    assert [r["customer_id"] for r in rows] == [1475, 820, 2751]
    assert rows[0]["total_spend"] == Decimal("35907.91")


def test_top_customers_filters(engine):
    rows = top_customers(engine, limit=5, segment="enterprise", state="tx")
    assert len(rows) == 5
    assert all(r["segment"] == "enterprise" for r in rows)
    spends = [r["total_spend"] for r in rows]
    assert spends == sorted(spends, reverse=True)


def test_total_spend():
    assert total_spend(
        [{"total_spend": Decimal("1.10")}, {"total_spend": Decimal("2.20")}]
    ) == Decimal("3.30")
