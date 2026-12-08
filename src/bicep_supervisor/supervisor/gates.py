"""Validation gates run by the supervisor."""

from pathlib import Path

from ..bicep_cli import BicepCLI
from ..models import CheckResult, JudgeVerdict, Severity
from .rules import run_regex_rules


def run_rule_gate(path: Path, compiler: BicepCLI | None = None) -> list[CheckResult]:
    """Compile a Bicep file, then run regex checks."""
    source = path.read_text(encoding="utf-8")
    output = (compiler or BicepCLI()).build(path)
    compile_result = CheckResult(
        name="bicep-build",
        passed=output.passed,
        severity=Severity.ERROR,
        message=output.message
        or ("Bicep compilation succeeded." if output.passed else "Build failed."),
    )
    return [compile_result, *run_regex_rules(source)]


def gate_passed(results: list[CheckResult]) -> bool:
    """Return true when all error-level checks pass."""
    return all(result.passed or result.severity == Severity.WARNING for result in results)


def judge_passed(verdict: JudgeVerdict | None, *, skipped: bool = False) -> bool:
    """Return true for a passing verdict or an intentionally skipped judge."""
    return skipped or (verdict is not None and verdict.passed)
