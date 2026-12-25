"""Dagster asset graph: Bronze Extract -> dbt Build -> Quality Check -> Warehouse Publish."""

import os
import subprocess
import sys
from pathlib import Path

from dagster import AssetExecutionContext, MaterializeResult, MetadataValue, asset

from pipeline.extract.bronze_extract import run_bronze_extract
from pipeline.publish import publish_gold_warehouse
from pipeline.quality.checks import run_quality_checks


@asset(group_name="shoppulse_elt")
def bronze_extract_asset(context: AssetExecutionContext) -> MaterializeResult:
    """Extract incremental OLTP rows into Bronze Parquet files."""
    result = run_bronze_extract()
    context.log.info(f"Bronze extract complete: {result}")
    return MaterializeResult(
        metadata={
            "run_id": result.run_id,
            "tables_extracted": result.tables_extracted,
            "rows_extracted": result.rows_extracted,
            "lake_backend": result.lake_backend,
        }
    )


@asset(deps=[bronze_extract_asset], group_name="shoppulse_elt")
def dbt_build_asset(context: AssetExecutionContext) -> MaterializeResult:
    """Run dbt build (Bronze -> Silver -> SCD2 Snapshot -> Gold + dbt tests)."""
    dbt_exe = Path(sys.executable).parent / ("dbt.exe" if os.name == "nt" else "dbt")
    cmd = [str(dbt_exe), "build", "--project-dir", "dbt", "--profiles-dir", "dbt"]
    env = os.environ.copy()
    env["DO_NOT_TRACK"] = "1"
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    context.log.info(proc.stdout)
    if proc.returncode != 0:
        context.log.error(proc.stderr)
        raise RuntimeError(f"dbt build failed (exit {proc.returncode}): {proc.stderr[-500:]}")
    return MaterializeResult(
        metadata={"status": "passed", "stdout_lines": len(proc.stdout.splitlines())}
    )


@asset(deps=[dbt_build_asset], group_name="shoppulse_elt")
def quality_check_asset(context: AssetExecutionContext) -> MaterializeResult:
    """Run declarative quality checks, source/bronze/gold reconciliation, and freshness log."""
    report = run_quality_checks()
    context.log.info(
        f"Quality report run={report.run_id} passed={report.passed} "
        f"checks={report.checks_passed}"
    )
    return MaterializeResult(
        metadata={
            "run_id": report.run_id,
            "checks_passed": MetadataValue.int(report.checks_passed),
            "checks_failed": MetadataValue.int(report.checks_failed),
            "reconciled_entities": MetadataValue.int(len(report.reconciliations)),
        }
    )


@asset(deps=[quality_check_asset], group_name="shoppulse_elt")
def warehouse_publish_asset(context: AssetExecutionContext) -> MaterializeResult:
    """Cluster-sort Gold tables and sync to MotherDuck if MOTHERDUCK_TOKEN is set."""
    result = publish_gold_warehouse()
    context.log.info(f"Warehouse publish complete: {result}")
    return MaterializeResult(
        metadata={
            "run_id": result.run_id,
            "target": result.target,
            "tables_published": result.tables_published,
            "total_rows": result.total_rows,
        }
    )
