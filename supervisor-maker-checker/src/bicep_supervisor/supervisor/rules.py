"""Deterministic security and configuration checks for Bicep."""

import re
from collections.abc import Callable
from pathlib import Path

from ..models import CheckResult, Severity

Rule = Callable[[str], CheckResult]


def _check(
    name: str,
    passed: bool,
    success: str,
    failure: str,
    severity: Severity = Severity.ERROR,
) -> CheckResult:
    return CheckResult(
        name=name,
        passed=passed,
        severity=severity,
        message=success if passed else failure,
    )


def no_hardcoded_secrets(code: str) -> CheckResult:
    """Reject literal values assigned to secret-like declarations or properties."""
    pattern = re.compile(
        r"""(?imx)
        \b(?P<name>[A-Za-z0-9_]*(?:password|secret|connectionstring|accesskey)
        [A-Za-z0-9_]*)\b
        \s*(?:string\s*)?(?::|=)\s*
        ['"]
        """,
    )
    match = pattern.search(code)
    return _check(
        "no-hardcoded-secrets",
        match is None,
        "No literal secret, password, access key, or connection string found.",
        f"Hardcoded secret-like value found near '{match.group('name')}'."
        if match
        else "Hardcoded secret found.",
    )


def secure_secret_params(code: str) -> CheckResult:
    """Require `@secure()` on parameters whose names indicate secret values."""
    declarations = re.finditer(
        r"""(?im)^[ \t]*(?P<decorators>(?:@\w+(?:\([^)]*\))?[ \t]*\n?)*)"""
        r"""[ \t]*param[ \t]+(?P<name>\w*(?:password|secret|connectionstring|accesskey)\w*)"""
        r"""\b""",
        code,
    )
    insecure = [
        match.group("name")
        for match in declarations
        if "@secure(" not in match.group("decorators").lower()
    ]
    return _check(
        "secure-secret-parameters",
        not insecure,
        "Secret-like parameters use @secure().",
        f"Add @secure() to: {', '.join(insecure)}.",
    )


def no_hardcoded_locations(code: str) -> CheckResult:
    """Reject literal resource locations; a `location` parameter remains allowed."""
    match = re.search(r"(?im)\blocation\s*:\s*(['\"])[^'\"]+\1", code)
    return _check(
        "location-parameter",
        match is None,
        "Resource locations are not hardcoded.",
        "Use the `location` parameter for resource location properties.",
    )


def explicit_public_network_access(code: str) -> CheckResult:
    """Require explicit network exposure choices for networked resources."""
    sensitive_type = re.search(
        r"(?im)\bresource\b[\s\S]{0,120}"
        r"Microsoft\.(?:Web/sites|KeyVault/vaults|Sql/servers|Cache/redis)",
        code,
    )
    configured = re.search(r"(?im)\bpublicNetworkAccess\s*:", code)
    return _check(
        "public-network-access",
        sensitive_type is None or configured is not None,
        "Public network access is explicitly configured.",
        "Set publicNetworkAccess explicitly on network-facing resources.",
    )


RULES: tuple[Rule, ...] = (
    no_hardcoded_secrets,
    secure_secret_params,
    no_hardcoded_locations,
    explicit_public_network_access,
)


def run_regex_rules(code: str) -> list[CheckResult]:
    """Run all deterministic regex rules."""
    return [rule(code) for rule in RULES]


def read_and_validate_path(path: Path) -> str:
    """Read Bicep source and reject files that are not Bicep."""
    if path.suffix.lower() != ".bicep":
        raise ValueError("Validation input must be a .bicep file.")
    return path.read_text(encoding="utf-8")
