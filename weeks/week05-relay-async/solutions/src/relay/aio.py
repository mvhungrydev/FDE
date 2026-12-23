"""The async twin of ApiClient: same rules, but many requests can be in flight at once."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

import httpx

from relay.client import DEFAULT_TIMEOUT
from relay.errors import PermanentError, TransientError
from relay.jobs import Outcome, run_all
from relay.ratelimit import TokenBucket
from relay.retry import RetryPolicy, retry_after_seconds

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
        url = f"{self._base_url}/{path.lstrip('/')}"
        attempt = 0
        while True:
            attempt += 1
            if self._limiter is not None:
                await self._limiter.acquire()  # every attempt counts, retries included
            try:
                response = await self._http.get(url, params=params, timeout=self._timeout)
            except httpx.TransportError as exc:
                if attempt >= self._policy.max_attempts:
                    raise TransientError(
                        f"gave up after {attempt} attempts: {type(exc).__name__}", url=url
                    ) from exc
                await self._wait(attempt, None, url, type(exc).__name__)
                continue
            status = response.status_code
            if status in self._policy.retry_statuses:
                if attempt >= self._policy.max_attempts:
                    raise TransientError(
                        f"gave up after {attempt} attempts: last status {status}",
                        status=status,
                        url=url,
                    )
                retry_after = retry_after_seconds(response.headers.get("Retry-After"))
                await self._wait(attempt, retry_after, url, str(status))
                continue
            if response.is_error:
                raise PermanentError(f"{status} from {url}", status=status, url=url)
            return response.json()

    async def fetch_many(self, paths: Iterable[str], *, concurrency: int) -> dict[str, Outcome]:
        """GET many paths at once. One failure never stops the rest."""
        return await run_all(
            {path: (lambda p=path: self.get_json(p)) for path in paths}, concurrency=concurrency
        )

    async def _wait(self, attempt: int, retry_after: float | None, url: str, reason: str) -> None:
        delay = self._policy.delay(attempt, self._rng)
        if retry_after is not None:
            delay = max(delay, retry_after)
        log.warning("retrying %s after %s (attempt %d), waiting %.2fs", url, reason, attempt, delay)
        await self._sleep(delay)
