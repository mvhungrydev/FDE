# Week 4: Talking to other people’s APIs

## This week at a glance

Every FDE engagement involves someone else’s API: a CRM, a ticketing system, a data vendor. They’re slow, they rate-limit you, their tokens expire, and they fail at 2 a.m. This week you build **relay**, a small library that handles all of that once, so every later project can simply call `client.paginate("customers")`.

You test it two ways: with scripted fake servers in pytest (fast and exact), and against a real, deliberately unreliable server running on your laptop.

```text
$ uv run python examples/fetch_customers.py
WARNING relay: retrying http://127.0.0.1:8765/v1/customers after 503 (attempt 1 of 6), waiting 0.13s
...
250 customers in 1.3s
unique ids: 250, first 1, last 250
```

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Lessons 1–5 |
| Build | 9 | relay, Stages 1–7 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | An integration note for a vendor |

**Starter pack:** `week04-relay.zip`. This is a **new repo**, not csvprof. Ruff, pre-commit, coverage settings and CI come already configured, because you’ve built them yourself twice now. At the start, 45 tests fail. P1 in Week 6 is built on relay, so it is **not skippable**.

## Lesson 1: HTTP for integrators, and httpx (1.5 hours)

**The point:** you can’t debug an integration you can’t see. Know what’s on the wire.

### A request and its response

```text
GET /v1/customers?status=active&page_token=40 HTTP/1.1
Host: api.example.com
Authorization: Bearer eyJhbGciOi...
Accept: application/json

HTTP/1.1 429 Too Many Requests
Retry-After: 2
Content-Type: application/json

{"error": "rate_limited"}
```

| Status class | Means | What a client should do |
| --- | --- | --- |
| 2xx | Success | Use the body |
| 3xx | Moved | Usually follow it; httpx needs `follow_redirects=True` |
| 4xx | *You* did something wrong | Don’t retry (except 429, and 401 once after a token refresh) |
| 5xx | *They* had a problem | Retry with backoff: it may clear |

**Idempotent** means doing it twice has the same effect as doing it once. GET, PUT and DELETE should be idempotent; POST usually isn’t. That decides what’s safe to retry: retrying a GET is harmless, but retrying a “create invoice” POST after a timeout might create two invoices. relay only retries GETs this week. Phase 2 covers idempotency keys for safe POST retries.

### httpx essentials

```python
import httpx

with httpx.Client(base_url="https://api.example.com") as http:   # reuse one client
    response = http.get(
        "/v1/customers",
        params={"status": "active"},                 # query string, encoded for you
        headers={"Authorization": "Bearer ..."},
        timeout=httpx.Timeout(10.0, connect=5.0),  # ALWAYS set a timeout
    )
    response.status_code        # 200
    response.headers["Retry-After"]
    response.json()             # parsed body
    response.raise_for_status() # raises httpx.HTTPStatusError on 4xx/5xx
```

Three rules to keep:

1. **Reuse one `httpx.Client`.** It keeps connections open between requests (connection pooling), which is often several times faster than opening a new connection per call.
2. **Always set a timeout.** Without one, a hung server hangs your job forever. httpx defaults to 5 seconds, but set it on purpose. `connect` is the time to reach the server, and `read` is the time to wait for each piece of the answer.
3. **Send JSON with `json=`, forms with `data=`.** They set different `Content-Type` headers, and OAuth token endpoints want a form.

### Exercise 1.1: poke the flaky server

Start the pack’s server (`uv run python scripts/flaky_server.py --failure-rate 0.5`). In another terminal, use `curl -i` to: get a token, call `/v1/customers` without one, call it with one, and keep calling until you’ve seen at least three different failure types. Write down each status and any headers that would help a client decide what to do.

- Hint

  ```bash
  curl -i -X POST -u demo:s3cret http://127.0.0.1:8765/oauth/token
  curl -i -H "Authorization: Bearer <token>" http://127.0.0.1:8765/v1/customers
  ```
- Solution
  - No token: **401** `invalid_token`. Get a token and try again (once).
  - **429** with `Retry-After: 1`: wait at least that long, then retry.
  - **503** and **500**: retry with backoff.
  - A response that takes 3 seconds: from `curl` it just looks slow. With a 1-second read timeout, a client sees `httpx.ReadTimeout`, which it should retry.
  - After 20 seconds the token expires and you get 401 again, even with a token that worked a moment ago.

  Notice what the server does *not* tell you: whether a stalled request was processed. For a GET it doesn’t matter. For a POST it’s the whole problem.

