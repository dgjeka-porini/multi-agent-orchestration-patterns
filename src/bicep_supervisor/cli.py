"""Typer/Rich command-line interface."""

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import IntPrompt, Prompt
from rich.table import Table
from pydantic import ValidationError

from .agents.judge import JudgeAgent
from .agents.maker import MakerAgent
from .bicep_cli import BicepCLI, BicepNotFoundError
from .config import get_settings
from .models import Decision
from .supervisor.gates import gate_passed, judge_passed
from .supervisor.runner import Supervisor, validate_bicep
from .tracing import configure

app = typer.Typer(help="Generate and supervise Azure Bicep with a maker-checker pattern.")
console = Console()


def _compiler() -> BicepCLI:
    try:
        return BicepCLI()
    except BicepNotFoundError as error:
        console.print(f"[red]Prerequisite error:[/red] {error}")
        raise typer.Exit(1) from error


def _settings_error(error: ValidationError) -> None:
    missing = ", ".join(str(item["loc"][-1]) for item in error.errors())
    console.print(
        "[red]Missing or invalid Foundry configuration.[/red] "
        f"Set: {missing}. See .env.example."
    )
    raise typer.Exit(1) from error


def _print_results(results: list[object], verbose: bool = True) -> None:
    if not verbose:
        return
    table = Table(title="Supervisor checks")
    table.add_column("Check")
    table.add_column("Result")
    table.add_column("Message")
    for result in results:
        table.add_row(
            result.name,  # type: ignore[attr-defined]
            "[green]PASS[/green]" if result.passed else "[red]FAIL[/red]",  # type: ignore[attr-defined]
            result.message,  # type: ignore[attr-defined]
        )
    console.print(table)


def _escalate(code: str, feedback: str) -> tuple[str, str | None]:
    console.print(
        Panel.fit(
            f"[bold]Automatic attempts exhausted[/bold]\n\n{feedback}\n\n"
            f"[cyan]Last Bicep[/cyan]\n{code}",
            title="Human escalation",
            border_style="yellow",
        )
    )
    choice = IntPrompt.ask(
        "Choose: [1] approve anyway  [2] provide feedback and retry once  [3] abort",
        choices=["1", "2", "3"],
        default="3",
    )
    if choice == 1:
        return "approve", None
    if choice == 2:
        return "retry", Prompt.ask("Feedback for the one final retry")
    return "abort", None


@app.command()
def generate(
    request: Annotated[str, typer.Argument(help="Natural-language Bicep request")],
    max_attempts: Annotated[int | None, typer.Option("--max-attempts", min=1)] = None,
    skip_judge: Annotated[bool, typer.Option("--skip-judge")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Generate and supervise Bicep, retrying only for reported problems."""
    configure(verbose)
    compiler = _compiler()
    try:
        settings = get_settings()
    except ValidationError as error:
        _settings_error(error)
    max_attempts = max_attempts or settings.max_attempts
    maker = MakerAgent(settings)
    judge = None if skip_judge else JudgeAgent(settings)
    supervisor = Supervisor(maker, judge, compiler=compiler, escalation=_escalate)
    try:
        output = asyncio.run(
            supervisor.generate(
                request,
                max_attempts=max_attempts,
                skip_judge=skip_judge,
            )
        )
        console.print(f"[green]Approved output:[/green] {output.resolve()}")
        if verbose:
            show_log(output)
    except (RuntimeError, ValueError) as error:
        console.print(f"[red]Generation did not complete:[/red] {error}")
        raise typer.Exit(1) from error


@app.command()
def validate(
    path: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    skip_judge: Annotated[bool, typer.Option("--skip-judge")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Run the supervisor gates on an existing Bicep file."""
    compiler = _compiler()
    judge = None
    if not skip_judge:
        try:
            judge = JudgeAgent(get_settings())
        except ValidationError as error:
            _settings_error(error)
    rules, verdict = asyncio.run(
        validate_bicep(
            path,
            f"Validate existing file {path}",
            judge,
            compiler=compiler,
            skip_judge=skip_judge,
        )
    )
    _print_results(rules, verbose=True)
    if verdict:
        console.print(
            f"Judge: score {verdict.score}/10, "
            f"{'[green]PASS[/green]' if verdict.passed else '[red]FAIL[/red]'}"
        )
        for issue in verdict.issues:
            console.print(f"- {issue.message}")
    if not gate_passed(rules) or not judge_passed(verdict, skipped=skip_judge):
        raise typer.Exit(1)


@app.command("show-log")
def show_log(path: Annotated[Path, typer.Argument(exists=True, file_okay=False)]) -> None:
    """Print a saved iteration history."""
    log_path = path / "iterations.json"
    if not log_path.exists():
        raise typer.BadParameter(f"No iterations.json in {path}")
    iterations = json.loads(log_path.read_text(encoding="utf-8"))
    for item in iterations:
        console.print(
            Panel.fit(
                f"Decision: [bold]{item['decision']}[/bold]\n"
                f"Code hash: {item['code_hash']}\n"
                f"Duration: {item['duration_seconds']:.3f}s\n"
                f"Feedback: {item['feedback_sent'] or 'None'}",
                title=f"Attempt {item['attempt']}",
            )
        )
        table = Table(show_header=True)
        table.add_column("Check")
        table.add_column("Result")
        table.add_column("Message")
        for result in item["rule_results"]:
            table.add_row(result["name"], "PASS" if result["passed"] else "FAIL", result["message"])
        console.print(table)
        if item.get("judge_verdict"):
            console.print(f"Judge: {json.dumps(item['judge_verdict'], indent=2)}")
    if iterations and iterations[-1]["decision"] == Decision.ESCALATE:
        console.print("[yellow]This run required human escalation.[/yellow]")


if __name__ == "__main__":
    app()
