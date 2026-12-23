# Week 2: Modelling data in code

## This week at a glance

By Sunday csvprof 0.2 stops passing dictionaries around. It gains typed data models, pluggable quality checks, a validated settings file, and row-by-row validation that rejects bad customer records with a clear reason.

Two new commands come out of it:

```text
$ csvprof check data/customers_export.csv --config csvprof.example.toml
ERROR    duplicate_key  customer_id      customer_id=1009 appears 2 times (rows 9, 10)
ERROR    bad_dates      signup_date      2 unparseable dates: TBD, 2025-02-30 (rows 5, 6)
WARNING  null_rate      lifetime_value   27.3% null (limit 25.0%)

$ csvprof validate data/customers_export.csv --out clean.jsonl
row 4    email           Value error, not a valid email address  (got 'ben.carter@example')
row 5    signup_date     Value error, not a recognised date: 'TBD'  (got 'TBD')
row 6    signup_date     Value error, not a recognised date: '2025-02-30'  (got '2025-02-30')
8 valid, 3 rejected
```

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Lessons 1–5 |
| Build | 9 | csvprof 0.2, Stages 1–7 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A short design note |

**Starter pack:** `week02-csvprof.zip` has an `overlay/` folder that you copy on top of your Week 1 repo. It holds four new modules with TODOs, new and updated tests, and a sample settings file. It also has a `solutions/` folder. Follow the pack’s README. After applying it, 81 tests fail: that’s this week’s to-do list.

You’ll also change two of your own Week 1 files, `profile.py` and `cli.py`, by hand. That’s deliberate: changing working code safely, with tests keeping you honest, is daily FDE work.

## Lesson 1: Classes from first principles (1.5 hours)

**The point:** a dictionary will hold anything, which is exactly the problem. A class says what a thing *is*, so mistakes show up when you write the code rather than at 2 a.m. in a customer’s pipeline.

### The trouble with dictionaries

In Week 1, `profile_column` returned a dict. Nothing stops this:

```python
report["colums"]           # typo: KeyError, but only when this line runs
report["row_count"] = "11" # wrong type: nothing complains at all
```

Your editor can’t autocomplete dict keys or warn you about either mistake. A class fixes both.

### Anatomy of a class

```python
class Account:
    """A customer's prepaid balance."""

    def __init__(self, owner: str, balance: float = 0.0) -> None:
        self.owner = owner          # attributes live on self
        self.balance = balance

    def deposit(self, amount: float) -> None:
        if amount <= 0:
            raise ValueError("deposit must be positive")
        self.balance += amount

    def __repr__(self) -> str:
        return f"Account(owner={self.owner!r}, balance={self.balance})"


ana = Account("Ana")        # calls __init__ with self = the new object
ana.deposit(50)             # Python passes ana as self for you
print(ana)                  # Account(owner='Ana', balance=50.0)
```

| Term | Meaning |
| --- | --- |
| Class | The blueprint: `Account` |
| Instance | One object built from it: `ana` |
| `self` | Inside a method, the instance the method was called on |
| `__init__` | Runs when an instance is created; sets its starting attributes |
| Method | A function defined in the class that works on `self` |
| `__repr__` | What you see when you print the object or inspect it in a debugger |
| `__eq__` | What `==` means for this class. Without it, `==` only checks “is this the same object?” |

Methods whose names start and end with double underscores are called **dunder methods**. Python calls them for you at the right moment: `__init__` on creation, `__repr__` on printing, `__eq__` on `==`.

### Exercise 1.1: a Shipment class, by hand

In a scratch file, write a `Shipment` class with:

- attributes `shipment_id: str`, `origin: str`, `destination: str`, `weight_kg: float`
- a method `is_heavy(self, limit_kg: float = 1000) -> bool`
- `__repr__` showing all four attributes
- `__eq__`, so two shipments with the same four values are equal

Then predict what each line prints before running it:

```python
a = Shipment("S1", "DAL", "HOU", 1200)
b = Shipment("S1", "DAL", "HOU", 1200)
print(a.is_heavy(), a.is_heavy(limit_kg=2000))
print(a == b, a is b)
print(a)
```

- Hint

  `__eq__(self, other)` should first check `isinstance(other, Shipment)` and return `NotImplemented` if it isn’t one. That tells Python to try the comparison the other way round, rather than crashing or wrongly saying True.
- Solution

  ```python
  class Shipment:
      def __init__(self, shipment_id: str, origin: str, destination: str, weight_kg: float) -> None:
          self.shipment_id = shipment_id
          self.origin = origin
          self.destination = destination
          self.weight_kg = weight_kg
  
      def is_heavy(self, limit_kg: float = 1000) -> bool:
          return self.weight_kg > limit_kg
  
      def __repr__(self) -> str:
          return (
              f"Shipment(shipment_id={self.shipment_id!r}, origin={self.origin!r}, "
              f"destination={self.destination!r}, weight_kg={self.weight_kg})"
          )
  
      def __eq__(self, other: object) -> bool:
          if not isinstance(other, Shipment):
              return NotImplemented
          return (self.shipment_id, self.origin, self.destination, self.weight_kg) == (
              other.shipment_id, other.origin, other.destination, other.weight_kg
          )
  ```

  Output: `True False`, then `True False` (equal values, but two different objects), then the repr.

  Now count the lines that merely repeat the four field names: most of the class. Add a fifth field and you must remember to update four places. Lesson 2 makes Python write all of that for you.