## Lesson 2: Retries, backoff and jitter (2 hours)

**The point:** retry the failures that might clear, give up on the ones that won’t, and never make a struggling server’s day worse.

### What to retry

| Failure | Retry? | Why |
| --- | --- | --- |
| Timeout, connection refused or reset | Yes | Network blips and overloaded servers clear up |
| 429 Too Many Requests | Yes, after `Retry-After` | The server told you exactly when |
| 500, 502, 503, 504 | Yes | Server-side trouble, often brief |
| 401 Unauthorized | Once, with a fresh token | The token probably expired |
| 400, 403, 404, 422 | No | Your request is wrong. It will be just as wrong in 5 seconds. |

### The decision order relay follows

For every attempt at a GET:

1. Send it, with a bearer token if there is a token provider.
2. **Network error** (any `httpx.TransportError`): retry, or raise `TransientError` on the last attempt.
3. **401, first time:** throw the token away, get a fresh one, and try again.
4. **401 again** (or with no provider): raise `AuthError`. Retrying won’t help.
5. **Retryable status:** retry, respecting `Retry-After`, or raise `TransientError` on the last attempt.
6. **Any other error status:** raise `PermanentError` straight away.
7. **Success:** return the JSON.

### Backoff: wait longer each time

If a server is overloaded, hammering it with instant retries makes things worse. **Exponential backoff** doubles the wait after each failure: 0.5s, 1s, 2s, 4s, and so on, capped at a maximum.

### Jitter: don’t all come back at once

Picture 500 customer jobs that all failed when the API blipped at 02:00:00. With plain backoff, all 500 retry at exactly 02:00:00.5, then at 02:00:01.5, in lockstep, knocking the server over again each time. This is the **thundering herd**.

**Full jitter** spreads them out. Instead of waiting exactly the backoff time, each client waits a random time between zero and that ceiling:

```python
ceiling = min(max_delay, base_delay * 2 ** (attempt - 1))
delay = rng.uniform(0, ceiling)
```

It sounds wasteful, since some clients retry almost instantly. In practice it gets the whole herd through faster, because the retries no longer collide.

The random number generator is passed in (`rng=random.Random(42)` in tests), so tests get the same “random” delays every run. It’s the same dependency-injection idea as last week’s clock.

### Exercise 2.1: the worst case

With relay’s default policy (5 attempts, base 0.5s, maximum 30s) and the default 10-second read timeout, what’s the longest one `get_json` call can take before it gives up, if every attempt times out? Is that acceptable for a nightly batch job? For a web page a customer’s user is waiting on?

- Solution

  Five attempts × 10s timeout = 50s, plus at most four waits with ceilings of 0.5 + 1 + 2 + 4 = 7.5s. That’s up to about **57.5 seconds**.

  For a nightly job that’s fine: patience is cheap. For a page someone is staring at, it’s terrible. You’d use a much tighter policy there (2 attempts, a 2-second timeout) and show a “try again” message instead. The right retry policy depends on who’s waiting, which is why it’s a parameter and not a constant.

### Exercise 2.2: classify these

For each, decide: retry with backoff, refresh the token once, or fail straight away?

1. `httpx.ConnectError` because DNS couldn’t resolve the hostname
2. 404 on `/v1/customers/99999`
3. 503 with `Retry-After: 120`
4. 400 `{"error": "page_token expired"}` halfway through paginating
5. 403 `{"error": "insufficient_scope"}`

- Solution
  1. relay retries it, because it’s a `TransportError`. But a hostname that doesn’t resolve rarely fixes itself in seconds, so this is usually a configuration mistake. The final error message should make that obvious.
  2. Fail. The customer doesn’t exist; that’s an answer, not a glitch.
  3. Retry, but only after at least 120 seconds, which is longer than relay’s 30-second maximum. relay honours the server and waits 120s. Some teams would rather give up and alert; it’s a choice to agree with the customer.
  4. Fail with a clear message. Retrying with the same expired cursor can’t work. The fix (restart pagination, or fetch faster) belongs to the caller.
  5. Fail, and say exactly which scope is missing. A fresh token has the same scopes, so refreshing is pointless. Someone has to change the app’s permissions.

## Lesson 3: Pagination and generators (1.5 hours)

**The point:** APIs hand data over a page at a time. Your code should hide that, and use only as much memory as one page needs.

### Three pagination styles you’ll meet

