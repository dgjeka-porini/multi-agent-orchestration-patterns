import asyncio
from typing import Protocol

from due_diligence.agents.report_writer import ReportWriter
from due_diligence.contracts import CodeAnalysis, Report, RepositoryRef, RiskAnalysis


class CodeCoordinator(Protocol):
    async def analyze(self, repository: RepositoryRef) -> CodeAnalysis: ...


class RiskCoordinator(Protocol):
    async def analyze(self, repository: RepositoryRef) -> RiskAnalysis: ...


class Writer(Protocol):
    async def write(self, code: CodeAnalysis, risk: RiskAnalysis) -> Report: ...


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
        code, risk = await asyncio.gather(
            self.code.analyze(repository),
            self.risk.analyze(repository),
        )
        return await self.writer.write(
            CodeAnalysis.model_validate(code),
            RiskAnalysis.model_validate(risk),
        )
