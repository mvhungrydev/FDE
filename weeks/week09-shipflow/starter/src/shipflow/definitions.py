"""Dagster: what to build, how the pieces depend on each other, and when to run.

uv run dagster dev -m shipflow.definitions      then open http://localhost:3000
"""

from datetime import date

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from shipflow.ingest import WAREHOUSE, connect, load_customers, load_day
from shipflow.transform import DBT_DIR

daily = dg.DailyPartitionsDefinition(start_date="2026-06-01", end_date="2026-06-15")

dbt_project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR)
dbt_project.prepare_if_dev()  # in `dagster dev`, (re)parse the project so the manifest exists


@dg.asset(key=["raw", "orders_feed"], partitions_def=daily, group_name="ingest")
def raw_orders_feed(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """One partition = one day's landing file, loaded idempotently."""
    day = date.fromisoformat(context.partition_key)
    with connect(WAREHOUSE) as con:
        rows = load_day(con, day)
    return dg.MaterializeResult(metadata={"rows": rows, "day": context.partition_key})


@dg.asset(key=["raw", "customers"], group_name="ingest")
def raw_customers() -> dg.MaterializeResult:
    with connect(WAREHOUSE) as con:
        rows = load_customers(con)
    return dg.MaterializeResult(metadata={"rows": rows})


@dbt_assets(manifest=dbt_project.manifest_path)
def shipflow_dbt(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    """Every dbt model and test becomes a Dagster asset or check, wired to raw/* above."""
    yield from dbt.cli(["build"], context=context).stream()


ingest_job = dg.define_asset_job("daily_ingest", selection=[raw_orders_feed])
transform_job = dg.define_asset_job("transform", selection=[shipflow_dbt, raw_customers])

# TODO (Stage 6):
#   daily_schedule: run ingest_job for each day's partition at 06:00
#       (dg.build_schedule_from_partitioned_job, hour_of_day=6)
#   transform_after_ingest: a @dg.run_status_sensor on SUCCESS of ingest_job that
#       requests transform_job (return a dg.RunRequest keyed by the finished run's id)


defs = dg.Definitions(
    assets=[raw_orders_feed, raw_customers, shipflow_dbt],
    jobs=[ingest_job, transform_job],
    schedules=[],  # TODO (Stage 6)
    sensors=[],  # TODO (Stage 6)
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
