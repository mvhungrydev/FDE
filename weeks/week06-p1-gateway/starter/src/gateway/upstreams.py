"""Adapters: turn each upstream's own format into the gateway's models."""

import time
from collections.abc import Callable
from datetime import datetime

from relay import ApiClient

from gateway.breaker import CircuitBreaker
from gateway.models import Alert, Customer, Severity  # noqa: F401


class CrmUpstream:
    """The customer CRM: OAuth-protected and paginated. Results are cached briefly."""

    def __init__(
        self,
        client: ApiClient,
        breaker: CircuitBreaker,
        *,
        cache_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._breaker = breaker
        self._cache_seconds = cache_seconds
        self._clock = clock
        self._cached: list[Customer] | None = None
        self._cached_at = 0.0

    def customers(self) -> list[Customer]:
        # TODO (Stage 3): return the cached list if it is younger than cache_seconds.
        # Otherwise fetch every page of "v1/customers" THROUGH the breaker
        # (breaker.call(lambda: ...)), validate each item as a Customer, cache, return.
        raise NotImplementedError


class WeatherUpstream:
    """The US National Weather Service alerts API (GeoJSON)."""

    def __init__(self, client: ApiClient, breaker: CircuitBreaker) -> None:
        self._client = client
        self._breaker = breaker

    def alerts(self, state: str) -> list[Alert]:
        # TODO (Stage 3): GET "alerts/active" with params {"area": STATE IN CAPITALS},
        # through the breaker. Parse each feature's "properties" with parse_alert.
        raise NotImplementedError


def parse_alert(props: dict) -> Alert:
    """Map one NWS alert's properties to the gateway's Alert model."""
    # TODO (Stage 3): see the lesson for the NWS fields. Unknown or missing severity
    # -> Severity.UNKNOWN; missing event -> "Unknown event"; areas via parse_areas;
    # expires via _parse_time.
    raise NotImplementedError


def parse_areas(area_desc: str) -> list[str]:
    """'Dallas, TX; Tarrant, TX' or 'Dallas; Tarrant' -> ['dallas', 'tarrant']."""
    raise NotImplementedError  # TODO (Stage 3)


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
