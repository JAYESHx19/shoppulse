"""CLI runner to materialize the full Dagster asset graph with failure alerting."""

from __future__ import annotations

import logging

from dagster import materialize

from pipeline.orchestration.alerts import send_failure_alert
from pipeline.orchestration.definitions import ALL_ASSETS

logger = logging.getLogger("shoppulse.orchestration")


def run_daily_pipeline() -> bool:
    """Materialize all ShopPulse Dagster assets in dependency order."""
    try:
        result = materialize(ALL_ASSETS)
        if not result.success:
            raise RuntimeError("Dagster materialization reported failure.")
        logger.info("Daily ShopPulse ELT pipeline succeeded.")
        return True
    except Exception as exc:
        logger.exception("Daily ShopPulse ELT pipeline failed: %s", exc)
        send_failure_alert(stage="dagster_daily_elt", error_message=str(exc))
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    run_daily_pipeline()
