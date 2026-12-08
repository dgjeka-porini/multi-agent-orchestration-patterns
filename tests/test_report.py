import pytest

from due_diligence.agents.report_writer import ReportWriter
from due_diligence.contracts import (
    CodeAnalysis,
    Finding,
    RepositoryRef,
    RiskAnalysis,
    SecurityReview,
)


@pytest.mark.asyncio
async def test_report_aggregates_deterministically_and_redacts_failures() -> None:
    repository = RepositoryRef(owner="octo", name="repo")
    security = SecurityReview(
        findings=(
            Finding(
                severity="critical",
                title="Leaked credential",
                detail="Found ghp_" + "z" * 36,
            ),
        )
    )
    first = await ReportWriter().write(
        CodeAnalysis(repository=repository),
        RiskAnalysis(repository=repository, security=security),
    )
    second = await ReportWriter().write(
        CodeAnalysis(repository=repository),
        RiskAnalysis(repository=repository, security=security),
    )
    assert first.markdown == second.markdown
    assert "[REDACTED SECRET]" in first.markdown
    assert "z" * 36 not in first.markdown
    assert "z" * 36 not in first.model_dump_json()
