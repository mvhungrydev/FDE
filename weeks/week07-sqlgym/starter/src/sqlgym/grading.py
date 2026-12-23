"""Run a problem's SQL and turn the result into plain, comparable values."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
PROBLEMS = ROOT / "problems"
ANSWERS = ROOT / "answers"

SLOW_QUERY = """
SELECT occurred_at::date AS day, count(*) AS checkouts
FROM events
WHERE customer_id = 1234
  AND event_type = 'checkout'
  AND occurred_at >= timestamptz '2025-06-01 00:00:00+00'
  AND occurred_at <  timestamptz '2025-09-01 00:00:00+00'
GROUP BY day
ORDER BY day
"""


def query_text(path: Path) -> str:
    """The SQL in a problem file, without the comment lines."""
    lines = [line for line in path.read_text().splitlines() if not line.lstrip().startswith("--")]
    return "\n".join(lines).strip().rstrip(";")


def normalise(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, float):
        return round(value, 6)
    return value


def run(conn: psycopg.Connection, sql: str) -> dict:
    cursor = conn.execute(sql)
    columns = [c.name for c in cursor.description or []]
    rows = [[normalise(v) for v in row] for row in cursor.fetchall()]
    return {"columns": columns, "rows": rows}


def explain(conn: psycopg.Connection, sql: str) -> tuple[str, float]:
    """(plan text, execution time in ms) from EXPLAIN ANALYZE."""
    lines = [row[0] for row in conn.execute(f"EXPLAIN ANALYZE {sql}").fetchall()]
    ms = next(float(line.split()[2]) for line in lines if line.startswith("Execution Time"))
    return "\n".join(lines), ms
