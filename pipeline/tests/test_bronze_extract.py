"""Phase 3 tests: incremental dlt Bronze extraction, idempotency, retry, and metadata."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pyarrow.parquet as pq
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.database import Base, build_engine
from app.models import Event
from pipeline.extract.bronze_extract import OLTP_TABLES, _fetch_incremental_rows, run_bronze_extract
from simulator.generate_events import run_simulation


def test_bronze_extract_incremental_and_idempotent(tmp_path: Path, monkeypatch) -> None:
    """Verify initial full extract, Parquet metadata columns, idempotency, and incremental delta."""
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("RUNTIME__DLTHUB_TELEMETRY", "false")
    db_file = tmp_path / "oltp.db"
    db_url = f"sqlite:///{db_file}"
    engine = build_engine(db_url)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    with SessionCls() as db:
        run_simulation(db, users=10, days=3, rate=10, dirty_rate=0.02, seed=11)

    lake_dir = tmp_path / "lake" / "bronze"
    dlt_state_dir = tmp_path / "dlt_state"

    # 1. Initial load: should extract all 10 tables
    run1 = run_bronze_extract(
        database_url=db_url,
        lake_backend="local",
        local_lake_path=str(lake_dir),
        pipelines_dir=str(dlt_state_dir),
    )
    assert run1.status == "success"
    assert run1.tables_extracted == len(OLTP_TABLES)
    assert run1.rows_extracted > 0

    # Verify Parquet files exist and contain Bronze audit columns
    events_parquets = list((lake_dir / "bronze" / "events").rglob("*.parquet"))
    assert events_parquets, "Expected Parquet files for events table"
    table = pq.read_table(events_parquets[0])
    for col in ("_ingested_at", "_source_table", "ingest_date"):
        assert col in table.column_names, f"Missing Bronze column {col}"

    # 2. Idempotent re-run with no new rows -> 0 rows extracted
    run2 = run_bronze_extract(
        database_url=db_url,
        lake_backend="local",
        local_lake_path=str(lake_dir),
        pipelines_dir=str(dlt_state_dir),
    )
    assert run2.status == "success"
    assert run2.rows_extracted == 0

    # 3. Insert 1 new event with a future updated_at -> extracts exactly 1 row
    future_ts = datetime.now(timezone.utc) + timedelta(minutes=5)
    with SessionCls() as db:
        db.add(
            Event(
                event_uuid="evt-incremental-test-1",
                user_id=1,
                session_id="sess-inc",
                event_type="product_view",
                product_id=1,
                occurred_at=future_ts,
                created_at=future_ts,
                updated_at=future_ts,
            )
        )
        db.commit()

    run3 = run_bronze_extract(
        database_url=db_url,
        lake_backend="local",
        local_lake_path=str(lake_dir),
        pipelines_dir=str(dlt_state_dir),
    )
    assert run3.status == "success"
    assert run3.rows_extracted == 1

    # Verify run metadata audit log has 3 records
    meta_log = lake_dir / "_metadata" / "extract_runs.jsonl"
    assert meta_log.is_file()
    assert len(meta_log.read_text(encoding="utf-8").strip().splitlines()) == 3
    engine.dispose()


def test_fetch_retries_on_transient_operational_error(tmp_path: Path) -> None:
    """Verify tenacity retries transient OperationalError before succeeding."""
    db_file = tmp_path / "retry.db"
    engine = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)

    attempts = {"count": 0}
    real_connect = engine.connect

    def flaky_connect():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OperationalError("SELECT 1", {}, Exception("transient lock"))
        return real_connect()

    with patch.object(engine, "connect", side_effect=flaky_connect):
        rows = _fetch_incremental_rows(engine, "users", None)

    assert attempts["count"] >= 2
    assert rows == []
    engine.dispose()
