import asyncio
from typing import Any

from due_diligence.agents.base import Specialist
from due_diligence.contracts import (
    LicenseReview,
    RepositoryRef,
    RiskAnalysis,
    SecurityReview,
    SpecialistFailure,
)
from due_diligence.secrets import SecretsScanner


class RiskOrchestrator:
    """Coordinates independently replaceable risk specialists in parallel."""

    def __init__(
        self, security: Specialist[SecurityReview], license_agent: Specialist[LicenseReview]
    ) -> None:
        self.security = security
        self.license = license_agent

    async def analyze(self, repository: RepositoryRef) -> RiskAnalysis:
        outcomes = await asyncio.gather(
            self.security.run(repository),
            self.license.run(repository),
            return_exceptions=True,
        )
        values: dict[str, Any] = {}
        failures: list[SpecialistFailure] = []
        for name, expected, outcome in zip(
            ("security", "license"),
            (SecurityReview, LicenseReview),
            outcomes,
            strict=True,
        ):
            if isinstance(outcome, BaseException):
                if isinstance(outcome, asyncio.CancelledError):
                    raise outcome
                failures.append(self._failure(name, outcome))
                continue
            values[name] = expected.model_validate(outcome, from_attributes=True)
        return RiskAnalysis(repository=repository, failures=tuple(failures), **values)

    @staticmethod
    def _failure(name: str, error: BaseException) -> SpecialistFailure:
        return SpecialistFailure(
            specialist=name,
            error_type=type(error).__name__,
            message=SecretsScanner.redact(str(error) or type(error).__name__),
        )
