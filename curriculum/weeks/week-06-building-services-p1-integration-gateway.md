# Week 6: Building services (P1: Integration Gateway)

## This week at a glance

P1 is your first portfolio project and the end of Phase 1. A logistics customer asks: **“Which of our customers are in counties with an active severe-weather alert right now?”** The answer lives in two systems that don’t know each other: their flaky, OAuth-protected CRM, and the US National Weather Service. You build the **Integration Gateway**, one clean, authenticated API in front of both.

```text
   their apps / dashboards
            |   X-API-Key
            v
  +---------------------------+
  |    Integration Gateway    |   FastAPI, request IDs, JSON logs
  |  /v1/customers            |
  |  /v1/alerts?state=TX      |
  |  /v1/customers/at-risk    |   joins the two by county
  +-------------+-------------+
     relay +    |      relay +
     breaker    |      breaker
        v               v
  flaky CRM          api.weather.gov
  (OAuth, pages,     (public, needs a
   429s, 503s)        User-Agent)
```

Everything from Weeks 1–5 shows up here: Pydantic models at the boundary, Protocols for swapping in fakes, relay for retries and tokens, tests with stubbed upstreams, CI, and a README written as a handover.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 7 | Lessons 1–5 |
| Build | 11 | P1, Stages 1–7 (a longer build: it’s the phase project) |
| Customer drill | 2 | Demo role-play |
| Write | 2 | Handover README |

**Starter pack:** `week06-p1-gateway.zip`, a new `gateway` repo that installs **your** relay v0.2.0 straight from GitHub. At the start, 31 tests fail.

**What I could and couldn’t verify:** all 36 tests pass against the solution, with 100% coverage. I ran the gateway live against the flaky CRM: auth, city filtering, request IDs and JSON logs all worked. The circuit breaker opened after three failures and then answered 503 straight away. Two things I couldn’t run in my sandbox: calls to the real `api.weather.gov` (network blocked) and building the Docker image (no Docker daemon). The NWS parsing is tested against the documented response format, and the Dockerfile follows uv’s standard pattern. Treat your first live run and your first `docker compose up` as part of the build, and fix anything that differs.

## Lesson 1: FastAPI fundamentals (1.5 hours)

**The point:** FastAPI turns typed Python functions into an HTTP API: it validates the input, shapes the output and writes the documentation for you. It’s the default for Python services at AI companies.

```python
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel

app = FastAPI(title="Demo")


class Customer(BaseModel):
    id: int
    name: str
    city: str


@app.get("/v1/customers")
def list_customers(
    city: Annotated[str | None, Query(description="Filter by city")] = None,
) -> list[Customer]:
    """Every customer, optionally filtered by city."""     # becomes the docs text
    customers = [Customer(id=1, name="Ana", city="Dallas")]
    return [c for c in customers if city is None or c.city == city]
```

Run it with `uv run uvicorn demo:app --reload`, then open `http://127.0.0.1:8000/docs`. That’s an interactive API page generated from your type hints. Customers’ developers love it, and it’s half your API documentation done.

| Feature | How |
| --- | --- |
| Path parameter | `@app.get("/v1/customers/{customer_id}")` with `customer_id: int`; `/v1/customers/abc` gets a 422 automatically |
| Query parameter | Any other argument; `Query(pattern=..., ge=..., description=...)` adds rules and docs |
| Response shape | The return annotation (`-> list[Customer]`) filters and documents the output |
| Request body | An argument whose type is a Pydantic model |
| Tests | `TestClient(app).get("/v1/customers")`, with no server needed |

### `def` or `async def`?

FastAPI accepts both. An `async def` route runs on the event loop, so anything blocking inside it freezes the whole server (Week 5, trap 1). A plain `def` route runs in a thread pool, so blocking calls are fine. relay’s `ApiClient` is synchronous, so P1’s routes are plain `def`. That’s correct, not old-fashioned. Use `async def` when everything inside is async too.

### Exercise 1.1: break the validation

With the demo above running, predict the status code for each request, then check:

1. `/v1/customers?city=Dallas`
2. `/v1/customers/abc` (after adding the path-parameter route from the table)
3. `/v1/customers?unknown=1`
4. `POST /v1/customers`

- Solution
  1. **200**. 2. **422**: `abc` isn’t an int, so FastAPI rejects it before your code runs, with a JSON error naming the field. 3. **200**: unknown query parameters are ignored by default. 4. **405 Method Not Allowed**: the path exists, but not for POST.