## Lesson 2: Dataclasses (1.5 hours)

**The point:** declare the fields once and let Python write `__init__`, `__repr__` and `__eq__` for you.

```python
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Shipment:
    shipment_id: str
    origin: str
    destination: str
    weight_kg: float
    tags: tuple[str, ...] = ()       # fields with defaults come last

    @property
    def weight_lb(self) -> float:    # computed on demand, never stored
        return round(self.weight_kg * 2.20462, 1)

    def is_heavy(self, limit_kg: float = 1000) -> bool:
        return self.weight_kg > limit_kg


s = Shipment("S1", "DAL", "HOU", 1200)
s.weight_lb      # 2645.5: a property is read like an attribute, no brackets
asdict(s)        # {'shipment_id': 'S1', ..., 'tags': ()}: properties not included
```

A handful of field lines replaces most of the hand-written class from Lesson 1.

### Four rules worth knowing

1. **`frozen=True` makes instances read-only.** `s.weight_kg = 5` raises `FrozenInstanceError`. A finished result can’t be changed by accident halfway through a pipeline, and frozen instances can go in sets and be dict keys.
2. **Defaults go last.** Python needs to know which positional value goes where, so a field without a default can’t follow one with a default.
3. **Never use a mutable default.** `tags: list[str] = []` is refused by dataclasses, for the same reason as Ruff’s B006 in Week 1. Use an immutable tuple, or `field(default_factory=list)` when you truly need a list.
4. **Use a property for anything derived.** If `null_pct` were stored next to `nulls` and `count`, the three could disagree. Computing it means they never can.

### Exercise 2.1: rewrite and break it

Rewrite Lesson 1’s `Shipment` as a frozen dataclass. Then try each of these and write down what happens:

```python
a = Shipment("S1", "DAL", "HOU", 1200)
b = Shipment("S1", "DAL", "HOU", 1200)
print(a == b, a)
print(len({a, b}))
a.weight_kg = 10
```

- Solution

  `a == b` is True and the repr is generated for you. `len({a, b})` is 1: frozen dataclasses are hashable, and equal values count as one set member. The last line raises `dataclasses.FrozenInstanceError`.

### Exercise 2.2: why a tuple?

csvprof’s `ColumnProfile.bad_dates` is a `tuple[str, ...]`, not a `list[str]`, even though the class is frozen. Give two reasons.

- Hint

  What exactly does `frozen` stop: replacing the attribute, or changing what’s inside it? And what happens when Python tries to hash an object that contains a list?
- Solution
  1. `frozen` only stops you *replacing* `bad_dates`. With a list, `profile.bad_dates.append("oops")` would still work, and the “read-only” result would quietly change. A tuple can’t be changed at all.
  2. A frozen dataclass’s hash is built from its fields. Lists can’t be hashed, so `hash(profile)` would raise `TypeError`, and the object couldn’t go in a set or be a dict key.

## Lesson 3: Enums and type hints (1.5 hours)

**The point:** when a value can only be one of a few things, say so in code. And write down every function’s types, so your editor catches mistakes as you type.

### Enums: a closed set of choices

With plain strings, `"warn"`, `"Warning"` and `"warning"` are three different severities, and nothing stops a typo. An enum lists the only valid values.

```python
from enum import StrEnum


class Status(StrEnum):
    PENDING = "pending"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"


Status("pending")             # Status.PENDING: look up a member by its value
Status("lost")                # ValueError: not a valid Status
Status.DELIVERED == "delivered"  # True: a StrEnum is also a str
list(Status)                  # members, in the order you defined them
```

`StrEnum` (Python 3.11+) is the right choice when values travel as text: in JSON, TOML or CSV. Each member also behaves as its string, so it prints and serialises cleanly.

### Type hints

Hints don’t change what Python does at runtime. They are checked by your **editor**: VS Code’s Python extension (Pylance) underlines mistakes as you type. Set *Python › Analysis: Type Checking Mode* to `basic` now.

| Hint | Means |
| --- | --- |
| `str \| None` | A string or None (the modern spelling of `Optional[str]`) |
| `list[str]` | A list of strings |
| `dict[str, int]` | Keys are strings, values are ints |
| `tuple[int, ...]` | A tuple of any length, all ints |
| `tuple[str, int]` | Exactly two items: a string, then an int |
| `Iterable[str]` | Anything you can loop over: a list, tuple, set or generator. Import it from `collections.abc`. |
| `Rows = list[dict[str, str]]` | A type alias: a short name for a long type |
| `def first[T](items: list[T]) -> T` | A generic function: the return type follows the input type (Python 3.12+) |

A good rule: accept the most general type you can (`Iterable`), and return the most specific type you can (`list`).

Since hints aren’t enforced when the code runs, how do you stop bad data at runtime? That’s Lesson 5: Pydantic reads these same hints and enforces them.

### Exercise 3.1: an enum with behaviour

