"""Phase 8 tests: verify Streamlit dashboard query layer against Gold DuckDB tables."""

from pathlib import Path

import duckdb

from dashboard.data import (
    fetch_category_revenue,
    fetch_customer_cohorts,
    fetch_daily_funnel,
    fetch_daily_revenue,
    fetch_executive_kpis,
    fetch_pipeline_health,
    fetch_top_wishlisted,
)


def _create_bi_test_db(db_path: Path) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(str(db_path))
    conn.execute("CREATE SCHEMA gold")
    conn.execute(
        "CREATE TABLE gold.fct_orders "
        "(order_id INT, user_id INT, order_date DATE, order_status VARCHAR, total_usd DOUBLE)"
    )
    conn.execute(
        "INSERT INTO gold.fct_orders VALUES "
        "(1, 1, DATE '2026-12-10', 'paid', 100.0), "
        "(2, 2, DATE '2026-12-11', 'paid', 50.0), "
        "(3, 3, DATE '2026-12-11', 'failed', 25.0)"
    )
    conn.execute(
        "CREATE TABLE gold.fct_funnel_daily "
        "(funnel_date DATE, sessions_product_view INT, sessions_wishlist_add INT, "
        "sessions_cart_add INT, sessions_checkout_start INT, sessions_payment_success INT, "
        "conversion_rate_pct DOUBLE, cart_abandonment_pct DOUBLE)"
    )
    conn.execute(
        "INSERT INTO gold.fct_funnel_daily VALUES "
        "(DATE '2026-12-10', 10, 3, 4, 2, 2, 20.0, 50.0)"
    )
    conn.execute(
        "CREATE TABLE gold.mart_category_revenue "
        "(category_id INT, category_name VARCHAR, total_revenue_usd DOUBLE)"
    )
    conn.execute("INSERT INTO gold.mart_category_revenue VALUES (1, 'Electronics', 150.0)")
    conn.execute(
        "CREATE TABLE gold.mart_top_wishlisted "
        "(product_id INT, product_name VARCHAR, wishlist_adds INT)"
    )
    conn.execute("INSERT INTO gold.mart_top_wishlisted VALUES (1, 'Headphones', 5)")
    conn.execute(
        "CREATE TABLE gold.mart_customer_cohorts "
        "(cohort_month DATE, cohort_users INT, retention_30d_pct DOUBLE, "
        "retention_60d_pct DOUBLE, retention_90d_pct DOUBLE)"
    )
    conn.execute(
        "INSERT INTO gold.mart_customer_cohorts VALUES (DATE '2026-12-01', 20, 25.0, 0.0, 0.0)"
    )
    conn.execute(
        "CREATE TABLE gold._pipeline_run_log "
        "(run_id VARCHAR, checked_at TIMESTAMPTZ, status VARCHAR)"
    )
    conn.execute("INSERT INTO gold._pipeline_run_log VALUES ('q1', CURRENT_TIMESTAMP, 'passed')")
    conn.execute(
        "CREATE TABLE gold._reconciliation_log "
        "(run_id VARCHAR, checked_at TIMESTAMPTZ, entity VARCHAR, status VARCHAR)"
    )
    conn.execute(
        "INSERT INTO gold._reconciliation_log VALUES ('q1', CURRENT_TIMESTAMP, 'orders', 'match')"
    )
    conn.execute("CREATE TABLE gold._data_freshness (table_name VARCHAR, row_count BIGINT)")
    conn.execute("INSERT INTO gold._data_freshness VALUES ('gold.fct_orders', 3)")
    return conn


def test_dashboard_queries_return_expected_metrics(tmp_path: Path) -> None:
    """Verify all 5 BI page query functions return valid KPIs and DataFrames."""
    conn = _create_bi_test_db(tmp_path / "bi.duckdb")
    try:
        kpis = fetch_executive_kpis(conn)
        assert kpis.total_revenue_usd == 150.0
        assert kpis.paid_orders == 2
        assert kpis.avg_order_value_usd == 75.0
        assert kpis.conversion_rate_pct == 20.0
        assert kpis.cart_abandonment_pct == 50.0

        assert len(fetch_daily_revenue(conn)) == 2
        assert len(fetch_daily_funnel(conn)) == 1
        assert len(fetch_category_revenue(conn)) == 1
        assert len(fetch_top_wishlisted(conn)) == 1
        assert len(fetch_customer_cohorts(conn)) == 1

        health = fetch_pipeline_health(conn)
        assert len(health["run_logs"]) == 1
        assert len(health["reconciliation"]) == 1
        assert len(health["freshness"]) == 1
    finally:
        conn.close()