## Lesson 2: Dependency injection, app factories and settings (1.5 hours)

**The point:** the same Weeks 2–4 idea, at service size. Routes ask for what they need, and tests hand them fakes.

### Depends

```python
def get_deps(request: Request) -> Deps:
    return request.app.state.deps


@app.get("/v1/customers")
def list_customers(deps: Annotated[Deps, Depends(get_deps)]) -> list[Customer]:
    return deps.crm.customers()
```

FastAPI calls `get_deps` for each request and passes in the result. Dependencies can depend on other dependencies: P1's `require_api_key` depends on `get_deps` to find the valid keys.

### The app factory

P1 never creates a global `app = FastAPI()` that reaches out to real services when imported. Instead, `create_app(deps=None)` builds the app:

- **Tests** call `create_app(Deps(FakeCrm(), FakeWeather(), ["test-key"]))`. No network, no environment variables.
- **The server** runs `uvicorn --factory gateway.app:create_app`. With no deps, it reads settings and wires up the real upstreams.

### Settings from the environment

`pydantic-settings` reads `GATEWAY_*` environment variables (or a `.env` file) into a validated model:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GATEWAY_", env_file=".env")

    api_keys: list[SecretStr]          # GATEWAY_API_KEYS='["key-one","key-two"]'
    crm_base_url: str = "http://127.0.0.1:8765"
    crm_client_secret: SecretStr = SecretStr("s3cret")
```

If a setting is missing or invalid, the service refuses to start, with a clear message. That beats failing on the first request at 3 a.m. `SecretStr` prints as `**********` in logs and error messages; you call `.get_secret_value()` only at the moment you actually need the value. Add `.env` to `.gitignore` (the pack already does).

### Exercise 2.1: why not a global?

A colleague writes `crm = CrmUpstream(...)` at the top of `app.py`, and patches it in tests with `monkeypatch`. List two problems this causes, compared with the factory.

- Solution
  1. Importing the module, even just to run one unrelated test, builds real HTTP clients and reads real settings. If those environment variables aren't set, the import itself fails.
  2. Every test shares one instance, including its cache and its breaker state, so one test's failures can open the breaker for the next test. The factory gives each test a fresh app.

  A third: the global's dependencies are hidden. `create_app`'s signature tells a reader exactly what the service depends on.

## Lesson 3: API keys and JWTs (1.5 hours)

**The point:** every endpoint except health checks needs authentication, and the way you compare secrets matters.

### API keys, done properly

The caller sends `X-API-Key: <key>`. P1 accepts a *list* of valid keys, so a key can be rotated without downtime: add the new key, move each client over, then remove the old one.

```python
def require_api_key(deps, key) -> None:
    if key is None or not any(secrets.compare_digest(key, valid) for valid in deps.api_keys):
        raise UnauthorizedError
