"""Typer and Rich command-line interface."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table
from rich.tree import Tree

from travel_planner.agents.hub import TripOrchestrator
from travel_planner.config import get_settings
from travel_planner.models import PlanResult, TraceEventRecord
from travel_planner.tracing import configure_observability

app = typer.Typer(
    name="travel-planner",
    help="Hub-and-spoke travel planner powered by Microsoft Foundry.",
    no_args_is_help=True,
)
console = Console()
LOGGER = logging.getLogger(__name__)


@app.callback()
def main() -> None:
    """Coordinate specialized travel-planning spokes."""


def _render_trace(events: list[TraceEventRecord]) -> Tree:
    root = Tree("[bold cyan]TripOrchestrator trace[/]")
    for event in events:
        if event.kind == "decision":
            branch = root.add(f"[yellow]decision[/] {event.name}")
        else:
            style = "red" if event.error else "green"
            branch = root.add(
                f"[{style}]{event.name}[/] ({event.duration_seconds:.3f}s)"
            )
        if event.arguments:
            branch.add(f"[dim]arguments:[/] {_safe_result(event.arguments)}")
        branch.add(
            f"[dim]{'error' if event.error else 'result'}:[/] "
            f"{event.error or _safe_result(event.result)}"
        )
    return root


def _render_summary(result: PlanResult) -> Table:
    summary = result.trace
    table = Table(title="Trace summary", show_header=False)
    table.add_row("Spokes called", ", ".join(summary.spokes_called) or "none")
    table.add_row("Parallel groups", str(summary.parallel_groups))
    table.add_row("Budget retries", str(summary.retries))
    table.add_row("Total time", f"{summary.total_time_seconds:.3f}s")
    if summary.input_tokens is not None:
        table.add_row(
            "Tokens",
            f"{summary.input_tokens} input / {summary.output_tokens} output",
        )
    else:
        table.add_row("Tokens", "not reported by provider")
    table.add_row(
        "Degradations",
        "; ".join(
            f"{failure.spoke}: {failure.reason}" for failure in summary.failures
        )
        or "none",
    )
    return table


def _safe_result(value: object) -> str:
    if hasattr(value, "model_dump_json"):
        return str(value.model_dump_json())  # type: ignore[no-untyped-call]
    text = str(value)
    return text if len(text) <= 1_000 else f"{text[:997]}..."


async def _plan(request: str, verbose: bool) -> PlanResult:
    settings = get_settings()
    connection_string = (
        settings.application_insights_connection_string.get_secret_value()
        if settings.application_insights_connection_string
        else None
    )
    configure_observability(verbose, connection_string)
    orchestrator = TripOrchestrator(settings)
    return await orchestrator.plan(request)


@app.command()
def plan(
    request: Annotated[str, typer.Argument(help="Natural-language trip request")],
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Show every hub and spoke decision."),
    ] = False,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write final Markdown to this path."),
    ] = None,
) -> None:
    """Create a weather- and budget-aware day-by-day itinerary."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        result = asyncio.run(_plan(request, verbose))
    except (ValidationError, ValueError) as error:
        console.print(f"[bold red]Configuration or planning error:[/] {error}")
        raise typer.Exit(code=2) from error
    except Exception as error:
        LOGGER.exception("Planning failed")
        console.print(f"[bold red]Planning failed:[/] {error}")
        raise typer.Exit(code=1) from error

    if verbose:
        console.print(_render_trace(result.trace.events))
    console.print(Markdown(result.markdown))
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(f"{result.markdown.rstrip()}\n", encoding="utf-8")
        console.print(f"[green]Wrote[/] {output}")
    console.print(_render_summary(result))


if __name__ == "__main__":
    app()
