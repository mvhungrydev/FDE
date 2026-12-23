"""A guard for SQL the agent writes itself (explore mode), parsed rather than pattern-matched."""

from __future__ import annotations

import sqlglot  # noqa: F401 - used in TODO 2
from sqlglot import exp  # noqa: F401 - used in TODO 2


class UnsafeSQL(ValueError):
    pass


def check(sql: str, allowed_tables: set[str], max_rows: int = 1000) -> str:
    """Return safe SQL (with a LIMIT) or raise UnsafeSQL."""
    # reads is allowed (CTE names are not tables); add or lower the LIMIT to max_rows
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as error:
        raise UnsafeSQL(f"could not parse: {error}") from error
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeSQL(f"expected one statement, got {len(statements)}")
    tree = statements[0]
    if not isinstance(tree, exp.Select | exp.Union):
        raise UnsafeSQL(f"only SELECT is allowed, got {tree.key.upper()}")
    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not table.name:
            raise UnsafeSQL("table functions are not allowed")
        if table.name not in ctes and table.name not in allowed_tables:
            raise UnsafeSQL(f"table {table.name!r} is not allowed")
    limit = tree.args.get("limit")
    current = int(limit.expression.this) if limit is not None else None
    if current is None or current > max_rows:
        tree = tree.limit(max_rows)
    return tree.sql(dialect="duckdb")