```

Why `secrets.compare_digest` and not `==`? `==` stops at the first character that differs, so a wrong key that shares the first five characters takes slightly longer to reject. With enough attempts, an attacker can time those differences and guess a key one character at a time. `compare_digest` takes the same time however much matches. It’s one line, and security reviewers look for it.

In a real deployment, store only a **hash** of each key (as with passwords) and give every client its own key, so you can revoke one without breaking the others.

### JWTs: what they are, and when to use them

A JSON Web Token is three base64 pieces: `header.payload.signature`. The payload holds **claims**, such as who the user is (`sub`), which service it’s for (`aud`), when it expires (`exp`) and what they may do (`scope`). The signature proves an identity provider (Okta, Entra ID, Cognito) issued it.

Use JWTs when the customer already has an identity provider and wants their own users or services to call your API with their existing identity. Your service then **verifies**, in this order: the signature (with the provider’s public keys), `exp`, `aud` (it was meant for *your* API) and `iss` (from the expected provider). Skipping `aud` is a classic hole: a token issued for some other app of theirs would work on yours.

P1 uses API keys. Adding JWT validation is stretch goal 1. Enterprise customers often ask for it, typically in an early security conversation.

### Exercise 3.1: rotate a leaked key

A customer’s developer pasted P1’s API key into a public Slack channel. Using P1’s design, write the steps to rotate it with no downtime for their other services.

- Solution
  1. Generate a new key: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
  2. Add it to `GATEWAY_API_KEYS` *alongside* the leaked one, and redeploy. Both now work.
  3. Give the new key to each legitimate client through a proper secrets channel, and confirm each one switched over (request logs, plus per-key metrics if you have them).
  4. Remove the leaked key and redeploy. Anyone still using it now gets a 401.
  5. Check the logs for requests made with the old key from unexpected places since the leak.

  With a single key, you’d have to break every client at once. That’s why the setting is a list.

## Lesson 4: Circuit breakers and honest errors (1.5 hours)

**The point:** when an upstream is down, a gateway that keeps retrying every request makes everyone wait, and keeps hammering a service that’s already struggling. Fail fast, say why, and say when to try again.

### The circuit breaker

It works like the breaker in your house. It sits around each upstream and has three states:

| State | Behaviour | Moves to |
| --- | --- | --- |
| Closed | Calls go through; consecutive failures are counted | Open, after `failure_threshold` failures in a row |
| Open | Calls are refused at once with `CircuitOpenError`, without touching the upstream | Half-open, once `reset_after` seconds have passed |
| Half-open | One trial call goes through | Closed if it succeeds; straight back to open if it fails |

Retries (relay) and breakers work as a team. Retries smooth over a brief blip within one request. The breaker notices that the blips have become an outage, across requests, and stops the gateway from spending 57 seconds per request rediscovering it.

### Map failures to honest status codes

| What happened | Status | Body |
| --- | --- | --- |
| No key or a wrong key | 401 | “Send a valid key in the X-API-Key header.” |
| Bad input (`state=Texas`) | 422 | FastAPI’s field-level details |
| Upstream failed after retries | 502 Bad Gateway | “An upstream service failed; try again shortly.” |
| Breaker open | 503 Service Unavailable, with `Retry-After` | Which upstream, and for how long |

Every error body has the same shape (`title`, `detail`, `status`, `request_id`), loosely following the RFC 9457 “problem details” standard. One rule matters most: **never leak internals.** No stack traces, upstream URLs, or exception messages that might contain tokens. The `request_id` is how support finds the full story in your logs instead.

### Caching, briefly

The CRM’s customer list changes slowly, but fetching it takes 7 paginated calls. P1 caches it for 60 seconds in memory. That’s fine for one server process. With several processes or containers, each has its own cache; a shared cache (Redis) comes in Phase 2. Always tell the customer how stale data can be: “customer data may be up to a minute old” belongs in the README.

### Exercise 4.1: trace an outage

The CRM goes down at 10:00:00 and comes back at 10:00:45. The breaker threshold is 3 and the reset time is 30 seconds. Requests for `/v1/customers` arrive at 10:00:01, :02, :03, :04, :20, :34, :40 and :50, and the cache is empty. What does each one get?

- Solution
  - **:01, :02, :03**: each runs relay’s retries, fails, and gets a **502**. The third failure opens the breaker at about :03 (a little later in reality, because of retry time).
  - **:04, :20**: breaker open, so an instant **503** with `Retry-After` of about 29s and about 13s.
  - **:34**: more than 30 seconds since it opened, so half-open. The trial call fails (the CRM is still down), so **502**, and the breaker reopens at :34.
  - **:40**: open again, so **503** with `Retry-After` of about 24.
  - **:50**: still open (only 16s since :34), so **503**. The first request after about 10:01:04 will be the trial that succeeds and closes it.

  Notice the recovery delay: the CRM was back at :45, but users wait until about 1:04. Choosing `reset_after` trades quick recovery against hammering a sick service. Write that trade-off in your README.

## Lesson 5: Request IDs, JSON logs and Docker (1.5 hours)

**The point:** when the customer says “a request failed at 14:02”, you find it in seconds. And the service runs the same on your laptop, in their data centre and in AWS.

### Request IDs and context variables

A middleware runs around every request. P1’s middleware reuses the caller’s `X-Request-ID` header (so IDs can follow a request across systems), or generates one. It stores the ID in a **ContextVar**, sends it back in the response header, and logs one line per request.

A `ContextVar` is like a global variable that has a separate value for each request being handled, even when many run at once. That’s how the log formatter, deep in the stack, knows which request it’s logging for without the ID being passed through every function.

```json
{"time": "2026-12-20T11:19:27", "level": "INFO", "logger": "gateway", "message": "handled request", "request_id": "a3db92e1bf80", "method": "GET", "path": "/v1/alerts", "status": 503, "duration_ms": 0.9}
```

One JSON object per line is what CloudWatch, Datadog and Splunk search best: `request_id = "a3db92e1bf80"` finds everything that happened during that request.

### Docker: the same box everywhere

The pack’s `Dockerfile` follows the standard pattern for uv projects:

1. **Build stage:** install git (relay comes from GitHub) and uv, then copy `pyproject.toml` and `uv.lock` *first*, and install dependencies. Docker caches that layer, so editing your code doesn’t reinstall FastAPI.
2. Copy `src/` and install the project itself.
3. **Runtime stage:** a fresh slim Python image with only the finished `.venv`: no uv, no git, no compilers. It’s smaller, and has less for a security scanner to flag.
4. Run as a **non-root user**, with a `HEALTHCHECK` that calls `/health`.

`compose.yaml` starts the gateway next to the mock CRM on a private network, where the gateway reaches it as `http://crm:8765`. One `docker compose up --build`, and a reviewer has your whole system running.

