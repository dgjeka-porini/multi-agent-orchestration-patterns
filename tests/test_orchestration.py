import asyncio

import pytest

from due_diligence.contracts import (
    CodeAnalysis,
    DependencyReview,
    DocumentationReview,
    LicenseReview,
    MaintenanceReview,
    Report,
    RepositoryRef,
    RiskAnalysis,
    SecurityReview,
    StructureReview,
)
from due_diligence.orchestrators.code_analysis import CodeAnalysisOrchestrator
from due_diligence.orchestrators.risk import RiskOrchestrator
from due_diligence.orchestrators.top import TopOrchestrator

REPOSITORY = RepositoryRef(owner="octo", name="repo")


class Agent:
    def __init__(self, name, value=None, error: Exception | None = None):
        self.name = name
        self.value = value
        self.error = error

    async def run(self, _repository):
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        return self.value


@pytest.mark.asyncio
async def test_suborchestrator_preserves_partial_failure() -> None:
    orchestrator = CodeAnalysisOrchestrator(
        Agent("structure", StructureReview(file_count=2)),
        Agent("dependency", error=RuntimeError("dependency service unavailable")),
        Agent("documentation", DocumentationReview(has_readme=True)),
    )
    result = await orchestrator.analyze(REPOSITORY)
    assert result.dependency is None
    assert result.documentation and result.documentation.has_readme
    assert result.structure and result.structure.file_count == 2
    assert result.status == "partial"
    assert result.missing == ("dependency",)
    assert result.failures[0].specialist == "dependency"


@pytest.mark.asyncio
async def test_risk_agents_are_parallel() -> None:
    starts: list[str] = []
    gate = asyncio.Event()

    class BlockingAgent(Agent):
        async def run(self, repository):
            starts.append(self.name)
            await gate.wait()
            return await super().run(repository)

    orchestrator = RiskOrchestrator(
        BlockingAgent("security", SecurityReview()),
        BlockingAgent("maintenance", MaintenanceReview(recent_commits=3)),
        BlockingAgent("license", LicenseReview(spdx_id="MIT")),
    )
    task = asyncio.create_task(orchestrator.analyze(REPOSITORY))
    for _ in range(3):
        await asyncio.sleep(0)
    assert set(starts) == {"security", "maintenance", "license"}
    gate.set()
    result = await task
    assert result.security and result.license


@pytest.mark.asyncio
async def test_top_orchestrator_only_consumes_coordinator_contracts() -> None:
    code = CodeAnalysis(repository=REPOSITORY, dependency=DependencyReview())
    risk = RiskAnalysis(repository=REPOSITORY, license=LicenseReview(spdx_id="MIT"))
    expected = Report(
        repository=REPOSITORY,
        title="test",
        markdown="test",
        code=code,
        risk=risk,
        overall_score=3,
        recommendation="proceed-with-conditions",
        total_seconds=0,
    )

    class Coordinator:
        def __init__(self, value):
            self.value = value
            self.calls = 0

        async def analyze(self, repository):
            self.calls += 1
            assert repository == REPOSITORY
            return self.value

    class Writer:
        async def write(self, received_code, received_risk, trace, total_seconds):
            assert received_code == code
            assert received_risk == risk
            assert len(trace) == 1
            assert total_seconds >= 0
            return expected

    code_coordinator = Coordinator(code)
    risk_coordinator = Coordinator(risk)
    result = await TopOrchestrator(code_coordinator, risk_coordinator, Writer()).analyze(REPOSITORY)
    assert result == expected
    assert code_coordinator.calls == risk_coordinator.calls == 1
