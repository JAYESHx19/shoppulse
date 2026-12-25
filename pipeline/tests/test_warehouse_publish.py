"""Phase 5 tests: Gold warehouse publish, clustering, and audit logging."""

from pathlib import Path

import duckdb

from pipeline.publish import GOLD_TABLE_CLUSTER_KEYS, publish_gold_warehouse


def _create_mock_gold_db(db_path: Path) -> None:
    """Populate a minimal DuckDB file with all Gold tables for unit testing."""
    conn = duckdb.connect(str(db_path))
    conn.execute("CREATE SCHEMA gold")
    conn.execute("CREATE TABLE gold.dim_category (category_id INT, category_name VARCHAR)")
    conn.execute("INSERT INTO gold.dim_category VALUES (1, 'Electronics')")
    conn.execute(
        "CREATE TABLE gold.dim_product (product_id INT, category_id INT, product_name VARCHAR)"
    )
    conn.execute("INSERT INTO gold.dim_product VALUES (10, 1, 'Headphones')")
    conn.execute("CREATE TABLE gold.dim_customer (user_id INT, valid_from TIMESTAMPTZ)")
    conn.execute("INSERT INTO gold.dim_customer VALUES (1, TIMESTAMPTZ '2026-01-01 00:00:00+00')")
    conn.execute("CREATE TABLE gold.dim_date (date_day DATE)")
    conn.execute("INSERT INTO gold.dim_date VALUES (DATE '2026-01-01')")
    conn.execute("CREATE TABLE gold.dim_payment_method (payment_method VARCHAR)")
    conn.execute("INSERT INTO gold.dim_payment_method VALUES ('card')")
    conn.execute("CREATE TABLE gold.fct_orders (order_id INT, order_date DATE)")
    conn.execute(
        "INSERT INTO gold.fct_orders VALUES (2, DATE '2026-01-02'), (1, DATE '2026-01-01')"
    )
    conn.execute(
        "CREATE TABLE gold.fct_order_items (order_item_id INT, order_date DATE, product_id INT)"
    )
    conn.execute("INSERT INTO gold.fct_order_items VALUES (1, DATE '2026-01-01', 10)")
    conn.execute(
        "CREATE TABLE gold.fct_events (event_uuid VARCHAR, event_date DATE, event_type VARCHAR)"
    )
    conn.execute("INSERT INTO gold.fct_events VALUES ('u1', DATE '2026-01-01', 'product_view')")
    conn.execute("CREATE TABLE gold.fct_funnel_daily (funnel_date DATE, sessions_total INT)")
    conn.execute("INSERT INTO gold.fct_funnel_daily VALUES (DATE '2026-01-01', 5)")
    conn.execute(
        "CREATE TABLE gold.mart_category_revenue (category_id INT, total_revenue_usd DOUBLE)"
    )
    conn.execute("INSERT INTO gold.mart_category_revenue VALUES (1, 100.0)")
    conn.execute("CREATE TABLE gold.mart_top_wishlisted (product_id INT, wishlist_adds INT)")
    conn.execute("INSERT INTO gold.mart_top_wishlisted VALUES (10, 3)")
    conn.execute("CREATE TABLE gold.mart_customer_cohorts (cohort_month DATE, cohort_users INT)")
    conn.execute("INSERT INTO gold.mart_customer_cohorts VALUES (DATE '2026-01-01', 1)")
    conn.close()


def test_publish_gold_warehouse_local_clusters_and_logs(tmp_path: Path) -> None:
    """Verify local publish sorts by cluster keys and writes _publish_log."""
    db_path = tmp_path / "wh.duckdb"
    _create_mock_gold_db(db_path)

    result = publish_gold_warehouse(duckdb_path=str(db_path), motherduck_token="")
    assert result.status == "success"
    assert result.target == "local"
    assert result.tables_published == len(GOLD_TABLE_CLUSTER_KEYS)
    assert result.total_rows == 13

    conn = duckdb.connect(str(db_path))
    ordered_dates = [r[0] for r in conn.execute("SELECT order_id FROM gold.fct_orders").fetchall()]
    assert ordered_dates == [1, 2]

    log_count = conn.execute("SELECT COUNT(*) FROM gold._publish_log").fetchone()[0]
    assert log_count == len(GOLD_TABLE_CLUSTER_KEYS)
    conn.close()


def test_publish_gold_warehouse_neon_syncs_via_sqlalchemy(tmp_path: Path) -> None:
    """Verify neon target syncs Gold tables to a SQLAlchemy database."""
    db_path = tmp_path / "wh.duckdb"
    _create_mock_gold_db(db_path)
    target_db = tmp_path / "neon_mock.db"

    result = publish_gold_warehouse(
        duckdb_path=str(db_path),
        warehouse_target="neon",
        database_url=f"sqlite:///{target_db}",
    )
    assert result.status == "success"
    assert result.target == "neon"
    assert result.tables_published == len(GOLD_TABLE_CLUSTER_KEYS)