As said at the top: I couldn’t build this image in my sandbox. Expect to fix a detail or two on the first build. Reading Docker’s build errors closely is part of the skill.

### Exercise 5.1: find a request

Run the gateway with `uv run uvicorn --factory gateway.app:create_app 2> gateway.log` (set `GATEWAY_API_KEYS` first). Make 20 requests with `curl`, one with `-H "X-Request-ID: find-me"`. Using only `grep` or `jq` on the log file, show that request’s status and duration. Then list every request slower than 500 ms.

- Solution

  ```bash
  grep '"request_id": "find-me"' gateway.log
  jq -c 'select(.request_id == "find-me") | {status, duration_ms}' gateway.log
  jq -c 'select(.duration_ms != null and .duration_ms > 500) | {path, status, duration_ms}' gateway.log
  ```

  `jq` will complain about uvicorn’s own plain-text lines in the same file. Add `-R 'fromjson? // empty'` handling, or better, configure uvicorn’s loggers to use the JSON formatter too (stretch goal 3).

## Build: P1 in seven stages (11 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | Set-up: relay v0.2.0 tagged, gateway repo, mock CRM running | `uv run pytest` (31 fail) | 1 hr |
| 2 | `CircuitBreaker` | `tests/test_breaker.py` | 1.5 hr |
| 3 | Upstream adapters: `parse_areas`, `parse_alert`, `CrmUpstream`, `WeatherUpstream` | `tests/test_upstreams.py` | 2 hr |
| 4 | `at_risk` | `tests/test_service.py` | 1 hr |
| 5 | Auth, the three routes, request-ID middleware | `tests/test_app.py` | 2.5 hr |
| 6 | Error handlers, plus a live outage drill | All tests, then manual | 1 hr |
| 7 | Ship it: Docker, the handover README, optionally AWS | Manual | 2 hr |

### Stage 1: set-up

1. In your relay repo, make sure `v0.2.0` is tagged and pushed, and the repo is public.
2. Set up the gateway repo from the pack. `uv sync` fetches relay from your GitHub. If that fails, fix `[tool.uv.sources]` in pyproject.toml first.
3. In a second terminal, run the CRM: `uv run python mocks/crm_server.py --failure-rate 0.2`.
4. Create a `.env` file (already git-ignored) containing `GATEWAY_API_KEYS='["dev-key"]'`.

### Stage 2: the circuit breaker

Branch: `stage-2-breaker`. Fill in `state`, `call` and `_record_failure` in `breaker.py`. The tests use a hand-moved clock, just like relay's.

- Solution

  ```python
      @property
      def state(self) -> State:
          if self._opened_at is None:
              return State.CLOSED
          if self._clock() - self._opened_at >= self._reset_after:
              return State.HALF_OPEN
          return State.OPEN
  
      def call[T](self, fn: Callable[[], T]) -> T:
          state = self.state
          if state is State.OPEN:
              assert self._opened_at is not None
              raise CircuitOpenError(self.name, self._reset_after - (self._clock() - self._opened_at))
          try:
              result = fn()
          except Exception:
              self._record_failure(trial=state is State.HALF_OPEN)
              raise
          self._failures = 0
          self._opened_at = None
          return result
  
      def _record_failure(self, *, trial: bool) -> None:
          self._failures += 1
          if trial or self._failures >= self._threshold:
              self._opened_at = self._clock()
  ```

  The state is never stored. It's worked out from `_opened_at` and the clock, so it can't drift out of sync, the same idea as Week 2's `null_pct` property.

### Stage 3: the upstream adapters

Branch: `stage-3-upstreams`. An **adapter** turns someone else's format into yours, and is the only code that knows their format. Here's an abridged alert from the NWS `GET /alerts/active?area=TX` endpoint, which returns GeoJSON:

