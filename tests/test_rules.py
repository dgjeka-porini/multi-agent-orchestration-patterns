"""Focused tests for deterministic Bicep rules."""

from pathlib import Path

import pytest

from bicep_supervisor.supervisor.rules import (
    RULES,
    explicit_public_network_access,
    no_hardcoded_locations,
    no_hardcoded_secrets,
    secure_secret_params,
)

SAMPLES = Path(__file__).parents[1] / "samples"


def results_for(name: str) -> dict[str, bool]:
    code = (SAMPLES / name).read_text(encoding="utf-8")
    return {rule(code).name: rule(code).passed for rule in RULES}


def test_valid_sample_passes_regex_rules() -> None:
    assert all(results_for("valid.bicep").values())


def test_hardcoded_secret_sample_fails_secret_rules() -> None:
    results = results_for("hardcoded-secret.bicep")
    assert not results["no-hardcoded-secrets"]
    assert not results["secure-secret-parameters"]


@pytest.mark.parametrize(
    ("code", "passes"),
    [
        ("location: 'swedencentral'", False),
        ("param location string = 'swedencentral'\nlocation: location", True),
    ],
)
def test_location_rule(code: str, passes: bool) -> None:
    assert no_hardcoded_locations(code).passed is passes


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("@secure()\nparam dbPassword string", True),
        ("param clientSecret string", False),
        ("@description('safe')\nparam connectionString string", False),
    ],
)
def test_secure_parameter_rule(code: str, expected: bool) -> None:
    assert secure_secret_params(code).passed is expected


def test_secret_rule_ignores_param_reference() -> None:
    assert no_hardcoded_secrets("secretValue: secretParam").passed


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (
            "resource app 'Microsoft.Web/sites@2023-12-01' = {\n"
            " properties: { publicNetworkAccess: 'Disabled' }\n}",
            True,
        ),
        ("resource app 'Microsoft.Web/sites@2023-12-01' = {\nname: 'app'\n}", False),
    ],
)
def test_public_network_rule(code: str, expected: bool) -> None:
    assert explicit_public_network_access(code).passed is expected
