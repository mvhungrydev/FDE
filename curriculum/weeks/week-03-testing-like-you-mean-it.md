# Week 3: Testing like you mean it

## This week at a glance

For two weeks you’ve run tests someone else wrote. This week the roles flip: the starter pack hands you code, and **you** write the tests.

- `numbers.py` parses numbers the way people type them (`1,250.50`, `1.250,50`, `(45.00)`, `€12`). It has bugs.
- `notify.py` posts a summary to a Slack-style webhook. It has bugs.
- There are **five bugs** across the two files. Your tests must find all five before you fix any.
- `freshness.py` is a stub for a check you build **test-first**: tests before code.

You finish with csvprof 0.3.0: at least 95% test coverage, property-based tests that invent inputs for you, and a GitHub Actions pipeline that blocks any PR which breaks the build.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Lessons 1–5 |
| Build | 9 | Stages 1–7 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A customer-facing bug report |

**Starter pack:** `week03-csvprof.zip`. Apply `overlay/` as its README describes. Your 126 Week 2 tests should still pass afterwards; the new code simply has no tests yet.

**Why this week matters for an FDE:** at a customer, you’ll inherit code with no tests and a deadline. Writing tests that pin down what code *should* do, and catch where it doesn’t, is how you change it without breaking their production system.

## Lesson 1: pytest essentials (1.5 hours)

**The point:** a test is a small, runnable statement of what the code must do. A good one fails for exactly one reason, and its name tells you that reason.

### How pytest finds and runs tests

pytest collects files named `test_*.py`, and inside them functions named `test_*`. A test passes if it finishes without raising an exception. Plain `assert` is all you need: pytest rewrites it to show the values on both sides when it fails.

```python
def test_parses_us_thousands():
    assert parse_number("1,250") == Decimal("1250")

# On failure:
#   AssertionError: assert Decimal('1.250') == Decimal('1250')
```

| Command | Use |
| --- | --- |
| `uv run pytest -x` | Stop at the first failure |
| `uv run pytest --lf` | Rerun only the tests that failed last time |
| `uv run pytest -k "comma and not eu"` | Run tests whose names match an expression |
| `uv run pytest -vv` | Show full values in failures, not shortened ones |
| `uv run pytest --pdb` | Drop into the debugger at the failure |
| `pytest.raises(ValueError)` | Assert that code raises (used as `with pytest.raises(...)`) |

### Arrange, act, assert

Every test has three parts. Keep them visibly separate:

```python
def test_duplicate_key_reports_row_numbers():
    rows = [{"id": "1"}, {"id": "2"}, {"id": "2"}]          # arrange
    [finding] = DuplicateKeyCheck(key="id").run(              # act
        ["id"], rows, profile_rows(["id"], rows)
    )
    assert finding.rows == (2, 3)                              # assert
```

`[finding] = ...` is a small trick worth stealing: it unpacks the list, and fails loudly if there isn’t exactly one item.

### What makes a test good

1. **It tests behaviour, not implementation.** Assert on outputs and effects, not on which private helper got called. Then you can refactor freely.
2. **Its name is a sentence.** `test_single_comma_with_three_digits_is_thousands` explains the rule. `test_parse_3` explains nothing.
3. **It’s deterministic.** No real clock, no network, no random data without a fixed seed. A test that sometimes fails trains everyone to ignore failures.
4. **It’s fast.** Hundreds should run in seconds, so you run them constantly.
5. **It fails for one reason.** Several asserts are fine if they describe one behaviour.

### Exercise 1.1: read the docstring as a spec

Open the pack’s `numbers.py` and read only the docstring of `parse_number`, not the code. List every rule it promises as a one-line test name, for example `test_brackets_mean_negative`. Aim for at least 10. These become Stage 2.

- Solution
  - `test_plain_integer`
  - `test_plain_decimal`
  - `test_us_thousands_and_decimal`
  - `test_eu_thousands_and_decimal`
  - `test_dollar_sign_is_ignored`
  - `test_euro_sign_is_ignored`
  - `test_leading_minus_is_negative`
  - `test_brackets_mean_negative`
  - `test_surrounding_spaces_are_ignored`
  - `test_null_tokens_give_none`
  - `test_garbage_raises_value_error`
  - `test_last_separator_is_the_decimal_point`
  - `test_repeated_separator_is_thousands`
  - `test_single_comma_with_three_digits_is_thousands`
  - `test_single_comma_with_other_digit_count_is_decimal`
  - `test_single_dot_is_always_decimal`

  The docstring is a contract. Every sentence in it should have a test, because each one is a promise a customer’s data might rely on.

