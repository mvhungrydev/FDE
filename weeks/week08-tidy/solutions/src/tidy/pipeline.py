"""Run everything: load -> standardise -> validate -> deduplicate -> write -> report.

uv run python -m tidy.pipeline data/legacy_crm.csv data/web_signups.jsonl out/
"""

import json
import sys
from datetime import date
from pathlib import Path

import duckdb
import polars as pl

from tidy.clean import standardise
from tidy.dedupe import assign_customers, merge
from tidy.load import load_all
from tidy.validate import split_valid


def run(legacy: Path, web: Path, out: Path, as_of: date = date(2026, 6, 30)) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    raw = load_all(legacy, web)
    records = standardise(raw)
    valid, rejects = split_valid(records, as_of)
    customers = merge(assign_customers(valid))

    customers.write_parquet(out / "customers.parquet")
    rejects.write_csv(out / "rejects.csv")
    report = {
        "input_records": raw.height,
        "rejected_records": rejects.height,
        "customers": customers.height,
        "duplicates_merged": valid.height - customers.height,
        "customers_in_both_sources": customers.filter(pl.col("sources") == "legacy+web").height,
        "by_state": summarise(out / "customers.parquet"),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    return report


def summarise(parquet: Path) -> dict[str, int]:
    """DuckDB queries the Parquet file in place: no loading step, plain SQL."""
    rows = duckdb.sql(
        f"SELECT state, count(*) AS n FROM '{parquet}' GROUP BY state ORDER BY state"
    ).fetchall()
    return {state: n for state, n in rows}


if __name__ == "__main__":
    legacy, web, out = (Path(p) for p in sys.argv[1:4])
    print(json.dumps(run(legacy, web, out), indent=2))
