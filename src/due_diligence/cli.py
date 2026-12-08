import asyncio
import logging
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.tree import Tree

from due_diligence.agents.dependency import DependencyAgent
from due_diligence.agents.docs import DocsAgent
from due_diligence.agents.license import LicenseAgent
from due_diligence.agents.maintenance import MaintenanceAgent
from due_diligence.agents.security import SecurityAgent
from due_diligence.agents.structure import StructureAgent
from due_diligence.config import get_settings
from due_diligence.contracts import Report, RepositoryRef
from due_diligence.github_client import GitHubClient
from due_diligence.llm import FoundryAdapter
from due_diligence.orchestrators.code_analysis import CodeAnalysisOrchestrator
from due_diligence.orchestrators.risk import RiskOrchestrator
from due_diligence.orchestrators.top import TopOrchestrator
from due_diligence.tracing import configure_tracing

app = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()


@app.callback()
def main() -> None:
    """Run repository due-diligence workflows."""


@app.command()
def analyze(
    repository: Annotated[str, typer.Argument(help="GitHub repository as owner/repo")],
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Markdown path")] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Also save the raw versioned contracts")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    foundry: Annotated[
        bool, typer.Option("--foundry", help="Run optional Foundry agent-as-tool review")
    ] = False,
) -> None:
    """Analyze owner/repo using parallel Code and Risk sub-orchestrators."""
    if verbose:
        logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    configure_tracing(
        settings.tracing_enabled,
        (
            settings.applicationinsights_connection_string.get_secret_value()
            if settings.applicationinsights_connection_string
            else None
        ),
    )
    try:
        ref = parse_repository(repository)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="repository") from exc
    security_reviewer = FoundryAdapter(settings) if foundry else None
    report = asyncio.run(_analyze(ref, security_reviewer=security_reviewer))
    if foundry:
        advisor = asyncio.run(
            FoundryAdapter(settings).review_report(report.model_dump_json(indent=2))
        )
        console.print(
            Markdown(
                f"## Foundry review\n\n"
                f"- Recommendation: **{advisor.recommendation}**\n"
                f"- Rationale: {advisor.rationale}"
            )
        )
    markdown_path = output or Path("reports") / f"{ref.owner}-{ref.name}.md"
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(report.markdown, encoding="utf-8")
    if json_output:
        json_path = markdown_path.with_suffix(".json")
        json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"Saved raw contracts: [green]{json_path}[/green]")
    console.print(Markdown(report.markdown))
    if verbose:
        console.print(_trace_tree(report))
    partial = len(report.code.missing) + len(report.risk.missing)
    console.print(
        f"[bold]3 levels · {sum(item.level == 'specialist' for item in report.trace)} agents · "
        f"{partial} partial · {report.total_seconds:.3f}s[/bold]"
    )
    console.print(f"Saved report: [green]{markdown_path}[/green]")


def parse_repository(value: str) -> RepositoryRef:
    pieces = value.strip().split("/")
    if len(pieces) != 2 or not all(pieces):
        raise ValueError("expected exactly owner/repo")
    return RepositoryRef(owner=pieces[0], name=pieces[1])


async def _analyze(repository: RepositoryRef, security_reviewer=None) -> Report:
    github = GitHubClient(get_settings())
    try:
        code = CodeAnalysisOrchestrator(
            StructureAgent(github),
            DependencyAgent(github),
            DocsAgent(github),
        )
        risk = RiskOrchestrator(
            SecurityAgent(github, reviewer=security_reviewer),
            MaintenanceAgent(github),
            LicenseAgent(github),
        )
        return await TopOrchestrator(code, risk).analyze(repository)
    finally:
        await github.aclose()


def _trace_tree(report: Report) -> Tree:
    root = Tree(
        f"[bold]Top / due-diligence[/bold] — {report.total_seconds:.3f}s "
        f"({report.code.status}/{report.risk.status})"
    )
    for branch in ("code", "risk"):
        branch_tree = root.add(f"[cyan]Suborchestrator / {branch}[/cyan]")
        for item in report.trace:
            if item.level == "specialist" and (
                (branch == "code" and item.agent in {"structure", "dependency", "documentation"})
                or (
                    branch == "risk"
                    and item.agent in {"security", "maintenance", "license"}
                )
            ):
                branch_tree.add(
                    f"{item.agent} — {item.status} ({item.duration_seconds:.3f}s)"
                )
    return root


if __name__ == "__main__":
    app()
