# Week 5: Concurrency

## This week at a glance

Last week’s relay waits for each request to finish before sending the next. Most of that time is spent waiting on the network, not working. This week relay learns to keep many requests in flight at once, and to do it politely, so going faster never gets you rate-limited or banned.

Here’s the comparison you’ll reproduce against the flaky server (fetching 120 customers one by one; the server allows 20 requests a second, and each lookup takes 50 ms):

| Approach | Time | Requests sent |
| --- | --- | --- |
| One at a time | 10.0s | 141 |
| 50 at once, no rate limiter | 9.3s | 320 |
| 50 at once, limiter at 18/s | 8.0s | 147 |
| 10 at once, limiter at 18/s | 7.7s | 142 |

The second row is this week’s lesson in one line. Fifty requests at once *without* a limiter was barely faster, and sent more than twice as many requests, because most of them bounced off the rate limit and had to be retried. Concurrency without a rate limit is just a way to get throttled.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Lessons 1–5 |
| Build | 9 | relay 0.2, Stages 1–6 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A capacity note |

**Starter pack:** `week05-relay-async.zip`, an overlay for your relay repo. After you apply it, 23 tests fail.

## Lesson 1: Threads, processes and async (1.5 hours)

**The point:** first work out *why* the program is slow. The right tool depends on whether it’s waiting or computing.

| Work is mostly... | Example | Use | Why |
| --- | --- | --- | --- |
| Waiting on the network or disk | API calls, database queries, file downloads | **asyncio** (or threads) | While one request waits, others can be sent. Thousands of waits cost almost nothing. |
| Computing in Python | Parsing huge files, number crunching, model features | **processes** | Each process has its own interpreter, so it uses its own CPU core |
| Waiting, inside a library that isn’t async | An old SDK, or boto3 | **threads** | Wrap the blocking calls; each thread waits independently |

### Why threads don’t speed up computing

Standard Python has a **Global Interpreter Lock (GIL)**: only one thread runs Python code at any moment. Threads still help with waiting, because a thread waiting on the network releases the lock. But four threads computing take turns on one core. Python 3.13 added an optional “free-threaded” build without the GIL; it’s still experimental, so don’t count on it at a customer’s site.

### Exercise 1.1: measure it

Save this as `examples/threads_vs_processes.py` and run it. Predict each time before you look.

```python
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor


def count_primes(limit: int) -> int:          # CPU-bound: pure computation
    return sum(all(n % d for d in range(2, int(n**0.5) + 1)) for n in range(2, limit))


def wait_for_api(_: int) -> int:              # I/O-bound: mostly waiting
    time.sleep(0.5)
    return 1


def timed(label, pool_cls, fn, jobs):
    start = time.perf_counter()
    with pool_cls(max_workers=4) as pool:
        list(pool.map(fn, jobs))
    print(f"{label:<28} {time.perf_counter() - start:5.2f}s")


if __name__ == "__main__":                    # required for processes on Mac and Windows
    cpu_jobs, io_jobs = [150_000] * 4, list(range(4))
    start = time.perf_counter()
    [count_primes(j) for j in cpu_jobs]
    print(f"{'CPU, one after another':<28} {time.perf_counter() - start:5.2f}s")
    timed("CPU, 4 threads", ThreadPoolExecutor, count_primes, cpu_jobs)
    timed("CPU, 4 processes", ProcessPoolExecutor, count_primes, cpu_jobs)
    timed("I/O, 4 threads", ThreadPoolExecutor, wait_for_api, io_jobs)
    timed("I/O, 4 processes", ProcessPoolExecutor, wait_for_api, io_jobs)
```

- What to expect

  On a 2-core machine, one run gave: CPU one after another 0.68s, 4 threads 0.71s (no faster: the GIL), 4 processes 0.43s. For I/O, both threads and processes took 0.50s, the same as one wait, because all four waits overlap.

  On your Mac with more cores, processes should win the CPU test by more. The lesson holds either way: threads don’t help computing, and for waiting, processes add start-up cost and gain nothing over threads. For thousands of concurrent waits, asyncio beats both, because a coroutine costs far less memory than a thread.

