"""Querying Postgres from Python: psycopg for plain SQL, SQLAlchemy Core for composed queries."""

from decimal import Decimal

import psycopg
from psycopg.rows import dict_row  # noqa: F401
from sqlalchemy import Engine, MetaData, Table, func, select  # noqa: F401

metadata = MetaData()


def customers_in_city(conn: psycopg.Connection, city: str) -> list[dict]:
    """Customers in one city, newest sign-ups first.

    The city is passed as a PARAMETER (%s), never pasted into the SQL string,
    so a value like "Dallas'; DROP TABLE customers; --" is just an odd city name.
    """
    # TODO (Stage 6): with a dict_row cursor, run a SELECT that passes `city` as a
    # %s parameter (never an f-string), matching on lower(city) = lower(%s),
    # ordered by signup_date DESC, customer_id. Return cur.fetchall().
    raise NotImplementedError


def top_customers(
    engine: Engine, *, limit: int = 10, segment: str | None = None, state: str | None = None
) -> list[dict]:
    """Biggest spenders (orders that weren't cancelled), optionally filtered.

    SQLAlchemy Core builds the query from Python objects, so optional filters
    are added with plain `if` statements instead of string concatenation.
    """
    # TODO (Stage 6): reflect the customers, orders and order_items tables with
    # Table(name, metadata, autoload_with=engine), build the same query as problem 03
    # with select(...).join(...).where(...).group_by(...).order_by(...).limit(...),
    # add the optional segment and state filters with plain `if`s, then run it and
    # return [dict(row._mapping) for row in ...].
    raise NotImplementedError


def total_spend(rows: list[dict]) -> Decimal:
    return sum((row["total_spend"] for row in rows), Decimal("0"))
