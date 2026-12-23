# Week 8: Wrangling messy data

## This week at a glance

ShipFast is moving to a new CRM, and the first job is one clean customer list. It has two sources that disagree with each other:

- **legacy\_crm.csv** (2,337 rows): Windows-1252 text, semicolons, names in four kinds of capitals, phones in five formats, states as both “TX” and “Texas”, segments like “rtl” and “Ent.”, three date formats, money as “$1,234.50”, and duplicates inside the CRM itself.
- **web\_signups.jsonl** (1,300 rows): cleaner, but with no CRM ID, and 500 of these people are also in the CRM.

You build **tidy**, a pipeline that loads both, cleans every column, rejects bad records with a reason for each, works out which records are the same person, and writes one trusted Parquet file. It’s then checked against **ground truth**. The data was generated from a known list of people, so a correct pipeline produces exactly 2,940 customers, finds the 500 in both sources, and rejects the 60 planted bad records. My reference solution hits all three numbers.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 7 | Lessons 1–4 |
| Build | 10 | The pipeline, Stages 1–6 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A data-quality report |

**Starter pack:** `week08-tidy.zip`, a new `tidy` repo. The loading and the final pipeline are provided; the cleaning rules, validation schema and duplicate finding are yours. At the start, 19 of the 20 tests fail.

**A note on versions:** the pack uses Polars 2.x and pandas 3.x, the current releases. Everything here was run against them. If a Polars method name differs from an older tutorial you find online, trust the official docs for your installed version.

## Lesson 1: pandas, Polars and DuckDB (2 hours)

**The point:** three good tools for tables in Python. Know what each is for, and measure instead of believing benchmarks.

| Tool | Style | Reach for it when |
| --- | --- | --- |
| **pandas** | Eager: each step runs immediately. Huge ecosystem. | The customer’s code and their analysts already use it; plotting; small to medium data |
| **Polars** | Expressions, eager or lazy. Strict types, multi-threaded. | Pipelines you write from scratch; data that pushes memory; when you want type errors to surface early |
| **DuckDB** | SQL, run in-process on files and DataFrames | Querying Parquet or CSV directly; joining big files; anyone who thinks in SQL |

They interoperate through Apache Arrow, so moving data between them is cheap: `pl.from_pandas(df)`, `df.to_pandas()`, `duckdb.sql("SELECT ... FROM df")` (DuckDB can query a DataFrame variable by name).

### Polars in one example

```python
import polars as pl

customers = pl.read_parquet("out/customers.parquet")
summary = (
    customers
    .filter(pl.col("segment") == "enterprise")
    .group_by("state")
    .agg(pl.len().alias("customers"), pl.col("lifetime_value").mean().round(2).alias("avg_ltv"))
    .sort("customers", descending=True)
)
```

Everything is an **expression** (`pl.col("x")...`) describing what to compute. Polars plans and runs it, in parallel where it can. `pl.scan_parquet(...)` (lazy) instead of `read_parquet` lets Polars optimise the whole chain before reading anything, such as skipping columns you never use.

### DuckDB in one line

```python
import duckdb
duckdb.sql("SELECT state, count(*) AS n FROM 'out/customers.parquet' GROUP BY state ORDER BY n DESC")
```

There’s no server and no loading step: it reads the file where it is. Everything from Week 7 works here, window functions included.

### Exercise 1.1: measure, don’t assume

Polars is often described as much faster than pandas. Test it on something relevant: clean one million phone numbers both ways, and check they agree.

```python
import time

import pandas as pd
import polars as pl

from tidy.clean import clean_phone   # once you've written it in Stage 2

phones = ["(214) 555-0101", "214.555.0101", "+1 214 555 0101", "555-0101"] * 250_000

start = time.perf_counter()
s = pd.Series(phones)
digits = s.str.replace(r"\D", "", regex=True)
ten = digits.where(digits.str.len() != 11, digits.str.removeprefix("1"))
pd_result = ("+1" + ten).where(ten.str.len() == 10, digits)
print(f"pandas {time.perf_counter() - start:.2f}s")

start = time.perf_counter()
pl_result = pl.DataFrame({"phone": phones}).select(clean_phone()).to_series()
print(f"polars {time.perf_counter() - start:.2f}s")
print("same:", pd_result.tolist() == pl_result.to_list())
```

