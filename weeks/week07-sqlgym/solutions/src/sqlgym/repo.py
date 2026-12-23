"""Querying Postgres from Python: psycopg for plain SQL, SQLAlchemy Core for composed queries."""

from decimal import Decimal

import psycopg
from psycopg.rows import dict_row
from sqlalchemy import Engine, MetaData, Table, func, select

metadata = MetaData()


def customers_in_city(conn: psycopg.Connection, city: str) -> list[dict]:
    """Customers in one city, newest sign-ups first.

    The city is passed as a PARAMETER (%s), never pasted into the SQL string,
    so a value like "Dallas'; DROP TABLE customers; --" is just an odd city name.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT customer_id, name, segment, signup_date
            FROM customers
            WHERE lower(city) = lower(%s)
            ORDER BY signup_date DESC, customer_id
            """,
            (city,),
        )
        return cur.fetchall()


def top_customers(
    engine: Engine, *, limit: int = 10, segment: str | None = None, state: str | None = None
) -> list[dict]:
    """Biggest spenders (orders that weren't cancelled), optionally filtered.

    SQLAlchemy Core builds the query from Python objects, so optional filters
    are added with plain `if` statements instead of string concatenation.
    """
    customers = Table("customers", metadata, autoload_with=engine)
    orders = Table("orders", metadata, autoload_with=engine)
    items = Table("order_items", metadata, autoload_with=engine)

    spend = func.round(func.sum(items.c.quantity * items.c.unit_price), 2).label("total_spend")
    query = (
        select(customers.c.customer_id, customers.c.name, customers.c.segment, spend)
        .join(orders, orders.c.customer_id == customers.c.customer_id)
        .join(items, items.c.order_id == orders.c.order_id)
        .where(orders.c.status != "cancelled")
        .group_by(customers.c.customer_id, customers.c.name, customers.c.segment)
        .order_by(spend.desc(), customers.c.customer_id)
        .limit(limit)
    )
    if segment is not None:
        query = query.where(customers.c.segment == segment)
    if state is not None:
        query = query.where(customers.c.state == state.upper())

    with engine.connect() as connection:
        return [dict(row._mapping) for row in connection.execute(query)]


def total_spend(rows: list[dict]) -> Decimal:
    return sum((row["total_spend"] for row in rows), Decimal("0"))