Add `CANCELLED = "cancelled"` to `Status`, and a property `is_final` that’s True for DELIVERED and CANCELLED. Then predict:

```python
print(Status("cancelled").is_final, Status.PENDING.is_final)
print(f"Shipment is {Status.IN_TRANSIT}")
print(sorted(Status)[0])
```

- Solution

  ```python
  class Status(StrEnum):
      PENDING = "pending"
      IN_TRANSIT = "in_transit"
      DELIVERED = "delivered"
      CANCELLED = "cancelled"
  
      @property
      def is_final(self) -> bool:
          return self in (Status.DELIVERED, Status.CANCELLED)
  ```

  Output: `True False`, then `Shipment is in_transit` (a StrEnum formats as its value), then `cancelled`. `sorted` compares members as strings, alphabetically, not in definition order. That’s exactly why csvprof’s `Severity` needs a `rank` property: alphabetically, “error” would come before “info” and “warning” for the wrong reason.

### Exercise 3.2: annotate it

Add type hints to these signatures. Choose the most useful types, not just `Any`.

```python
def mean(values): ...                  # numbers in, number out; empty input returns None
def group_by_city(customers): ...      # list of customer dicts in, city -> list of those dicts out
def parse_ids(text): ...               # "1, 2, 3" in, a tuple of ints out
def find(customers, customer_id): ...  # returns the matching dict, or None
```

- Solution

  ```python
  from collections.abc import Iterable
  
  Customer = dict[str, str]
  
  def mean(values: Iterable[float]) -> float | None: ...
  def group_by_city(customers: Iterable[Customer]) -> dict[str, list[Customer]]: ...
  def parse_ids(text: str) -> tuple[int, ...]: ...
  def find(customers: Iterable[Customer], customer_id: str) -> Customer | None: ...
  ```

  The `Customer` alias makes four signatures readable at once, and in Stage 5 it becomes a real Pydantic model.

## Lesson 4: Protocols and duck typing (1.5 hours)

**The point:** define what a component must be able to *do*, not what it must inherit from. Then a customer’s engineer can plug in their own check, and your tests can swap in fakes, without touching your code.

### Three ways to say “these things are interchangeable”

| Approach | How | Trade-off |
| --- | --- | --- |
| Inheritance | `class NullCheck(BaseCheck)` | Every check must import and subclass your base class. That ties their code to yours. |
| Abstract base class (ABC) | Base class with `@abstractmethod` | Errors early if a method is missing, but still requires subclassing |
| **Protocol** | Describe the required shape; any matching class fits | No imports or subclassing needed. The editor checks the match. |

“If it walks like a duck and quacks like a duck, it’s a duck.” Python has always worked this way at runtime; a `Protocol` lets your editor check it too.

```python
from typing import Protocol


class Notifier(Protocol):
    def send(self, message: str) -> None: ...


class SlackNotifier:                 # no base class
    def __init__(self, channel: str) -> None:
        self.channel = channel

    def send(self, message: str) -> None:
        print(f"[slack {self.channel}] {message}")


class FakeNotifier:                  # for tests: records instead of sending
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, message: str) -> None:
        self.sent.append(message)


def alert(notifier: Notifier, message: str) -> None:
    notifier.send(f"csvprof: {message}")
```

`alert` accepts either one. Pass something without a `send` method and Pylance underlines it before you run anything.

### How csvprof uses this

This week’s `checks.py` defines a `Check` protocol: a `name` and a `run(headers, rows, profile)` method that returns findings. `run_checks` accepts any mix of objects with that shape. Look at `test_any_object_with_the_right_shape_is_a_check` in the new tests: it defines a check inside the test, with no import from `checks.py` beyond the protocol name, and it just works.

### Exercise 4.1: test with a fake

Using the code above, write a test showing that `alert(fake, "3 bad dates")` records exactly `"csvprof: 3 bad dates"`. Why is a fake better than calling the real Slack in a test?

- Solution

  ```python
  def test_alert_prefixes_message():
      fake = FakeNotifier()
      alert(fake, "3 bad dates")
      assert fake.sent == ["csvprof: 3 bad dates"]
  ```

  A fake is fast, needs no network or credentials, never spams a real channel, and lets you check exactly what *would* have been sent. Week 3 goes deeper into fakes and mocks.

### Exercise 4.2: design a check a customer would ask for

Dana’s team says a `status` column may only contain `active`, `paused` or `closed`. Design an `AllowedValuesCheck` that fits the `Check` protocol: which fields does it need, what severity would it report, and what goes in the message? Write it after you finish Stage 3.

- Solution

  ```python
  @dataclass(frozen=True)
  class AllowedValuesCheck:
      column: str
      allowed: frozenset[str]
      name: str = "allowed_values"
  
      def run(self, headers, rows, profile):
          bad = [
              (number, row[self.column])
              for number, row in enumerate(rows, start=1)
              if not is_null(row[self.column]) and row[self.column] not in self.allowed
          ]
          if not bad:
              return []
          values = sorted({value for _, value in bad})
          return [
              Finding(
                  check=self.name,
                  column=self.column,
                  severity=Severity.ERROR,
                  message=f"unexpected values: {', '.join(values)}",
                  rows=tuple(number for number, _ in bad),
              )
          ]
  ```

  It’s an ERROR, because downstream systems usually branch on status values. It uses a `frozenset` because the dataclass is frozen and the field needs to be hashable. Nulls are skipped because a null rate is a different check’s job: one check, one concern.

