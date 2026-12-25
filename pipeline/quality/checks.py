"""Phase 7: Data quality checks, source-bronze-gold reconciliation, and observability.

Evaluates declarative YAML checks against DuckDB, reconciles row counts across
OLTP -> Bronze -> Gold, and persists `_pipeline_run_log` and `_data_freshness`
tables for downstream BI monitoring.
"""

from __future__ import annotations

import argparse
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import yaml
from sqlalchemy import text

from pipeline.extract.bronze_extract import _build_source_engine

logger = logging.getLogger("shoppulse.quality")

DEFAULT_CHECKS_PATH = Path(__file__).with_name("checks.yml")


@dataclass
class CheckResult:
    """Outcome of a single data quality check."""

    name: str
    table: str
    passed: bool
    observed_value: Any
    details: str


@dataclass
class ReconciliationRow:
    """Row-count comparison across Source OLTP, Bronze, and Gold."""

    entity: str
    source_count: int
    bronze_count: int
    gold_count: int
    status: str


@dataclass
class QualityReport:
    """Aggregated quality and reconciliation report for a pipeline run."""

    run_id: str
    checked_at: datetime
    passed: bool
    checks_passed: int
    checks_failed: int
    reconciliations: list[ReconciliationRow]
    check_results: list[CheckResult]


def _evaluate_check(conn: duckdb.DuckDBPyConnection, check: dict[str, Any]) -> CheckResult:
    """Execute one declarative check against DuckDB."""
    name = check["name"]
    table = check["table"]
    check_type = check["type"]

    if check_type == "row_count_gt":
        val = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        passed = val > check["threshold"]
        return CheckResult(name, table, passed, val, f"expected > {check['threshold']}")

    if check_type == "missing_count_eq":
        col = check["column"]
        val = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {col} IS NULL").fetchone()[0]
        passed = val == check["threshold"]
        return CheckResult(name, table, passed, val, f"expected == {check['threshold']}")

    if check_type == "duplicate_count_eq":
        col = check["column"]
        val = conn.execute(
            f"SELECT COALESCE(SUM(cnt - 1), 0) FROM "
            f"(SELECT COUNT(*) AS cnt FROM {table} GROUP BY {col} HAVING COUNT(*) > 1)"
        ).fetchone()[0]
        passed = val == check["threshold"]
        return CheckResult(name, table, passed, val, f"expected == {check['threshold']}")

    if check_type == "accepted_values":
        col = check["column"]
        allowed = ", ".join(f"'{v}'" for v in check["values"])
        val = conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {col} NOT IN ({allowed}) OR {col} IS NULL"
        ).fetchone()[0]
        passed = val == 0
        return CheckResult(name, table, passed, val, f"allowed={check['values']}")

    if check_type == "custom_sql_zero_rows":
        val = conn.execute(check["sql"]).fetchone()[0]
        passed = val == 0
        return CheckResult(name, table, passed, val, "expected 0 failing rows")

    raise ValueError(f"Unsupported check type: {check_type}")


def reconcile_counts(
    *,
    database_url: str,
    conn: duckdb.DuckDBPyConnection,
) -> list[ReconciliationRow]:
    """Compare row counts across OLTP source, Bronze views, and Gold tables."""
    mappings = [
        ("users", "users", "bronze.brz_users", "gold.dim_customer", "exact_or_scd"),
        ("products", "products", "bronze.brz_products", "gold.dim_product", "exact"),
        ("orders", "orders", "bronze.brz_orders", "gold.fct_orders", "exact"),
        ("events", "events", "bronze.brz_events", "gold.fct_events", "deduped"),
    ]
    engine = _build_source_engine(database_url)
    rows: list[ReconciliationRow] = []
    try:
        with engine.connect() as sa_conn:
            for entity, src_tbl, brz_tbl, gld_tbl, mode in mappings:
                src_cnt = int(sa_conn.execute(text(f"SELECT COUNT(*) FROM {src_tbl}")).scalar_one())
                brz_cnt = int(conn.execute(f"SELECT COUNT(*) FROM {brz_tbl}").fetchone()[0])
                gld_cnt = int(conn.execute(f"SELECT COUNT(*) FROM {gld_tbl}").fetchone()[0])

                if mode == "exact":
                    ok = src_cnt == brz_cnt == gld_cnt
                elif mode == "deduped":
                    # Gold events may be <= Bronze because Silver deduplicates duplicate event_uuids
                    ok = (src_cnt == brz_cnt) and (0 < gld_cnt <= brz_cnt)
                else:
                    # SCD2 dim_customer has >= 1 row per user
                    ok = (src_cnt == brz_cnt) and (gld_cnt >= src_cnt)

                rows.append(
                    ReconciliationRow(
                        entity=entity,
                        source_count=src_cnt,
                        bronze_count=brz_cnt,
                        gold_count=gld_cnt,
                        status="match" if ok else "mismatch",
                    )
                )
    finally:
        engine.dispose()
    return rows