| Style | Request looks like | Weakness |
| --- | --- | --- |
| Offset | `?offset=200&limit=100` | Records added or deleted mid-way shift everything: you skip or repeat rows |
| Page number | `?page=3&per_page=100` | The same weakness as offset |
| Cursor | `?page_token=eyJpZCI6MjAwfQ` | Stable under changes, but you can only go forward, and cursors can expire |

Cursors are the most common style in modern APIs, and they’re what relay supports. Some APIs put the next link in a `Link:` response header instead of the body. The idea is the same.

### Generators: produce items as they’re needed

A function containing `yield` is a **generator**. Calling it doesn’t run it. It returns an object that runs the function up to the next `yield` each time you ask for an item.

```python
def countdown(n):
    while n > 0:
        print(f"(working out {n})")
        yield n
        n -= 1

items = countdown(3)   # nothing printed yet
next(items)            # (working out 3) -> 3
list(items)            # (working out 2) (working out 1) -> [2, 1]
```

`paginate` works the same way: `yield from page["items"]` hands out one page’s items, and the next page is only fetched when the caller asks for more. A million customers never sit in memory at once, and `next(client.paginate(...))` costs exactly one request.

### Defend against broken APIs

Real APIs sometimes return the same cursor twice, which turns a naive loop into an infinite one that hammers their server all night. Keep a set of cursors you’ve seen, and raise an error if one comes back.

### Exercise 3.1: lazy or not?

How many HTTP requests does each line make, for an endpoint with 10 pages of 40 items?

```python
pages = client.paginate("customers")              # a
first = next(client.paginate("customers"))        # b
top = list(itertools.islice(client.paginate("customers"), 50))  # c
n = sum(1 for _ in client.paginate("customers"))  # d
```

- Solution

  (a) **0**: creating a generator runs nothing. (b) **1**. (c) **2**: 50 items needs the first page of 40 plus 10 from page 2. (d) **10**: counting has to see everything. Laziness is what lets a caller stop early and only pay for what they used.

## Lesson 4: OAuth 2.0 client credentials (1.5 hours)

**The point:** machine-to-machine APIs (your job talking to their CRM, with no human logging in) almost always use the **client credentials** flow. Get it right once and you’ll reuse it in every engagement.

### The flow

1. The customer’s admin registers your app and gives you a **client id** and a **client secret**. Treat the secret like a password.
2. Your code POSTs them to the **token endpoint**, as HTTP Basic auth with the form body `grant_type=client_credentials` (and sometimes a `scope`).
3. You get back an **access token** and `expires_in`, often 3600 seconds.
4. Every API call sends `Authorization: Bearer <token>`.
5. When it expires, go back to step 2.

### Three things that go wrong in real deployments

- **Fetching a token for every request.** It’s slow, and token endpoints often have strict rate limits. Cache the token until it’s nearly expired.
- **Using a token that expires on the way.** Refresh a little early. relay’s `skew` (30 seconds by default) treats a token as expired that many seconds before it really is.
- **Clocks disagree.** Your server’s clock and theirs differ, and a token can be revoked early. So when the API answers 401 anyway, throw the token away and try exactly *once* more. A second 401 means the credentials are wrong, not the timing.

### Secrets hygiene

Never put a secret in code, a commit, a log line or an exception message. Read it from an environment variable or a secrets manager. At a customer’s site, use whatever they already run (AWS Secrets Manager, Vault, Azure Key Vault). Phase 4 covers this.

```python
import os

auth = ClientCredentials(
    token_url=os.environ["CRM_TOKEN_URL"],
    client_id=os.environ["CRM_CLIENT_ID"],
    client_secret=os.environ["CRM_CLIENT_SECRET"],   # a KeyError beats a silent empty string
    http=http,
)
```

### Exercise 4.1: when skew goes wrong

Run the flaky server with `--token-ttl 3`, and the example with `skew=5` (as it is in the pack). Watch the log: how often does it fetch a token, and why? What rule about `skew` and token lifetime does this show?

- Solution

  It fetches a new token before **every** request. Each token lives 3 seconds, but relay treats it as expired 5 seconds before expiry, which is before it was even issued, so every cached token already looks stale.

  The rule: skew must be much smaller than the token’s lifetime. A safe default is a small fraction of it (30 seconds against an hour). If a vendor issues very short tokens, adjust skew to match, and say so in your integration notes.

## Lesson 5: Logging that helps at 2 a.m. (1 hour)

**The point:** when a customer’s nightly job fails, the log is all you’ll have. Write logs for the tired person reading them, and never leak secrets into them.

