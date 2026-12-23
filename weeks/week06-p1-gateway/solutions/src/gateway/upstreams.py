"""Adapters: turn each upstream's own format into the gateway's models."""

import time
from collections.abc import Callable
from datetime import datetime

from relay import ApiClient

from gateway.breaker import CircuitBreaker
from gateway.models import Alert, Customer, Severity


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
        now = self._clock()
        if self._cached is not None and now - self._cached_at < self._cache_seconds:
            return self._cached
        raw = self._breaker.call(lambda: list(self._client.paginate("v1/customers")))
        self._cached = [Customer.model_validate(item) for item in raw]
        self._cached_at = now
        return self._cached


class WeatherUpstream:
    """The US National Weather Service alerts API (GeoJSON)."""

    def __init__(self, client: ApiClient, breaker: CircuitBreaker) -> None:
        self._client = client
        self._breaker = breaker

    def alerts(self, state: str) -> list[Alert]:
        body = self._breaker.call(
            lambda: self._client.get_json("alerts/active", {"area": state.upper()})
        )
        return [parse_alert(feature["properties"]) for feature in body.get("features", [])]


def parse_alert(props: dict) -> Alert:
    """Map one NWS alert's properties to the gateway's Alert model."""
    severity = str(props.get("severity") or "unknown").lower()
    return Alert(
        id=props["id"],
        event=props.get("event") or "Unknown event",
        severity=Severity(severity)
        if severity in Severity._value2member_map_
        else Severity.UNKNOWN,
        headline=props.get("headline"),
        areas=parse_areas(props.get("areaDesc") or ""),
        expires=_parse_time(props.get("expires")),
    )


def parse_areas(area_desc: str) -> list[str]:
    """'Dallas, TX; Tarrant, TX' or 'Dallas; Tarrant' -> ['dallas', 'tarrant']."""
    names = []
    for part in area_desc.split(";"):
        name = part.split(",")[0].strip().lower()
        if name:
            names.append(name)
    return names


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
