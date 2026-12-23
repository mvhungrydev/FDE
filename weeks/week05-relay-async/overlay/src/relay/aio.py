"""The async twin of ApiClient: same rules, but many requests can be in flight at once."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

import httpx

from relay.client import DEFAULT_TIMEOUT
from relay.errors import PermanentError, TransientError  # noqa: F401
from relay.jobs import Outcome, run_all  # noqa: F401
from relay.ratelimit import TokenBucket
from relay.retry import RetryPolicy, retry_after_seconds  # noqa: F401

log = logging.getLogger("relay")


class AsyncApiClient:
    """GET JSON with retries and backoff, optionally throttled by a TokenBucket."""

    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient,
        *,
        policy: RetryPolicy | None = None,
        limiter: TokenBucket | None = None,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._policy = policy or RetryPolicy()
        self._limiter = limiter
        self._timeout = timeout
        self._sleep = sleep
        self._rng = rng or random.Random()

    async def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        # TODO (Stage 4): the same decision order as ApiClient.get_json, minus tokens,
        # with `await` wherever it waits, plus: if there is a limiter, await
        # limiter.acquire() before EVERY attempt (retries spend tokens too).
        raise NotImplementedError

    async def fetch_many(self, paths: Iterable[str], *, concurrency: int) -> dict[str, Outcome]:
        """GET many paths at once. One failure never stops the rest."""
        # TODO (Stage 4): one run_all job per path, each calling self.get_json(path).
        # Careful with lambdas in a loop: see Lesson 2's late-binding trap.
        raise NotImplementedError

    async def _wait(self, attempt: int, retry_after: float | None, url: str, reason: str) -> None:
        delay = self._policy.delay(attempt, self._rng)
        if retry_after is not None:
            delay = max(delay, retry_after)
        log.warning("retrying %s after %s (attempt %d), waiting %.2fs", url, reason, attempt, delay)
        await self._sleep(delay)
