import pytest
from pydantic import ValidationError

from due_diligence.contracts import RepositoryRef, SecurityReview


def test_contracts_reject_extra_fields() -> None:
    with pytest.raises(ValidationError):
        RepositoryRef(owner="octo", name="repo", unexpected=True)


def test_contracts_validate_version_and_constraints() -> None:
    with pytest.raises(ValidationError):
        SecurityReview(contract_version="security/999")
    with pytest.raises(ValidationError):
        RepositoryRef(owner="../octo", name="repo")
