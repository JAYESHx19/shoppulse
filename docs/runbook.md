# ShopPulse Operations Runbook

## Daily Automated Run
- **Schedule:** `.github/workflows/scheduled_pipeline.yml` runs daily at `02:00 UTC` via `python -m pipeline.orchestration.run_daily`.
- **Alerting:** Failures post automatically to `ALERT_WEBHOOK_URL` (Discord or Slack).

## Manual Backfill / Recovery
1. **Re-run full Dagster pipeline locally:**
   ```powershell
   $env:DO_NOT_TRACK = "1"
   .\.venv\Scripts\python.exe -m pipeline.orchestration.run_daily
   ```
2. **Full-refresh dbt models (if schema or logic changed):**
   ```powershell
   .\.venv\Scripts\dbt.exe build --full-refresh --project-dir dbt --profiles-dir dbt
   ```
3. **Inspect Pipeline Health:**
   Open the **Pipeline Health** page in `streamlit run dashboard/app.py` to view `_data_freshness`, `_reconciliation_log`, and `_pipeline_run_log`.

## Common Troubleshooting
- **Quality gate fails with `mismatches > 0`:** Run `python -m pipeline.extract.bronze_extract` followed by `dbt build` to sync any late OLTP writes.
- **Render free tier cold start:** First request after 15 minutes idle takes ~30s while the web service wakes up.
