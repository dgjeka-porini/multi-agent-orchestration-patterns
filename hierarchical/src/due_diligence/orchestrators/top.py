import asyncio
import time
from typing import Protocol

from due_diligence.agents.report_writer import ReportWriter
from due_diligence.contracts import AgentTrace, CodeReport, Report, RepositoryRef, RiskReport


class CodeCoordinator(Protocol):
    async def analyze(self, repository: RepositoryRef) -> CodeReport: ...


class RiskCoordinator(Protocol):
    async def analyze(self, repository: RepositoryRef) -> RiskReport: ...


class Writer(Protocol):
    async def write(
        self,
        code: CodeReport,
        risk: RiskReport,
        trace: tuple[AgentTrace, ...],
        total_seconds: float,
    ) -> Report: ...


class TopOrchestrator:
    """Only consumes sub-orchestrator contracts; it never knows specialists or GitHub."""

    def __init__(
        self,
        code: CodeCoordinator,
        risk: RiskCoordinator,
        writer: Writer | None = None,
    ) -> None:
        self.code = code
        self.risk = risk
        self.writer = writer or ReportWriter()

    async def analyze(self, repository: RepositoryRef) -> Report:
        started = time.perf_counter()
        code, risk = await asyncio.gather(
            self.code.analyze(repository),
            self.risk.analyze(repository),
        )
        code = CodeReport.model_validate(code)
        risk = RiskReport.model_validate(risk)
        total = time.perf_counter() - started
        status = "partial" if code.status == "partial" or risk.status == "partial" else "complete"
        trace = (
            *code.trace,
            *risk.trace,
            AgentTrace(
                level="top",
                agent="due-diligence",
                duration_seconds=total,
                status=status,
            ),
        )
        return await self.writer.write(code, risk, trace, total)
