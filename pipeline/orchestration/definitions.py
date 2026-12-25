"""Dagster Definitions combining assets, job, and daily cron schedule."""

from dagster import Definitions, ScheduleDefinition, define_asset_job

from pipeline.orchestration.assets import (
    bronze_extract_asset,
    dbt_build_asset,
    quality_check_asset,
    warehouse_publish_asset,
)

ALL_ASSETS = [
    bronze_extract_asset,
    dbt_build_asset,
    quality_check_asset,
    warehouse_publish_asset,
]

daily_pipeline_job = define_asset_job(
    name="shoppulse_daily_elt",
    selection=ALL_ASSETS,
)

daily_schedule = ScheduleDefinition(
    job=daily_pipeline_job,
    cron_schedule="0 2 * * *",
)

defs = Definitions(
    assets=ALL_ASSETS,
    jobs=[daily_pipeline_job],
    schedules=[daily_schedule],
)