## Lesson 2: asyncio fundamentals (2 hours)

**The point:** async code is ordinary-looking code that politely steps aside whenever it would wait, so other work can run in the meantime.

### The four words

```python
import asyncio

import httpx


async def fetch(http: httpx.AsyncClient, n: int) -> dict:   # async def: a coroutine function
    response = await http.get(f"https://api.example.com/customers/{n}")  # await: pause here
    return response.json()


async def main() -> None:
    async with httpx.AsyncClient() as http:
        customers = await asyncio.gather(*(fetch(http, n) for n in range(1, 11)))
        print(len(customers))


asyncio.run(main())       # asyncio.run: start the event loop, run main, stop
```

| Word | Meaning |
| --- | --- |
| `async def` | Calling it doesn’t run it: you get a *coroutine*, a paused piece of work |
| `await` | Run this coroutine; while it waits, let the **event loop** run something else |
| event loop | The scheduler. It resumes whichever coroutine’s wait has finished. |
| `asyncio.gather(...)` | Run several coroutines concurrently, and return their results in order |

The ten requests above go out almost together and finish in about the time of the slowest one, not the sum of all ten.

### Trap 1: blocking the loop

There is only one thread. A blocking call inside async code freezes *everything*:

```python
async def bad():
    time.sleep(1)            # blocks the whole loop: nothing else runs for a second
    requests.get(url)        # same: a non-async HTTP library

async def good():
    await asyncio.sleep(1)   # steps aside while waiting
    await http.get(url)      # httpx.AsyncClient
```

If you must call blocking code (an old SDK), use `await asyncio.to_thread(blocking_fn, arg)`, which runs it in a thread and awaits the result.

### Trap 2: late binding in lambdas

You’ll build job factories in a loop. This is a classic bug:

```python
jobs = [lambda: i for i in range(3)]
[job() for job in jobs]      # [2, 2, 2]: every lambda reads i *when called*, after the loop

jobs = [lambda i=i: i for i in range(3)]
[job() for job in jobs]      # [0, 1, 2]: the default argument captures i now
```

`fetch_many` in Stage 4 needs exactly this fix.

### Testing async code without a plugin

This week’s tests call `asyncio.run(...)` inside ordinary test functions. That’s simple and needs no extra packages. Async fakes follow the same idea as before: an `async def fake_sleep(seconds)` that records the delay and moves a fake clock, so a test of a 10-second rate limit runs in microseconds.

### Exercise 2.1: spot the problems

There are three bugs here. Find them before running anything.

```python
async def fetch_all(ids):
    async with httpx.AsyncClient() as http:
        results = []
        for n in ids:
            results.append(http.get(f"{BASE}/customers/{n}"))
        time.sleep(0.1)
        return [r.json() for r in results]
```

- Solution
  1. `http.get(...)` is never awaited, so `results` holds coroutines, not responses, and `r.json()` fails.
  2. Even with `await` added inside the loop, the requests would run one after another. To run them concurrently, collect the coroutines and `await asyncio.gather(*coroutines)`.
  3. `time.sleep(0.1)` blocks the event loop. Use `await asyncio.sleep(0.1)`, or better, delete it.

  ```python
  async def fetch_all(ids):
      async with httpx.AsyncClient() as http:
          responses = await asyncio.gather(*(http.get(f"{BASE}/customers/{n}") for n in ids))
          return [r.json() for r in responses]
  ```

  This version has no limit at all. With 200,000 ids it opens 200,000 requests at once, which is Lesson 3’s problem.

## Lesson 3: Bounding concurrency and handling failures (1.5 hours)

**The point:** “as many as possible at once” melts servers and runs out of sockets. Choose a number, and make one failure cost one job, not the whole batch.

### Two ways to cap concurrency

**A semaphore** is a counter of free slots. Everything starts at once, but only N get past the gate together:

```python
limit = asyncio.Semaphore(10)

async def fetch_one(n):
    async with limit:                  # waits here if 10 are already inside
        return await client.get_json(f"customers/{n}")

results = await asyncio.gather(*(fetch_one(n) for n in ids))
```