- What I got, and why it matters

  On my 2-core sandbox: **pandas 0.50s, Polars 0.89s**, with identical results. pandas won. pandas 3 stores text with Arrow and has fast regular-expression string methods, and this task is a chain of string operations on one column with little room for Polars to parallelise. On wide tables, joins, group-bys and lazy pipelines, Polars usually wins clearly.

  The point isn’t which library is faster. When a customer asks “should we rewrite in Polars for speed?”, the right answer is “let’s measure your actual workload first”. Now you know how to do that in ten minutes.

## Lesson 2: Cleaning patterns that scale (2 hours)

**The point:** cleaning code grows into a mess unless it has a shape. Here’s the one tidy uses, which works for any number of sources.

### Five rules

1. **Read everything as text first** (`infer_schema=False`). If a library guesses types, it turns “00501” into 501 and reads “N/A” as a failed number before you’ve seen either. You decide each type, on purpose.
2. **Map each source to one raw shape**, then clean once. `load.py` renames the CRM’s `CustID` and the website’s `plan` into shared column names. Every cleaning rule is then written once, not once per source.
3. **One small, testable function per column rule.** `clean_phone()` returns a Polars expression, so a test can run it on a five-row frame. `test_clean.py` does exactly that for every rule.
4. **Normalise towards a canonical form,** not just “tidier text”. Phones become `+1XXXXXXXXXX` (the international E.164 format), states two-letter codes, segments one of three fixed values. A canonical form is what makes duplicates findable later.
5. **Don’t silently fix what you can’t fix.** A 7-digit phone is left as its digits and rejected in validation, so the reject file shows exactly what was there. Guessing an area code would invent data.

### Polars patterns used in tidy

| Need | Expression |
| --- | --- |
| Several date formats | `pl.coalesce([text.str.strptime(pl.Date, fmt, strict=False) for fmt in FORMATS])`: the first format that parses wins |
| Map known variants, keep anything else | `.replace({"TEXAS": "TX", ...})` |
| Map known variants, **null** anything else | `.replace_strict(MAPPING, default=None)` |
| Conditional value | `pl.when(cond).then(a).when(cond2).then(b).otherwise(c)` |
| Turn null-like text into null | `pl.when(text.str.to_uppercase().is_in(["", "N/A", ...])).then(None).otherwise(text)` |

### Nulls spread, just like in SQL

While building the reject report, I joined the failing column’s name to the check’s name with `pl.concat_str`. For the one check that applies to a whole row rather than a column, the column name was null, so the entire reason came out null, and showed up as an empty string. The fix was `pl.col("column").fill_null("record")`. Week 7’s NULL rules apply in DataFrames too: any null input to an operation usually makes the output null.

### Exercise 2.1: which mapping?

For each column, should unknown values be kept (`replace`) or turned into null (`replace_strict` with `default=None`)? Think about what validation will do next.

1. `state`, mapping full names to codes
2. `segment`, mapping variants to the three canonical values
3. A `country` column, mapping “United States” and “U.S.A.” to “US”

- Solution
  1. **Keep** (`replace`). An unknown like “ZZ” stays visible, validation rejects it, and the reject file says `state: ZZ`. That’s useful to the customer.
  2. tidy uses `replace_strict` with `default=None`, so “gold” becomes null and validation rejects it as `segment: not_nullable`. The reject file then loses the original word. Keeping it, with `replace` plus a validation check, would be friendlier. Both are defensible; choose on purpose.
  3. **Keep.** “Canada” is a real value, not an error. Nulling it would destroy correct data.

  The general rule: only null out values when anything unmapped is certainly meaningless. Otherwise keep it, and let validation decide.

## Lesson 3: Validation as a contract, with Pandera (1.5 hours)

**The point:** a schema is a written contract for data: “every row we keep satisfies these rules”. Check it in code, every run, and send rows that break it to a reject file that a person can act on.

### A Pandera schema

```python
import pandera.polars as pa

schema = pa.DataFrameSchema(
    {
        "email": pa.Column(pl.String, pa.Check.str_matches(EMAIL), nullable=True),
        "state": pa.Column(pl.String, pa.Check.isin(["TX", "OK", "CO", "AZ", "GA"])),
        "signup_date": pa.Column(pl.Date, pa.Check.in_range(date(2015, 1, 1), as_of)),
    },
    checks=pa.Check(                                  # a rule about the whole row
        lambda data: data.lazyframe.select(
            pl.col("email").is_not_null() | pl.col("phone").is_not_null()
        ),
        error="needs an email or a phone to identify the customer",
    ),
    strict=True,                                      # unexpected columns are errors too
)

schema.validate(df, lazy=True)   # lazy=True: collect EVERY failure, not just the first
```

