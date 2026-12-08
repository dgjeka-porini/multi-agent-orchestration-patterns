import asyncio
import logging
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

from due_diligence.agents.dependency import DependencyAgent
from due_diligence.agents.docs import DocumentationAgent
from due_diligence.agents.license import LicenseAgent
from due_diligence.agents.maintenance import MaintenanceAgent
from due_diligence.agents.security import SecurityAgent
from due_diligence.config import get_settings
from due_diligence.contracts import RepositoryRef
from due_diligence.github_client import GitHubClient
from due_diligence.orchestrators.code_analysis import CodeAnalysisOrchestrator
from due_diligence.orchestrators.risk import RiskOrchestrator
from due_diligence.orchestrators.top import TopOrchestrator
from due_diligence.tracing import configure_tracing

app = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()


@app.command()
def analyze(
    owner: Annotated[str, typer.Argument(help="GitHub repository owner")],
    repo: Annotated[str, typer.Argument(help="GitHub repository name")],
    output: Annotated[Path | None, typer.Option("--output", "-o")] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print the versioned JSON contract")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Analyze a public or token-accessible GitHub repository."""
    if verbose:
        logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    configure_tracing(settings.tracing_enabled)
    report = asyncio.run(_analyze(owner, repo))
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            report.model_dump_json(indent=2) if json_output else report.markdown,
            encoding="utf-8",
        )
        console.print(f"Wrote [green]{output}[/green]")
    elif json_output:
        console.print(report.model_dump_json(indent=2), markup=False)
    else:
        console.print(Markdown(report.markdown))


async def _analyze(owner: str, repo: str):
    github = GitHubClient(get_settings())
    try:
        code = CodeAnalysisOrchestrator(
            DependencyAgent(github),
            DocumentationAgent(github),
            MaintenanceAgent(github),
        )
        risk = RiskOrchestrator(SecurityAgent(github), LicenseAgent(github))
        return await TopOrchestrator(code, risk).analyze(RepositoryRef(owner=owner, name=repo))
    finally:
        await github.aclose()


if __name__ == "__main__":
    app()
