"""Fetch every customer from the flaky server and report what happened.

uv run python scripts/flaky_server.py          (in one terminal)
uv run python examples/fetch_customers.py      (in another)
"""

import logging
import time

import httpx

from relay import ApiClient, ClientCredentials, RetryPolicy

logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(name)s: %(message)s")

BASE = "http://127.0.0.1:8765"

with httpx.Client() as http:
    auth = ClientCredentials(f"{BASE}/oauth/token", "demo", "s3cret", http, skew=5)
    client = ApiClient(
        f"{BASE}/v1",
        http,
        auth=auth,
        policy=RetryPolicy(max_attempts=6, base_delay=0.2, max_delay=5),
        timeout=httpx.Timeout(1.0),
    )
    started = time.monotonic()
    customers = list(client.paginate("customers"))
    ids = [c["id"] for c in customers]
    print(f"\n{len(customers)} customers in {time.monotonic() - started:.1f}s")
    print(f"unique ids: {len(set(ids))}, first {ids[0]}, last {ids[-1]}")
