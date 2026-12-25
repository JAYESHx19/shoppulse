"""Incremental OLTP -> Bronze Parquet extraction pipeline using dlt.

Extracts all 10 ShopPulse operational tables incrementally via `updated_at`
cursors, enriches rows with `_ingested_at`, `_source_table`, and `ingest_date`,
writes Parquet files to local storage (or Cloudflare R2), and logs run metadata.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import uuid
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import dlt
from sqlalchemy import MetaData, Table, create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import normalize_database_url

logger = logging.getLogger("shoppulse.extract")

OLTP_TABLES = (
    "users",
    "categories",
    "products",
    "wishlists",
    "carts",
    "cart_items",
    "orders",
    "order_items",
    "payments",
    "events",
)


@dataclass
class ExtractRunMetadata:
    """Audit record for a single Bronze extraction run."""

    run_id: str
    started_at: str
    finished_at: str
    status: str
    lake_backend: str
    tables_extracted: int
    rows_extracted: int
    error_message: str | None = None


def _to_utc_datetime(value: Any) -> datetime | None:
    """Normalize SQLite naive/string or Postgres aware timestamps to UTC datetime."""
    if value is None:
        return None
    if isinstance(value, str):
        dt = datetime.fromisoformat(value)
    elif isinstance(value, datetime):
        dt = value
    else:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _build_source_engine(database_url: str) -> Engine:
    """Create SQLAlchemy engine for source OLTP database."""
    normalized = normalize_database_url(database_url)
    connect_args = {"check_same_thread": False} if normalized.startswith("sqlite:///") else {}
    return create_engine(normalized, connect_args=connect_args, pool_pre_ping=True)


@retry(
    retry=retry_if_exception_type(OperationalError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
def _fetch_incremental_rows(
    engine: Engine,
    table_name: str,
    last_updated_at: datetime | None,
) -> list[dict[str, Any]]:
    """Query rows modified strictly after `last_updated_at` with retry on transient errors."""
    metadata = MetaData()
    table = Table(table_name, metadata, autoload_with=engine)
    stmt = select(table).order_by(table.c.updated_at.asc(), table.c.id.asc())
    if last_updated_at is not None:
        # Compare using naive UTC for SQLite compatibility and aware UTC for Postgres
        cutoff = (
            last_updated_at.replace(tzinfo=None)
            if engine.dialect.name == "sqlite"
            else last_updated_at
        )
        stmt = stmt.where(table.c.updated_at > cutoff)

    with engine.connect() as conn:
        result = conn.execute(stmt)
        return [dict(row._mapping) for row in result]


def _make_table_resource(
    engine: Engine,
    table_name: str,
    ingested_at: datetime,
    row_counter: dict[str, int],
):
    """Create a dlt incremental resource for a single OLTP table."""
    ingest_date = ingested_at.strftime("%Y-%m-%d")
    ingested_at_iso = ingested_at.isoformat()

    @dlt.resource(
        name=table_name,
        write_disposition="append",
        schema_contract="evolve",
    )
    def _resource(
        updated_at: dlt.sources.incremental[datetime] = dlt.sources.incremental(
            "updated_at",
            initial_value=datetime(1970, 1, 1, tzinfo=timezone.utc),
        ),
    ) -> Iterator[dict[str, Any]]:
        last_val = _to_utc_datetime(updated_at.last_value)
        rows = _fetch_incremental_rows(engine, table_name, last_val)
        row_counter[table_name] = len(rows)
        for row in rows:
            row["created_at"] = _to_utc_datetime(row.get("created_at"))
            row["updated_at"] = _to_utc_datetime(row.get("updated_at"))
            if "occurred_at" in row:
                row["occurred_at"] = _to_utc_datetime(row.get("occurred_at"))
            row["_ingested_at"] = ingested_at_iso
            row["_source_table"] = table_name
            row["ingest_date"] = ingest_date
            yield row

    return _resource


def _resolve_destination(
    lake_backend: str,
    local_lake_path: str,
) -> tuple[Any, str]:
    """Build dlt filesystem destination for local Parquet or Cloudflare R2."""
    if lake_backend == "r2":
        bucket = os.environ["R2_BUCKET_NAME"]
        endpoint = os.environ["R2_ENDPOINT_URL"]
        access_key = os.environ["R2_ACCESS_KEY_ID"]
        secret_key = os.environ["R2_SECRET_ACCESS_KEY"]
        bucket_url = f"s3://{bucket}/bronze"
        dest = dlt.destinations.filesystem(
            bucket_url=bucket_url,
            credentials={
                "aws_access_key_id": access_key,
                "aws_secret_access_key": secret_key,
                "endpoint_url": endpoint,
            },
        )
        return dest, bucket_url

    lake_dir = Path(local_lake_path).resolve()
    lake_dir.mkdir(parents=True, exist_ok=True)
    bucket_url = lake_dir.as_uri()
    return dlt.destinations.filesystem(bucket_url=bucket_url), str(lake_dir)


def _record_run_metadata(meta_dir: Path, record: ExtractRunMetadata) -> Path:
    """Append extraction run metadata to a JSONL audit log in the Bronze metadata folder."""
    meta_dir.mkdir(parents=True, exist_ok=True)
    log_path = meta_dir / "extract_runs.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(record)) + "\n")
    return log_path


def run_bronze_extract(
    *,
    database_url: str | None = None,
    lake_backend: str | None = None,
    local_lake_path: str | None = None,
    pipelines_dir: str | None = None,
    tables: tuple[str, ...] = OLTP_TABLES,
) -> ExtractRunMetadata:
    """Run incremental extraction from OLTP DB to Bronze Parquet files."""
    run_id = f"extract_{uuid.uuid4().hex[:12]}"
    started_at = datetime.now(timezone.utc)
    db_url = database_url or os.getenv("DATABASE_URL", "sqlite:///./data/shoppulse_oltp.db")
    backend = lake_backend or os.getenv("LAKE_BACKEND", "local")
    lake_path = local_lake_path or os.getenv("LOCAL_LAKE_PATH", "./data/lake/bronze")

    engine = _build_source_engine(db_url)
    destination, target_desc = _resolve_destination(backend, lake_path)
    meta_dir = Path(lake_path) / "_metadata"
    row_counter: dict[str, int] = {t: 0 for t in tables}

    try:
        pipeline = dlt.pipeline(
            pipeline_name="shoppulse_bronze",
            destination=destination,
            dataset_name="bronze",
            pipelines_dir=pipelines_dir,
        )

        resources = [
            _make_table_resource(engine, table_name, started_at, row_counter)
            for table_name in tables
        ]

        # layout="{table_name}/ingest_date={YYYY}-{MM}-{DD}/{load_id}.{file_id}.{ext}"
        pipeline.run(
            resources,
            loader_file_format="parquet",
        )

        total_rows = sum(row_counter.values())
        finished_at = datetime.now(timezone.utc)
        record = ExtractRunMetadata(
            run_id=run_id,
            started_at=started_at.isoformat(),
            finished_at=finished_at.isoformat(),
            status="success",
            lake_backend=backend,
            tables_extracted=len(tables),
            rows_extracted=total_rows,
        )
        _record_run_metadata(meta_dir, record)
        logger.info(
            "Bronze extract run=%s status=success rows=%s target=%s",
            run_id,
            total_rows,
            target_desc,
        )
        return record
    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        record = ExtractRunMetadata(
            run_id=run_id,
            started_at=started_at.isoformat(),
            finished_at=finished_at.isoformat(),
            status="failed",
            lake_backend=backend,
            tables_extracted=len(tables),
            rows_extracted=sum(row_counter.values()),
            error_message=str(exc),
        )
        _record_run_metadata(meta_dir, record)
        logger.error("Bronze extract run=%s failed: %s", run_id, exc)
        raise
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> ExtractRunMetadata:
    """CLI entrypoint for Bronze extraction."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Extract OLTP tables to Bronze Parquet")
    parser.add_argument("--lake-backend", choices=["local", "r2"], default=None)
    parser.add_argument("--local-lake-path", default=None)
    args = parser.parse_args(argv)
    return run_bronze_extract(
        lake_backend=args.lake_backend,
        local_lake_path=args.local_lake_path,
    )


if __name__ == "__main__":
    main()