## Lesson 5: Pydantic v2 validation (2 hours)

**The point:** every value that crosses into your system (a CSV row, an API response, a config file) is untrusted until checked. Pydantic turns type hints into runtime checks, and explains every failure.

### Dataclass or Pydantic?

| Use | When | In csvprof |
| --- | --- | --- |
| Dataclass | Shapes your own code builds from data it already trusts | `Finding`, `ColumnProfile`, `FileProfile` |
| Pydantic model | The boundary, where outside data comes in | `Config` (from TOML), `Customer` (from CSV rows) |

### A first model

```python
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class Shipment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    shipment_id: str = Field(min_length=1)
    origin: str = Field(pattern=r"^[A-Z]{3}$")   # an airport-style code
    weight_kg: float = Field(gt=0)
    status: Status = Status.PENDING               # the StrEnum from Lesson 3

    @field_validator("weight_kg", mode="before")
    @classmethod
    def drop_thousands_commas(cls, value: object) -> object:
        if isinstance(value, str):
            return value.replace(",", "")
        return value


Shipment.model_validate({"shipment_id": "S1", "origin": " DAL ", "weight_kg": "1,200"})
# Shipment(shipment_id='S1', origin='DAL', weight_kg=1200.0, status=<Status.PENDING: 'pending'>)
```

Notice the **coercion**: the text `"1,200"` became the float `1200.0`, and `" DAL "` was stripped. Pydantic converts when the conversion is safe and unambiguous, and refuses when it isn't.

### When it fails, it tells you everything at once

```python
try:
    Shipment.model_validate(
        {"shipment_id": "", "origin": "Dallas", "weight_kg": -3, "status": "lost", "notes": "x"}
    )
except ValidationError as exc:
    for error in exc.errors():
        print(error["loc"], error["msg"])

# ('shipment_id',) String should have at least 1 character
# ('origin',) String should match pattern '^[A-Z]{3}$'
# ('weight_kg',) Input should be greater than 0
# ('status',) Input should be 'pending' or 'delivered'
# ('notes',) Extra inputs are not permitted
```