## Lesson 2: Fixtures and parametrize (1.5 hours)

**The point:** remove the copy-paste from tests without hiding what each one does.

### Fixtures: shared setup, asked for by name

A fixture is a function marked `@pytest.fixture`. Any test that names it as a parameter gets its return value. pytest works out the wiring for you.

```python
@pytest.fixture
def mixed_findings() -> list[Finding]:
    return [
        Finding("bad_dates", "joined", Severity.ERROR, "2 unparseable dates", (2, 4)),
        Finding("null_rate", "email", Severity.WARNING, "40.0% null (limit 20.0%)"),
    ]


def test_summary_counts_by_severity(mixed_findings):   # pytest passes it in
    assert summarise(mixed_findings) == "csvprof: 1 error(s), 1 warning(s)"
```

Put fixtures in `tests/conftest.py` and every test file can use them, with no imports needed.

| Built-in fixture | Gives you |
| --- | --- |
| `tmp_path` | A fresh, empty folder per test, as a `Path` |
| `monkeypatch` | Temporarily replace an attribute, environment variable or dict entry; undone after the test |
| `capsys` | What the code printed to stdout and stderr |

**Factory fixtures** return a function instead of a value, for when each test needs its own variation:

```python
@pytest.fixture
def write_csv(tmp_path):
    def _write(text: str, name: str = "data.csv") -> Path:
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path
    return _write


def test_reads_semicolons(write_csv):
    headers, _ = read_rows(write_csv("a;b\n1;2\n"))
    assert headers == ["a", "b"]
```

A fixture that needs cleaning up uses `yield` instead of `return`. Code after the `yield` runs once the test finishes, even if it failed. You’ll use this in Phase 2 for test databases.

### parametrize: one test, many cases

```python
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1,250.50", "1250.50"),
        ("1.250,50", "1250.50"),
        ("(45.00)", "-45.00"),
    ],
)
def test_parses(text, expected):
    assert parse_number(text) == Decimal(expected)
```

Each tuple becomes its own test, named `test_parses[(45.00)--45.00]`, so a failure tells you exactly which input broke. Stack two `parametrize` decorators and you get every combination: Week 2’s `test_null_tokens_become_none` runs 4 fields × 5 null spellings = 20 tests from six lines.

**When not to parametrize:** if the cases need different assertions, they’re different behaviours. Write separate tests.

### Exercise 2.1: tidy a messy test file

Rewrite these four tests as one parametrized test plus one separate test. Which test doesn’t belong in the parametrize, and why?

```python
def test_na():
    assert parse_number("NA") is None

def test_empty():
    assert parse_number("") is None

def test_dash():
    assert parse_number("-") is None

def test_letters():
    with pytest.raises(ValueError):
        parse_number("abc")
```

- Solution

  ```python
  @pytest.mark.parametrize("text", ["NA", "", "-", "n/a", "  "])
  def test_null_tokens_give_none(text):
      assert parse_number(text) is None
  
  
  @pytest.mark.parametrize("text", ["abc", "12abc", "$", "()"])
  def test_garbage_raises(text):
      with pytest.raises(ValueError):
          parse_number(text)
  ```

  `test_letters` checks a different behaviour (raising, not returning None), so it gets its own test, which itself grows into a parametrize. Notice that the null test now also covers `n/a` and blank spaces. Once adding a case costs one line, you add more cases.

## Lesson 3: Fakes, mocks and injecting dependencies (2 hours)

**The point:** a test can’t depend on the network, the clock or a customer’s Slack. You design code so those things can be swapped out, then swap in stand-ins.

### The family of stand-ins

| Name | What it is | Example |
| --- | --- | --- |
| Fake | A working, simplified version | The `FakeNotifier` from Week 2, which records messages in a list |
| Stub | Returns canned answers | A webhook that always replies 500 |
| Mock | Records how it was called, so you can assert on calls | `Mock().post.assert_called_once_with(...)` |

