"""The FastAPI application: routes, auth, request ids and error handling."""

import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Annotated, Protocol

import httpx
from fastapi import Depends, FastAPI, Query, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from relay import ApiClient, ClientCredentials, RelayError, RetryPolicy

from gateway.breaker import CircuitBreaker, CircuitOpenError
from gateway.logs import configure_logging, request_id
from gateway.models import Alert, AtRiskCustomer, Customer, Problem
from gateway.service import at_risk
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

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id.set(rid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            log.info(
                "handled request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id.reset(token)

    @app.exception_handler(UnauthorizedError)
    async def unauthorized(request: Request, exc: UnauthorizedError) -> JSONResponse:
        return problem(401, "Unauthorized", "Send a valid key in the X-API-Key header.")

    @app.exception_handler(CircuitOpenError)
    async def circuit_open(request: Request, exc: CircuitOpenError) -> JSONResponse:
        return problem(
            503, "Upstream unavailable", str(exc), {"Retry-After": f"{exc.retry_in:.0f}"}
        )

    @app.exception_handler(RelayError)
    async def upstream_failed(request: Request, exc: RelayError) -> JSONResponse:
        log.warning("upstream call failed: %s", exc)
        return problem(502, "Upstream error", "An upstream service failed; try again shortly.")

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        """Liveness check for load balancers. No API key needed."""
        return {"status": "ok"}

    @app.get("/v1/customers", tags=["customers"], responses={401: {"model": Problem}})
    def list_customers(
        _: Annotated[None, Depends(require_api_key)],
        deps: Annotated[Deps, Depends(get_deps)],
        city: Annotated[str | None, Query(description="Filter by city, any case")] = None,
    ) -> list[Customer]:
        """Every customer in the CRM, optionally filtered by city."""
        customers = deps.crm.customers()
        if city:
            customers = [c for c in customers if c.city.lower() == city.strip().lower()]
        return customers

    @app.get("/v1/alerts", tags=["weather"], responses={401: {"model": Problem}})
    def list_alerts(
        _: Annotated[None, Depends(require_api_key)],
        deps: Annotated[Deps, Depends(get_deps)],
        state: Annotated[str, Query(pattern=r"^[A-Za-z]{2}$", description="Two-letter code")],
    ) -> list[Alert]:
        """Active weather alerts for a US state."""
        return deps.weather.alerts(state)

    @app.get("/v1/customers/at-risk", tags=["customers"], responses={401: {"model": Problem}})
    def customers_at_risk(
        _: Annotated[None, Depends(require_api_key)],
        deps: Annotated[Deps, Depends(get_deps)],
        state: Annotated[str, Query(pattern=r"^[A-Za-z]{2}$")] = "TX",
    ) -> list[AtRiskCustomer]:
        """Customers in counties that currently have an active weather alert."""
        return at_risk(deps.crm.customers(), deps.weather.alerts(state))

    return app


api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_deps(request: Request) -> Deps:
    return request.app.state.deps


def require_api_key(
    deps: Annotated[Deps, Depends(get_deps)],
    key: Annotated[str | None, Security(api_key_header)],
) -> None:
    """Reject the request unless X-API-Key matches one of the configured keys."""
    if key is None or not any(secrets.compare_digest(key, valid) for valid in deps.api_keys):
        raise UnauthorizedError


class UnauthorizedError(Exception):
    pass


def problem(status: int, title: str, detail: str, headers: dict | None = None) -> JSONResponse:
    body = Problem(title=title, detail=detail, status=status, request_id=request_id.get())
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)
