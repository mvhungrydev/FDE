"""A guard for SQL the agent writes itself (explore mode), parsed rather than pattern-matched."""

from __future__ import annotations

import sqlglot  # noqa: F401 - used in TODO 2
from sqlglot import exp  # noqa: F401 - used in TODO 2


class UnsafeSQL(ValueError):
    pass


def check(sql: str, allowed_tables: set[str], max_rows: int = 1000) -> str:
    """Return safe SQL (with a LIMIT) or raise UnsafeSQL."""
    # TODO 2: exactly one statement; it is a SELECT (a CTE is fine); every table it
    raise NotImplementedError("TODO 2")
