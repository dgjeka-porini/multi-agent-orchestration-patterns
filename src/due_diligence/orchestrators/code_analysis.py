import asyncio
from typing import Any

from due_diligence.agents.base import Specialist
from due_diligence.contracts import (
    CodeAnalysis,
    DependencyReview,
    DocumentationReview,
    MaintenanceReview,
    RepositoryRef,
    SpecialistFailure,
)
from due_diligence.secrets import SecretsScanner


class CodeAnalysisOrchestrator:
    """Coordinates specialists and exposes only the versioned aggregate contract."""

    def __init__(
        self,
        dependency: Specialist[DependencyReview],
        documentation: Specialist[DocumentationReview],
        maintenance: Specialist[MaintenanceReview],
    ) -> None:
        self.dependency = dependency
        self.documentation = documentation
        self.maintenance = maintenance

    async def analyze(self, repository: RepositoryRef) -> CodeAnalysis:
        outcomes = await asyncio.gather(
            self.dependency.run(repository),
            self.documentation.run(repository),
            self.maintenance.run(repository),
            return_exceptions=True,
        )
        values: dict[str, Any] = {}
        failures: list[SpecialistFailure] = []
        for name, expected, outcome in zip(
            ("dependency", "documentation", "maintenance"),
            (DependencyReview, DocumentationReview, MaintenanceReview),
            outcomes,
            strict=True,
        ):
            if isinstance(outcome, BaseException):
                if isinstance(outcome, asyncio.CancelledError):
                    raise outcome
                failures.append(self._failure(name, outcome))
                continue
            values[name] = expected.model_validate(outcome, from_attributes=True)
        return CodeAnalysis(repository=repository, failures=tuple(failures), **values)

    @staticmethod
    def _failure(name: str, error: BaseException) -> SpecialistFailure:
        return SpecialistFailure(
            specialist=name,
            error_type=type(error).__name__,
            message=SecretsScanner.redact(str(error) or type(error).__name__),
        )