Each entry in `exc.errors()` is a dict with `loc` (which field), `msg` (what's wrong), `input` (what it got) and `type` (a stable error code). `RowError` in Stage 5 is built from exactly these.

### The toolkit

| Tool | Does |
| --- | --- |
| `Field(gt=0, le=100, min_length=1, pattern=...)` | Built-in constraints, no code needed |
| `ConfigDict(extra="forbid")` | Unknown keys are errors. Use it for config files, so typos fail loudly. |
| `ConfigDict(extra="ignore")` | Unknown keys are dropped. Use it for CSV rows with columns you don't care about. |
| `ConfigDict(frozen=True)` | Read-only instances, like a frozen dataclass |
| `ConfigDict(str_strip_whitespace=True)` | Strips every string field |
| `@field_validator("x", mode="before")` | Runs on the raw input, *before* type conversion. Use it for cleaning: nulls, commas, odd date formats. |
| `@field_validator("x")` ("after" mode) | Runs on the already-converted value. Use it for rules: "must be a real email". |
| `Model.model_validate(data)` | Build from a dict, validating everything |
| `instance.model_dump_json()` | Serialise to JSON, with dates and Decimals handled |

Raise `ValueError("...")` inside a validator to reject a value. Pydantic adds your message to the error list, prefixed with "Value error, ".

### Settings files with tomllib

Python reads TOML with `tomllib`, which is built in. Opening files in binary mode is required:

```python
import tomllib

with open("csvprof.toml", "rb") as file:
    data = tomllib.load(file)       # a plain dict
config = Config.model_validate(data)  # now checked and typed
```

### Exercise 5.1: before or after?

For each rule, would you use a `before` validator, an `after` validator, or just `Field(...)`?

1. `NA`, `N/A` and an empty string mean "no value"
2. A percentage must be between 0 and 100
3. Emails are stored in lower case and must contain an `@` and a domain ending
4. Dates may arrive as `03/14/2025` or `14-Mar-2025`
5. A name can't be blank

- Solution
  1. **Before**: the raw text must become `None` before Pydantic tries to convert it to, say, a date or a number. After conversion it would already have failed.
  2. **Field**: `Field(ge=0, le=100)`, with no code needed.
  3. **After**: it's a rule about a value that's already a valid string. (`str_strip_whitespace` runs before it anyway.)
  4. **Before**: Pydantic only understands ISO dates by itself, so you parse the other formats first and hand it a `date`.
  5. **Field**: `Field(min_length=1)` with `str_strip_whitespace=True`, so `"   "` becomes `""` and fails.

### Exercise 5.2: read the errors like a customer

Take the five errors printed above. Rewrite them as one short message to a non-technical operations lead who sent the data, telling her what to fix in her source system.

- Solution

  "One shipment in your file can't be loaded. It has no shipment ID, its origin is 'Dallas' where we need the three-letter code (DAL), its weight is negative, its status 'lost' isn't one we recognise (we accept pending or delivered), and it has an extra 'notes' column. Could you check how that record is created? Should 'lost' be added as a status?"

  Note the last question: an unknown value might be the customer's data being wrong, or *your model* being wrong. Ask, don't assume.

## Build: csvprof 0.2 in seven stages (9 hours)

Same rhythm as Week 1: one branch and one merged PR per stage, and only that stage’s tests until you’re ready to merge.

| Stage | You write | Tests to run | Time |
| --- | --- | --- | --- |
| 1 | `Severity`, `Finding` | `tests/test_models.py -k "severity or finding"` | 1 hr |
| 2 | `ColumnProfile`, `FileProfile`, then change your `profile.py` and `cli.py` to use them | `tests/test_models.py tests/test_profile.py`, plus `tests/test_cli.py -k "profile or strict or missing"` | 2 hr |
| 3 | Three checks and `run_checks` | `tests/test_checks.py` | 2 hr |
| 4 | `Config`, `load_config`, `build_checks` | `tests/test_config.py` | 1 hr |
| 5 | `Customer`, `RowError`, `validate_rows` | `tests/test_records.py` | 1.5 hr |
| 6 | The `check` and `validate` commands | `tests/test_cli.py` | 1 hr |
| 7 | Version 0.2.0, README, release | Everything, plus Ruff and pre-commit | 30 min |

### Stage 1: Severity and Finding

Branch: `stage-1-models`. Follow the TODOs in `models.py`.

- Hint

  For `rank`, `list(Severity)` gives the members in definition order, and `.index(self)` finds this member’s position. For `Finding.to_dict`, call `asdict(self)` first, then replace `data["rows"]` with a list.
- Solution

  ```python
  class Severity(StrEnum):
      INFO = "info"
      WARNING = "warning"
      ERROR = "error"
  
      @property
      def rank(self) -> int:
          return list(Severity).index(self)
  
  
  @dataclass(frozen=True)
  class Finding:
      check: str
      column: str | None
      severity: Severity
      message: str
      rows: tuple[int, ...] = ()
  
      def to_dict(self) -> dict:
          data = asdict(self)
          data["rows"] = list(self.rows)
          return data
  ```

  The severity in the dict stays a `Severity`. Because it’s a StrEnum, `json.dumps` writes it as `"error"`.

### Stage 2: profiles become dataclasses

Branch: `stage-2-profile-models`. This stage has three parts, and the tests guide you through each.

1. Write `ColumnProfile` and `FileProfile` in `models.py`.
2. Change **your** `profile.py`: `profile_column` returns a `ColumnProfile` (with `bad_dates` as a tuple), and `profile_rows` returns a `FileProfile`.
3. Change **your** `cli.py`: `render_table` reads attributes (`column.nulls`, not `column["nulls"]`), `--json` prints `report.to_dict()`, and `--strict` checks `column.bad_dates`.

Run the whole suite before you merge. Refactors break things far from where you changed them.

- Hint

  The JSON output must look exactly as it did in Week 1, so customers’ scripts that read it don’t break. That’s why `to_dict` adds `null_pct` back in. Changing a format someone depends on is a breaking change; avoid it unless you’ve agreed it with them.
- Solution: models.py

  ```python
  @dataclass(frozen=True)
  class ColumnProfile:
      name: str
      count: int
      nulls: int
      distinct: int
      is_date: bool
      bad_dates: tuple[str, ...] = ()
  
      @property
      def null_pct(self) -> float:
          return round(100 * self.nulls / self.count, 1) if self.count else 0.0
  
      def to_dict(self) -> dict:
          data = asdict(self)
          data["null_pct"] = self.null_pct
          data["bad_dates"] = list(self.bad_dates)
          return data
  
  
  @dataclass(frozen=True)
  class FileProfile:
      row_count: int
      columns: tuple[ColumnProfile, ...]
  
      def column(self, name: str) -> ColumnProfile:
          for column in self.columns:
              if column.name == name:
                  return column
          raise KeyError(name)
  
      def to_dict(self) -> dict:
          return {"row_count": self.row_count, "columns": [c.to_dict() for c in self.columns]}
  ```
- Solution: profile.py

  ```python
  from csvprof.models import ColumnProfile, FileProfile
  
  
  def profile_column(name: str, values: list[str]) -> ColumnProfile:
      present = [value for value in values if not is_null(value)]
      parsed = [parse_date(value) for value in present]
      date_hits = sum(result is not None for result in parsed)
      is_date = bool(present) and date_hits / len(present) >= DATE_THRESHOLD
      bad_dates = (
          tuple(value for value, result in zip(present, parsed, strict=True) if result is None)
          if is_date
          else ()
      )
      return ColumnProfile(
          name=name,
          count=len(values),
          nulls=len(values) - len(present),
          distinct=len(set(present)),
          is_date=is_date,
          bad_dates=bad_dates,
      )
  
  
  def profile_rows(headers: list[str], rows: list[dict[str, str]]) -> FileProfile:
      return FileProfile(
          row_count=len(rows),
          columns=tuple(profile_column(h, [row[h] for row in rows]) for h in headers),
      )
  ```
- Solution: cli.py changes

  ```python
  # in profile():
      if as_json:
          typer.echo(json.dumps(report.to_dict(), indent=2))
      else:
          typer.echo(render_table(report))
  
      if strict and any(column.bad_dates for column in report.columns):
          typer.echo("Bad dates found.", err=True)
          raise typer.Exit(code=1)
  
  
  def render_table(report: FileProfile) -> str:
      lines = [f"Rows: {report.row_count}", ""]
      lines.append(f"{'column':<20} {'nulls':>6} {'null %':>7} {'distinct':>9}  notes")
      for column in report.columns:
          notes = ""
          if column.is_date:
              bad = len(column.bad_dates)
              notes = f"date, {bad} bad" if bad else "date"
          lines.append(
              f"{column.name:<20} {column.nulls:>6} {column.null_pct:>7} "
              f"{column.distinct:>9}  {notes}"
          )
      return "\n".join(lines)
  ```

  The function signature now says `report: FileProfile` rather than `dict`. Hover over `column` in VS Code and you get autocomplete for every field, which is the payoff of this whole stage.

### Stage 3: pluggable checks

Branch: `stage-3-checks`. Follow the TODOs in `checks.py`. The `Check` protocol is provided.

- Hint
  - `NullRateCheck.run` is a single list comprehension over `profile.columns`.
  - `BadDateCheck` uses the profile to find *which* columns have bad dates, then the rows to find *where*: `enumerate(rows, start=1)` gives row numbers counting from 1.
  - `DuplicateKeyCheck`: a `defaultdict(list)` mapping each key value to the row numbers it appears on. Then report the entries with more than one row number.
  - Sorting by severity, highest first: `key=lambda f: (-f.severity.rank, f.column or "", f.check)`. The minus sign reverses rank, and `or ""` avoids comparing `None` with a string.
- Solution

  ```python
  @dataclass(frozen=True)
  class NullRateCheck:
      max_null_pct: float = 20.0
      name: str = "null_rate"
  
      def run(self, headers, rows, profile):
          return [
              Finding(
                  check=self.name,
                  column=column.name,
                  severity=Severity.WARNING,
                  message=f"{column.null_pct}% null (limit {self.max_null_pct}%)",
              )
              for column in profile.columns
              if column.null_pct > self.max_null_pct
          ]
  
  
  @dataclass(frozen=True)
  class BadDateCheck:
      name: str = "bad_dates"
  
      def run(self, headers, rows, profile):
          findings = []
          for column in profile.columns:
              if not column.bad_dates:
                  continue
              bad = set(column.bad_dates)
              row_numbers = tuple(
                  number for number, row in enumerate(rows, start=1) if row[column.name] in bad
              )
              findings.append(
                  Finding(
                      check=self.name,
                      column=column.name,
                      severity=Severity.ERROR,
                      message=f"{len(row_numbers)} unparseable dates: {', '.join(column.bad_dates)}",
                      rows=row_numbers,
                  )
              )
          return findings
  
  
  @dataclass(frozen=True)
  class DuplicateKeyCheck:
      key: str
      name: str = "duplicate_key"
  
      def run(self, headers, rows, profile):
          if self.key not in headers:
              return [
                  Finding(self.name, self.key, Severity.ERROR, f"key column {self.key!r} not found")
              ]
          seen: dict[str, list[int]] = defaultdict(list)
          for number, row in enumerate(rows, start=1):
              value = row[self.key]
              if not is_null(value):
                  seen[value].append(number)
          return [
              Finding(
                  check=self.name,
                  column=self.key,
                  severity=Severity.ERROR,
                  message=f"{self.key}={value} appears {len(numbers)} times",
                  rows=tuple(numbers),
              )
              for value, numbers in seen.items()
              if len(numbers) > 1
          ]
  
  
  def run_checks(checks, headers, rows, profile):
      findings = [finding for check in checks for finding in check.run(headers, rows, profile)]
      return sorted(findings, key=lambda f: (-f.severity.rank, f.column or "", f.check))
  ```

  The full type hints are in `solutions/src/csvprof/checks.py`; they’re left off here to keep the code short. Keep them in yours.

### Stage 4: a validated settings file

Branch: `stage-4-config`. Follow the TODOs in `config.py`. Try `csvprof.example.toml` from the pack once it works.

- Hint
  - `model_config = ConfigDict(extra="forbid", frozen=True)` goes at the top of the class body.
  - Range check: `Field(default=20.0, ge=0, le=100)`.
  - The `key` validator runs in “after” mode, so it receives either `None` or a string. Strip it, then `return value or None`: an empty string is falsy.
  - `fail_on: Severity = Severity.ERROR` is all you need. Pydantic turns the TOML text `"warning"` into `Severity.WARNING` by itself.
- Solution

  ```python
  class Config(BaseModel):
      model_config = ConfigDict(extra="forbid", frozen=True)
  
      max_null_pct: float = Field(default=20.0, ge=0, le=100)
      key: str | None = None
      fail_on: Severity = Severity.ERROR
  
      @field_validator("key")
      @classmethod
      def blank_key_means_none(cls, value: str | None) -> str | None:
          if value is None:
              return None
          value = value.strip()
          return value or None
  
  
  def load_config(path: Path | None) -> Config:
      if path is None:
          return Config()
      with path.open("rb") as file:
          return Config.model_validate(tomllib.load(file))
  
  
  def build_checks(config: Config) -> list[Check]:
      checks: list[Check] = [NullRateCheck(max_null_pct=config.max_null_pct), BadDateCheck()]
      if config.key:
          checks.append(DuplicateKeyCheck(key=config.key))
      return checks
  ```

### Stage 5: validate every row

Branch: `stage-5-records`. Follow the TODOs in `records.py`. This is the biggest Pydantic workout of the week.

- Hint
  - One `before` validator can serve several fields: `@field_validator("email", "city", "lifetime_value", mode="before")`. Return `None` for null tokens, otherwise return the value unchanged.
  - `signup_date` needs its own `before` validator: handle nulls, then call `parse_date`, and raise `ValueError` if it returns `None`.
  - The email check runs in `after` mode. By then the value is `None` or a stripped string.
  - In `validate_rows`, `error["loc"]` is a tuple like `("email",)`. Join it with `"."` so nested fields would read `address.city`.
- Solution

  ```python
  class Customer(BaseModel):
      model_config = ConfigDict(str_strip_whitespace=True, extra="ignore", frozen=True)
  
      customer_id: int = Field(gt=0)
      full_name: str = Field(min_length=1)
      email: str | None = None
      signup_date: date | None = None
      city: str | None = None
      lifetime_value: Decimal | None = Field(default=None, ge=0)
  
      @field_validator("email", "city", "lifetime_value", mode="before")
      @classmethod
      def nulls_become_none(cls, value: object) -> object:
          if isinstance(value, str) and is_null(value):
              return None
          return value
  
      @field_validator("signup_date", mode="before")
      @classmethod
      def parse_any_date_format(cls, value: object) -> object:
          if isinstance(value, str):
              if is_null(value):
                  return None
              parsed = parse_date(value)
              if parsed is None:
                  raise ValueError(f"not a recognised date: {value!r}")
              return parsed
          return value
  
      @field_validator("email")
      @classmethod
      def email_looks_real(cls, value: str | None) -> str | None:
          if value is None:
              return None
          value = value.lower()
          if not EMAIL_PATTERN.fullmatch(value):
              raise ValueError("not a valid email address")
          return value
  
      @field_validator("city")
      @classmethod
      def city_in_title_case(cls, value: str | None) -> str | None:
          return value.title() if value else value
  
  
  @dataclass(frozen=True)
  class RowError:
      row: int
      field: str
      message: str
      value: str
  
  
  def validate_rows[T: BaseModel](
      rows: list[dict[str, str]], model: type[T]
  ) -> tuple[list[T], list[RowError]]:
      valid: list[T] = []
      errors: list[RowError] = []
      for number, row in enumerate(rows, start=1):
          try:
              valid.append(model.model_validate(row))
          except ValidationError as exc:
              for error in exc.errors():
                  field = ".".join(str(part) for part in error["loc"])
                  errors.append(RowError(number, field, error["msg"], str(error.get("input", ""))))
      return valid, errors
  ```

  `Decimal`, not `float`, for money: `float` can’t represent most decimal amounts exactly, so totals drift by fractions of a cent. Finance teams notice.

### Stage 6: the check and validate commands

Branch: `stage-6-commands`. Add two commands to `cli.py`:

- `csvprof check PATH [--config FILE] [--json]` prints one line per finding (or “No issues found.”). It exits with code 1 if any finding reaches the config’s `fail_on` level, and with code 2 for a bad config file.
- `csvprof validate PATH [--out FILE]` prints each row error, then “N valid, M rejected”. With `--out`, it writes valid rows as JSON lines. It exits with code 1 if any row was rejected.

* Hint

  Three commands now share the same `path` argument. Define it once as a type alias: `CsvPath = Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)]`. Catch Pydantic’s `ValidationError` around `load_config` and turn it into `typer.Exit(code=2)`. A broken config file is a usage error, not a data problem.
* Solution

  ```python
  CsvPath = Annotated[
      Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="CSV file to read.")
  ]
  
  
  @app.command()
  def check(
      path: CsvPath,
      config_path: Annotated[
          Path | None,
          typer.Option("--config", exists=True, dir_okay=False, help="TOML settings file."),
      ] = None,
      as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
  ) -> None:
      """Run data-quality checks and exit with code 1 if any reach the fail_on level."""
      try:
          config = load_config(config_path)
      except ValidationError as exc:
          typer.echo(f"Invalid config file {config_path}:\n{exc}", err=True)
          raise typer.Exit(code=2) from exc
  
      headers, rows = read_rows(path)
      findings = run_checks(build_checks(config), headers, rows, profile_rows(headers, rows))
  
      if as_json:
          typer.echo(json.dumps([finding.to_dict() for finding in findings], indent=2))
      elif findings:
          typer.echo("\n".join(render_finding(finding) for finding in findings))
      else:
          typer.echo("No issues found.")
  
      if any(finding.severity.rank >= config.fail_on.rank for finding in findings):
          raise typer.Exit(code=1)
  
  
  @app.command()
  def validate(
      path: CsvPath,
      out: Annotated[
          Path | None, typer.Option(help="Write valid rows to this file as JSON lines.")
      ] = None,
  ) -> None:
      """Validate every row as a Customer record and report the rows that fail."""
      _, rows = read_rows(path)
      valid, errors = validate_rows(rows, Customer)
  
      for error in errors:
          typer.echo(f"row {error.row:<4} {error.field:<15} {error.message}  (got {error.value!r})")
      rejected = len({error.row for error in errors})
      typer.echo(f"{len(valid)} valid, {rejected} rejected")
  
      if out is not None:
          out.write_text("".join(record.model_dump_json() + "\n" for record in valid))
  
      if errors:
          raise typer.Exit(code=1)
  
  
  def render_finding(finding: Finding) -> str:
      rows = f" (rows {', '.join(map(str, finding.rows))})" if finding.rows else ""
      column = finding.column or "-"
      return f"{finding.severity.upper():<8} {finding.check:<14} {column:<16} {finding.message}{rows}"
  ```

  Note `rejected = len({error.row ...})`: one row can have several errors, so count distinct row numbers, not errors.

### Stage 7: release 0.2.0

Branch: `stage-7-release`.

- [ ] Bump `version` in pyproject.toml to `0.2.0` (the version test expects it), then `uv sync`
- [ ] Delete leftover `# noqa: F401` comments; Ruff, pre-commit and all 126 tests pass
- [ ] README: add sections for `check` (with the settings file) and `validate`, and update **known limits**
- [ ] Merge, tag `v0.2.0`, push the tag, and reinstall with `uv tool install --force .`

### Stretch goals

1. Add Exercise 4.2’s `AllowedValuesCheck`, and a `[allowed]` table in the settings file to configure it.
2. Make `validate` work for any model: `--schema customers` chooses the model from a dict of name to model class.
3. Add `--rejects rejects.csv`, which writes rejected rows plus an `error` column, so the customer can fix them and send them back.

## Customer drill and writing task (5 hours)

### Role-play: “Just load everything, we’ll clean it later” (45 minutes)

**Setup:** Marcus Lee is the customer’s lead data engineer. He’s sharp, under deadline pressure, and sceptical of anything that slows the pipeline down. He’s seen `csvprof validate` reject 3 of 11 rows. He wants every row loaded now and cleaned “later”.

**Your goals:**

1. Understand *why* he wants this before you argue. What breaks for him if rows are held back?
2. Explain the real risk in his terms: what happens downstream when a fake email or an impossible date gets into the warehouse?
3. Offer options rather than a yes or no: reject, **quarantine** (load valid rows now and park rejects in a separate table with the reason), or load everything with a flag column.
4. Leave with an agreed policy and an owner for fixing the rejects.

**To start:** message me “Start Week 2 role-play”.

### Decomposition case: “Customers keep getting duplicate invoices” (45 minutes, timed)

A regional water utility says some customers receive two invoices a month, and the call centre is swamped. Write out:

1. Clarifying questions: how many customers, since when, and does it happen every month for the same ones?
2. Stakeholders: billing, the call centre, IT, and the customers themselves. What does “fixed” mean to each?
3. Hypotheses: duplicate customer records, a job running twice, a retry without an idempotency check, a migration leftover. What evidence would confirm or rule out each one?
4. The thinnest first step. (Hint: Stage 3 of this week’s build is a tool for it.)

Then message me “Review my Week 2 case”.

### Writing: a decision record (2 hours)

After the role-play, write an **Architecture Decision Record** (ADR) of no more than one page. An ADR is how an FDE leaves a trail a customer’s team can follow after you’ve gone. Save it in your repo as `docs/adr/0001-reject-or-quarantine.md`.

```markdown
# 1. Quarantine invalid customer rows instead of rejecting the whole file

Status: Accepted (2026-12-27)

## Context
What problem forced a decision? Include numbers (3 of 11 rows failed).

## Options considered
1. Reject the file. 2. Quarantine bad rows. 3. Load all rows with a flag.
One line each on the trade-off.

## Decision
What you chose, and who agreed (Marcus, in the role-play).

## Consequences
What gets easier, what gets harder, and what has to be built next.
```

It should be short enough to read in two minutes, and specific enough that someone joining in six months knows why the pipeline behaves the way it does.

## Done when

- [ ] Exercises 1.1 to 5.2 attempted, each before opening its solution
- [ ] All 126 tests pass: `uv run pytest`
- [ ] `csvprof profile --json` output is unchanged from Week 1 (same keys)
- [ ] Ruff and pre-commit pass, with no `# noqa` left
- [ ] Seven merged PRs, one per stage
- [ ] `v0.2.0` tagged and installed with `uv tool install --force .`
- [ ] `csvprof check` with the example settings file reports 2 errors and 1 warning on `customers_export.csv`
- [ ] `csvprof validate` reports 8 valid and 3 rejected rows
- [ ] Role-play and decomposition case done, with feedback noted
- [ ] ADR 0001 committed in `docs/adr/`

**Next week:** Week 3 is testing. You’ve been running tests for two weeks; now you write them yourself, with fixtures, parametrising, mocks and property-based tests that hunt for inputs you never thought of.
