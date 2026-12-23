# Week 9: Pipelines and orchestration

## This week at a glance

A script you run by hand isn’t a pipeline. At a customer, the job runs at 6 a.m. while you’re asleep. Sometimes it fails halfway, sometimes someone reruns last Tuesday, and sometimes yesterday’s file arrives twice. This week you build **shipflow**, a small but complete pipeline that copes with all of that:

- **Ingest** (Python and DuckDB): load each day’s order file into a raw table, **idempotently**. Loading a day twice, or after a crash, leaves exactly the right rows.
- **Transform** (dbt): staging and mart models with tests, including an **incremental** fact table that only reprocesses orders that changed.
- **Orchestrate** (Dagster): daily partitions, a 06:00 schedule, a sensor that runs dbt after each ingest, and backfills from a web UI.

The source is realistic: 14 daily files in which each order appears once when placed, then again every time its status changes. A few orders get a price correction days later. Each file holds 160 to 600 rows; together they describe 2,613 orders.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 7 | Lessons 1–3 |
| Build | 10 | shipflow, Stages 1–7 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | An on-call runbook |

**Starter pack:** `week09-shipflow.zip`, a new repo. 10 of its 14 tests fail at the start.

> **Corrected 22 December 2026.** The first test run after finishing the TODOs could fail `test_dbt_models_depend_on_the_raw_assets`, because `tests/conftest.py` only ran `dbt parse` when no manifest existed, so Dagster read the manifest left over from your starter run. The conftest now runs `dbt parse` every time (it writes no data). Re-download `week09-shipflow.zip` from our chat, or delete `transform/target/` before testing.

**Verified:** dbt 1.12 with the DuckDB adapter and Dagster 1.13: all 14 tests pass against the solution, including the key one, that an incremental run gives exactly the same tables as a full rebuild. `dagster dev` starts cleanly. One thing to set once: `export DO_NOT_TRACK=1` turns off dbt’s anonymous usage tracking.

## Lesson 1: Idempotent and incremental loads (2 hours)

**The point:** design every step so that running it again is always safe. Then retries, reruns and backfills are boring instead of terrifying.

### Idempotency

An operation is **idempotent** if doing it twice has the same effect as doing it once (you met the word in Week 4, for HTTP). For loads, the standard pattern is **delete-then-insert, per partition, in one transaction**:

```sql
BEGIN TRANSACTION;
DELETE FROM raw.orders_feed WHERE _file_date = DATE '2026-06-03';
INSERT INTO raw.orders_feed SELECT ..., DATE '2026-06-03' FROM read_csv('.../date=2026-06-03/orders.csv');
COMMIT;
```

Run it once, twice or ten times, and the table holds that file’s rows exactly once. The **transaction** matters as much as the delete. If the insert fails halfway (a corrupt file), `ROLLBACK` undoes the delete too, so yesterday’s good rows survive. `test_a_broken_file_leaves_the_previous_load_untouched` checks exactly this.

The tempting alternative, a plain `INSERT` of each new file, works until the first retry. Then every number downstream silently doubles.

### Bookkeeping columns

Every raw row gets `_file_date` (which file it came from) and `_loaded_at` (when). They cost almost nothing, and they answer the first questions in every incident: “which file did this come from?” and “was it loaded before or after the fix?”

### Change feeds: the same order, many times

In the feed, order 50001 appears in the 1 June file as “placed”, again in the 2 June file as “shipped”, and again on 5 June as “delivered”. The raw table keeps all three (it’s the history). Staging picks the **latest version** of each order:

```sql
row_number() over (partition by order_id order by updated_at desc, _file_date desc) = 1
```

The `_file_date desc` tie-breaker matters. If two versions share an `updated_at` (which happens), the newer file wins, every time, so reruns are reproducible.

### Incremental processing

Rebuilding every table from scratch is simplest, and fine until the data gets big. **Incremental** models process only what changed since the last run: “orders that appear in any file newer than the newest file already in the table”. The danger is drift. An incremental table can slowly diverge from what a full rebuild would produce, through late updates, bad filters or edge cases. Hence the rule this week’s main test enforces: **incremental must equal full refresh.**

### Exercise 1.1: break it on purpose

Temporarily change `load_day` to skip the `DELETE`. Which tests fail, and what would a customer see on their revenue dashboard the morning after an engineer reran last night’s job?

- Solution

  `test_loading_a_day_twice_changes_nothing` fails at once. `test_running_everything_twice_changes_nothing` probably doesn’t, and that’s the frightening part. Staging deduplicates by `order_id`, so the facts still look right, while `raw.orders_feed` has quietly doubled. Any report built straight from raw, or any count of feed rows, would be wrong. Idempotency has to hold at **every** layer, not just be rescued by a later one.

  On the dashboard: if anything sums raw rows, that day’s numbers double. The usual first sign is an executive asking why Tuesday’s revenue jumped 100%.

