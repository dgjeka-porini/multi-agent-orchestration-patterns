from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal["complete", "partial"]
Score = int
Recommendation = Literal["adopt", "proceed-with-conditions", "do-not-adopt"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RepositoryRef(Contract):
    contract_version: Literal["repository/1"] = "repository/1"
    owner: str = Field(min_length=1, max_length=100, pattern=r"^[\w.-]+$")
    name: str = Field(min_length=1, max_length=100, pattern=r"^[\w.-]+$")

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.name}"


class RunTrace(Contract):
    contract_version: Literal["run-trace/1"] = "run-trace/1"
    level: Literal["top", "suborchestrator", "specialist"]
    agent: str = Field(min_length=1)
    duration_seconds: float = Field(ge=0)
    status: Literal["complete", "partial", "failed"]


AgentTrace = RunTrace


class Finding(Contract):
    contract_version: Literal["finding/1"] = "finding/1"
    severity: Literal["info", "low", "medium", "high", "critical"]
    title: str = Field(min_length=1, max_length=200)
    detail: str = Field(min_length=1, max_length=2000)
    evidence: str | None = Field(default=None, max_length=1000)


class AreaReview(Contract):
    score: int = Field(default=3, ge=1, le=5)
    findings: tuple[Finding, ...] = ()


class StructureReview(AreaReview):
    contract_version: Literal["structure/1"] = "structure/1"
    languages: tuple[tuple[str, int], ...] = ()
    default_branch: str | None = None
    top_level: tuple[str, ...] = ()
    file_count: int = Field(default=0, ge=0)


class DependencyReview(AreaReview):
    contract_version: Literal["dependency/1"] = "dependency/1"
    manifests: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    pinned_count: int = Field(default=0, ge=0)
    unpinned_count: int = Field(default=0, ge=0)


class DocumentationReview(AreaReview):
    contract_version: Literal["documentation/1"] = "documentation/1"
    files: tuple[str, ...] = ()
    readme: str | None = None
    has_readme: bool = False
    readme_length: int = Field(default=0, ge=0)
    readme_sections: tuple[str, ...] = ()
    has_contributing: bool = False
    docs_file_count: int = Field(default=0, ge=0)


class MaintenanceReview(AreaReview):
    contract_version: Literal["maintenance/1"] = "maintenance/1"
    recent_commits: int = Field(default=0, ge=0)
    open_issues: int = Field(default=0, ge=0)
    closed_issues: int = Field(default=0, ge=0)
    release_count: int = Field(default=0, ge=0)
    contributor_count: int = Field(default=0, ge=0)


class SecurityReview(AreaReview):
    contract_version: Literal["security/1"] = "security/1"
    has_security_policy: bool = False
    possible_secrets: tuple[str, ...] = ()


class LicenseReview(AreaReview):
    contract_version: Literal["license/1"] = "license/1"
    spdx_id: str | None = None
    path: str | None = None


class SpecialistFailure(Contract):
    contract_version: Literal["specialist-failure/1"] = "specialist-failure/1"
    specialist: str = Field(min_length=1)
    error_type: str = Field(min_length=1)
    message: str = Field(min_length=1, max_length=2000)


class CodeReport(Contract):
    contract_version: Literal["code-report/1"] = "code-report/1"
    repository: RepositoryRef
    status: Status = "complete"
    missing: tuple[str, ...] = ()
    structure: StructureReview | None = None
    dependency: DependencyReview | None = None
    documentation: DocumentationReview | None = None
    failures: tuple[SpecialistFailure, ...] = ()
    trace: tuple[RunTrace, ...] = ()


class RiskReport(Contract):
    contract_version: Literal["risk-report/1"] = "risk-report/1"
    repository: RepositoryRef
    status: Status = "complete"
    missing: tuple[str, ...] = ()
    security: SecurityReview | None = None
    maintenance: MaintenanceReview | None = None
    license: LicenseReview | None = None
    failures: tuple[SpecialistFailure, ...] = ()
    trace: tuple[RunTrace, ...] = ()


CodeAnalysis = CodeReport
RiskAnalysis = RiskReport


class Report(Contract):
    contract_version: Literal["report/1"] = "report/1"
    repository: RepositoryRef
    title: str = Field(min_length=1, max_length=300)
    markdown: str = Field(min_length=1)
    code: CodeReport
    risk: RiskReport
    overall_score: int = Field(ge=1, le=5)
    recommendation: Recommendation
    trace: tuple[RunTrace, ...] = ()
    total_seconds: float = Field(ge=0)

    @field_validator("markdown")
    @classmethod
    def markdown_without_secrets(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("report text may not contain NUL bytes")
        return value
