"""Create the schema and load the ShipFast data.  Run: uv run python -m sqlgym.load"""

import gzip
import time
from pathlib import Path

import psycopg

from sqlgym import DATABASE_URL

ROOT = Path(__file__).resolve().parents[2]
TABLES = ["customers", "products", "orders", "order_items", "shipments", "tickets"]

# One million clickstream events, generated inside Postgres from arithmetic only,
# so every machine gets exactly the same rows.
EVENTS_SQL = """
INSERT INTO events (event_id, customer_id, event_type, occurred_at)
SELECT i,
       1 + (i * 104729) % 5000,
       (ARRAY['page_view', 'search', 'add_to_cart', 'checkout', 'support_chat'])
           [1 + ((i / 5000) * 3 + i) % 5],
       timestamptz '2025-01-01 00:00:00+00' + ((i * 37) % 47304000) * interval '1 second'
FROM generate_series(1::bigint, 1000000::bigint) AS i
"""


def main() -> None:
    started = time.perf_counter()
    with psycopg.connect(DATABASE_URL, options="-c timezone=UTC") as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text())
        for table in TABLES:
            with gzip.open(ROOT / "data" / f"{table}.csv.gz", "rb") as source:
                with conn.cursor().copy(
                    f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER)"
                ) as copy:
                    while chunk := source.read(1 << 16):
                        copy.write(chunk)
            print(f"loaded {table}")
        conn.execute(EVENTS_SQL)
        print("generated 1,000,000 events")
        conn.execute("ANALYZE")
    print(f"done in {time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
