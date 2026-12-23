"""Tests for gateway.upstreams: the adapters between upstream formats and our models."""

import random

import httpx
import pytest
from relay import ApiClient, RetryPolicy, TransientError

from gateway.breaker import CircuitBreaker
from gateway.models import Severity
from gateway.upstreams import CrmUpstream, WeatherUpstream, parse_alert, parse_areas

NWS_ALERT = {
    "id": "urn:oid:2.49.0.1.840.0.abc",
    "areaDesc": "Dallas, TX; Tarrant, TX",
    "event": "Severe Thunderstorm Warning",
    "severity": "Severe",
    "headline": "Severe Thunderstorm Warning issued January 15 at 4:12PM CST",
    "expires": "2026-01-15T17:00:00-06:00",
}


def api(handler, **kwargs) -> ApiClient:
    return ApiClient(
        "https://upstream.example.com",
        httpx.Client(transport=httpx.MockTransport(handler)),
        policy=RetryPolicy(max_attempts=2, base_delay=0),
        sleep=lambda s: None,
        rng=random.Random(0),
        **kwargs,
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Dallas, TX; Tarrant, TX", ["dallas", "tarrant"]),
        ("Collin; Dallas; Denton", ["collin", "dallas", "denton"]),
        ("El Paso, TX", ["el paso"]),
        ("", []),
        (" ; ", []),
    ],
)
def test_parse_areas(text, expected):
    assert parse_areas(text) == expected


def test_parse_alert():
    alert = parse_alert(NWS_ALERT)
    assert alert.event == "Severe Thunderstorm Warning"
    assert alert.severity is Severity.SEVERE
    assert alert.areas == ["dallas", "tarrant"]
    assert alert.expires is not None and alert.expires.hour == 17


def test_parse_alert_tolerates_missing_and_odd_fields():
    alert = parse_alert({"id": "x", "severity": "Catastrophic", "areaDesc": None})
    assert alert.severity is Severity.UNKNOWN
    assert alert.event == "Unknown event"
    assert alert.areas == [] and alert.expires is None and alert.headline is None


def test_weather_upstream_calls_nws_and_parses():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"features": [{"properties": NWS_ALERT}]})

    weather = WeatherUpstream(api(handler), CircuitBreaker("weather"))
    [alert] = weather.alerts("tx")
    assert alert.areas == ["dallas", "tarrant"]
    assert seen[0].url.path == "/alerts/active"
    assert seen[0].url.params["area"] == "TX"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def crm_handler(calls):
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"items": [{"id": 1, "name": "Ana", "city": "Dallas"}]})

    return handler


def test_crm_customers_are_cached():
    calls, clock = [], Clock()
    crm = CrmUpstream(api(crm_handler(calls)), CircuitBreaker("crm"), cache_seconds=60, clock=clock)
    assert crm.customers()[0].name == "Ana"
    clock.now = 59
    crm.customers()
    assert len(calls) == 1
    clock.now = 60
    crm.customers()
    assert len(calls) == 2


def test_crm_failures_go_through_the_breaker():
    def down(request):
        return httpx.Response(503)

    breaker = CircuitBreaker("crm", failure_threshold=1)
    crm = CrmUpstream(api(down), breaker)
    with pytest.raises(TransientError):
        crm.customers()
    assert breaker.state == "open"