### The logging module in four lines

```python
import logging

log = logging.getLogger("relay")    # one named logger per library or module
log.warning("retrying %s after %s (attempt %d of %d)", url, reason, attempt, max_attempts)
```

| Level | Use for |
| --- | --- |
| DEBUG | Detail you’d only want while investigating |
| INFO | Normal milestones: “fetched 250 customers in 1.3s” |
| WARNING | Something went wrong but was handled: a retry |
| ERROR | It failed, and someone needs to know |

### Rules for libraries like relay

1. **Libraries log; applications configure.** relay calls `getLogger("relay")` and never `logging.basicConfig()`. The application (your example script, or the customer’s job) decides where logs go and how much detail to show.
2. **Pass values as arguments**, as in `log.warning("... %s", url)`, not as f-strings. The message is only built if that level is switched on, and log tools can group messages by their template.
3. **Log decisions with their reasons**: “retrying after 503, waiting 0.13s” beats “error occurred”.
4. **Never log secrets.** No tokens, no `Authorization` headers, no client secrets. Note that httpx’s own INFO logs show full URLs, so an API that takes its key as a URL parameter would leak it. Quieten them with `logging.getLogger("httpx").setLevel(logging.WARNING)`.

In tests, the built-in `caplog` fixture captures log records so you can assert on them. You’ll see it in `test_retries_are_logged`.

### Exercise 5.1: improve these log lines

Rewrite each one:

```python
log.error("Error!")
log.info(f"token={token}")
log.warning("retry")
print("fetched page")
```

- Solution

  ```python
  log.error("giving up on %s after %d attempts: %s", url, attempts, reason)
  log.info("fetched a new access token, valid for %ds", expires_in)   # never the token itself
  log.warning("retrying %s after %s (attempt %d of %d), waiting %.2fs", url, reason, n, total, delay)
  log.debug("fetched page %d with %d items", page_number, len(items))
  ```

  The `print` becomes a DEBUG log line. Libraries should never print, because the application can’t silence or redirect a print.

## Build: relay in seven stages (9 hours)

| Stage | You write | Tests to run | Time |
| --- | --- | --- | --- |
| 1 | Repo set-up; read `errors.py` and the test helpers | `uv run pytest` (45 fail) | 30 min |
| 2 | `RetryPolicy` checks and `delay`, `retry_after_seconds` | `tests/test_retry.py` | 1 hr |
| 3 | `ClientCredentials` | `tests/test_auth.py` | 1.5 hr |
| 4 | `ApiClient.get_json` | `tests/test_client.py` | 2.5 hr |
| 5 | Tests for `paginate`, then `paginate` itself | `tests/test_paginate.py` | 1.5 hr |
| 6 | A field test against the flaky server | Manual, with notes | 1.5 hr |
| 7 | README and release v0.1.0 | Everything, plus CI | 30 min |

### Stage 1: read before you write

Set up the repo as the pack’s README describes. Then read two files closely:

- `src/relay/errors.py`: four exception classes. Callers can catch `RelayError` to handle everything, or catch `TransientError` alone to, say, reschedule the job.
- `tests/conftest.py`: `Script` plays back a list of replies (or exceptions) in order and records every request. `fake_sleep` collects the delays instead of sleeping, so a test with five retries runs instantly. `FakeClock` is a clock you move by hand.

Before going on, write a one-paragraph note in your own words on how `Script` lets a test simulate “503, then a timeout, then success”.

### Stage 2: the retry policy

Branch: `stage-2-retry`. Fill in the TODOs in `retry.py`.

- Solution

  ```python
      def __post_init__(self) -> None:
          if self.max_attempts < 1:
              raise ValueError("max_attempts must be at least 1")
          if self.base_delay < 0 or self.max_delay < 0:
              raise ValueError("delays cannot be negative")
  
      def delay(self, attempt: int, rng: random.Random) -> float:
          ceiling = min(self.max_delay, self.base_delay * 2 ** (attempt - 1))
          return rng.uniform(0, ceiling)
  
  
  def retry_after_seconds(value: str | None, now: datetime | None = None) -> float | None:
      if value is None:
          return None
      value = value.strip()
      if value.isdigit():
          return float(value)
      try:
          when = parsedate_to_datetime(value)
      except (TypeError, ValueError):
          return None
      if when.tzinfo is None:
          when = when.replace(tzinfo=UTC)
      now = now or datetime.now(UTC)
      return max(0.0, (when - now).total_seconds())
  ```

  `"-5".isdigit()` is False, so a negative value falls through to date parsing, fails, and returns None. That’s the safe answer for nonsense.

