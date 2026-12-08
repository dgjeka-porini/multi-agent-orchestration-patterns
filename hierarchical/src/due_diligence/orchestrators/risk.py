import asyncio
import time
from typing import Any

from due_diligence.agents.base import Specialist
from due_diligence.contracts import (
    AgentTrace,
    LicenseReview,
    MaintenanceReview,
    RepositoryRef,
    RiskReport,
    SecurityReview,
    SpecialistFailure,
)
from due_diligence.secrets import SecretsScanner


class RiskOrchestrator:
    """Risk sub-orchestrator: security, maintenance, and license specialists."""

    def __init__(
        self,
        security: Specialist[SecurityReview],
        maintenance: Specialist[MaintenanceReview],
        license_agent: Specialist[LicenseReview],
    ) -> None:
        self.security = security
        self.maintenance = maintenance
        self.license = license_agent

    async def analyze(self, repository: RepositoryRef) -> RiskReport:
        started = time.perf_counter()
        outcomes = await asyncio.gather(
            self._run("security", self.security, repository),
            self._run("maintenance", self.maintenance, repository),
            self._run("license", self.license, repository),
        )
        values: dict[str, Any] = {}
        failures: list[SpecialistFailure] = []
        traces: list[AgentTrace] = []
        missing: list[str] = []
        for name, expected, (outcome, trace) in zip(
            ("security", "maintenance", "license"),
            (SecurityReview, MaintenanceReview, LicenseReview),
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
                agent="risk",
                duration_seconds=time.perf_counter() - started,
                status="partial" if missing else "complete",
            )
        )
        return RiskReport(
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