Prefer fakes and stubs, which check *results*. Mocks check *how* the code did its job, and break whenever you refactor, even when behaviour is unchanged.

### Step one is design: inject the dependency

Code that reaches out and grabs the world is hard to test:

```python
def is_future(value: date) -> bool:
    return value > date.today()          # the test result depends on when you run it
```

Code that is *given* the world is easy to test:

```python
def is_future(value: date, today: date) -> bool:
    return value > today

assert is_future(date(2026, 1, 16), today=date(2026, 1, 15))
```

This is **dependency injection**: pass in what the code depends on. `FutureDateCheck(today=...)` and `send_summary(..., client=...)` in this week’s pack are both built this way. The CLI, at the very edge of the program, is the only place that calls `date.today()` or creates a real `httpx.Client()`.

### Stubbing HTTP with httpx.MockTransport

`send_summary` takes an `httpx.Client`. In tests, you give it a real client whose *transport* (the part that talks to the network) is replaced by a function:

```python
def recording_client(status: int = 200):
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)              # remember what was sent
        return httpx.Response(status)     # reply with whatever the test wants

    return httpx.Client(transport=httpx.MockTransport(handler)), sent


def test_send_posts_json(mixed_findings):
    client, sent = recording_client()
    send_summary("https://hooks.example.com/abc", mixed_findings, client)
    [request] = sent
    assert json.loads(request.content) == {"text": "csvprof: 2 error(s), 1 warning(s)"}
```

Nothing leaves your machine, the test runs in milliseconds, and you can make the “server” fail in any way you like.

### monkeypatch, for when you can’t inject

Sometimes the code reads an environment variable or a module-level setting. `monkeypatch` changes it for one test, then puts it back:

```python
def test_reads_webhook_from_env(monkeypatch):
    monkeypatch.setenv("CSVPROF_WEBHOOK", "https://hooks.example.com/x")
    assert webhook_from_env() == "https://hooks.example.com/x"
```

If you reach for `monkeypatch` to replace a function inside your own code, that’s usually a hint the code should take it as a parameter instead.

### Exercise 3.1: make it testable

This function is called from a nightly job at a customer. Rewrite it so it can be tested without a network or a real clock, then write two tests: one where the report is fresh, and one where the API is down.

```python
def report_is_stale() -> bool:
    response = httpx.get("https://api.example.com/report/latest")
    response.raise_for_status()
    generated = date.fromisoformat(response.json()["generated_on"])
    return (date.today() - generated).days > 1
```

- Hint

  Two things are pulled in from the world: the HTTP call and today’s date. Make both parameters. The URL can stay a default argument.
- Solution

  ```python
  REPORT_URL = "https://api.example.com/report/latest"
  
  
  def report_is_stale(client: httpx.Client, today: date, url: str = REPORT_URL) -> bool:
      response = client.get(url)
      response.raise_for_status()
      generated = date.fromisoformat(response.json()["generated_on"])
      return (today - generated).days > 1
  
  
  def client_replying(status: int, body: dict | None = None) -> httpx.Client:
      return httpx.Client(
          transport=httpx.MockTransport(lambda request: httpx.Response(status, json=body))
      )
  
  
  def test_fresh_report():
      client = client_replying(200, {"generated_on": "2026-01-15"})
      assert report_is_stale(client, today=date(2026, 1, 16)) is False
  
  
  def test_api_down_raises():
      with pytest.raises(httpx.HTTPStatusError):
          report_is_stale(client_replying(503), today=date(2026, 1, 16))
  ```

  The second test pins down a decision you’d want to discuss with the customer: when the API is down, should the job crash loudly (as now), or report “stale”? Tests make that kind of choice visible.

## Lesson 4: Property-based testing with Hypothesis (1.5 hours)

**The point:** you only test the inputs you think of. Hypothesis invents hundreds you didn’t, and when one breaks your code it shrinks it down to the simplest failing example.

### From examples to properties

An example test says “for *this* input, expect *that* output”. A property test says “for *any* input of this kind, *this* must always be true”.

```python
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

money = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False)


@given(money)
def test_us_round_trip(value):
    text = f"{value:,.2f}"                # 1234567.5 -> "1,234,567.50"
    assert parse_number(text) == value
```