When validation fails, `SchemaErrors.failure_cases` is a table with one row per failed check, saying which column, which check and which row. tidy’s `split_valid` turns that into two outputs: the valid rows, and the rejects with a `reason` column such as `state: isin(['TX', 'OK', ...])`.

### Pydantic or Pandera?

Both validate. Week 2’s Pydantic checks **one record at a time**, which suits API requests and config files. Pandera checks **whole columns at once**, which is much faster for tables of thousands or millions of rows, and it can express rules about the whole table (uniqueness, row counts).

### Record-level and dataset-level rules

Some problems are about one row (“this email is invalid”). Others are about the batch: “we got 40% fewer rows than yesterday”, or “15% of phones are invalid this week, normally it’s 1%”. Rules of the second kind catch a broken upstream export before it quietly empties a dashboard. tidy’s report includes counts, so you can add alerts on them (stretch goal 2).

### Exercise 3.1: write the rule

Write Pandera checks for: (a) `lifetime_value` must be no more than 1,000,000; (b) a record’s `updated_at` must not be before its `signup_date`. Which of the two needs a dataframe-level check, and why?

- Solution

  ```python
  "lifetime_value": pa.Column(pl.Float64, [pa.Check.ge(0), pa.Check.le(1_000_000)], nullable=True),
  
  # dataframe-level, in checks=[...]:
  pa.Check(
      lambda data: data.lazyframe.select(
          pl.col("updated_at").is_null()
          | (pl.col("updated_at").dt.date() >= pl.col("signup_date"))
      ),
      error="updated before the customer signed up",
  )
  ```

  (b) needs the dataframe level, because it compares two columns. A column check only ever sees one column. Expect some legacy records to fail rule (b) in real data. When they do, ask the customer whether the import date was recorded as the update date. That’s a data-lineage question, not a bug.

## Lesson 4: Finding duplicate customers (1.5 hours)

**The point:** “how many customers do we have?” is often the hardest question in a customer’s business. The answer depends on deciding which records are the same person, which is called **entity resolution**. It’s central to Palantir-style FDE work.

### Three steps

1. **Normalise** the identifying fields (Lesson 2) so that `ANA.RUIZ@EXAMPLE.COM` and `ana.ruiz@example.com` become identical, and `(214) 555-0101` matches `214.555.0101`.
2. **Link** records that share a strong identifier: email, phone or CRM ID.
3. **Merge** each group into one record, with clear rules for which value wins.

### Why linking needs a graph

Record A has email E and phone P. Record B has only phone P. Record C has only email E. B and C share nothing directly, but they’re the same person through A. Grouping by email, or by phone, misses this; you need **connected components**.

**Union-find** is the standard tool. Every record and every identifier is a node. Each record is joined to its own identifiers. Anything connected, however indirectly, ends up with the same root, and each root is one customer.

```text
record:1 --- email:ana@x.com --- record:3
    |
phone:+12145550101 --- record:2
```

Records 1, 2 and 3 share one root, so they’re one customer.

### Survivorship: which value wins?

Once records are grouped, each field needs a rule. tidy uses **“newest non-null wins”**: sort by `updated_at`, newest first, and for each field take the first value that isn’t null. So the newest state wins, but a lifetime value that only the old CRM had still survives. Other common rules include “the system of record wins for this field” (the CRM for billing data, say) and “most frequent value”. Agree the rules with the customer, and write them down.

### A word on fuzzy matching

The two “Omar Wells” in Week 7’s data are different people. Matching on names, even fuzzily, merges strangers, and that’s much worse than leaving a duplicate. In tidy, names are never used for linking. If a customer wants fuzzy matching (“J. Smith” with “John Smith” at the same address), score candidate pairs, review a sample with them, and merge automatically only above a threshold they’ve signed off.

### Exercise 4.1: link by hand

Using union-find on email and phone, how many customers are there?

