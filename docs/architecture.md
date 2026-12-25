# ShopPulse Architecture

ShopPulse implements a 3-layer, **$0-cost** modern data platform without Docker:

```mermaid
flowchart LR
    subgraph L1["Layer 1: Operational App & Simulator"]
        API["FastAPI Storefront API<br/>(app/main.py)"]
        SIM["Faker Event Simulator<br/>(simulator/generate_events.py)"]
        OLTP[("SQLite (Local) /<br/>Neon PostgreSQL (Cloud)")]
        API --> OLTP
        SIM --> OLTP
    end

    subgraph L2["Layer 2: Incremental ELT & Medallion Lakehouse"]
        DLT["dlt Incremental Extract<br/>(updated_at cursors + retry)"]
        BRZ[("Bronze Parquet Lake<br/>Local / Cloudflare R2")]
        DBT["dbt-duckdb<br/>Silver (dedupe, PII hash, incremental)<br/>SCD2 Snapshot (snap_customers)<br/>Gold Star Schema & Marts"]
        QUAL["Quality & Reconciliation<br/>(YAML checks + Source/Bronze/Gold)"]
        WH[("DuckDB (Local) /<br/>MotherDuck (Cloud)")]
        DLT --> BRZ --> DBT --> QUAL --> WH
    end

    subgraph L3["Layer 3: Orchestration & BI"]
        DAG["Dagster OSS Asset Graph<br/>+ GitHub Actions Daily Cron"]
        ALERT["Discord / Slack<br/>Webhook Alerts"]
        BI["Streamlit 5-Page<br/>BI Dashboard"]
        DAG --> ALERT
        WH --> BI
    end
```

## Key Design Decisions

1. **Zero-Docker Local Parity:** Local runs use SQLite + local Parquet + DuckDB, while cloud runs swap in Neon Postgres + Cloudflare R2 + MotherDuck solely via `.env` / GitHub Secrets.
2. **Incremental Extraction (`updated_at`):** `dlt` tracks watermarks per table so re-runs extract only changed rows (idempotent, 0-row no-op when unchanged).
3. **Medallion + SCD Type 2:**
   - **Bronze:** Immutable raw Parquet partitioned by `ingest_date` with `_ingested_at` and `_source_table`.
   - **Silver:** Deduplicated (`event_uuid`), PII-masked (`sha256(email)`), USD-standardized, with incremental models (`slv_events`, `slv_orders`).
   - **Gold:** Star schema (`fct_*`, `dim_*`, `mart_*`) including `dim_customer` backed by `snap_customers` SCD2 history.
4. **Defense-in-Depth Quality:** 66 dbt schema/relationship/singular tests + 6 declarative YAML checks + Source↔Bronze↔Gold row-count reconciliation.
