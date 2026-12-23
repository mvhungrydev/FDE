"""OAuth 2.0 client-credentials tokens, fetched once and reused until they expire."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx

from relay.errors import AuthError  # noqa: F401


class TokenProvider(Protocol):
    """Anything that can hand out a bearer token and forget it on request."""

    def token(self) -> str: ...

    def invalidate(self) -> None: ...


@dataclass(frozen=True)
class Token:
    value: str
    expires_at: float  # in the same units as the provider's clock


class ClientCredentials:
    """Fetches a token with a client id and secret, and caches it.

    The token is refreshed `skew` seconds before it expires, so a request
    never sets off with a token that dies on the way.
    """

    def __init__(
        self,
        token_url: str,
        client_id: str,
        client_secret: str,
        http: httpx.Client,
        *,
        scope: str | None = None,
        clock: Callable[[], float] = time.monotonic,
        skew: float = 30.0,
    ) -> None:
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http
        self._scope = scope
        self._clock = clock
        self._skew = skew
        self._token: Token | None = None

    def token(self) -> str:
        """Return a valid token, fetching a new one only when needed."""
        raise NotImplementedError  # TODO (Stage 3): fetch when missing or within skew of expiry

    def invalidate(self) -> None:
        """Forget the cached token, e.g. after the API answered 401."""
        raise NotImplementedError  # TODO (Stage 3)

    def _fetch(self) -> Token:
        """TODO (Stage 3): POST to the token URL.

        - form body: grant_type=client_credentials, plus scope if one was given
        - HTTP Basic auth with the client id and secret (httpx: auth=(id, secret))
        - 400 or 401 -> raise AuthError with the status and url
        - any other error status -> response.raise_for_status()
        - expires_in defaults to 3600 seconds when missing
        - expires_at is measured on self._clock
        """
        raise NotImplementedError
