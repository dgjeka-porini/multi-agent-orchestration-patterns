import pytest
from pydantic import ValidationError

from due_diligence.contracts import CodeReport, RepositoryRef, RiskReport, SecurityReview


def test_contracts_reject_extra_fields() -> None:
    with pytest.raises(ValidationError):
        RepositoryRef(owner="octo", name="repo", unexpected=True)


def test_contracts_validate_version_and_constraints() -> None:
    with pytest.raises(ValidationError):
        SecurityReview(contract_version="security/999")
    with pytest.raises(ValidationError):
        RepositoryRef(owner="../octo", name="repo")


def test_aggregate_status_and_missing_are_versioned() -> None:
    repository = RepositoryRef(owner="octo", name="repo")
    code = CodeReport(repository=repository, status="partial", missing=("dependency",))
    risk = RiskReport(repository=repository)
    assert code.contract_version == "code-report/1"
    assert code.status == "partial"
    assert code.missing == ("dependency",)
    assert risk.status == "complete"