```json
{
  "features": [
    {
      "id": "https://api.weather.gov/alerts/urn:oid:2.49.0.1.840.0.abc",
      "properties": {
        "id": "urn:oid:2.49.0.1.840.0.abc",
        "areaDesc": "Dallas, TX; Tarrant, TX",
        "event": "Severe Thunderstorm Warning",
        "severity": "Severe",
        "headline": "Severe Thunderstorm Warning issued January 15 at 4:12PM CST",
        "expires": "2026-01-15T17:00:00-06:00"
      }
    }
  ]
}
```

Be defensive: real alerts sometimes lack `headline` or `expires`, and `severity` can be "Unknown". Your first live call on your own machine is the moment to check this sample against reality. Save one real response as a test fixture.

- Solution

  ```python
      def customers(self) -> list[Customer]:
          now = self._clock()
          if self._cached is not None and now - self._cached_at < self._cache_seconds:
              return self._cached
          raw = self._breaker.call(lambda: list(self._client.paginate("v1/customers")))
          self._cached = [Customer.model_validate(item) for item in raw]
          self._cached_at = now
          return self._cached
  
      def alerts(self, state: str) -> list[Alert]:
          body = self._breaker.call(
              lambda: self._client.get_json("alerts/active", {"area": state.upper()})
          )
          return [parse_alert(feature["properties"]) for feature in body.get("features", [])]
  
  
  def parse_alert(props: dict) -> Alert:
      severity = str(props.get("severity") or "unknown").lower()
      return Alert(
          id=props["id"],
          event=props.get("event") or "Unknown event",
          severity=Severity(severity) if severity in Severity._value2member_map_ else Severity.UNKNOWN,
          headline=props.get("headline"),
          areas=parse_areas(props.get("areaDesc") or ""),
          expires=_parse_time(props.get("expires")),
      )
  
  
  def parse_areas(area_desc: str) -> list[str]:
      names = []
      for part in area_desc.split(";"):
          name = part.split(",")[0].strip().lower()
          if name:
              names.append(name)
      return names
  ```

  Note `list(...)` inside the lambda. `paginate` is lazy (Week 4), so without `list`, the breaker would only see creating the generator, which never fails. The real requests would run *after* `breaker.call` returned, outside its protection.

### Stage 4: the join

Branch: `stage-4-at-risk`. Fill in `at_risk` in `service.py`. It's pure logic with no HTTP, which is why it lives apart from the routes.

- Solution

  ```python
  def at_risk(customers: list[Customer], alerts: list[Alert]) -> list[AtRiskCustomer]:
      by_county: dict[str, list[Alert]] = {}
      for alert in alerts:
          for county in alert.areas:
              by_county.setdefault(county, []).append(alert)
      results = []
      for customer in customers:
          county = CITY_COUNTY.get(customer.city.strip().lower())
          if county and county in by_county:
              results.append(AtRiskCustomer(customer=customer, county=county, alerts=by_county[county]))
      return results
  ```

  Indexing the alerts first makes this one pass over each list, rather than checking every customer against every alert.

### Stage 5: auth, routes and request IDs

Branch: `stage-5-routes`. Fill in `require_api_key`, the three routes and the middleware, following the TODOs in `app.py`. Get `test_routes_need_a_valid_key` and `test_list_customers` passing first.

- Solution: auth and routes

  ```python
  def require_api_key(
      deps: Annotated[Deps, Depends(get_deps)],
      key: Annotated[str | None, Security(api_key_header)],
  ) -> None:
      if key is None or not any(secrets.compare_digest(key, valid) for valid in deps.api_keys):
          raise UnauthorizedError
  
  
      # inside create_app:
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
  ```
- Solution: the middleware

  ```python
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
  ```

  The log line sits *inside* the `try`, before the `finally` resets the ContextVar. My first draft logged after the reset, so every line showed `request_id: null`. A good reason to have a test that checks the log line itself.

### Stage 6: error handlers and an outage drill

Branch: `stage-6-errors`. Add the three exception handlers from the TODO, using `problem(...)`. All 36 tests should now pass.

