"""Discord / Slack webhook failure alerting for pipeline runs."""

from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger("shoppulse.alerts")


def send_failure_alert(
    *,
    stage: str,
    error_message: str,
    webhook_url: str | None = None,
) -> bool:
    """Send a failure notification to Discord or Slack via webhook.

    Returns True if a notification was posted, False if no webhook URL is configured.
    """
    url = (webhook_url if webhook_url is not None else os.getenv("ALERT_WEBHOOK_URL", "")).strip()
    if not url:
        logger.info("No ALERT_WEBHOOK_URL configured; skipping alert for stage=%s", stage)
        return False

    message = f"[ShopPulse Pipeline FAILED] Stage: `{stage}`\nError: {error_message[:1500]}"
    # Discord expects {"content": ...}; Slack expects {"text": ...}
    payload = {"content": message} if "discord.com" in url.lower() else {"text": message}

    response = httpx.post(url, json=payload, timeout=10.0)
    response.raise_for_status()
    logger.info("Sent failure alert for stage=%s", stage)
    return True