**A worker pool** starts exactly N workers that pull jobs from a queue until it’s empty:

```python
queue = asyncio.Queue()
for n in ids:
    queue.put_nowait(n)

async def worker():
    while True:
        try:
            n = queue.get_nowait()
        except asyncio.QueueEmpty:
            return
        results[n] = await client.get_json(f"customers/{n}")

async with asyncio.TaskGroup() as group:
    for _ in range(10):
        group.create_task(worker())
```

Both cap concurrency at 10. The semaphore version creates every coroutine up front: 200,000 small objects for 200,000 ids. The worker pool only ever has 10, and it’s the shape you’ll reuse for job queues in Phase 2. relay’s `run_all` is a worker pool.

### When one job fails

| Tool | When a job raises |
| --- | --- |
| `asyncio.gather(...)` | The first exception is raised to you, but the other jobs keep running unwatched |
| `asyncio.gather(..., return_exceptions=True)` | Exceptions come back as values in the results list |
| `asyncio.TaskGroup` | Cancels every other task, then raises all the errors together as an `ExceptionGroup` |

For a batch of independent lookups, one missing customer must not cancel the other 199,999. So `run_all` catches each job’s exception inside the worker and records it in an `Outcome`, and the TaskGroup only ever sees clean exits. You get a full report: 199,998 succeeded, 2 failed, and here’s why.

### Exercise 3.1: pick the behaviour

For each job, should one failure cancel the rest, or be recorded so the rest carry on?

1. Fetching 500 customer records for a nightly sync
2. Three steps that must all succeed: create an account, set its permissions, send a welcome email
3. Calling three pricing APIs and taking the cheapest answer

- Solution
  1. **Record and carry on** (`run_all`), then report the failures. Retry them later.
  2. **Cancel the rest.** These aren’t independent: a welcome email for an account whose permissions failed is wrong. Use a TaskGroup, or just run them in order, and think about undoing step 1 if step 2 fails.
  3. **Record and carry on.** Two answers out of three is still useful, so take the cheapest one that succeeded. Fail only if all three fail.

## Lesson 4: Rate limiting with a token bucket (1.5 hours)

**The point:** concurrency is how many requests are in flight. Rate is how many you send per second. APIs limit the rate, so you need to control both.

### The token bucket

Picture a bucket that holds up to `capacity` tokens and refills at `rate` tokens per second, never overflowing. Each request takes a token. If the bucket is empty, you wait for one to drip in.

- A full bucket allows a **burst** of `capacity` requests straight away.
- Over any longer period, you never average more than `rate` per second.

The arithmetic is small. You don’t need a background timer: just work out how much has dripped in since you last looked.

```python
def _refill(self):
    now = self._clock()
    self._tokens = min(self._capacity, self._tokens + (now - self._updated) * self._rate)
    self._updated = now
```

When there aren’t enough tokens, sleep for exactly `(needed - available) / rate` seconds, then check again. An `asyncio.Lock` around the wait makes callers queue up fairly instead of all waking at once and racing for the same token.

### The bug I hit writing the solution

The first version of `acquire` hung forever in one test (a rate of 10, over 101 acquires). Why? In floating-point arithmetic, 0.1 × 10 can come out as `0.9999999999999999` rather than `1.0`. The bucket was one hair short of a token, so it slept for about 1e-17 seconds. Added to a clock reading of 9.9, that’s too small to change the number at all, so the clock never moved. The loop spun forever.

The fix is a small tolerance: treat a bucket within `EPSILON = 1e-9` of enough as enough. The lesson generalises: **never compare floats for exact equality in a loop condition.** The test caught it in seconds because it used a fake clock. Against a real clock it would have looked like an occasional, unexplained hang in production.

### Choosing the numbers

- Set `rate` a little **below** the API’s documented limit (18 against a limit of 20). That leaves room for clock differences and other clients sharing the same API key.
- Keep `capacity` small (a few requests), so a burst can’t break a per-second limit.
- Set concurrency to roughly `rate × typical response time`, plus some headroom. At 18 per second with 50 ms responses, about 1 in flight is enough on average; 10 covers slow responses comfortably. More than that just queues up at the limiter.

