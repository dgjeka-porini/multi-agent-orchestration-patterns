"""Decision policy and user-feedback construction."""

from ..models import CheckResult, Decision, JudgeVerdict


def choose_decision(
    rules_ok: bool,
    judge_ok: bool,
    *,
    attempt: int,
    max_attempts: int,
) -> Decision:
    """Choose an outcome while enforcing the automatic-attempt boundary."""
    if rules_ok and judge_ok:
        return Decision.APPROVE
    if attempt < max_attempts:
        return Decision.RETRY
    return Decision.ESCALATE


def build_feedback(
    rule_results: list[CheckResult], verdict: JudgeVerdict | None
) -> str:
    """Serialize only actionable failures for the next Maker attempt."""
    lines: list[str] = []
    for result in rule_results:
        if not result.passed:
            lines.append(f"- [{result.name}] {result.message}")
    if verdict and not verdict.passed:
        for issue in verdict.issues:
            lines.append(f"- [judge/{issue.severity}] {issue.message}")
        lines.extend(f"- reference: {reference}" for reference in verdict.references)
    return "\n".join(lines) or "Review the generated Bicep and satisfy the supervisor gates."