| record | email | phone |
| --- | --- | --- |
| 1 | a@x.com | 111 |
| 2 |  | 111 |
| 3 | b@x.com | 222 |
| 4 | b@x.com | 333 |
| 5 |  | 333 |
| 6 | c@x.com |  |

- Solution

  **Three.** {1, 2} share phone 111. {3, 4, 5}: 3 and 4 share b@x.com, and 4 and 5 share 333, so 3 and 5 are linked through 4. {6} stands alone. Grouping by email alone would give five “customers” (records 2 and 5 each look new). Grouping by phone alone gives four (1 and 2 together, 3 alone, 4 and 5 together, 6 alone).

## Build: the tidy pipeline in six stages (10 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | Profile both sources before touching any code | Notes only | 1 hr |
| 2 | Seven cleaning rules in `clean.py` | `tests/test_clean.py` | 2.5 hr |
| 3 | The Pandera schema in `validate.py` | `-k "valid or reject"` | 1.5 hr |
| 4 | `UnionFind` and `assign_customers` | `-k "union or linked"` | 1.5 hr |
| 5 | `merge`, then the whole pipeline against ground truth | `tests/test_pipeline.py` | 2 hr |
| 6 | Inspect the outputs and write the data-quality report | Manual | 1.5 hr |

Full solutions for every module are in the pack’s `solutions/`. The trickiest pieces are below.

### Stage 1: profile first

Branch: `stage-1-profile`. Before writing any cleaning code, use DuckDB to count the variants you’ll have to handle. For example:

```python
import duckdb
legacy = "read_csv('data/legacy_crm.csv', delim=';', all_varchar=true, encoding='latin-1')"
duckdb.sql(f"SELECT Segment, count(*) FROM {legacy} GROUP BY ALL ORDER BY 2 DESC").show()
duckdb.sql(f"SELECT regexp_replace(Phone, '[0-9]', '9', 'g') AS shape, count(*) FROM {legacy} GROUP BY ALL").show()
```

The second query is a favourite trick: replacing every digit with 9 shows the *shapes* of the phone numbers, such as `(999) 999-9999`, without the noise of the actual digits. Note every variant for every column in `docs/profile.md`. That list *is* your cleaning spec. (`latin-1` is close enough to Windows-1252 for profiling; the loader uses the exact codec.)

### Stage 2: cleaning rules

Branch: `stage-2-clean`. `clean_name()` is a worked example. Write the other six, one test at a time.

- Solution: clean\_phone and clean\_signup

  ```python
  def clean_phone() -> pl.Expr:
      digits = pl.col("phone").str.replace_all(r"\D", "")
      ten = pl.when(digits.str.len_chars() == 11).then(digits.str.strip_prefix("1")).otherwise(digits)
      return (
          pl.when(digits == "").then(None)
          .when(ten.str.len_chars() == 10).then(pl.lit("+1") + ten)
          .otherwise(digits)
          .alias("phone")
      )
  
  
  def clean_signup() -> pl.Expr:
      text = blank_to_null("signup")
      return pl.coalesce(
          [text.str.strptime(pl.Date, fmt, strict=False) for fmt in DATE_FORMATS]
      ).alias("signup_date")
  ```

### Stage 3: the schema

Branch: `stage-3-validate`. Write the schema from the TODO. `split_valid` (provided) turns Pandera’s failures into a reject table. Once the tests pass, run the cleaning and validation on the real files and check that exactly 60 records are rejected.

### Stage 4: link the duplicates

Branch: `stage-4-link`.

- Solution

  ```python
  class UnionFind:
      def __init__(self) -> None:
          self.parent: dict[str, str] = {}
  
      def find(self, item: str) -> str:
          self.parent.setdefault(item, item)
          root = item
          while self.parent[root] != root:
              root = self.parent[root]
          while self.parent[item] != root:          # path compression
              self.parent[item], item = root, self.parent[item]
          return root
  
      def union(self, a: str, b: str) -> None:
          self.parent[self.find(a)] = self.find(b)
  
  
  def assign_customers(records: pl.DataFrame) -> pl.DataFrame:
      uf = UnionFind()
      for row in records.select("record_id", "email", "phone", "legacy_id").iter_rows(named=True):
          node = f"record:{row['record_id']}"
          uf.find(node)
          for kind in ("email", "phone", "legacy_id"):
              if row[kind] is not None:
                  uf.union(node, f"{kind}:{row[kind]}")
      roots = [uf.find(f"record:{rid}") for rid in records["record_id"]]
      keys = {root: n for n, root in enumerate(dict.fromkeys(roots), start=1)}
      return records.with_columns(pl.Series("customer_key", [keys[r] for r in roots], pl.Int64))
  ```

  This is a plain Python loop, which is fine for thousands or even a few million records. Prefixing nodes (`email:`, `phone:`) stops a phone number from ever colliding with an ID that happens to have the same digits.

