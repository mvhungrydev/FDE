"""A JSON API client that retries what's worth retrying and gives up cleanly."""

import logging
import random
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from relay.auth import TokenProvider
from relay.errors import AuthError, PermanentError, TransientError  # noqa: F401
from relay.retry import RetryPolicy, retry_after_seconds  # noqa: F401

log = logging.getLogger("relay")

DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class ApiClient:
    """GET JSON from an API, with retries, backoff, timeouts and token refresh.

    Everything that touches the outside world is passed in: the httpx client,
    the token provider, the sleep function and the random number generator.
    That is what makes every behaviour here testable in milliseconds.
    """

    def __init__(
        self,
        base_url: str,
        http: httpx.Client,
        *,
        auth: TokenProvider | None = None,
        policy: RetryPolicy | None = None,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._auth = auth
        self._policy = policy or RetryPolicy()
        self._timeout = timeout
        self._sleep = sleep
        self._rng = rng or random.Random()

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET base_url + path and return the decoded JSON body.

        Raises TransientError when retries run out, AuthError when credentials
        are rejected even after a fresh token, and PermanentError for other
        4xx answers, which retrying would not fix.
        """
        # TODO (Stage 4): follow the lesson's decision order:
        #   1. build the url; add "Authorization: Bearer <token>" when there is a provider
        #   2. httpx.TransportError (timeouts, refused connections) -> retry, or
        #      TransientError(...) from exc on the last attempt
        #   3. 401 with a provider, first time -> invalidate the token and try again
        #   4. any other 401 -> AuthError
        #   5. a status in policy.retry_statuses -> retry (respecting Retry-After), or
        #      TransientError with the status on the last attempt
        #   6. any other 4xx/5xx -> PermanentError, no retry
        #   7. otherwise return response.json()
        # Use self._wait(...) to sleep between attempts.
        raise NotImplementedError

    def paginate(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        items_key: str = "items",
        cursor_key: str = "next_page_token",
        cursor_param: str = "page_token",
    ) -> Iterator[Any]:
        """Yield every item from a cursor-paginated endpoint, one page at a time."""
        # TODO (Stage 5): write tests/test_paginate.py FIRST, then this.
        #   - call get_json, yield every item in page[items_key]
        #   - stop when page.get(cursor_key) is missing or empty
        #   - otherwise send it back as params[cursor_param] for the next page
        #   - a cursor seen before means the API is looping: raise PermanentError
        #   - keep the caller's other params on every page
        raise NotImplementedError

    def _wait(self, attempt: int, retry_after: float | None, url: str, reason: str) -> None:
        delay = self._policy.delay(attempt, self._rng)
        if retry_after is not None:
            delay = max(delay, retry_after)  # never retry sooner than the server asked
        log.warning(
            "retrying %s after %s (attempt %d of %d), waiting %.2fs",
            url,
            reason,
            attempt,
            self._policy.max_attempts,
            delay,
        )
        self._sleep(delay)