- Solution

  ```python
      @app.exception_handler(UnauthorizedError)
      async def unauthorized(request: Request, exc: UnauthorizedError) -> JSONResponse:
          return problem(401, "Unauthorized", "Send a valid key in the X-API-Key header.")
  
      @app.exception_handler(CircuitOpenError)
      async def circuit_open(request: Request, exc: CircuitOpenError) -> JSONResponse:
          return problem(503, "Upstream unavailable", str(exc), {"Retry-After": f"{exc.retry_in:.0f}"})
  
      @app.exception_handler(RelayError)
      async def upstream_failed(request: Request, exc: RelayError) -> JSONResponse:
          log.warning("upstream call failed: %s", exc)
          return problem(502, "Upstream error", "An upstream service failed; try again shortly.")
  ```

Then run the **outage drill**. Start the gateway with `GATEWAY_BREAKER_RESET_SECONDS=10` and `GATEWAY_CUSTOMER_CACHE_SECONDS=0`. Call `/v1/customers` once a second in a loop, then stop the mock CRM (Ctrl+C), wait 20 seconds, and start it again. Write down the sequence of status codes you see, and check it matches your answer to Exercise 4.1.

### Stage 7: ship it

Branch: `stage-7-ship`.

- [ ] `docker compose up --build`, then call the gateway on `localhost:8000` with `X-API-Key: dev-key`. Fix whatever the first build complains about, and note each fix in the PR.
- [ ] Make the README a **handover**: the problem in two sentences, the architecture sketch, a quick start (compose and local), every endpoint with a `curl` example, the error table, configuration (every `GATEWAY_*` variable), known limits (in-memory cache, county table, data up to 60s stale), and a screenshot of `/docs`
- [ ] Make the repo public, protect `main`, and tag `v0.1.0`
- [ ] Optional, worth doing if you have time (this is your strong ground): deploy to AWS. Add `mangum`, expose `handler = Mangum(create_app())` in a `lambda_handler.py`, package the image for Lambda, put API Gateway in front, keep `GATEWAY_API_KEYS` in Secrets Manager, and write it all in Terraform. Phase 4 goes deeper; even a minimal version gives your portfolio a live URL now.

### Stretch goals

1. Accept JWTs from a real identity provider (a free Auth0 or Cognito tenant) alongside API keys, checking `iss`, `aud` and `exp`.
2. Add `/v1/customers/{id}` with a 404 problem response, and contract tests that save real NWS responses as fixtures.
3. Make uvicorn's own access logs JSON too, then drop the duplicate access line.

## Customer drill and writing task (4 hours)

### Role-play: the demo (45 minutes, recorded)

**Setup:** You’re demoing P1 to Dana (operations, from Week 1) and Marcus (data engineering, from Week 2). Ten minutes in, the CRM starts failing, because I’ll tell you it has. Dana wants to know if the dashboard can go live on Monday. Marcus wants to know what happens to his nightly job when the CRM is down.

**Your goals:**

1. Demo the value in under 5 minutes: the at-risk customers, not the architecture.
2. When the outage hits, use it: show the 503 with `Retry-After`, and explain in one sentence each to Dana and to Marcus what it means for them.
3. Be straight about the limits: a 60-second cache, the hand-made county table, and the Docker image built once.
4. Agree the conditions for going live on Monday, and who owns each one.

**To start:** message me “Start P1 demo”. Record yourself; this video is a portfolio asset.

### Writing: the handover README (counted in Stage 7)

The README *is* this week’s writing task. Test it by giving the repo to someone (or to me, by pasting it in) with only this instruction: “get it running and find the at-risk customers in Texas”. Note every question they have to ask. Each question is a gap to fix.

### Phase 1 retrospective (30 minutes)

Before starting Phase 2, write half a page in `~/code/fde-notes/phase-1-retro.md`: what was harder than expected, which customer skill felt weakest in the role-plays, and one habit to change in Phase 2.

## Done when

- [ ] Exercises 1.1 to 5.1 attempted, each before opening its solution
- [ ] All 36 tests pass with at least 90% coverage, and CI is green on the public `gateway` repo
- [ ] Outage drill run, with the status-code sequence written down and matching Exercise 4.1
- [ ] `docker compose up --build` works on your Mac or WSL, with any Dockerfile fixes noted
- [ ] A real NWS response saved as a test fixture, and `parse_alert` checked against it
- [ ] Handover README tested on a second reader
- [ ] `v0.1.0` tagged (and, ideally, a live AWS URL)
- [ ] Demo recorded, and the Phase 1 retrospective written

**Phase 1 is done.** You can now write typed, tested, packaged Python that talks to unreliable systems and serves a clean API, which is the FDE baseline. **Next week** starts Phase 2: data engineering, beginning with SQL in depth on PostgreSQL.