### Stage 3: tokens

Branch: `stage-3-auth`. Fill in `token`, `invalidate` and `_fetch` in `auth.py`.

- Hint

  `token()` is three lines: if there’s no cached token, or `self._clock() >= expires_at - skew`, fetch a new one; then return its value. In `_fetch`, check for 400 and 401 *before* calling `raise_for_status()`, so those become your friendlier `AuthError`.
- Solution

  ```python
      def token(self) -> str:
          if self._token is None or self._clock() >= self._token.expires_at - self._skew:
              self._token = self._fetch()
          return self._token.value
  
      def invalidate(self) -> None:
          self._token = None
  
      def _fetch(self) -> Token:
          data = {"grant_type": "client_credentials"}
          if self._scope:
              data["scope"] = self._scope
          response = self._http.post(
              self._token_url,
              data=data,
              auth=(self._client_id, self._client_secret),
              timeout=10,
          )
          if response.status_code in (400, 401):
              raise AuthError(
                  "token request was rejected: check the client id and secret",
                  status=response.status_code,
                  url=self._token_url,
              )
          response.raise_for_status()
          body = response.json()
          expires_in = float(body.get("expires_in", 3600))
          return Token(value=body["access_token"], expires_at=self._clock() + expires_in)
  ```

  The error message tells the reader what to check, and never includes the secret.

### Stage 4: get\_json

Branch: `stage-4-get-json`. This is the heart of the library. Follow the decision order from Lesson 2. Get the tests passing in this order: the happy path, then retries, then token refresh.

- Hint

  Use a `while True:` loop with an `attempt` counter and a `refreshed` flag. Each branch either `continue`s (try again), `raise`s, or `return`s. `httpx.TransportError` is the parent class of timeouts and connection errors, so one `except` catches them all. Raise `TransientError(...) from exc` so the original error survives as `__cause__`.
- Solution

  ```python
      def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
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
              except httpx.TransportError as exc:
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
  ```

  The check `attempt >= max_attempts` comes *before* the wait, so the client never sleeps when there’s no attempt left. `test_gives_up_after_max_attempts` checks exactly that.

### Stage 5: paginate, tests first

Branch: `stage-5-paginate`. The pack’s `tests/test_paginate.py` holds only helpers and a list of seven behaviours. Write a test for each, see them fail, commit them, then write `paginate`.

- Solution: the tests

  ```python
  def test_single_page(fake_sleep, rng):
      script = Script(page([1, 2]))
      assert list(make(script, fake_sleep, rng).paginate("things")) == [1, 2]
  
  
  def test_follows_cursors_and_keeps_other_params(fake_sleep, rng):
      script = Script(page([1, 2], "c2"), page([3], "c3"), page([4]))
      items = list(make(script, fake_sleep, rng).paginate("things", {"status": "active"}))
      assert items == [1, 2, 3, 4]
      params = [dict(r.url.params) for r in script.requests]
      assert params == [
          {"status": "active"},
          {"status": "active", "page_token": "c2"},
          {"status": "active", "page_token": "c3"},
      ]
  
  
  @pytest.mark.parametrize("last_cursor", [None, "", 0])
  def test_empty_or_missing_cursor_ends(last_cursor, fake_sleep, rng):
      script = Script(json_reply({"items": [1], "next_page_token": last_cursor}))
      assert list(make(script, fake_sleep, rng).paginate("things")) == [1]
  
  
  def test_empty_page_with_cursor_keeps_going(fake_sleep, rng):
      script = Script(page([], "c2"), page([1]))
      assert list(make(script, fake_sleep, rng).paginate("things")) == [1]
  
  
  def test_repeated_cursor_is_an_error_not_an_endless_loop(fake_sleep, rng):
      script = Script(page([1], "same"), page([2], "same"))
      with pytest.raises(PermanentError):
          list(make(script, fake_sleep, rng).paginate("things"))
  
  
  def test_is_lazy(fake_sleep, rng):
      script = Script(page([1, 2], "c2"), page([3]))
      items = make(script, fake_sleep, rng).paginate("things")
      assert next(items) == 1
      assert len(script.requests) == 1
  
  
  def test_custom_keys(fake_sleep, rng):
      script = Script(json_reply({"data": [1], "next": "p2"}), json_reply({"data": [2]}))
      client = make(script, fake_sleep, rng)
      items = list(client.paginate("x", items_key="data", cursor_key="next", cursor_param="after"))
      assert items == [1, 2]
      assert script.requests[1].url.params["after"] == "p2"
  ```
