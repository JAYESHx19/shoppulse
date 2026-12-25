"""Phase 0 verification tests: repository layout, config files, and secret hygiene."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_DIRS = [
    "app",
    "simulator",
    "pipeline/extract",
    "pipeline/orchestration",
    "pipeline/quality",
    "dbt/models/bronze",
    "dbt/models/silver",
    "dbt/models/gold",
    "dbt/tests",
    "dbt/macros",
    "dbt/seeds",
    "dbt/snapshots",
    "dashboard",
    "infra",
    ".github/workflows",
    "docs",
    "scripts",
]


def test_required_directories_exist() -> None:
    """Verify the ShopPulse repository skeleton is in place."""
    missing = [d for d in REQUIRED_DIRS if not (ROOT / d).is_dir()]
    assert not missing, f"Missing required directories: {missing}"


def test_env_example_has_expected_keys_and_no_secrets() -> None:
    """Ensure .env.example documents required variables without real credentials."""
    env_file = ROOT / ".env.example"
    assert env_file.is_file(), ".env.example is missing"

    content = env_file.read_text(encoding="utf-8")
    expected_keys = [
        "APP_ENV",
        "DATABASE_URL",
        "LAKE_BACKEND",
        "LOCAL_LAKE_PATH",
        "DUCKDB_PATH",
        "MOTHERDUCK_TOKEN",
        "ALERT_WEBHOOK_URL",
    ]
    for key in expected_keys:
        assert f"{key}=" in content, f"Expected {key}= in .env.example"

    # Guard against accidentally pasting real tokens
    assert "MOTHERDUCK_TOKEN=\n" in content or "MOTHERDUCK_TOKEN=\r\n" in content


def test_precommit_config_is_valid_yaml_with_ruff_and_black() -> None:
    """Verify .pre-commit-config.yaml parses cleanly and includes ruff + black."""
    precommit_file = ROOT / ".pre-commit-config.yaml"
    assert precommit_file.is_file(), ".pre-commit-config.yaml is missing"

    config = yaml.safe_load(precommit_file.read_text(encoding="utf-8"))
    hook_ids = [hook["id"] for repo in config.get("repos", []) for hook in repo.get("hooks", [])]
    assert "ruff" in hook_ids, "ruff hook missing from .pre-commit-config.yaml"
    assert "black" in hook_ids, "black hook missing from .pre-commit-config.yaml"


def test_makefile_and_ps1_exist() -> None:
    """Ensure both Makefile and Windows PowerShell helper script exist."""
    makefile = ROOT / "Makefile"
    ps1 = ROOT / "scripts" / "dev.ps1"
    assert makefile.is_file(), "Makefile is missing"
    assert ps1.is_file(), "scripts/dev.ps1 is missing"

    makefile_text = makefile.read_text(encoding="utf-8")
    for target in ["setup:", "lint:", "test:", "run:"]:
        assert target in makefile_text, f"Target {target} missing from Makefile"
