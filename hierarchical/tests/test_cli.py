import shutil
from pathlib import Path

from typer.testing import CliRunner

from due_diligence.cli import app, parse_repository
from due_diligence.contracts import (
    CodeReport,
    Report,
    RiskReport,
    RunTrace,
)


def test_repository_argument_is_exact_slug() -> None:
    assert parse_repository("octo/repo").slug == "octo/repo"
    for invalid in ("octo", "octo/repo/extra", "/repo"):
        try:
            parse_repository(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid repository {invalid}")


def test_cli_help_documents_slug_and_json_sidecar() -> None:
    result = CliRunner().invoke(app, ["analyze", "--help"])
    assert result.exit_code == 0
    assert "owner/repo" in result.stdout
    assert "raw versioned contracts" in result.stdout


def test_cli_writes_markdown_json_and_verbose_tree(monkeypatch) -> None:
    repository = parse_repository("octo/repo")
    report = Report(
        repository=repository,
        title="test",
        markdown="# report",
        code=CodeReport(repository=repository),
        risk=RiskReport(repository=repository),
        overall_score=3,
        recommendation="proceed-with-conditions",
        trace=(
            RunTrace(
                level="specialist",
                agent="structure",
                duration_seconds=0.01,
                status="complete",
            ),
        ),
        total_seconds=0.02,
    )

    async def analyze(_repository, security_reviewer=None):
        assert security_reviewer is None
        return report

    monkeypatch.setattr("due_diligence.cli._analyze", analyze)
    output = Path(".test-output/report.md")
    try:
        result = CliRunner().invoke(
            app, ["analyze", "octo/repo", "--output", str(output), "--json", "--verbose"]
        )
        assert result.exit_code == 0
        assert output.read_text() == "# report"
        assert output.with_suffix(".json").exists()
        assert "Top / due-diligence" in result.stdout
        assert "structure" in result.stdout
        assert "3 levels" in result.stdout
    finally:
        shutil.rmtree(".test-output", ignore_errors=True)
