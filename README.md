# ShopPulse — End-to-End E-Commerce Data Platform

**Operational App → Incremental ELT → Medallion Lakehouse → Star-Schema Warehouse → BI Dashboards**

ShopPulse is a production-style, **$0-cost**, zero-Docker data engineering platform that captures e-commerce storefront activity, extracts incremental changes into a Parquet Bronze lake, transforms data through Bronze → Silver → Gold with **dbt** (including SCD Type 2 snapshots), enforces 72+ automated quality & reconciliation checks, orchestrates daily runs with **Dagster** + **GitHub Actions**, and serves a 5-page **Streamlit** BI dashboard.

## Live Deployments ($0 Cloud Stack)

- **BI Dashboard (Streamlit Community Cloud):** https://shoppulse-7v4rg6samvtcyv6fdmtghy.streamlit.app/
- **Storefront API Docs (Render):** https://shoppulse-3.onrender.com/docs
- **dbt Docs & Lineage (GitHub Pages):** https://jayeshx19.github.io/shoppulse/

---

## Architecture

```mermaid
flowchart LR
    A["FastAPI Storefront API<br/>+ Faker Simulator"] --> B[("SQLite (Local) /<br/>Neon Postgres (Cloud)")]
    B -->|"dlt Incremental Extract<br/>(updated_at cursors)"| C[("Bronze Parquet Lake<br/>Local / Cloudflare R2")]
    C -->|"dbt-duckdb<br/>Silver + SCD2 + Gold Star Schema"| D[("DuckDB (Local) /<br/>MotherDuck (Cloud)")]
    D -->|"Quality Checks &<br/>Reconciliation"| E["Dagster + GitHub Actions<br/>(Discord/Slack Alerts)"]
    D --> F["Streamlit 5-Page<br/>BI Dashboard"]
```

Detailed docs: [Architecture](docs/architecture.md) · [Data Dictionary](docs/data_dictionary.md) · [Operations Runbook](docs/runbook.md)

---

## Setup in Under 10 Minutes (Local, Zero-Docker)

```powershell
# 1. Clone & create virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies & create .env
pip install -e ".[dev]"
Copy-Item .env.example .env

# 3. Migrate OLTP schema & generate 14 days of simulated e-commerce traffic
alembic upgrade head
python -m simulator.generate_events --users 50 --days 14 --rate 40 --seed 42

# 4. Run the full Dagster ELT pipeline (Extract -> dbt build -> Quality -> Publish)
$env:DO_NOT_TRACK = "1"
python -m pipeline.orchestration.run_daily

# 5. Launch the 5-page Streamlit BI Dashboard
streamlit run dashboard/app.py
```

Optional API server (`http://127.0.0.1:8000/docs`):
```powershell
uvicorn app.main:app --reload
```

---

## $0 Cloud Cost Breakdown

| Layer | Local (Zero-Docker) | Cloud ($0 Free Tier) | Card Required? |
|---|---|---|---|
| Storefront API | FastAPI + Uvicorn | **Render** Free Web Service | No |
| Operational DB | SQLite | **Neon PostgreSQL** Free Tier | No |
| Data Lake (Bronze) | Local Parquet (`./data/lake/bronze`) | **Cloudflare R2** (10 GB/mo free) | R2 may ask for card at signup ($0 within free tier) |
| Transform & Warehouse | dbt-duckdb (`./data/shoppulse.duckdb`) | **MotherDuck** Free Tier | No |
| Orchestration & CI/CD | Dagster OSS | **GitHub Actions** (public repo) | No |
| BI Dashboard & Docs | Streamlit Local | **Streamlit Community Cloud** + **GitHub Pages** | No |

---

## Quality & Testing

- **23+ automated `pytest` tests** covering FastAPI endpoints, Faker funnel/dirty-data simulation, `dlt` incremental idempotency & retry, Dagster asset graph & webhook alerts, quality reconciliation, Streamlit queries, and CI/CD workflows.
- **66 dbt tests** (`unique`, `not_null`, `relationships`, `accepted_values`, plus custom funnel bounds test) + **6 declarative YAML quality checks** + **Source ↔ Bronze ↔ Gold row-count reconciliation**.

---

## Lessons Learned & Future Work

- **Lessons Learned:**
  - Separating `occurred_at` (event time) from `created_at` (ingestion time) and deduplicating on `event_uuid` in Silver cleanly handles late-arriving and duplicate events without losing auditability in Bronze.
  - Designing with environment-driven backends (`DATABASE_URL`, `LAKE_BACKEND`, `MOTHERDUCK_TOKEN`) gives 100% local parity without Docker overhead.
- **Future Work:**
  - **Streaming Ingestion:** Replace batch `dlt` polling on `events` with Kafka / Redpanda for sub-minute clickstream latency.
  - **Open Table Formats:** Upgrade Bronze/Silver Parquet files to **Apache Iceberg** or **Delta Lake** for ACID time-travel and compaction.
  - **Infrastructure as Code:** Provision Neon, Cloudflare R2, and Render resources declaratively with **Terraform**.

---

## Portfolio Write-Up (Resume Bullets & LinkedIn)

### Resume Bullets
- Built **ShopPulse**, an end-to-end e-commerce data platform (FastAPI/Postgres → Parquet Bronze lake → dbt Silver/Gold star schema → Streamlit BI) processing 3,800+ incremental OLTP records and 2,500+ simulated funnel events on a **$0 cloud stack**.
- Designed a medallion lakehouse with `dlt` incremental `updated_at` cursors, `dbt-duckdb` incremental models, PII email hashing, and **SCD Type 2** customer history (`snap_customers`), validated by **72 automated data quality & reconciliation checks**.
- Orchestrated daily ELT runs with **Dagster** and **GitHub Actions** (CI smoke builds, dbt docs on GitHub Pages, and Discord/Slack failure alerting).

### LinkedIn Post Draft
> Just wrapped up **ShopPulse** — an end-to-end, $0-cost e-commerce data engineering platform built from scratch:
> - Operational FastAPI storefront + Faker traffic simulator (with realistic funnel drop-offs and intentional dirty data)
> - Incremental `dlt` extraction into partitioned Bronze Parquet
> - `dbt-duckdb` Silver & Gold star schema (SCD Type 2 customer dimension, conversion funnel, 30/60/90-day retention cohorts)
> - 72+ dbt & YAML data-quality/reconciliation checks orchestrated via Dagster + GitHub Actions
> - 5-page Streamlit BI dashboard tracking revenue, funnel conversion, and pipeline health!