## Lesson 2: dbt models and tests (2.5 hours)

**The point:** dbt turns a folder of SELECT statements into a tested, documented, dependency-ordered warehouse. It’s the most common transformation tool at FDE customers, so learn its conventions.

### The essentials

| Concept | In shipflow |
| --- | --- |
| **Model:** one `.sql` file, one SELECT, becomes a table or view | `models/marts/daily_revenue.sql` |
| `{{ source('raw', 'orders_feed') }}`: a raw table dbt doesn’t build | declared in `_sources.yml` |
| `{{ ref('stg_orders') }}`: another model. This is how dbt learns the build order | `fct_orders` refs `stg_orders` |
| **Materialisation:** how a model is stored | staging = `view`, marts = `table`, `fct_orders` = `incremental` |
| **Generic tests** in YAML | `unique`, `not_null`, `accepted_values`, `relationships` |
| **Singular tests:** a SQL file that fails if it returns rows | `tests/assert_amounts_positive.sql` |
| `dbt build` | Runs models and tests in dependency order, stopping downstream of any failure |

The layers have jobs. **Staging** (`stg_`) cleans and renames one source, one-to-one, with no business logic. **Marts** (`fct_` for facts, which are events like orders; `dim_` for dimensions, which describe things like customers) answer business questions. Keeping them separate means a source change is fixed in exactly one place.

### An incremental model

```sql
{{ config(materialized='incremental', unique_key='order_id',
          incremental_strategy='delete+insert') }}

select ... from {{ ref('stg_orders') }}
{% if is_incremental() %}
where order_id in (
    select order_id from {{ source('raw', 'orders_feed') }}
    where _file_date > (select max(_file_date) from {{ this }})
)
{% endif %}
```

On the first run, `is_incremental()` is false, so everything is built. On later runs, only orders touched by newer files are selected. Then `delete+insert` removes those order IDs from the table and inserts their fresh versions. `{{ this }}` means “this model’s existing table”. `dbt build --full-refresh` throws the table away and rebuilds it. You’ll need that after changing the model’s logic.

**Why filter by order IDs that changed, rather than by `ordered_at`?** Because an order placed on 1 June can change on 9 June. A filter on order date would never see that update. This is the most common incremental bug, and `test_late_updates_reach_old_orders` exists to catch it.

### Exercise 2.1: the obvious filter that’s wrong

A colleague suggests a simpler incremental filter: `where ordered_at > (select max(ordered_at) from {{ this }})`. Predict which test fails, then try it.

- Solution

  `test_incremental_equals_full_refresh` fails, and so does test\_late\_updates\_reach\_old\_orders (I checked both). After the second batch of files, orders placed in the first week stay stuck on whatever status they had at the first run, because their later updates have old `ordered_at` values and are filtered out. The full refresh shows them correctly as delivered. The incremental table silently says “placed”. That’s exactly the drift the equality test is there to catch, and why it’s the most valuable test in the repo.

## Lesson 3: Dagster assets, partitions, schedules and backfills (2.5 hours)

**The point:** an orchestrator decides what runs, when and in what order. It shows you what’s stale, and lets you rerun exactly the broken piece. Dagster thinks in **assets** (the tables you produce) rather than tasks, which matches how customers think: “is the revenue table fresh?”

### Assets

```python
import dagster as dg

daily = dg.DailyPartitionsDefinition(start_date="2026-06-01", end_date="2026-06-15")


@dg.asset(key=["raw", "orders_feed"], partitions_def=daily)
def raw_orders_feed(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    day = date.fromisoformat(context.partition_key)      # "2026-06-03"
    with connect(WAREHOUSE) as con:
        rows = load_day(con, day)
    return dg.MaterializeResult(metadata={"rows": rows})  # shown in the UI, per run
```

The asset key `raw/orders_feed` matches dbt’s `source('raw', 'orders_feed')`. dagster-dbt reads dbt’s manifest and turns every model and test into Dagster assets and checks, automatically wired downstream of `raw/orders_feed`. You get one lineage graph from file to dashboard.

### Partitions and backfills

A **partition** is one slice of an asset, here one day. Each day’s materialisation is tracked separately, so the UI shows which days are loaded, failed or missing. A **backfill** reruns a range of partitions (“reload 3 to 7 June after the vendor resent those files”). It’s a click in the UI or one CLI command, and it’s safe *only because* `load_day` is idempotent. Lessons 1 and 3 are the same idea from two sides.

### Schedules and sensors

