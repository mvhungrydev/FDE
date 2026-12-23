"""A JSON API client that retries what's worth retrying and gives up cleanly."""

import logging
import random
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from relay.auth import TokenProvider
from relay.errors import AuthError, PermanentError, TransientError
from relay.retry import RetryPolicy, retry_after_seconds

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
        url = f"{self._base_url}/{path.lstrip('/')}"
        refreshed = False
        attempt = 0
        while True:
            attempt += 1
            headers = {"Authorization": f"Bearer {self._auth.token()}"} if self._auth else {}
            try:
                response = self._http.get(
                    url, params=params, headers=headers, timeout=self._timeout
                )
            except httpx.TransportError as exc:  # timeouts, refused connections, resets
                if attempt >= self._policy.max_attempts:
                    raise TransientError(
                        f"gave up after {attempt} attempts: {type(exc).__name__}", url=url
                    ) from exc
                self._wait(attempt, None, url, type(exc).__name__)
                continue

            status = response.status_code
            if status == 401 and self._auth is not None and not refreshed:
                refreshed = True
                self._auth.invalidate()
                log.info("401 from %s: fetching a fresh token and trying once more", url)
                continue
            if status == 401:
                raise AuthError("credentials rejected", status=status, url=url)
            if status in self._policy.retry_statuses:
                if attempt >= self._policy.max_attempts:
                    raise TransientError(
                        f"gave up after {attempt} attempts: last status {status}",
                        status=status,
                        url=url,
                    )
                retry_after = retry_after_seconds(response.headers.get("Retry-After"))
                self._wait(attempt, retry_after, url, str(status))
                continue
            if response.is_error:
                raise PermanentError(f"{status} from {url}", status=status, url=url)
            return response.json()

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
        query = dict(params or {})
        seen: set[str] = set()
        while True:
            page = self.get_json(path, query)
            yield from page[items_key]
            cursor = page.get(cursor_key)
            if not cursor:
                return
            if cursor in seen:
                raise PermanentError(f"pagination loop: cursor {cursor!r} came back twice")
            seen.add(cursor)
            query[cursor_param] = cursor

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