### Exercise 4.1: work the bucket by hand

A bucket with `rate=2, capacity=4` starts full at t = 0. Requests arrive at t = 0 (five of them), at t = 1 (one) and at t = 10 (six). At what time is each request allowed through?

- Solution
  - t = 0: the first four go straight through (the burst), emptying the bucket. The fifth waits for one token: 1 / 2 = 0.5s, so it goes at **t = 0.5**.
  - t = 1: since t = 0.5 the bucket has gained 0.5 × 2 = 1 token, so this request goes at **t = 1.0**.
  - t = 10: nine seconds of refill would be 18 tokens, but the bucket caps at 4. Four go at t = 10, and the remaining two at **t = 10.5** and **t = 11.0**.

## Lesson 5: Timeouts, cancellation and streaming (1.5 hours)

**The point:** long-running work needs a way to stop: a deadline for the whole job, not just for each request. And large files should flow through your program, never sit whole in memory.

### A deadline for a whole batch

Per-request timeouts don’t bound a whole job: 5,000 requests that each take 9 seconds all pass a 10-second timeout. `asyncio.timeout` sets a deadline for a whole block. When it expires, the work inside is **cancelled**:

```python
try:
    async with asyncio.timeout(300):              # five minutes for the whole sync
        results = await client.fetch_many(paths, concurrency=10)
except TimeoutError:
    log.error("sync did not finish in 5 minutes; the next run will pick up the rest")
```

Cancellation arrives inside a coroutine as an `asyncio.CancelledError` at an `await`. Two rules follow: never swallow `CancelledError` with a bare `except:`, and put clean-up in `finally` blocks or `async with`, which run even when work is cancelled. relay’s `run_all` catches `Exception`, which deliberately does *not* include `CancelledError`. That’s why cancellation still works through it.

### Streaming big responses

`response.json()` reads the whole body into memory, which is fine for a page of 40 customers and not for a 3 GB export. Stream it instead:

```python
async with http.stream("GET", f"{BASE}/exports/2026-01.csv") as response:
    response.raise_for_status()
    with open("export.csv", "wb") as out:
        async for chunk in response.aiter_bytes():   # pieces of about 64 KB
            out.write(chunk)
```

For line-based formats (CSV, JSON Lines), `response.aiter_lines()` hands you one line at a time. Process each and move on, so memory stays flat however big the file.

### Exercise 5.1: stream and count

Write a function `count_lines(http, url) -> int` that streams a URL and counts its lines without ever holding the whole body. Test it with `httpx.MockTransport` returning a 100,000-line body. How would you prove it doesn’t load everything at once?

- Solution

  ```python
  async def count_lines(http: httpx.AsyncClient, url: str) -> int:
      count = 0
      async with http.stream("GET", url) as response:
          response.raise_for_status()
          async for _ in response.aiter_lines():
              count += 1
      return count
  
  
  def test_counts_streamed_lines():
      body = "\n".join(f"row {n}" for n in range(100_000)).encode()
      http = httpx.AsyncClient(
          transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body))
      )
      assert asyncio.run(count_lines(http, "https://example.com/big.csv")) == 100_000
  ```

  This mock hands over the body all at once, so the test checks correctness, not memory. To check memory, run it against a really large file (or a generator-backed fake that produces lines on demand) and watch the process’s memory with `tracemalloc`: it should stay flat as the file grows.

## Build: relay 0.2 in six stages (9 hours)

| Stage | You write | Tests to run | Time |
| --- | --- | --- | --- |
| 1 | Exercise 1.1, plus applying the pack | `uv run pytest` (23 fail) | 1 hr |
| 2 | `TokenBucket._refill` and `acquire` | `tests/test_ratelimit.py` | 1.5 hr |
| 3 | `Outcome.ok` and `run_all` | `tests/test_jobs.py` | 1.5 hr |
| 4 | `AsyncApiClient.get_json` and `fetch_many` | `tests/test_aio.py` | 2 hr |
| 5 | The four-way comparison against the flaky server | Manual, with notes | 2 hr |
| 6 | README, CHANGELOG, release v0.2.0 | Everything, plus CI | 1 hr |