- A **schedule** starts runs on a timetable. `build_schedule_from_partitioned_job(ingest_job, hour_of_day=6)` runs each day’s partition at 06:00.
- A **sensor** starts runs when something happens. shipflow’s `transform_after_ingest` watches for a successful ingest run and then starts the dbt job. Other common triggers: a new file appearing in S3, or an upstream team’s table updating.

Run `uv run dagster dev -m shipflow.definitions` and open `http://localhost:3000`: the asset graph, partition status, run logs and the dbt test results are all there. Schedules and sensors only fire while the daemon runs, which `dagster dev` starts for you.

### Testing pipelines

You don’t need the UI to test. `dg.materialize([raw_orders_feed], partition_key="2026-06-05")` runs an asset in-process, and `test_definitions.py` does exactly that against a temporary warehouse. Keep the logic in plain functions (`load_day`, the dbt models) and the Dagster code thin. Then most tests never touch Dagster at all.

### Exercise 3.1: plan a backfill

The vendor emails: “The order files for 4 and 5 June were incomplete; corrected files are now in landing.” List the exact steps in shipflow to fix the warehouse. Which tables change, and how do you prove the fix worked?

- Solution
  1. Put the corrected files in place (keep the old ones elsewhere, in case of disputes).
  2. In Dagster, backfill `raw/orders_feed` for the partitions 2026-06-04 and 2026-06-05. Each one deletes and reloads only its own day.
  3. Rebuild the dbt models. **Careful:** the incremental `fct_orders` only looks at files *newer* than its newest `_file_date`, so changes to old days are invisible to it. Run `dbt build --full-refresh -s fct_orders+` (that model and everything downstream).
  4. Prove it: compare raw row counts per day before and after, run `dbt build` again (all tests must pass), and check `daily_revenue` for 4 and 5 June against the vendor’s stated totals.

  Step 3 is the trap. It’s a limit of this incremental design, so write it in the runbook (Writing task). Stretch goal 1 removes it.

## Build: shipflow in seven stages (10 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | Explore the landing files with DuckDB | Notes | 30 min |
| 2 | `load_day`: idempotent and transactional | `tests/test_ingest.py` | 1.5 hr |
| 3 | `stg_orders.sql`: the latest version of each order | `uv run dbt build` | 1 hr |
| 4 | `fct_orders.sql` (incremental) and `daily_revenue.sql` | `tests/test_pipeline.py` | 2 hr |
| 5 | dbt tests in YAML, then break the data to watch them fail | `dbt build` | 1 hr |
| 6 | The Dagster schedule and sensor; a backfill in the UI | `tests/test_definitions.py`, then manual | 2.5 hr |
| 7 | README, with a screenshot of the asset graph; tag v0.1.0 | Everything | 1.5 hr |

Run dbt by hand with `uv run dbt build --project-dir transform --profiles-dir transform` (it writes to `warehouse.duckdb` in the repo). The tests use a fresh temporary warehouse every time.

### Stage 1: look at the feed

```python
import duckdb
feed = "read_csv('landing/orders/*/orders.csv', filename = true)"
duckdb.sql(f"SELECT order_id, count(*) AS versions FROM {feed} GROUP BY ALL ORDER BY versions DESC LIMIT 5").show()
duckdb.sql(f"SELECT * FROM {feed} WHERE order_id = 50001 ORDER BY updated_at").show()
```

Write down: how many versions does an order usually have, and how many different orders are there in total? Find an order whose amount changed between versions.

### Stage 2: the idempotent loader

- Solution

  ```python
      con.execute("BEGIN TRANSACTION")
      try:
          con.execute("DELETE FROM raw.orders_feed WHERE _file_date = ?", [day])
          con.execute(
              """
              INSERT INTO raw.orders_feed
              SELECT order_id, customer_id, ordered_at, status, amount, updated_at,
                     ?::DATE AS _file_date, now()::TIMESTAMP AS _loaded_at
              FROM read_csv(?, header = true, columns = {
                  'order_id': 'INTEGER', 'customer_id': 'INTEGER', 'ordered_at': 'TIMESTAMP',
                  'status': 'VARCHAR', 'amount': 'DECIMAL(10,2)', 'updated_at': 'TIMESTAMP'})
              """,
              [day, str(path)],
          )
          con.execute("COMMIT")
      except Exception:
          con.execute("ROLLBACK")
          raise
  ```

  The explicit `columns` stop DuckDB guessing types from the file. A file where every amount happens to be a whole number would otherwise come in as integers.

### Stages 3 and 4: the models

Write `stg_orders`, then `fct_orders`, then `daily_revenue`, using the comments in each file. `test_incremental_equals_full_refresh` is your judge for `fct_orders`.

