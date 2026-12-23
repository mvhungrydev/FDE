"""Dagster wiring: the graph is right, and a partition materialises in-process."""

import dagster as dg
import duckdb

from shipflow import definitions


def test_asset_graph():
    keys = {k.to_user_string() for k in definitions.defs.resolve_asset_graph().get_all_asset_keys()}
    assert {
        "raw/orders_feed",
        "raw/customers",
        "stg_orders",
        "fct_orders",
        "dim_customers",
        "daily_revenue",
    } <= keys


def test_dbt_models_depend_on_the_raw_assets():
    graph = definitions.defs.resolve_asset_graph()
    parents = graph.get(dg.AssetKey("stg_orders")).parent_keys
    assert dg.AssetKey(["raw", "orders_feed"]) in parents


def test_daily_partitions_and_schedule():
    assert len(definitions.daily.get_partition_keys()) == 14
    schedule = definitions.defs.resolve_schedule_def("daily_ingest_schedule")
    assert schedule.cron_schedule == "0 6 * * *"


def test_materialise_one_day(warehouse, monkeypatch):
    monkeypatch.setattr(definitions, "WAREHOUSE", warehouse)
    result = dg.materialize([definitions.raw_orders_feed], partition_key="2026-06-05")
    assert result.success
    with duckdb.connect(str(warehouse), read_only=True) as con:
        days = con.execute("SELECT DISTINCT _file_date FROM raw.orders_feed").fetchall()
    assert [str(d[0]) for d in days] == ["2026-06-05"]