def _write_observability_tables(
    conn: duckdb.DuckDBPyConnection,
    *,
    report: QualityReport,
) -> None:
    """Persist `_pipeline_run_log`, `_reconciliation_log`, and `_data_freshness` in Gold."""
    conn.execute("CREATE SCHEMA IF NOT EXISTS gold")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gold._pipeline_run_log (
            run_id VARCHAR,
            checked_at TIMESTAMPTZ,
            status VARCHAR,
            checks_passed INTEGER,
            checks_failed INTEGER,
            reconciliation_mismatches INTEGER
        )
        """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gold._reconciliation_log (
            run_id VARCHAR,
            checked_at TIMESTAMPTZ,
            entity VARCHAR,
            source_count BIGINT,
            bronze_count BIGINT,
            gold_count BIGINT,
            status VARCHAR
        )
        """)
    mismatches = sum(1 for r in report.reconciliations if r.status != "match")
    conn.execute(
        "INSERT INTO gold._pipeline_run_log VALUES (?, ?, ?, ?, ?, ?)",
        [
            report.run_id,
            report.checked_at,
            "passed" if report.passed else "failed",
            report.checks_passed,
            report.checks_failed,
            mismatches,
        ],
    )
    for rec in report.reconciliations:
        conn.execute(
            "INSERT INTO gold._reconciliation_log VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                report.run_id,
                report.checked_at,
                rec.entity,
                rec.source_count,
                rec.bronze_count,
                rec.gold_count,
                rec.status,
            ],
        )

    conn.execute("""
        CREATE OR REPLACE TABLE gold._data_freshness AS
        SELECT 'gold.fct_orders' AS table_name,
               COUNT(*) AS row_count,
               MAX(updated_at) AS latest_record_at,
               CURRENT_TIMESTAMP AS checked_at
        FROM gold.fct_orders
        UNION ALL
        SELECT 'gold.fct_events' AS table_name,
               COUNT(*) AS row_count,
               MAX(created_at) AS latest_record_at,
               CURRENT_TIMESTAMP AS checked_at
        FROM gold.fct_events
        """)


def run_quality_checks(
    *,
    duckdb_path: str | None = None,
    database_url: str | None = None,
    checks_path: Path = DEFAULT_CHECKS_PATH,
    skip_reconciliation: bool = False,
) -> QualityReport:
    """Run all YAML quality checks + source/bronze/gold reconciliation and log results."""
    run_id = f"qual_{uuid.uuid4().hex[:12]}"
    checked_at = datetime.now(timezone.utc)
    db_path = duckdb_path or os.getenv("DUCKDB_PATH", "data/shoppulse.duckdb")
    db_url = database_url or os.getenv("DATABASE_URL", "sqlite:///./data/shoppulse_oltp.db")

    spec = yaml.safe_load(checks_path.read_text(encoding="utf-8"))
    conn = duckdb.connect(db_path)
    try:
        results = [_evaluate_check(conn, chk) for chk in spec.get("checks", [])]
        reconciliations = (
            [] if skip_reconciliation else reconcile_counts(database_url=db_url, conn=conn)
        )
        passed_cnt = sum(1 for r in results if r.passed)
        failed_cnt = len(results) - passed_cnt
        mismatches = sum(1 for r in reconciliations if r.status != "match")
        overall_passed = (failed_cnt == 0) and (mismatches == 0)

        report = QualityReport(
            run_id=run_id,
            checked_at=checked_at,
            passed=overall_passed,
            checks_passed=passed_cnt,
            checks_failed=failed_cnt,
            reconciliations=reconciliations,
            check_results=results,
        )
        _write_observability_tables(conn, report=report)
        logger.info(
            "Quality check run=%s passed=%s (%s/%s checks, %s mismatches)",
            run_id,
            overall_passed,
            passed_cnt,
            len(results),
            mismatches,
        )
        if not overall_passed:
            failed_names = [r.name for r in results if not r.passed]
            raise ValueError(
                f"Quality checks failed: failed={failed_names}, mismatches={mismatches}"
            )
        return report
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> QualityReport:
    """CLI entrypoint for data quality checks and reconciliation."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run ShopPulse quality & reconciliation checks")
    parser.add_argument("--duckdb-path", default=None)
    parser.add_argument("--skip-reconciliation", action="store_true")
    args = parser.parse_args(argv)
    return run_quality_checks(
        duckdb_path=args.duckdb_path,
        skip_reconciliation=args.skip_reconciliation,
    )


if __name__ == "__main__":
    main()