- Solution: fct\_orders.sql

  ```sql
  {{
      config(
          materialized='incremental',
          unique_key='order_id',
          incremental_strategy='delete+insert'
      )
  }}
  
  with changed as (
      select * from {{ ref('stg_orders') }}
      {% if is_incremental() %}
      where order_id in (
          select order_id from {{ source('raw', 'orders_feed') }}
          where _file_date > (select coalesce(max(_file_date), date '1900-01-01') from {{ this }})
      )
      {% endif %}
  )
  select
      order_id,
      customer_id,
      ordered_at,
      cast(ordered_at as date) as order_date,
      status,
      amount,
      status not in ('cancelled', 'returned') as counts_as_revenue,
      updated_at,
      _file_date
  from changed
  ```

### Stage 5: tests that bite

Add the missing tests to `_marts.yml`. Then prove they work: in a **copy** of the landing folder, add a row with status `lost` and another with a negative amount, load it, and run `dbt build`. Two tests should fail, and nothing downstream of the failures should build. Note what dbt’s output tells you, and how quickly you could find the bad rows from it.

### Stage 6: schedule, sensor, backfill

- Solution

  ```python
  daily_schedule = dg.build_schedule_from_partitioned_job(ingest_job, hour_of_day=6)
  
  
  @dg.run_status_sensor(
      run_status=dg.DagsterRunStatus.SUCCESS,
      monitored_jobs=[ingest_job],
      request_job=transform_job,
  )
  def transform_after_ingest(context: dg.RunStatusSensorContext):
      return dg.RunRequest(run_key=context.dagster_run.run_id)
  ```

  `run_key` makes the sensor idempotent too: Dagster never starts two runs with the same key, so a sensor that checks twice can’t double-trigger.

Then, in `dagster dev`: turn on the sensor, backfill all 14 partitions of `raw/orders_feed`, and watch the transform job start after each one. Then backfill 3 to 5 June again. Nothing should change in the marts. Take a screenshot of the asset graph for your README.

### Stretch goals

1. Fix the old-files blind spot from Exercise 3.1: make `fct_orders` reprocess any order whose rows were **loaded** (`_loaded_at`) after the table was last built, instead of filtering on `_file_date`.
2. Add a dbt **source freshness** check on `raw.orders_feed` (warn if the newest `_file_date` is more than 1 day old), and run it from Dagster.
3. Swap DuckDB for the Week 7 Postgres (`dbt-postgres`). How much of the project has to change? (The answer should be: almost nothing outside `profiles.yml`.)

## Customer drill and writing task (5 hours)

### Role-play: “The dashboard was wrong this morning” (45 minutes)

**Setup:** Rachel (finance, Week 7) messages at 9:05: yesterday’s revenue on the dashboard is double what she expected. You check, and an engineer at the customer reran last night’s load by hand with an old script that didn’t delete first.

**Your goals:**

1. Acknowledge it within minutes, with what you know and when you’ll know more. Don’t promise a cause you haven’t confirmed.
2. Fix the data (Exercise 3.1’s steps), confirm the numbers, then tell her it’s fixed.
3. Agree on prevention without blaming the engineer: retire the old script, make the safe path the easy one, and add a dbt test that would have caught a doubled day.

**To start:** message me “Start Week 9 role-play”.

### Decomposition case: “Our nightly ETL takes 7 hours and sometimes doesn’t finish” (45 minutes, timed)

A customer’s nightly job rebuilds 40 tables from scratch from a production database, starting at 23:00, and must finish by 06:00. Write out: what you’d measure first, which tables are candidates for incremental models and how you’d prove each stays correct, how you’d make reruns safe, and what a first two-week improvement would look like.

Then message me “Review my Week 9 case”.

### Writing: an on-call runbook (2 hours)

Write `docs/runbook.md` for whoever looks after shipflow after you’ve gone, of no more than one page. Cover: what runs when (the schedule and sensor), how to tell it’s healthy, and the three most likely failures, each with symptoms, how to confirm it and the exact fix. Include “a day’s file arrived late”, “a day’s file was corrected” (the full-refresh trap) and “a dbt test failed”. Write commands someone can copy, not prose.

## Done when

- [ ] Exercises 1.1 to 3.1 attempted, each before opening its solution
- [ ] All 14 tests pass, including incremental-equals-full-refresh
- [ ] dbt tests shown to fail on bad data, and downstream models skipped
- [ ] Full backfill and a re-backfill done in the Dagster UI, with marts unchanged by the second
- [ ] README with the asset graph, and the runbook written
- [ ] Role-play and decomposition case done

**Next week:** Week 10 is integration and data modelling: webhooks, change data capture, SSO basics, entity resolution at scale, and designing an **ontology** (objects, links and actions), the heart of Palantir-style FDE work.