### Stage 5: merge and hit the ground truth

Branch: `stage-5-merge`.

- Solution

  ```python
  def merge(records: pl.DataFrame) -> pl.DataFrame:
      fields = ["legacy_id", "name", "email", "phone", "state", "segment", "signup_date",
                "lifetime_value"]
      return (
          records.sort("updated_at", descending=True, nulls_last=True)
          .group_by("customer_key", maintain_order=True)
          .agg(
              *[pl.col(f).drop_nulls().first().alias(f) for f in fields],
              pl.col("source").unique().sort().str.join("+").alias("sources"),
              pl.len().alias("records"),
              pl.col("updated_at").max().alias("updated_at"),
          )
          .sort("customer_key")
      )
  ```

Then run `uv run python -m tidy.pipeline data/legacy_crm.csv data/web_signups.jsonl out/`. The report must show 2,940 customers, 60 rejects and 500 in both sources. If you’re off by a few, look at what was merged: `customers.filter(pl.col("records") > 2)` is a good place to start.

### Stage 6: look at what you made

Branch: `stage-6-report`. Open `out/rejects.csv` and `out/customers.parquet` (with DuckDB or Polars) and answer: which reject reason is most common, and from which source? How many customers have no email? Which survivorship decisions surprised you? Then write the data-quality report (Writing task). Tag `v0.1.0`.

### Stretch goals

1. Add `--as-of` to the pipeline and make it a Typer CLI (Week 1).
2. Add dataset-level alerts: fail the run if rejects exceed 5% or if the customer count drops more than 10% from the last run’s `report.json`.
3. Load `customers.parquet` into your Week 7 Postgres with DuckDB’s `postgres` extension, and compare it with the `customers` table there. What would reconciling two customer masters involve?

## Customer drill and writing task (5 hours)

### Role-play: “Why do you say we have 2,940 customers? Our CRM says 2,337” (45 minutes)

**Setup:** Laura Chen, ShipFast’s VP of Sales, is used to the CRM’s number. Your pipeline says something different, and the board pack quotes customer counts.

**Your goals:**

1. Explain the gap in plain terms, as a short walk with real numbers. The CRM holds duplicates of itself. The website adds people the CRM never saw. Some records were too broken to count.
2. Show her a few real examples of merged and rejected records, not statistics.
3. Agree who decides what counts as “a customer” (does a sign-up who never ordered count?), and who fixes the rejected records at the source.

**To start:** message me “Start Week 8 role-play”.

### Decomposition case: “Merge our two acquired companies’ customer lists” (45 minutes, timed)

ShipFast has bought two competitors: one with 40,000 customers in Salesforce, one with 25,000 in a spreadsheet. Leadership wants a single list in 6 weeks. Write out the questions, the identifiers you’d hope to find, how you’d measure match quality without a ground-truth file, the survivorship rules you’d propose, and what you’d deliver in week 2 to build trust early.

Then message me “Review my Week 8 case”.

### Writing: a data-quality report (2 hours)

Write `docs/data-quality-report.md` for Laura’s team, of no more than one page: the headline numbers (in, rejected, merged, final), the top three problems by count with one real example each, what tidy fixes automatically and what needs a human, and three recommendations for the source systems. One example: “add phone validation to the web form”. Real examples persuade more than percentages.

## Done when

- [ ] Exercises 1.1 to 4.1 attempted, each before opening its solution
- [ ] `docs/profile.md` lists every variant you found, before any cleaning code
- [ ] All 20 tests pass, and the pipeline reproduces the ground truth: 2,940 customers, 60 rejects, 500 in both sources
- [ ] Your own pandas versus Polars timing written down
- [ ] Data-quality report written, with real examples
- [ ] Role-play and decomposition case done

**Next week:** Week 9 turns one-off scripts into pipelines that run themselves: idempotent and incremental loads, dbt models with tests, and Dagster to schedule it all.
