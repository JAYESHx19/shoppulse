# ShopPulse — End-to-End E-Commerce Data Platform

An end-to-end, **$0-cost**, zero-Docker e-commerce data platform:
**Operational App → Incremental ELT → Medallion Lakehouse → Star-Schema Warehouse → BI Dashboards**

## Live Deployments ($0 Cloud Stack)

- **BI Dashboard (Streamlit Community Cloud):** https://shoppulse-7v4rg6samvtcyv6fdmtghy.streamlit.app/
- **Storefront API Docs (Render):** https://shoppulse-3.onrender.com/docs
- **dbt Docs & Lineage (GitHub Pages):** https://jayeshx19.github.io/shoppulse/

---

## How It Works (Simple Overview)

ShopPulse is organized into 3 clean layers:

1. **Layer 1 — Storefront App & Traffic Simulator (OLTP)**
   - A **FastAPI** backend (`app/`) handles browsing products, wishlists, shopping carts, and mock checkouts, saving every transaction and clickstream event into **PostgreSQL (Neon)** (or local **SQLite**).
   - A **Faker** simulator (`simulator/`) generates realistic multi-day shopping sessions with funnel drop-offs, traffic bursts, and ~1.5% intentional dirty data (duplicates, null user IDs, late events) to test pipeline resilience.

2. **Layer 2 — Incremental ELT & Medallion Lakehouse**
   - **Extract (Bronze):** `dlt` (`pipeline/extract/`) pulls only newly created/updated rows using `updated_at` cursors and writes raw **Parquet** files partitioned by `ingest_date`.
   - **Transform (Silver → Gold):** `dbt-duckdb` (`dbt/`) cleans and deduplicates events, hashes customer emails (SHA-256 PII masking), tracks customer history with an **SCD Type 2** snapshot (`snap_customers`), and builds a **Gold star schema** (`dim_*`, `fct_*`, `mart_*`).
   - **Publish:** `pipeline/publish.py` syncs the finished Gold tables and observability logs into **Neon PostgreSQL's `gold` schema** (or local DuckDB / MotherDuck).

3. **Layer 3 — Orchestration, Quality & BI**
   - **Dagster** + **GitHub Actions** (`pipeline/orchestration/`) run the full pipeline daily at `02:00 UTC` with optional Discord/Slack failure alerts.
   - **Data Quality** (`pipeline/quality/`) runs **66 dbt tests**, **6 declarative YAML checks**, and **Source ↔ Bronze ↔ Gold row-count reconciliation**.
   - **Streamlit** (`dashboard/`) serves a 5-page BI dashboard (*Executive KPIs*, *Conversion Funnel*, *Product & Category Performance*, *Customer Cohorts & Retention*, *Pipeline Health*).

---

## Architecture

```mermaid
flowchart LR
    A["FastAPI Storefront<br/>+ Faker Simulator"] --> B[("Neon Postgres (public)<br/>or Local SQLite")]
    B -->|"dlt Incremental Extract"| C[("Bronze Parquet Lake")]
    C -->|"dbt-duckdb<br/>Silver + SCD2 + Gold"| D[("DuckDB / Neon (gold)")]
    D -->|"Quality & Reconciliation"| E["Dagster + GitHub Actions"]
    D --> F["Streamlit 5-Page<br/>BI Dashboard"]
```

Detailed docs: [Architecture](docs/architecture.md) · [Data Dictionary](docs/data_dictionary.md) · [Operations Runbook](docs/runbook.md)

---

## Setup in Under 10 Minutes (Local, Zero-Docker)

```powershell
# 1. Create and activate a Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies and copy environment template
pip install -e ".[dev]"
Copy-Item .env.example .env

# 3. Create OLTP tables and generate 14 days of simulated traffic
alembic upgrade head
python -m simulator.generate_events --users 50 --days 14 --rate 40 --seed 42

# 4. Run the full Dagster ELT pipeline (Extract -> dbt build -> Quality -> Publish)
$env:DO_NOT_TRACK = "1"
python -m pipeline.orchestration.run_daily

# 5. Launch the 5-page Streamlit BI Dashboard
streamlit run dashboard/app.py
```

Optional local API server (`http://127.0.0.1:8000/docs`):
```powershell
uvicorn app.main:app --reload
```

---

## $0 Cloud Cost Breakdown

| Layer | Local (Zero-Docker) | Cloud ($0 Free Tier) | Card Required? |
|---|---|---|---|
| Storefront API | FastAPI + Uvicorn | **Render** Free Web Service | No |
| Operational DB (`public`) | SQLite | **Neon PostgreSQL** Free Tier | No |
| Data Lake (Bronze) | Local Parquet (`./data/lake/bronze`) | Ephemeral / **Cloudflare R2** (10 GB/mo free) | R2 may ask for card at signup |
| Transform & Warehouse (`gold`) | dbt-duckdb (`./data/shoppulse.duckdb`) | **Neon `gold` schema** (or **MotherDuck**) | No |
| Orchestration & CI/CD | Dagster OSS | **GitHub Actions** (public repo) | No |
| BI Dashboard & Docs | Streamlit Local | **Streamlit Community Cloud** + **GitHub Pages** | No |

---

## Quality & Testing

- **25 `pytest` tests** covering FastAPI endpoints, Faker simulator, `dlt` incremental idempotency & retry, Dagster asset graph & webhook alerts, quality reconciliation, Streamlit queries, and CI/CD workflows.
- **66 dbt tests** (`unique`, `not_null`, `relationships`, `accepted_values`, funnel bounds) + **6 declarative YAML quality checks** + **Source ↔ Bronze ↔ Gold row-count reconciliation**.

---

## Lessons Learned & Future Work

- **Lessons Learned:**
  - Separating `occurred_at` (event time) from `created_at` (ingestion time) and deduplicating on `event_uuid` in Silver handles late-arriving and duplicate events cleanly while keeping Bronze immutable.
  - Using environment-driven backends (`DATABASE_URL`, `WAREHOUSE_TARGET`, `LAKE_BACKEND`) keeps local development fast and Docker-free while matching cloud deployments.
- **Future Work:**
  - **Streaming Ingestion:** Replace batch polling on `events` with Kafka / Redpanda for sub-minute clickstream latency.
  - **Open Table Formats:** Upgrade Parquet lake storage to **Apache Iceberg** or **Delta Lake** for ACID time-travel.
  - **Infrastructure as Code:** Provision Neon, Render, and Cloudflare R2 declaratively with **Terraform**.
