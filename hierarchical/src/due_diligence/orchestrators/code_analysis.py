import asyncio
import time
from typing import Any

from due_diligence.agents.base import Specialist
from due_diligence.contracts import (
    AgentTrace,
    CodeReport,
    DependencyReview,
    DocumentationReview,
    RepositoryRef,
    SpecialistFailure,
    StructureReview,
)
from due_diligence.secrets import SecretsScanner


class CodeAnalysisOrchestrator:
    """Code sub-orchestrator: structure, dependency, and documentation specialists."""

    def __init__(
        self,
        structure: Specialist[StructureReview],
        dependency: Specialist[DependencyReview],
        documentation: Specialist[DocumentationReview],
    ) -> None:
        self.structure = structure
        self.dependency = dependency
        self.documentation = documentation

    async def analyze(self, repository: RepositoryRef) -> CodeReport:
        started = time.perf_counter()
        outcomes = await asyncio.gather(
            self._run("structure", self.structure, repository),
            self._run("dependency", self.dependency, repository),
            self._run("documentation", self.documentation, repository),
        )
        values: dict[str, Any] = {}
        failures: list[SpecialistFailure] = []
        traces: list[AgentTrace] = []
        missing: list[str] = []
        for name, expected, (outcome, trace) in zip(
            ("structure", "dependency", "documentation"),
            (StructureReview, DependencyReview, DocumentationReview),
            outcomes,
            strict=True,
        ):
            traces.append(trace)
            if isinstance(outcome, BaseException):
                missing.append(name)
                failures.append(self._failure(name, outcome))
            else:
                values[name] = expected.model_validate(outcome, from_attributes=True)
        traces.append(
            AgentTrace(
                level="suborchestrator",
                agent="code",
                duration_seconds=time.perf_counter() - started,
                status="partial" if missing else "complete",
            )
        )
        return CodeReport(
            repository=repository,
            status="partial" if missing else "complete",
            missing=tuple(missing),
            failures=tuple(failures),
            trace=tuple(traces),
            **values,
        )

    @staticmethod
    async def _run(
        name: str, agent: Specialist[Any], repository: RepositoryRef
    ) -> tuple[Any, AgentTrace]:
        started = time.perf_counter()
        try:
            value = await agent.run(repository)
        except asyncio.CancelledError:
            raise
        except BaseException as error:
            return error, AgentTrace(
                level="specialist",
                agent=name,
                duration_seconds=time.perf_counter() - started,
                status="failed",
            )
        return value, AgentTrace(
            level="specialist",
            agent=name,
            duration_seconds=time.perf_counter() - started,
            status="complete",
        )

    @staticmethod
    def _failure(name: str, error: BaseException) -> SpecialistFailure:
        return SpecialistFailure(
            specialist=name,
            error_type=type(error).__name__,
            message=SecretsScanner.redact(str(error) or type(error).__name__),
        )
