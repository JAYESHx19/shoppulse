"""Warehouse query layer for the ShopPulse Streamlit BI dashboard.

Supports local DuckDB, MotherDuck, and Neon PostgreSQL (`gold` schema).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import duckdb
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.config import normalize_database_url

load_dotenv()


@dataclass
class ExecutiveKPIs:
    """Top-level e-commerce KPIs for the Executive summary page."""

    total_revenue_usd: float
    paid_orders: int
    avg_order_value_usd: float
    conversion_rate_pct: float
    cart_abandonment_pct: float
    active_customers: int


def get_warehouse_connection(
    *,
    duckdb_path: str | None = None,
    motherduck_token: str | None = None,
    database_url: str | None = None,
    warehouse_target: str | None = None,
) -> duckdb.DuckDBPyConnection | Engine:
    """Connect to local DuckDB, MotherDuck, or Neon PostgreSQL (`gold` schema)."""
    target = (
        (warehouse_target if warehouse_target is not None else os.getenv("WAREHOUSE_TARGET", ""))
        .strip()
        .lower()
    )
    token = (
        motherduck_token if motherduck_token is not None else os.getenv("MOTHERDUCK_TOKEN", "")
    ).strip()
    db_url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()

    if target == "neon" or (not target and not token and db_url.startswith("postgres")):
        return create_engine(normalize_database_url(db_url), pool_pre_ping=True)
    if token:
        return duckdb.connect(f"md:shoppulse?motherduck_token={token}")
    path = duckdb_path or os.getenv("DUCKDB_PATH", "data/shoppulse.duckdb")
    return duckdb.connect(path, read_only=True)


def _query_one(conn: duckdb.DuckDBPyConnection | Engine, sql: str) -> tuple[Any, ...]:
    """Execute a single-row SQL query against either DuckDB or SQLAlchemy."""
    if isinstance(conn, Engine):
        with conn.connect() as sa_conn:
            row = sa_conn.execute(text(sql)).fetchone()
            return tuple(row) if row is not None else ()
    return tuple(conn.execute(sql).fetchone())


def _query_df(conn: duckdb.DuckDBPyConnection | Engine, sql: str) -> pd.DataFrame:
    """Execute a SQL query and return a DataFrame from either DuckDB or SQLAlchemy."""
    if isinstance(conn, Engine):
        with conn.connect() as sa_conn:
            return pd.read_sql(text(sql), sa_conn)
    return conn.execute(sql).df()


def fetch_executive_kpis(conn: duckdb.DuckDBPyConnection | Engine) -> ExecutiveKPIs:
    """Compute top-level revenue, order, funnel, and customer KPIs from Gold tables."""
    order_row = _query_one(
        conn,
        """
        SELECT
            COALESCE(SUM(CASE WHEN order_status = 'paid' THEN total_usd ELSE 0 END), 0) AS rev,
            COUNT(CASE WHEN order_status = 'paid' THEN 1 END) AS paid_cnt,
            COALESCE(AVG(CASE WHEN order_status = 'paid' THEN total_usd END), 0) AS aov,
            COUNT(DISTINCT CASE WHEN order_status = 'paid' THEN user_id END) AS cust_cnt
        FROM gold.fct_orders
        """,
    )

    funnel_row = _query_one(
        conn,
        """
        SELECT
            COALESCE(
                ROUND(
                    CAST(
                        100.0 * SUM(sessions_payment_success)
                        / NULLIF(SUM(sessions_product_view), 0) AS NUMERIC
                    ),
                    2
                ),
                0
            ),
            COALESCE(
                ROUND(
                    CAST(
                        100.0 * (SUM(sessions_cart_add) - SUM(sessions_payment_success))
                        / NULLIF(SUM(sessions_cart_add), 0) AS NUMERIC
                    ),
                    2
                ),
                0
            )
        FROM gold.fct_funnel_daily
        """,
    )

    return ExecutiveKPIs(
        total_revenue_usd=round(float(order_row[0]), 2),
        paid_orders=int(order_row[1]),
        avg_order_value_usd=round(float(order_row[2]), 2),
        conversion_rate_pct=float(funnel_row[0]),
        cart_abandonment_pct=float(funnel_row[1]),
        active_customers=int(order_row[3]),
    )


def fetch_daily_revenue(conn: duckdb.DuckDBPyConnection | Engine) -> pd.DataFrame:
    """Return daily paid revenue and order counts."""
    return _query_df(
        conn,
        """
        SELECT
            order_date,
            COUNT(*) AS paid_orders,
            ROUND(CAST(SUM(total_usd) AS NUMERIC), 2) AS revenue_usd
        FROM gold.fct_orders
        WHERE order_status = 'paid'
        GROUP BY order_date
        ORDER BY order_date
        """,
    )


def fetch_daily_funnel(conn: duckdb.DuckDBPyConnection | Engine) -> pd.DataFrame:
    """Return daily conversion funnel metrics."""
    return _query_df(conn, "SELECT * FROM gold.fct_funnel_daily ORDER BY funnel_date")


def fetch_category_revenue(conn: duckdb.DuckDBPyConnection | Engine) -> pd.DataFrame:
    """Return revenue and AOV by product category."""
    return _query_df(
        conn, "SELECT * FROM gold.mart_category_revenue ORDER BY total_revenue_usd DESC"
    )


def fetch_top_wishlisted(conn: duckdb.DuckDBPyConnection | Engine) -> pd.DataFrame:
    """Return top wishlisted products with paid order conversion."""
    return _query_df(conn, "SELECT * FROM gold.mart_top_wishlisted ORDER BY wishlist_adds DESC")


def fetch_customer_cohorts(conn: duckdb.DuckDBPyConnection | Engine) -> pd.DataFrame:
    """Return monthly customer retention cohorts (30/60/90-day)."""
    return _query_df(conn, "SELECT * FROM gold.mart_customer_cohorts ORDER BY cohort_month")


def fetch_pipeline_health(conn: duckdb.DuckDBPyConnection | Engine) -> dict[str, pd.DataFrame]:
    """Return quality run logs, source-bronze-gold reconciliation, and freshness tables."""
    return {
        "run_logs": _query_df(
            conn, "SELECT * FROM gold._pipeline_run_log ORDER BY checked_at DESC LIMIT 20"
        ),
        "reconciliation": _query_df(
            conn, "SELECT * FROM gold._reconciliation_log ORDER BY checked_at DESC LIMIT 20"
        ),
        "freshness": _query_df(conn, "SELECT * FROM gold._data_freshness ORDER BY table_name"),
    }
