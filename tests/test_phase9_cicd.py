"""Phase 9 tests: validate GitHub Actions CI/CD workflows and Render blueprint."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load_workflow(name: str) -> dict:
    path = ROOT / ".github" / "workflows" / name
    assert path.is_file(), f"Missing workflow: {path}"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    # PyYAML parses unquoted `on:` key as boolean True
    assert True in data or "on" in data, f"Workflow {name} missing trigger block"
    return data


def test_ci_workflow_runs_lint_pytest_and_dbt_build() -> None:
    """Verify ci.yml runs ruff, black, pytest, and dbt build."""
    ci = _load_workflow("ci.yml")
    steps = ci["jobs"]["lint-test-dbt"]["steps"]
    run_scripts = "\n".join(s.get("run", "") for s in steps)
    assert "ruff check ." in run_scripts
    assert "black --check ." in run_scripts
    assert "pytest" in run_scripts
    assert "dbt build" in run_scripts


def test_deploy_workflow_publishes_dbt_docs_and_render() -> None:
    """Verify deploy.yml includes Render deploy hook and GitHub Pages dbt docs."""
    deploy = _load_workflow("deploy.yml")
    jobs = deploy["jobs"]
    assert "deploy-render-app" in jobs
    assert "publish-dbt-docs" in jobs

    docs_steps = jobs["publish-dbt-docs"]["steps"]
    uses_list = [s.get("uses", "") for s in docs_steps]
    assert any("actions/upload-pages-artifact" in u for u in uses_list)
    assert any("actions/deploy-pages" in u for u in uses_list)


def test_scheduled_pipeline_workflow_and_render_yaml() -> None:
    """Verify scheduled_pipeline.yml and infra/render.yaml parse cleanly."""
    sched = _load_workflow("scheduled_pipeline.yml")
    assert "run-elt" in sched["jobs"]

    render_file = ROOT / "infra" / "render.yaml"
    render_cfg = yaml.safe_load(render_file.read_text(encoding="utf-8"))
    assert render_cfg["services"][0]["plan"] == "free"
