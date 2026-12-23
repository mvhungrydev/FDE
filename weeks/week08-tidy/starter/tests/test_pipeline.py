"""End to end on the real messy files: the result must match the generator's ground truth."""

import json
from pathlib import Path

import polars as pl

from tidy.pipeline import run

DATA = Path(__file__).resolve().parents[1] / "data"


def test_pipeline_matches_ground_truth(tmp_path):
    expected = json.loads((DATA / "expected.json").read_text())
    report = run(DATA / "legacy_crm.csv", DATA / "web_signups.jsonl", tmp_path)
    assert report["input_records"] == expected["legacy_records"] + expected["web_records"]
    assert report["rejected_records"] == expected["rejected_records"]
    assert report["customers"] == expected["customers"]
    assert report["customers_in_both_sources"] == expected["customers_in_both_sources"]
    assert sum(report["by_state"].values()) == expected["customers"]


def test_outputs_are_written(tmp_path):
    run(DATA / "legacy_crm.csv", DATA / "web_signups.jsonl", tmp_path)
    customers = pl.read_parquet(tmp_path / "customers.parquet")
    assert customers["customer_key"].is_unique().all()
    assert customers["email"].drop_nulls().is_unique().all()
    assert customers["phone"].drop_nulls().is_unique().all()
    assert pl.read_csv(tmp_path / "rejects.csv").height == 60
    assert json.loads((tmp_path / "report.json").read_text())["customers"] == customers.height