### Stage 2: the token bucket

Branch: `stage-2-bucket`. Get `test_waits_exactly_long_enough_when_empty` passing first, then the others. Write `acquire` **without** the `EPSILON` tolerance at first, run `uv run pytest -k long_run`, and watch it hang (press Ctrl+C after a few seconds). Then add the tolerance. Seeing the bug yourself is the point.

- Solution

  ```python
      async def acquire(self, tokens: float = 1.0) -> None:
          if tokens > self._capacity:
              raise ValueError(f"cannot take {tokens} tokens from a bucket of {self._capacity}")
          async with self._lock:
              while True:
                  self._refill()
                  if self._tokens + EPSILON >= tokens:
                      self._tokens -= tokens
                      return
                  await self._sleep((tokens - self._tokens) / self._rate)
  
      def _refill(self) -> None:
          now = self._clock()
          elapsed = now - self._updated
          self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
          self._updated = now
  ```

### Stage 3: the worker pool

Branch: `stage-3-run-all`. Use Lesson 3’s worker-pool shape. The trickiest test is `test_never_more_than_concurrency_at_once`: it counts how many jobs are active at the same moment.

- Solution

  ```python
      @property
      def ok(self) -> bool:
          return self.error is None
  
  
  async def run_all(jobs, *, concurrency):
      if concurrency < 1:
          raise ValueError("concurrency must be at least 1")
      queue: asyncio.Queue[str] = asyncio.Queue()
      for key in jobs:
          queue.put_nowait(key)
      results = {}
  
      async def worker() -> None:
          while True:
              try:
                  key = queue.get_nowait()
              except asyncio.QueueEmpty:
                  return
              try:
                  results[key] = Outcome(key, value=await jobs[key]())
              except Exception as exc:
                  results[key] = Outcome(key, error=exc)
  
      async with asyncio.TaskGroup() as group:
          for _ in range(min(concurrency, len(jobs))):
              group.create_task(worker())
      return {key: results[key] for key in jobs}
  ```

  Notice that `results` is a plain dict shared by every worker, with no lock. That’s safe in asyncio because only one coroutine runs at a time, and nothing can interrupt between `await` points. With threads, the same code would need a lock.

### Stage 4: the async client

Branch: `stage-4-async-client`. Port the decision order from Week 4’s `get_json` to async: add `await` wherever it waits, drop the token logic, and acquire from the limiter before every attempt. Then write `fetch_many` on top of `run_all`.

- Hint

  Copy your sync `get_json`, delete the 401 branch and the auth header, and add `await` in three places: the limiter, `self._http.get` and `self._wait`. For `fetch_many`, build `{path: (lambda p=path: self.get_json(p)) for path in paths}`. Without `p=path`, every job fetches the last path (Lesson 2, trap 2).
- Solution

  ```python
      async def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
          url = f"{self._base_url}/{path.lstrip('/')}"
          attempt = 0
          while True:
              attempt += 1
              if self._limiter is not None:
                  await self._limiter.acquire()
              try:
                  response = await self._http.get(url, params=params, timeout=self._timeout)
              except httpx.TransportError as exc:
                  if attempt >= self._policy.max_attempts:
                      raise TransientError(
                          f"gave up after {attempt} attempts: {type(exc).__name__}", url=url
                      ) from exc
                  await self._wait(attempt, None, url, type(exc).__name__)
                  continue
              status = response.status_code
              if status in self._policy.retry_statuses:
                  if attempt >= self._policy.max_attempts:
                      raise TransientError(
                          f"gave up after {attempt} attempts: last status {status}",
                          status=status,
                          url=url,
                      )
                  retry_after = retry_after_seconds(response.headers.get("Retry-After"))
                  await self._wait(attempt, retry_after, url, str(status))
                  continue
              if response.is_error:
                  raise PermanentError(f"{status} from {url}", status=status, url=url)
              return response.json()
  
      async def fetch_many(self, paths, *, concurrency):
          return await run_all(
              {path: (lambda p=path: self.get_json(p)) for path in paths}, concurrency=concurrency
          )
  ```

  You now have the same decision logic in two places, sync and async. That’s a real maintenance risk. Stretch goal 2 is the standard fix.