- Solution: paginate

  ```python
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
  ```

  `dict(params or {})` makes a copy, so pagination never changes the dict the caller passed in.

### Stage 6: field test

Branch: `stage-6-field-test`. Run the example against the flaky server at failure rates of 0, 0.3 and 0.6. For each, record the time taken, the number of retries (count the WARNING lines) and whether all 250 customers arrived. Then try `--failure-rate 0.9`. What happens, and is that the right behaviour?

Add a **Field test** table to the README with your numbers, and one paragraph on how you’d choose a policy for a real customer.

- What to expect

  At 0 to 0.6 every customer arrives; only the time grows. At 0.9, some page eventually fails 6 times in a row, and the run ends with a `TransientError`. That’s correct: a client that never gives up turns an outage into a hung job. The error should be loud and specific, so the job’s scheduler can alert someone.

### Stage 7: release

Branch: `stage-7-release`. Write the README for another engineer: what relay does, a 10-line usage example, what is and isn’t retried, how token refresh works, the field-test table, and known limits (GETs only; no rate limiting on your side). Merge with CI green and tag `v0.1.0`.

In Week 6 you’ll install it into another project straight from GitHub with `uv add git+https://github.com/mvhungrydev/relay --tag v0.1.0`, so make the README good enough that you’d want to use it.

### Stretch goals

1. Add `post_json(path, body, *, idempotency_key=None)` that only retries when an idempotency key is given. Read how payment APIs use `Idempotency-Key` headers.
2. Add a client-side rate limiter (a token bucket) so relay never sends more than N requests a second. Week 5 builds one, async.
3. Add a total time budget to `RetryPolicy`: give up when the next wait would take the call past, say, 60 seconds overall.

## Customer drill and writing task (5 hours)

### Role-play: the vendor who says it’s your fault (45 minutes)

**Setup:** You’re integrating a customer’s CRM vendor. Their API returns 503 around 4% of the time, and 429 at night when your job runs. Jordan Wells, the vendor’s support engineer, says their API “meets its SLA” and suggests your code is the problem. Your customer is on the call, listening.

**Your goals:**

1. Stay factual and calm. Bring numbers from your field test, not adjectives.
2. Find out the actual rate limits and when their maintenance windows are, neither of which is in their docs.
3. Agree on what you’ll change (backoff, scheduling) and what you’re asking them for (higher limits, documented `Retry-After`).
4. Make sure the customer leaves seeing you as the person in control, without the vendor losing face.

**To start:** message me “Start Week 4 role-play”.

### Decomposition case: “Sync our CRM into the warehouse every hour” (45 minutes, timed)

A customer wants their CRM (200,000 contacts; the API returns 100 per page and allows 10 requests a second) copied into their warehouse hourly. Write out:

1. Clarifying questions: does every field change? Must deletes sync? How fresh is “hourly” really?
2. The arithmetic: how long does a full sync take at the rate limit? Does it fit in an hour?
3. Ways to make it fit: incremental sync with an `updated_since` filter, parallelism, a nightly full sync plus hourly incremental runs
4. What happens when a run fails halfway through, and how the next run recovers

Then message me “Review my Week 4 case”.

### Writing: an integration note (2 hours)

Write a one-page `docs/integration-notes.md` for relay as if handing it to the customer’s team. Cover what relay does on each kind of failure, the default retry policy and when to change it, how credentials are supplied (environment variables, never code), what gets logged (and what is deliberately never logged), and your field-test results. An on-call engineer should be able to answer “why did last night’s job take 40 minutes?” from this page alone.

## Done when

- [ ] Exercises 1.1 to 5.1 attempted, each before opening its solution
- [ ] All 55 tests pass with at least 95% coverage, and CI is green on the new public `relay` repo
- [ ] `paginate` tests committed before the `paginate` code
- [ ] Field-test table in the README for failure rates 0, 0.3, 0.6 and 0.9
- [ ] No secret appears anywhere in code, logs or tests (search the repo for `s3cret` outside the flaky server and its example)
- [ ] `v0.1.0` tagged, installable with `uv add git+https://github.com/mvhungrydev/relay`
- [ ] Role-play, decomposition case and integration note done

**Next week:** Week 5 is concurrency. Fetching 200,000 contacts one request at a time is slow, so you’ll make relay async, run many requests at once, and build a rate limiter so going faster never means getting banned.
