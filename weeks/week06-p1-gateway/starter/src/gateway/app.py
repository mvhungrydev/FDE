"""The FastAPI application: routes, auth, request ids and error handling."""

import logging
import secrets  # noqa: F401
import time  # noqa: F401
import uuid  # noqa: F401
from dataclasses import dataclass
from typing import Annotated, Protocol

import httpx
from fastapi import Depends, FastAPI, Query, Request, Security  # noqa: F401
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from relay import ApiClient, ClientCredentials, RelayError, RetryPolicy  # noqa: F401

from gateway.breaker import CircuitBreaker, CircuitOpenError  # noqa: F401
from gateway.logs import configure_logging, request_id  # noqa: F401
from gateway.models import Alert, AtRiskCustomer, Customer, Problem  # noqa: F401
from gateway.service import at_risk  # noqa: F401
from gateway.settings import Settings
from gateway.upstreams import CrmUpstream, WeatherUpstream

log = logging.getLogger("gateway")


class CustomerSource(Protocol):
    def customers(self) -> list[Customer]: ...


class AlertSource(Protocol):
    def alerts(self, state: str) -> list[Alert]: ...


@dataclass
class Deps:
    """Everything the routes need. Tests build this with fakes."""

    crm: CustomerSource
    weather: AlertSource
    api_keys: list[str]


def build_deps(settings: Settings) -> Deps:
    """Wire up the real upstreams from settings. Only the running server calls this."""
    crm_http = httpx.Client()
    crm = CrmUpstream(
        ApiClient(
            f"{settings.crm_base_url}",
            crm_http,
            auth=ClientCredentials(
                f"{settings.crm_base_url}/oauth/token",
                settings.crm_client_id,
                settings.crm_client_secret.get_secret_value(),
                crm_http,
            ),
            policy=RetryPolicy(max_attempts=4, base_delay=0.2, max_delay=2),
            timeout=httpx.Timeout(2.0),
        ),
        CircuitBreaker(
            "crm",
            failure_threshold=settings.breaker_failures,
            reset_after=settings.breaker_reset_seconds,
        ),
        cache_seconds=settings.customer_cache_seconds,
    )
    weather = WeatherUpstream(
        ApiClient(
            settings.nws_base_url,
            httpx.Client(
                headers={"User-Agent": settings.nws_user_agent, "Accept": "application/geo+json"}
            ),
            policy=RetryPolicy(max_attempts=3, base_delay=0.5, max_delay=4),
            timeout=httpx.Timeout(5.0),
        ),
        CircuitBreaker(
            "weather",
            failure_threshold=settings.breaker_failures,
            reset_after=settings.breaker_reset_seconds,
        ),
    )
    return Deps(crm, weather, [k.get_secret_value() for k in settings.api_keys])


def create_app(deps: Deps | None = None) -> FastAPI:
    """Build the app. Pass `deps` in tests; leave it out to read settings from the environment."""
    if deps is None:
        configure_logging()
        deps = build_deps(Settings())  # type: ignore[call-arg]  # values come from env vars

    app = FastAPI(
        title="Integration Gateway",
        version="0.1.0",
        description="One clean API over a flaky CRM and the US National Weather Service.",
    )
    app.state.deps = deps

    # TODO (Stage 5): a middleware that reuses the caller's X-Request-ID header or makes
    # a 12-character one, stores it in the request_id ContextVar, adds it to the
    # response headers, and logs one "handled request" line with method, path,
    # status and duration_ms (as `extra=`).

    # TODO (Stage 6): exception handlers, each returning problem(...):
    #   UnauthorizedError -> 401 "Unauthorized"
    #   CircuitOpenError  -> 503 "Upstream unavailable", with a Retry-After header
    #   RelayError        -> 502 "Upstream error", with a detail that does NOT
    #                        leak the exception's message

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        """Liveness check for load balancers. No API key needed."""
        return {"status": "ok"}

    # TODO (Stage 5): three routes, each needing a valid API key
    # (a parameter `_: Annotated[None, Depends(require_api_key)]`):
    #   GET /v1/customers?city=...        -> list[Customer], city filter ignores case/spaces
    #   GET /v1/alerts?state=TX           -> list[Alert]; state must be two letters (422 if not)
    #   GET /v1/customers/at-risk?state=  -> list[AtRiskCustomer], state defaults to "TX"

    return app


api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_deps(request: Request) -> Deps:
    return request.app.state.deps


def require_api_key(
    deps: Annotated[Deps, Depends(get_deps)],
    key: Annotated[str | None, Security(api_key_header)],
) -> None:
    """Reject the request unless X-API-Key matches one of the configured keys."""
    # TODO (Stage 5): raise UnauthorizedError unless `key` matches one of deps.api_keys.
    # Compare with secrets.compare_digest, never ==. The lesson explains why.
    raise NotImplementedError


class UnauthorizedError(Exception):
    pass


def problem(status: int, title: str, detail: str, headers: dict | None = None) -> JSONResponse:
    body = Problem(title=title, detail=detail, status=status, request_id=request_id.get())
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)
