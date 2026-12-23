"""End-to-end tests for the API, with fake upstreams in place of real ones."""

import pytest
from fastapi.testclient import TestClient
from relay import TransientError

from gateway.app import Deps, create_app
from gateway.breaker import CircuitOpenError
from gateway.models import Alert, Customer, Severity

KEY = "test-key-123"
AUTH = {"X-API-Key": KEY}


class FakeCrm:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def customers(self):
        if self.error:
            raise self.error
        return [
            Customer(id=1, name="Ana", city="Dallas"),
            Customer(id=2, name="Ben", city="Austin"),
        ]


class FakeWeather:
    def alerts(self, state):
        return [
            Alert(
                id="a1",
                event="Flood Warning",
                severity=Severity.SEVERE,
                headline=None,
                areas=["dallas"] if state == "TX" else [],
                expires=None,
            )
        ]


@pytest.fixture
def client():
    return TestClient(create_app(Deps(FakeCrm(), FakeWeather(), [KEY])))


def test_health_needs_no_key(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_routes_need_a_valid_key(client, headers):
    response = client.get("/v1/customers", headers=headers)
    assert response.status_code == 401
    assert response.json()["title"] == "Unauthorized"


def test_list_customers(client):
    response = client.get("/v1/customers", headers=AUTH)
    assert response.status_code == 200
    assert [c["name"] for c in response.json()] == ["Ana", "Ben"]


def test_filter_customers_by_city(client):
    response = client.get("/v1/customers", params={"city": " austin "}, headers=AUTH)
    assert [c["name"] for c in response.json()] == ["Ben"]


def test_alerts_validates_state(client):
    assert client.get("/v1/alerts", params={"state": "Texas"}, headers=AUTH).status_code == 422
    assert client.get("/v1/alerts", params={"state": "TX"}, headers=AUTH).status_code == 200


def test_at_risk_joins_customers_and_alerts(client):
    [result] = client.get("/v1/customers/at-risk", headers=AUTH).json()
    assert result["customer"]["name"] == "Ana"
    assert result["county"] == "dallas"


def test_request_id_is_echoed_or_created(client):
    given = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert given.headers["X-Request-ID"] == "abc123"
    assert len(client.get("/health").headers["X-Request-ID"]) == 12


def test_upstream_failure_is_a_clean_502():
    app = create_app(Deps(FakeCrm(TransientError("gave up")), FakeWeather(), [KEY]))
    response = TestClient(app).get("/v1/customers", headers={**AUTH, "X-Request-ID": "r1"})
    assert response.status_code == 502
    body = response.json()
    assert body["title"] == "Upstream error" and body["request_id"] == "r1"
    assert "gave up" not in body["detail"]  # internals stay out of the response


def test_open_circuit_is_a_503_with_retry_after():
    app = create_app(Deps(FakeCrm(CircuitOpenError("crm", 12.4)), FakeWeather(), [KEY]))
    response = TestClient(app).get("/v1/customers", headers=AUTH)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "12"


def test_openapi_docs_describe_the_api(client):
    spec = client.get("/openapi.json").json()
    assert spec["info"]["title"] == "Integration Gateway"
    assert "/v1/customers/at-risk" in spec["paths"]
