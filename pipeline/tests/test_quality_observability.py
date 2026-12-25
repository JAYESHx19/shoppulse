"""Phase 7 tests: declarative quality checks, reconciliation, and observability tables."""

from pathlib import Path

import duckdb
import pytest

from pipeline.quality.checks import run_quality_checks


def _seed_quality_duckdb(db_path: Path, *, inject_bad_rate: bool = False) -> None:
    """Create minimal Gold tables in DuckDB for quality check tests."""
    conn = duckdb.connect(str(db_path))
    conn.execute("CREATE SCHEMA gold")
    conn.execute(
        "CREATE TABLE gold.fct_orders (order_id INT, order_status VARCHAR, updated_at TIMESTAMPTZ)"
    )
    conn.execute(
        "INSERT INTO gold.fct_orders VALUES (1, 'paid', CURRENT_TIMESTAMP), "
        "(2, 'failed', CURRENT_TIMESTAMP)"
    )
    conn.execute("CREATE TABLE gold.fct_events (event_uuid VARCHAR, created_at TIMESTAMPTZ)")
    conn.execute(
        "INSERT INTO gold.fct_events VALUES ('e1', CURRENT_TIMESTAMP), ('e2', CURRENT_TIMESTAMP)"
    )
    conn.execute(
        "CREATE TABLE gold.fct_funnel_daily "
        "(conversion_rate_pct DOUBLE, cart_abandonment_pct DOUBLE)"
    )
    rate = 150.0 if inject_bad_rate else 12.5
    conn.execute(f"INSERT INTO gold.fct_funnel_daily VALUES ({rate}, 50.0)")
    conn.close()


def test_quality_checks_pass_and_write_observability_tables(tmp_path: Path) -> None:
    """Verify passing quality checks persist _pipeline_run_log and _data_freshness."""
    db_path = tmp_path / "qual.duckdb"
    _seed_quality_duckdb(db_path)

    report = run_quality_checks(duckdb_path=str(db_path), skip_reconciliation=True)
    assert report.passed is True
    assert report.checks_passed == 6
    assert report.checks_failed == 0

    conn = duckdb.connect(str(db_path))
    assert conn.execute("SELECT COUNT(*) FROM gold._pipeline_run_log").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM gold._data_freshness").fetchone()[0] == 2
    conn.close()


def test_quality_checks_fail_on_out_of_bounds_funnel_rate(tmp_path: Path) -> None:
    """Verify out-of-bounds conversion rate fails quality gate and logs failure."""
    db_path = tmp_path / "qual_fail.duckdb"
    _seed_quality_duckdb(db_path, inject_bad_rate=True)

    with pytest.raises(ValueError, match="Quality checks failed"):
        run_quality_checks(duckdb_path=str(db_path), skip_reconciliation=True)

    conn = duckdb.connect(str(db_path))
    status = conn.execute("SELECT status FROM gold._pipeline_run_log").fetchone()[0]
    assert status == "failed"
    conn.close()
