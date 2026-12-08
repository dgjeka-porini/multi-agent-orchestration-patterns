from collections.abc import Iterable

from due_diligence.contracts import (
    AgentTrace,
    CodeReport,
    Finding,
    Report,
    RiskReport,
)
from due_diligence.secrets import SecretsScanner


class ReportWriterAgent:
    name = "report-writer"

    async def write(
        self,
        code: CodeReport,
        risk: RiskReport,
        trace: tuple[AgentTrace, ...] = (),
        total_seconds: float = 0.0,
    ) -> Report:
        if code.repository != risk.repository:
            raise ValueError("code and risk analysis must describe the same repository")
        code = self._clean_code(code)
        risk = self._clean_risk(risk)
        reviews = (
            code.structure,
            code.dependency,
            code.documentation,
            risk.security,
            risk.maintenance,
            risk.license,
        )
        scores = [review.score if review is not None else 1 for review in reviews]
        overall = round(sum(scores) / len(scores))
        recommendation = "adopt" if overall >= 4 else (
            "proceed-with-conditions" if overall >= 2 else "do-not-adopt"
        )
        findings = sorted(
            self._findings(code, risk),
            key=lambda finding: (
                -{"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}[finding.severity],
                finding.title.casefold(),
            ),
        )
        executed = [item for item in trace if item.level == "specialist"]
        status = "partial" if code.status == "partial" or risk.status == "partial" else "complete"
        partial_count = len(code.missing) + len(risk.missing)
        summary_line = (
            f"3 levels · {len(executed)} agents · {partial_count} partial · "
            f"{total_seconds:.3f}s"
        )
        lines = [
            f"# Due diligence: `{code.repository.slug}`",
            "",
            "## Executive summary",
            "",
            f"- **Overall score:** {overall}/5",
            f"- **Recommendation:** {recommendation}",
            f"- **Status:** {status}",
            f"- **Findings:** {len(findings)}",
            f"- **Agents executed:** {len(executed)}",
            f"- **Total time:** {total_seconds:.3f}s",
            f"- **Summary:** {summary_line}",
            "",
            "## Code analysis",
            "",
            self._subsection("Structure", code.structure),
            self._subsection("Dependencies", code.dependency),
            self._subsection("Documentation", code.documentation),
            "## Risk analysis",
            "",
            self._subsection("Security", risk.security),
            self._subsection("Maintenance", risk.maintenance),
            self._subsection("License", risk.license),
            "## Findings",
            "",
        ]
        lines.extend(
            (
                f"- **{finding.severity.upper()} — {finding.title}:** {finding.detail}"
                + (f" Evidence: `{finding.evidence}`." if finding.evidence else "")
            )
            for finding in findings
        )
        if not findings:
            lines.append("- No findings.")
        failures = (*code.failures, *risk.failures)
        if failures:
            lines.extend(("", "## Partial results", ""))
            missing = (*code.missing, *risk.missing)
            lines.append(f"- **Missing:** {', '.join(missing)}")
            for failure in failures:
                lines.append(
                    f"- **{failure.specialist} ({failure.error_type}):** {failure.message}"
                )
        lines.extend(("", "## Execution trace", ""))
        lines.extend(
            f"- **{item.level} / {item.agent}:** {item.status} ({item.duration_seconds:.3f}s)"
            for item in trace
        )
        markdown = SecretsScanner.redact("\n".join(lines).rstrip() + "\n")
        return Report(
            repository=code.repository,
            title=f"Due diligence: {code.repository.slug}",
            markdown=markdown,
            code=code,
            risk=risk,
            overall_score=overall,
            recommendation=recommendation,
            trace=trace,
            total_seconds=total_seconds,
        )

    @staticmethod
    def _findings(code: CodeReport, risk: RiskReport) -> Iterable[Finding]:
        for item in (
            code.structure,
            code.dependency,
            code.documentation,
            risk.security,
            risk.maintenance,
            risk.license,
        ):
            if item is not None:
                yield from item.findings

    @staticmethod
    def _subsection(label: str, value: object | None) -> str:
        if value is None:
            return f"### {label}\n\nUnavailable because the specialist failed.\n"
        lines = [f"### {label}", "", f"- **Score:** {value.score}/5"]
        for field, field_value in value.model_dump().items():
            if field in {"contract_version", "findings", "score", "readme"}:
                continue
            if isinstance(field_value, (list, tuple)):
                display = ", ".join(f"`{item}`" for item in field_value) or "None"
            else:
                display = f"`{field_value}`" if field_value is not None else "Unknown"
            lines.append(f"- **{field.replace('_', ' ').title()}:** {display}")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _clean_finding(finding: Finding) -> Finding:
        return finding.model_copy(
            update={
                "detail": SecretsScanner.redact(finding.detail),
                "evidence": (
                    SecretsScanner.redact(finding.evidence) if finding.evidence else None
                ),
            }
        )

    @classmethod
    def _clean_code(cls, code: CodeReport) -> CodeReport:
        updates = {}
        for field in ("structure", "dependency", "documentation"):
            review = getattr(code, field)
            if review is not None:
                updates[field] = review.model_copy(
                    update={"findings": tuple(cls._clean_finding(f) for f in review.findings)}
                )
        failures = tuple(
            failure.model_copy(update={"message": SecretsScanner.redact(failure.message)})
            for failure in code.failures
        )
        return code.model_copy(update={**updates, "failures": failures})

    @classmethod
    def _clean_risk(cls, risk: RiskReport) -> RiskReport:
        updates = {}
        for field in ("security", "maintenance", "license"):
            review = getattr(risk, field)
            if review is not None:
                updates[field] = review.model_copy(
                    update={"findings": tuple(cls._clean_finding(f) for f in review.findings)}
                )
        failures = tuple(
            failure.model_copy(update={"message": SecretsScanner.redact(failure.message)})
            for failure in risk.failures
        )
        return risk.model_copy(update={**updates, "failures": failures})


ReportWriter = ReportWriterAgent