Hypothesis calls the test 100 times by default, with values chosen to hit edge cases: 0, tiny amounts, exactly 1,000, huge numbers.

### Four kinds of property worth knowing

| Kind | Statement | csvprof example |
| --- | --- | --- |
| Round trip | Format then parse gives back the original | `parse_number(us_style(x)) == x` |
| Invariant | Something always holds | `profile.row_count == len(rows)` for any rows |
| Oracle | Agrees with a simpler, trusted version | EU parsing equals US parsing after swapping separators |
| Doesn’t crash | Any input gives a valid answer or the documented error | `parse_number(any_text)` returns a Decimal or None, or raises ValueError, and nothing else |

### Shrinking: the killer feature

When a property fails, Hypothesis doesn’t show you a random 40-character mess. It keeps simplifying the input while the test still fails, then reports something like:

```text
Falsifying example: test_whole_numbers_with_thousands_commas(value=1000)
```

`1000` is the smallest number that breaks it, and that’s usually enough to see the bug immediately.

Two practical notes. Hypothesis saves failing examples in a `.hypothesis/` folder so they’re retried first next time: add it to `.gitignore`. And once you’ve found a bug, pin it permanently with `@example(...)` above `@given`, so it’s tested on every run.

### Exercise 4.1: a property that never stops looking

Write a “doesn’t crash” property for `parse_number`: for any text at all, it either returns a `Decimal` or `None`, or raises `ValueError`. Any other exception means a bug. Then write a second version that only generates characters that appear in numbers (`st.text(alphabet="0123456789.,-()$€ ")`). Why is the second version better at finding bugs?

- Solution

  ```python
  @given(st.text())
  def test_never_crashes(text):
      try:
          result = parse_number(text)
      except ValueError:
          return
      assert result is None or isinstance(result, Decimal)
  
  
  @given(st.text(alphabet="0123456789.,-()$€ ", max_size=12))
  def test_never_crashes_on_number_like_text(text):
      try:
          result = parse_number(text)
      except ValueError:
          return
      assert result is None or isinstance(result, Decimal)
  ```

  Fully random text almost always fails the first check (`not a number`), so it rarely reaches the separator logic where bugs hide. Restricting the alphabet means nearly every input gets deep into the code. Choosing a good strategy is most of the skill.

## Lesson 5: Coverage and CI on GitHub Actions (1.5 hours)

**The point:** coverage shows which code your tests never run. CI runs every check on every PR, so “it works on my machine” stops being an argument.

### Coverage

`pytest-cov` records which lines (and, with branch coverage, which sides of each `if`) ran during the tests. Configure it once in pyproject.toml:

```toml
[tool.coverage.run]
source = ["csvprof"]
branch = true          # also check that both sides of each if/else ran

[tool.coverage.report]
show_missing = true    # list the line numbers that never ran
skip_covered = true    # hide files already at 100%
fail_under = 95        # the test run fails below this
```

Then run `uv run pytest --cov`. The report lists each file with its untested line numbers.

**What coverage can’t tell you:** whether the tests *check* anything. This test gives `summarise` 100% coverage and catches nothing:

```python
def test_summarise_runs(mixed_findings):
    summarise(mixed_findings)      # no assert: passes even when the count is wrong
```

Treat coverage as a map of where you *haven’t looked*, not as proof the code works. Missing lines are questions: is this unreachable, untested, or dead?

### Sometimes the answer is “unreachable”

After this week, coverage will show two lines in `numbers.py` that never run: the `except InvalidOperation` branch. The regular expression before it already rejects anything `Decimal` couldn’t parse, so that branch is a safety net. You have three honest options: delete it, keep it with a `# pragma: no cover` comment explaining why, or find an input that reaches it (Hypothesis couldn’t). Pick one and write a sentence in the PR saying which, and why.

### GitHub Actions

