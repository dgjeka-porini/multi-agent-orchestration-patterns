from collections.abc import Iterable

from due_diligence.contracts import CodeAnalysis, Finding, Report, RiskAnalysis
from due_diligence.secrets import SecretsScanner


class ReportWriter:
    name = "report-writer"

    async def write(self, code: CodeAnalysis, risk: RiskAnalysis) -> Report:
        if code.repository != risk.repository:
            raise ValueError("code and risk analysis must describe the same repository")
        code = self._clean_code(code)
        risk = self._clean_risk(risk)
        findings = sorted(
            self._findings(code, risk),
            key=lambda finding: (
                -{"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}[finding.severity],
                finding.title.casefold(),
            ),
        )
        lines = [
            f"# Due diligence: `{code.repository.slug}`",
            "",
            "## Summary",
            "",
            f"- **Findings:** {len(findings)}",
            f"- **Partial failures:** {len(code.failures) + len(risk.failures)}",
            "",
            "## Code analysis",
            "",
            self._subsection("Dependencies", code.dependency),
            self._subsection("Documentation", code.documentation),
            self._subsection("Maintenance", code.maintenance),
            "## Risk analysis",
            "",
            self._subsection("Security", risk.security),
            self._subsection("License", risk.license),
            "## Findings",
            "",
        ]
        if findings:
            for finding in findings:
                evidence = f" Evidence: `{finding.evidence}`." if finding.evidence else ""
                lines.append(
                    f"- **{finding.severity.upper()} — {finding.title}:** "
                    f"{finding.detail}{evidence}"
                )
        else:
            lines.append("- No findings.")
        failures = (*code.failures, *risk.failures)
        if failures:
            lines.extend(("", "## Partial failures", ""))
            for failure in failures:
                lines.append(
                    f"- **{failure.specialist} ({failure.error_type}):** {failure.message}"
                )
        markdown = SecretsScanner.redact("\n".join(lines).rstrip() + "\n")
        return Report(
            repository=code.repository,
            title=f"Due diligence: {code.repository.slug}",
            markdown=markdown,
            code=code,
            risk=risk,
        )

    @staticmethod
    def _findings(code: CodeAnalysis, risk: RiskAnalysis) -> Iterable[Finding]:
        for item in (
            code.dependency,
            code.documentation,
            code.maintenance,
            risk.security,
            risk.license,
        ):
            if item is not None:
                yield from item.findings

    @staticmethod
    def _subsection(label: str, value: object | None) -> str:
        if value is None:
            return f"### {label}\n\nUnavailable because the specialist failed.\n"
        lines = [f"### {label}", ""]
        for field, field_value in value.model_dump().items():  # type: ignore[union-attr]
            if field in {"contract_version", "findings"}:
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
    def _clean_code(cls, code: CodeAnalysis) -> CodeAnalysis:
        updates = {}
        for field in ("dependency", "documentation", "maintenance"):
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
    def _clean_risk(cls, risk: RiskAnalysis) -> RiskAnalysis:
        updates = {}
        for field in ("security", "license"):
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
