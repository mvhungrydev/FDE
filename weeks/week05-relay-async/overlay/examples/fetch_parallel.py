"""Fetch customers 1..N one by one, four different ways, and compare.

uv run python scripts/flaky_server.py --quiet          (in one terminal)
uv run python examples/fetch_parallel.py 120           (in another)
"""

import asyncio
import logging
import sys
import time

import httpx

from relay import AsyncApiClient, RetryPolicy, TokenBucket

logging.basicConfig(level=logging.ERROR)  # hide the retry warnings: we count outcomes instead
BASE = "http://127.0.0.1:8765/v1/public"
POLICY = RetryPolicy(max_attempts=8, base_delay=0.2, max_delay=5)


async def trial(label: str, n: int, concurrency: int, limiter: TokenBucket | None) -> None:
    requests = 0

    async def count(request: httpx.Request) -> None:
        nonlocal requests
        requests += 1

    async with httpx.AsyncClient(event_hooks={"request": [count]}) as http:
        client = AsyncApiClient(BASE, http, policy=POLICY, limiter=limiter)
        started = time.perf_counter()
        results = await client.fetch_many(
            [f"customers/{i}" for i in range(1, n + 1)], concurrency=concurrency
        )
        elapsed = time.perf_counter() - started
    ok = sum(r.ok for r in results.values())
    print(f"{label:<34} {elapsed:6.1f}s  {ok:>4}/{n} ok  {requests:>4} requests sent")


async def main(n: int) -> None:
    await trial("one at a time", n, 1, None)
    await trial("50 at once, no limiter", n, 50, None)
    await trial("50 at once, limiter 18/s", n, 50, TokenBucket(18, 5))
    await trial("10 at once, limiter 18/s", n, 10, TokenBucket(18, 5))


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 120))