### Stage 5: the comparison

Branch: `stage-5-comparison`. Run the flaky server with `--quiet`, then `uv run python examples/fetch_parallel.py 120`. Run it three times and record the median of each row in a README table. Then experiment: what concurrency and limiter rate give the best time with zero 429s? Try the server’s `--rate-limit 5` too. Does your best setting change?

- What to expect

  Roughly the pattern in “This week at a glance”. Requests sent is the most telling column: without a limiter, it balloons with 429 retries. The best setting puts the limiter just below the server’s limit, with modest concurrency. Raising concurrency past that point changes nothing, because the limiter is the bottleneck, as it should be. With `--rate-limit 5`, the right limiter rate drops to about 4.5, and a run takes about four times longer. Speed was never in your hands: it was always the vendor’s limit.

### Stage 6: release

Branch: `stage-6-release`. Add an **Async** section to the README with a `fetch_many` example and your comparison table, and add a CHANGELOG entry. Merge with CI green, and tag `v0.2.0`.

### Stretch goals

1. Add async token support: an `AsyncClientCredentials` with an `asyncio.Lock`, so that when 10 workers find the token expired at the same moment, only one fetches a new token.
2. Remove the duplication: extract the decision order into a pure function, `decide(status_or_error, attempt, policy) -> Retry | Raise | Return`, that both clients call. Code that makes decisions without doing any I/O is called “sans-I/O”. It’s easy to test and impossible to get out of sync.
3. Add a `--concurrency` and `--rate` CLI to `fetch_parallel.py` using Typer.

## Customer drill and writing task (5 hours)

### Role-play: “Can’t you just make it faster?” (45 minutes)

**Setup:** Sam Ortiz, the customer’s head of operations, wants the CRM sync (currently 3 hours) under 30 minutes “by Friday”. You know the vendor allows 10 requests a second, and the sync needs about 200,000 requests.

**Your goals:**

1. Show, with simple arithmetic, why more parallelism alone can’t hit 30 minutes: 200,000 requests at 10 a second is about 5.5 hours at best, so the current 3 hours must already be cutting corners somewhere.
2. Find out what Sam actually needs fast. Is it all 200,000 records, or just the ones that changed today?
3. Offer real options: incremental sync, asking the vendor for a higher limit, a bulk export endpoint, or syncing priority records first.
4. Leave with an agreed next step and an honest date.

**To start:** message me “Start Week 5 role-play”.

### Decomposition case: “Enrich 2 million addresses overnight” (45 minutes, timed)

A logistics customer wants 2 million delivery addresses checked against a geocoding API: 50 requests a second allowed, about 200 ms per call, $0.002 per call. Write out:

1. Time and cost at the limit. Does it fit in an 8-hour night?
2. How many requests must be in flight to keep 50 per second flowing with 200 ms latency?
3. Which addresses can be skipped (unchanged since last month, duplicates) and how much that saves
4. How the job resumes if it dies at 3 a.m. with 1.2 million done

Then message me “Review my Week 5 case”.

### Writing: a capacity note (2 hours)

Write `docs/capacity.md` for relay, of no more than one page, that answers “how fast can we sync N records from an API with limit L?” with a formula, your measured numbers from Stage 5, and a worked example for 200,000 records at 10 per second. Finish with the three questions to ask any vendor before promising a customer a sync time.

## Done when

- [ ] Exercises 1.1 to 5.1 attempted, each before opening its solution
- [ ] All 81 tests pass with at least 95% coverage, and CI is green
- [ ] You’ve seen the floating-point hang for yourself, and know why `EPSILON` fixes it
- [ ] Comparison table (medians of three runs) and your best settings in the README
- [ ] `v0.2.0` tagged
- [ ] Role-play, decomposition case and capacity note done

**Next week:** Week 6 is the Phase 1 finale. You’ll build P1, the Integration Gateway: a FastAPI service with authentication that sits in front of two flaky APIs, uses relay to call them, and gives the customer one clean, documented API.
