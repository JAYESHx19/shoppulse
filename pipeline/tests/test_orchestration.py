"""Phase 6 tests: Dagster asset graph, daily schedule, and webhook alerting."""

from unittest.mock import MagicMock, patch

import pytest


def test_dagster_definitions_load_cleanly() -> None:
    """Verify Dagster Definitions, asset dependencies, and daily schedule resolve."""
    from pipeline.orchestration.definitions import defs

    job_def = defs.resolve_job_def("shoppulse_daily_elt")
    assert job_def is not None
    node_names = {node.name for node in job_def.nodes}
    assert {
        "bronze_extract_asset",
        "dbt_build_asset",
        "quality_check_asset",
        "warehouse_publish_asset",
    }.issubset(node_names)


def test_send_failure_alert_discord_and_slack() -> None:
    """Verify webhook payload format for Discord vs Slack and no-op when unset."""
    from pipeline.orchestration.alerts import send_failure_alert

    assert send_failure_alert(stage="test", error_message="boom", webhook_url="") is False

    mock_resp = MagicMock()
    with patch("pipeline.orchestration.alerts.httpx.post", return_value=mock_resp) as mock_post:
        sent = send_failure_alert(
            stage="dbt_build",
            error_message="test failure",
            webhook_url="https://discord.com/api/webhooks/123/abc",
        )
        assert sent is True
        assert "content" in mock_post.call_args.kwargs["json"]

    with patch("pipeline.orchestration.alerts.httpx.post", return_value=mock_resp) as mock_post:
        sent = send_failure_alert(
            stage="dbt_build",
            error_message="test failure",
            webhook_url="https://hooks.slack.com/services/T00/B00/XXX",
        )
        assert sent is True
        assert "text" in mock_post.call_args.kwargs["json"]


def test_run_daily_pipeline_triggers_alert_on_failure() -> None:
    """Verify run_daily_pipeline sends webhook alert when materialization fails."""
    from pipeline.orchestration.run_daily import run_daily_pipeline

    with (
        patch("pipeline.orchestration.run_daily.materialize", side_effect=RuntimeError("boom")),
        patch("pipeline.orchestration.run_daily.send_failure_alert") as mock_alert,
    ):
        with pytest.raises(RuntimeError, match="boom"):
            run_daily_pipeline()
        mock_alert.assert_called_once()
