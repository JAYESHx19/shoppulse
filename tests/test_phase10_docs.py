"""Phase 10 tests: verify portfolio documentation and runbook files exist and are complete."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_docs_and_readme_exist_with_required_sections() -> None:
    """Verify README.md and docs/{architecture,data_dictionary,runbook}.md are populated."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for section in ["```mermaid", "$0 Cloud Cost Breakdown", "Lessons Learned", "Live Deployments"]:
        assert section in readme, f"Missing '{section}' in README.md"

    for doc_name in ("architecture.md", "data_dictionary.md", "runbook.md"):
        doc_path = ROOT / "docs" / doc_name
        assert doc_path.is_file(), f"Missing docs/{doc_name}"
        assert len(doc_path.read_text(encoding="utf-8").strip()) > 100
