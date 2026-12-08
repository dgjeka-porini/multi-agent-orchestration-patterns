from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RepositoryRef(Contract):
    contract_version: Literal["1"] = "1"
    owner: str = Field(min_length=1, max_length=100, pattern=r"^[\w.-]+$")
    name: str = Field(min_length=1, max_length=100, pattern=r"^[\w.-]+$")

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.name}"


class Finding(Contract):
    contract_version: Literal["finding/1"] = "finding/1"
    severity: Literal["info", "low", "medium", "high", "critical"]
    title: str = Field(min_length=1, max_length=200)
    detail: str = Field(min_length=1, max_length=2000)
    evidence: str | None = Field(default=None, max_length=1000)


class DependencyReview(Contract):
    contract_version: Literal["dependency/1"] = "dependency/1"
    manifests: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    findings: tuple[Finding, ...] = ()


class DocumentationReview(Contract):
    contract_version: Literal["documentation/1"] = "documentation/1"
    files: tuple[str, ...] = ()
    has_readme: bool = False
    findings: tuple[Finding, ...] = ()


class MaintenanceReview(Contract):
    contract_version: Literal["maintenance/1"] = "maintenance/1"
    default_branch: str | None = None
    recent_commits: int = Field(default=0, ge=0)
    open_issues: int = Field(default=0, ge=0)
    release_count: int = Field(default=0, ge=0)
    findings: tuple[Finding, ...] = ()


class SecurityReview(Contract):
    contract_version: Literal["security/1"] = "security/1"
    has_security_policy: bool = False
    possible_secrets: tuple[str, ...] = ()
    findings: tuple[Finding, ...] = ()


class LicenseReview(Contract):
    contract_version: Literal["license/1"] = "license/1"
    spdx_id: str | None = None
    path: str | None = None
    findings: tuple[Finding, ...] = ()


class SpecialistFailure(Contract):
    contract_version: Literal["specialist-failure/1"] = "specialist-failure/1"
    specialist: str = Field(min_length=1)
    error_type: str = Field(min_length=1)
    message: str = Field(min_length=1, max_length=2000)


class CodeAnalysis(Contract):
    contract_version: Literal["code-analysis/1"] = "code-analysis/1"
    repository: RepositoryRef
    dependency: DependencyReview | None = None
    documentation: DocumentationReview | None = None
    maintenance: MaintenanceReview | None = None
    failures: tuple[SpecialistFailure, ...] = ()


class RiskAnalysis(Contract):
    contract_version: Literal["risk-analysis/1"] = "risk-analysis/1"
    repository: RepositoryRef
    security: SecurityReview | None = None
    license: LicenseReview | None = None
    failures: tuple[SpecialistFailure, ...] = ()


class Report(Contract):
    contract_version: Literal["report/1"] = "report/1"
    repository: RepositoryRef
    title: str = Field(min_length=1, max_length=300)
    markdown: str = Field(min_length=1)
    code: CodeAnalysis
    risk: RiskAnalysis

    @field_validator("markdown")
    @classmethod
    def markdown_without_secrets(cls, value: str) -> str:
        # Content is redacted by the report writer; reject accidental NUL bytes as well.
        if "\x00" in value:
            raise ValueError("report text may not contain NUL bytes")
        return value
