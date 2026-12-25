"""Phase 5: Publish Gold star-schema tables to DuckDB, Neon Postgres (`gold` schema), or MotherDuck.

Applies zone-map-friendly ordering (DuckDB's equivalent of clustering) on
fact tables and idempotently syncs all Gold + observability tables to Neon
or MotherDuck when configured, while recording a `_publish_log` audit table.
"""

from __future__ import annotations

import argparse
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import duckdb
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.config import normalize_database_url

load_dotenv()

logger = logging.getLogger("shoppulse.publish")

# Ordered by dimensions -> facts -> marts; values define sort keys for zone-map pruning
GOLD_TABLE_CLUSTER_KEYS: dict[str, str | None] = {
    "dim_category": "category_id",
    "dim_product": "product_id",
    "dim_customer": "user_id, valid_from",
    "dim_date": "date_day",
    "dim_payment_method": "payment_method",
    "fct_orders": "order_date, order_id",
    "fct_order_items": "order_date, product_id",
    "fct_events": "event_date, event_type",
    "fct_funnel_daily": "funnel_date",
    "mart_category_revenue": "total_revenue_usd DESC",
    "mart_top_wishlisted": "wishlist_adds DESC",
    "mart_customer_cohorts": "cohort_month",
}

OBSERVABILITY_TABLES: tuple[str, ...] = (
    "_pipeline_run_log",
    "_reconciliation_log",
    "_data_freshness",
    "_publish_log",
)


@dataclass
class PublishResult:
    """Summary of a warehouse publish run."""

    run_id: str
    target: str
    tables_published: int
    total_rows: int
    status: str


def _ensure_publish_log_table(conn: duckdb.DuckDBPyConnection) -> None:
    """Create the warehouse publish audit table if it does not exist."""
    conn.execute("CREATE SCHEMA IF NOT EXISTS gold")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gold._publish_log (
            run_id VARCHAR,
            published_at TIMESTAMPTZ,
            target VARCHAR,
            table_name VARCHAR,
            row_count BIGINT,
            status VARCHAR
        )
        """)


def _resolve_target(
    warehouse_target: str | None,
    motherduck_token: str | None,
) -> tuple[str, str]:
    """Determine target ('local', 'neon', or 'motherduck') and cleaned MotherDuck token."""
    token = (
        motherduck_token if motherduck_token is not None else os.getenv("MOTHERDUCK_TOKEN", "")
    ).strip()
    explicit = (
        (warehouse_target if warehouse_target is not None else os.getenv("WAREHOUSE_TARGET", ""))
        .strip()
        .lower()
    )
    if explicit in {"local", "neon", "motherduck"}:
        return explicit, token
    return ("motherduck" if token else "local"), token


def _publish_to_neon(
    conn: duckdb.DuckDBPyConnection,
    *,
    database_url: str,
    table_names: list[str],
) -> None:
    """Sync Gold and observability tables from DuckDB into Neon Postgres `gold` schema."""
    pg_url = normalize_database_url(database_url)
    pg_engine = create_engine(pg_url, pool_pre_ping=True)
    try:
        with pg_engine.begin() as pg_conn:
            if pg_engine.dialect.name == "postgresql":
                pg_conn.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
                target_schema: str | None = "gold"
            else:
                target_schema = None

            for tbl in table_names:
                exists = conn.execute(
                    "SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema = 'gold' AND table_name = ?",
                    [tbl],
                ).fetchone()[0]
                if not exists:
                    continue
                cluster_key = GOLD_TABLE_CLUSTER_KEYS.get(tbl)
                order_clause = f" ORDER BY {cluster_key}" if cluster_key else ""
                df = conn.execute(f"SELECT * FROM gold.{tbl}{order_clause}").df()
                df.to_sql(
                    tbl,
                    pg_conn,
                    schema=target_schema,
                    if_exists="replace",
                    index=False,
                    chunksize=500,
                    method="multi",
                )
    finally:
        pg_engine.dispose()


def publish_gold_warehouse(
    *,
    duckdb_path: str | None = None,
    warehouse_target: str | None = None,
    motherduck_token: str | None = None,
    motherduck_db: str = "shoppulse",
    database_url: str | None = None,
) -> PublishResult:
    """Validate, cluster-sort, and optionally sync Gold tables to Neon or MotherDuck."""
    run_id = f"pub_{uuid.uuid4().hex[:12]}"
    published_at = datetime.now(timezone.utc)
    db_path = duckdb_path or os.getenv("DUCKDB_PATH", "data/shoppulse.duckdb")
    target, token = _resolve_target(warehouse_target, motherduck_token)
    db_url = database_url or os.getenv("DATABASE_URL", "")

    conn = duckdb.connect(db_path)
    total_rows = 0
    tables_published = 0

    try:
        _ensure_publish_log_table(conn)

        if target == "motherduck":
            conn.execute(f"SET motherduck_token = '{token}'")
            conn.execute(f"ATTACH 'md:{motherduck_db}' AS md_wh")
            conn.execute("CREATE SCHEMA IF NOT EXISTS md_wh.gold")

        for table_name, cluster_key in GOLD_TABLE_CLUSTER_KEYS.items():
            order_clause = f" ORDER BY {cluster_key}" if cluster_key else ""
            row_count = conn.execute(f"SELECT COUNT(*) FROM gold.{table_name}").fetchone()[0]

            if target == "motherduck":
                conn.execute(
                    f"CREATE OR REPLACE TABLE md_wh.gold.{table_name} AS "
                    f"SELECT * FROM gold.{table_name}{order_clause}"
                )
            elif cluster_key:
                conn.execute(
                    f"CREATE OR REPLACE TABLE gold.{table_name} AS "
                    f"SELECT * FROM gold.{table_name}{order_clause}"
                )

            conn.execute(
                "INSERT INTO gold._publish_log VALUES (?, ?, ?, ?, ?, ?)",
                [run_id, published_at, target, table_name, row_count, "success"],
            )
            total_rows += int(row_count)
            tables_published += 1

        if target == "neon":
            if not db_url:
                raise ValueError("DATABASE_URL must be set when WAREHOUSE_TARGET=neon")
            all_sync_tables = list(GOLD_TABLE_CLUSTER_KEYS.keys()) + list(OBSERVABILITY_TABLES)
            _publish_to_neon(conn, database_url=db_url, table_names=all_sync_tables)

        logger.info(
            "Warehouse publish run=%s target=%s tables=%s rows=%s",
            run_id,
            target,
            tables_published,
            total_rows,
        )
        return PublishResult(
            run_id=run_id,
            target=target,
            tables_published=tables_published,
            total_rows=total_rows,
            status="success",
        )
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> PublishResult:
    """CLI entrypoint for publishing Gold tables to DuckDB / Neon / MotherDuck."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Publish Gold warehouse tables")
    parser.add_argument("--duckdb-path", default=None)
    parser.add_argument("--target", choices=["local", "neon", "motherduck"], default=None)
    parser.add_argument("--motherduck-db", default="shoppulse")
    args = parser.parse_args(argv)
    return publish_gold_warehouse(
        duckdb_path=args.duckdb_path,
        warehouse_target=args.target,
        motherduck_db=args.motherduck_db,
    )


if __name__ == "__main__":
    main()