A workflow is a YAML file in `.github/workflows/`. GitHub runs it on the events you choose.

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:                       # every PR, on every push to it

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.12", "3.13"]  # runs the job once per version
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
        with:
          python-version: ${{ matrix.python-version }}
      - run: uv sync --locked          # fails if uv.lock is out of date
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run pytest --cov --cov-report=term-missing
```

`--locked` matters: CI must install exactly what’s in the committed lockfile, never quietly resolve something newer. If you changed dependencies and forgot to commit `uv.lock`, CI tells you.

The final step is **branch protection**: in the repo’s Settings, under Branches, add a rule for `main` that requires the CI checks to pass before merging. From then on, a red build can’t be merged, even by you.

### Exercise 5.1: what the matrix buys you

Your Mac and WSL both run Python 3.13. Why test on 3.12 as well, when `requires-python = ">=3.12"`? And name one thing this pipeline still *can’t* catch.

- Solution

  Your pyproject.toml promises 3.12 works, and a customer’s locked-down server may only have 3.12. Without testing it, you’d find out on their machine. One 3.13-only feature used by accident would break them.

  Things this pipeline can’t catch: behaviour on Windows or macOS (it only runs Ubuntu); real webhook or API behaviour (everything is stubbed); performance on a customer’s 2 GB file; and whether the tests check the right things. Coverage and a green build only tell you that the tests pass.

## Build: bug hunt, test-first and CI in seven stages (9 hours)

**The rule for the bug hunt:** never fix a bug you haven't first caught with a failing test. Write the test, watch it fail, commit it as `test: ...`, *then* fix the code as `fix: ...`. The failing test proves the bug was real, and keeps it from ever coming back.

Keep a `BUGS.md` file as you go. For each bug: the test that catches it, the input, what was expected, what actually happened, and the fix.

| Stage | You write | Time |
| --- | --- | --- |
| 1 | Shared fixtures in `tests/conftest.py` | 30 min |
| 2 | Example tests for `numbers.py`: find 3 bugs, then fix them | 2 hr |
| 3 | Hypothesis properties for `numbers.py` | 1 hr |
| 4 | Tests for `notify.py` with a stubbed webhook: find 2 bugs, then fix them | 1.5 hr |
| 5 | `FutureDateCheck`, tests first | 1.5 hr |
| 6 | Coverage to 95%, the CI workflow, branch protection | 2 hr |
| 7 | CHANGELOG and release 0.3.0 | 30 min |

### Stage 1: shared fixtures

Branch: `stage-1-fixtures`. Create `tests/conftest.py` with two fixtures:

- `write_csv`: the factory from Lesson 2
- `mixed_findings`: a list of four findings, made up of two errors, one warning and one info

* Solution

  ```python
  @pytest.fixture
  def write_csv(tmp_path: Path) -> Callable[[str], Path]:
      def _write(text: str, name: str = "data.csv") -> Path:
          path = tmp_path / name
          path.write_text(text, encoding="utf-8")
          return path
  
      return _write
  
  
  @pytest.fixture
  def mixed_findings() -> list[Finding]:
      return [
          Finding("bad_dates", "joined", Severity.ERROR, "2 unparseable dates", (2, 4)),
          Finding("duplicate_key", "id", Severity.ERROR, "id=7 appears 2 times", (3, 9)),
          Finding("null_rate", "email", Severity.WARNING, "40.0% null (limit 20.0%)"),
          Finding("custom", None, Severity.INFO, "for your information"),
      ]
  ```

  The info finding is there on purpose. It's the kind of case that exposes counting bugs.

### Stage 2: hunt the bugs in numbers.py

Branch: `stage-2-numbers`. Turn your list from Exercise 1.1 into `tests/test_numbers.py`, using `parametrize`. Three bugs live in this file. Don't read the code to find them; let the tests find them. When all three are caught, fix them one commit at a time.

- Hint 1 (vague)

  One bug concerns accountants, one concerns Europe, and one concerns a number between one thousand and one million written in the most ordinary US way.
- Hint 2 (specific)

  Make sure you have test cases for: `(45.00)`, `€1.250,50` and `1,250`.
- Solution: the tests

  ```python
  @pytest.mark.parametrize(
      ("text", "expected"),
      [
          ("1250", "1250"),
          ("1250.5", "1250.5"),
          ("1,250.50", "1250.50"),
          ("1.250,50", "1250.50"),
          ("$1,250.50", "1250.50"),
          ("€1.250,50", "1250.50"),
          ("£12", "12"),
          ("-45", "-45"),
          ("(45.00)", "-45.00"),
          ("($1,250.00)", "-1250.00"),
          ("  12  ", "12"),
          ("1,250", "1250"),        # one comma + three digits = thousands
          ("12,5", "12.5"),         # one comma + other digit count = decimal comma
          ("1,250,000", "1250000"),
          ("1.250.000", "1250000"),
          ("0.75", "0.75"),
      ],
  )
  def test_parses(text, expected):
      assert parse_number(text) == Decimal(expected)
  
  
  @pytest.mark.parametrize("text", ["", "NA", "n/a", "-", "  "])
  def test_nulls_are_none(text):
      assert parse_number(text) is None
  
  
  @pytest.mark.parametrize("text", ["abc", "12abc", "1.2.3,4,5x", "$", "()", "1 250"])
  def test_garbage_raises(text):
      with pytest.raises(ValueError):
          parse_number(text)
  ```

  Four cases fail: `(45.00)`, `($1,250.00)`, `€1.250,50` and `1,250`. That's three bugs, since both bracket cases share one cause.
- Solution: the three fixes
  1. **Brackets ignored.** The code strips `(` and `)` but never sets `negative = True`. Add that line inside the bracket check.
  2. **Euro sign not stripped.** `CURRENCY_SYMBOLS = "$£"` is missing `€`. Make it `"$€£"`.
  3. **Thousands comma read as a decimal.** In `_normalise_separators`, the single-comma branch always treats it as a decimal comma. Add the documented rule:

  ```python
          whole, fraction = digits.split(",")
          if len(fraction) == 3:
              return whole + fraction
          return f"{whole}.{fraction}"
  ```

  Bug 3 is the scary one. `1,250` silently became `1.25`: no error, just a revenue figure out by a factor of a thousand. Bugs that don't crash are the ones that reach production.

### Stage 3: let Hypothesis look too

Branch: `stage-3-properties`. Add to `test_numbers.py`: US and EU round trips, "brackets mean negative", "whole numbers with thousands commas", and the "doesn't crash" property from Exercise 4.1.

Try this experiment: temporarily undo your fix for bug 3, and see whether Hypothesis finds it without help. Note in `BUGS.md` which smallest example it reports.

- Solution

  ```python
  money = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False)
  
  
  def us_style(value: Decimal) -> str:
      return f"{value:,.2f}"
  
  
  def eu_style(value: Decimal) -> str:
      return us_style(value).replace(",", "_").replace(".", ",").replace("_", ".")
  
  
  @given(money)
  def test_us_round_trip(value):
      assert parse_number(us_style(value)) == value
  
  
  @given(money)
  def test_eu_round_trip(value):
      assert parse_number(eu_style(value)) == value
  
  
  @given(money)
  def test_brackets_mean_negative(value):
      assert parse_number(f"({us_style(value)})") == -value
  
  
  @given(st.integers(min_value=1000, max_value=10_000_000))
  def test_whole_numbers_with_thousands_commas(value):
      assert parse_number(f"{value:,}") == value
  ```

  With bug 3 put back, `test_whole_numbers_with_thousands_commas` fails, typically shrinking to `value=1000`. Notice that `test_us_round_trip` does *not* catch it: two decimal places always add a `.`, which sends the input down the two-separator branch. Each property only sees what its strategy generates.

### Stage 4: hunt the bugs in notify.py

Branch: `stage-4-notify`. Write `tests/test_notify.py` using `httpx.MockTransport` (Lesson 3) and your `mixed_findings` fixture. Two bugs live in this file.

- Hint

  Test what the summary *says* when there are warnings but no errors. Then test what `send_summary` does when the webhook replies with 500.
- Solution: the tests

  ```python
  URL = "https://hooks.example.com/abc"
  
  
  def recording_client(status: int = 200) -> tuple[httpx.Client, list[httpx.Request]]:
      sent: list[httpx.Request] = []
  
      def handler(request: httpx.Request) -> httpx.Response:
          sent.append(request)
          return httpx.Response(status)
  
      return httpx.Client(transport=httpx.MockTransport(handler)), sent
  
  
  def test_summary_counts_by_severity(mixed_findings):
      assert summarise(mixed_findings) == "csvprof: 2 error(s), 1 warning(s)"
  
  
  def test_summary_of_nothing():
      assert summarise([]) == "csvprof: no issues found"
  
  
  def test_send_posts_json_to_the_webhook(mixed_findings):
      client, sent = recording_client()
      send_summary(URL, mixed_findings, client)
      [request] = sent
      assert request.method == "POST"
      assert json.loads(request.content) == {"text": "csvprof: 2 error(s), 1 warning(s)"}
  
  
  @pytest.mark.parametrize("status", [400, 404, 500, 503])
  def test_send_raises_when_the_webhook_refuses(mixed_findings, status):
      client, _ = recording_client(status)
      with pytest.raises(httpx.HTTPStatusError):
          send_summary(URL, mixed_findings, client)
  ```
- Solution: the two fixes
  1. **Warnings counted as errors.** `errors = sum(... if f.severity is not Severity.INFO)` counts warnings too. It should be `if f.severity is Severity.ERROR`.
  2. **Failures swallowed.** `send_summary` never checks the response, so a 500 from the webhook passes silently and nobody learns the alert was lost. Keep the response and call `response.raise_for_status()`.

  Bug 2 is a classic production incident: "we never got the alert", and no logs to show why.

### Stage 5: FutureDateCheck, tests first

Branch: `stage-5-future-dates`. Use the red, green, refactor loop:

1. **Red.** Write `tests/test_freshness.py` from the behaviour listed in the stub's docstring. Run it, see every test fail, and commit as `test: specify FutureDateCheck`.
2. **Green.** Write the simplest `run()` that passes. Commit.
3. **Refactor.** Tidy up with the tests still green. Commit.

- Solution: the tests

  ```python
  TODAY = date(2026, 1, 15)
  
  
  def run(headers, rows, today=TODAY):
      return FutureDateCheck(today=today).run(headers, rows, profile_rows(headers, rows))
  
  
  def test_no_future_dates_no_findings():
      rows = [{"joined": "2026-01-14"}, {"joined": "2026-01-15"}]  # today itself is fine
      assert run(["joined"], rows) == []
  
  
  def test_future_dates_are_warnings_with_row_numbers():
      rows = [{"joined": "2026-01-14"}, {"joined": "2026-01-16"}, {"joined": "02/01/2026"}]
      [finding] = run(["joined"], rows)
      assert finding.severity is Severity.WARNING
      assert finding.rows == (2, 3)
      assert "2026-01-15" in finding.message
  
  
  def test_nulls_and_bad_dates_are_ignored():
      rows = [{"joined": "2026-01-01"}, {"joined": ""}, {"joined": "TBD"}, {"joined": "2026-01-02"}]
      assert run(["joined"], rows) == []
  
  
  def test_text_columns_are_ignored():
      rows = [{"note": "2099-01-01 or later"}, {"note": "call back"}]
      assert run(["note"], rows) == []
  
  
  def test_same_data_different_today():
      rows = [{"joined": "2026-06-01"}, {"joined": "2026-07-01"}]
      assert run(["joined"], rows, today=date(2026, 12, 31)) == []
      assert run(["joined"], rows, today=date(2026, 6, 15))[0].rows == (2,)
  ```
- Solution: the implementation

  ```python
      def run(self, headers, rows, profile):
          findings = []
          for column in profile.columns:
              if not column.is_date:
                  continue
              future = tuple(
                  number
                  for number, row in enumerate(rows, start=1)
                  if not is_null(row[column.name])
                  and (parsed := parse_date(row[column.name])) is not None
                  and parsed > self.today
              )
              if future:
                  findings.append(
                      Finding(
                          check=self.name,
                          column=column.name,
                          severity=Severity.WARNING,
                          message=f"{len(future)} date(s) after {self.today.isoformat()}",
                          rows=future,
                      )
                  )
          return findings
  ```

  `:=` (the "walrus" operator) assigns and tests in one step, so each value is parsed only once.

### Stage 6: coverage, CI and branch protection

Branch: `stage-6-ci`.

- [ ] Add the coverage settings from Lesson 5 to pyproject.toml, and `.hypothesis/` to `.gitignore`
- [ ] Run `uv run pytest --cov` and raise total coverage to at least 95%. Read every missing line and decide: write a test, or justify a `# pragma: no cover`
- [ ] Add `.github/workflows/ci.yml` from Lesson 5, commit `uv.lock`, push, and watch the run on GitHub
- [ ] Make the repo **public** (it's a portfolio piece) and protect `main` so CI must pass before merging. On a free GitHub account, branch protection only works on public repos.
- [ ] Prove it works: open a PR that deliberately breaks a test, see the merge button blocked, then close the PR

### Stage 7: release 0.3.0

Branch: `stage-7-release`. Bump the version to `0.3.0`. Add a `CHANGELOG.md` with a **Fixed** section listing the five bugs in plain English, each with its customer impact. Tag `v0.3.0`.

> **Corrected 22 December 2026.** Bumping to `0.3.0` breaks Week 2’s `test_version_command`, which hard-codes `"0.2.0"`. Change that assertion to compare with `importlib.metadata.version("csvprof")` so it survives every future release. The pack’s `solutions/tests/test_cli.py` now does this; re-download `week03-csvprof.zip` from our chat if you have the old one.

### Stretch goals

1. Use `parse_number` in `profile_column` to detect number columns, and report values that don't parse.
2. Add `csvprof check --notify URL`, which calls `send_summary` with a real `httpx.Client()` at the edge of the program. Test it with `monkeypatch` or by injecting the client.
3. Add an invariant property for `profile_rows`: for any generated rows, `row_count == len(rows)`, and every column's `nulls <= count`.

## Customer drill and writing task (5 hours)

### Role-play: “Your tool told us revenue was 1.25” (45 minutes)

**Setup:** Priya Shah, the customer’s finance controller, has found that last month’s revenue report showed one account at $1.25 instead of $1,250. The report used an earlier csvprof build containing bug 3 from Stage 2. She’s calm but clearly unimpressed, and her CFO has asked how this happened.

**Your goals:**

1. Take ownership in the first minute, without grovelling and without blaming the data.
2. Explain the cause in plain language, with no jargon about separators or regular expressions.
3. Say what you’ve done (the fix, plus the test that now prevents it) and what she needs to do (rerun the affected reports).
4. Agree how to find any other affected figures, and by when.

**To start:** message me “Start Week 3 role-play”.

### Decomposition case: “Our nightly job sometimes doesn’t finish” (45 minutes, timed)

A retailer’s nightly stock-sync job fails roughly once a week, always with a different error, and never when an engineer reruns it by hand. Write out:

1. Clarifying questions: which errors, at what times, and what else runs at night?
2. Hypotheses: data volume, a flaky upstream API, rate limits, a race with a backup job, time zones or daylight saving. What evidence would test each one?
3. What you’d log or measure first, before changing any code
4. How you’d write a test that reproduces a failure that only happens sometimes

Then message me “Review my Week 3 case”.

### Writing: a customer-facing incident note (2 hours)

Write the follow-up email to Priya after the role-play, of no more than 250 words. This is the most common hard email an FDE writes.

- **Subject:** factual, no drama (“Revenue report figure error: cause, fix and next steps”)
- **What happened**, in two sentences, with the actual numbers
- **Impact:** which reports, which dates, and how you checked there were no others
- **Cause**, in one plain sentence
- **Fix**, plus what now prevents it happening again (the test and the CI gate)
- **What she needs to do**, with dates

One apology, early and plainly. No “unfortunately”, and no passive voice hiding who did what (“an error was introduced”). Say “our tool misread...”.

## Done when

- [ ] Exercises 1.1 to 5.1 attempted, each before opening its solution
- [ ] All five bugs caught by a failing test *before* being fixed, and logged in `BUGS.md`
- [ ] Hypothesis properties in place, including “doesn’t crash”
- [ ] `FutureDateCheck` built test-first, with a test commit visibly before the code commit
- [ ] `uv run pytest --cov` passes with at least 95% coverage
- [ ] CI green on GitHub for Python 3.12 and 3.13, with `main` protected
- [ ] A deliberately broken PR shown to be blocked, then closed
- [ ] `CHANGELOG.md` written and `v0.3.0` tagged
- [ ] Role-play, decomposition case and incident note done

**Next week:** Week 4 takes csvprof online. You’ll build a reusable client for other people’s APIs, with pagination, retries with backoff, timeouts and OAuth tokens, then point it at a deliberately unreliable server.
