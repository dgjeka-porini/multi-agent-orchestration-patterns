"""Lightweight event tracing shared by orchestration and the CLI."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from travel_planner.models import SpokeFailure, TraceEventRecord, TraceSummary

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class TraceEvent:
    """One completed hub decision or spoke call."""

    kind: str
    name: str
    arguments: dict[str, Any]
    duration_seconds: float
    result: Any
    error: str | None = None


class TraceRecorder:
    """Collect ordered, in-memory events with low instrumentation overhead."""

    def __init__(self) -> None:
        self.events: list[TraceEvent] = []
        self.started_at = datetime.now(tz=UTC)
        self._timer = perf_counter()
        self._input_tokens = 0
        self._output_tokens = 0
        self._parallel_groups = 0

    def record_call(
        self,
        name: str,
        *,
        arguments: dict[str, Any],
        duration: float,
        result: Any = None,
        error: str | None = None,
    ) -> None:
        """Record the result of one spoke or hub call."""
        self.events.append(
            TraceEvent("call", name, arguments, duration, result, error)
        )

    def record_decision(
        self, name: str, result: str, duration: float = 0.0
    ) -> None:
        """Record a hub decision that is useful in verbose mode."""
        self.events.append(
            TraceEvent("decision", name, {}, duration, result)
        )

    def record_parallel_group(self) -> None:
        """Increment the number of fan-out/fan-in groups."""
        self._parallel_groups += 1

    def add_tokens(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        """Accumulate token usage when the provider exposes it."""
        self._input_tokens += input_tokens
        self._output_tokens += output_tokens

    def summary(
        self,
        retries: int = 0,
        failures: list[SpokeFailure] | None = None,
    ) -> TraceSummary:
        """Create the compact end-of-run summary."""
        return TraceSummary(
            spokes_called=[
                event.name
                for event in self.events
                if event.kind == "call"
            ],
            parallel_groups=self._parallel_groups,
            retries=retries,
            total_time_seconds=round(perf_counter() - self._timer, 3),
            input_tokens=self._input_tokens or None,
            output_tokens=self._output_tokens or None,
            failures=failures or [],
            events=[
                TraceEventRecord(
                    kind=event.kind,
                    name=event.name,
                    arguments=event.arguments,
                    duration_seconds=event.duration_seconds,
                    result=_stringify(event.result),
                    error=event.error,
                )
                for event in self.events
            ],
        )


def _stringify(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "model_dump_json"):
        return str(value.model_dump_json())
    return str(value)


def configure_observability(
    verbose: bool = False, application_insights_connection_string: str | None = None
) -> None:
    """Enable framework OpenTelemetry providers and console export when asked."""
    try:
        from agent_framework.observability import configure_otel_providers

        configure_otel_providers(
            service_name="travel-planner",
            enable_console_exporters=verbose,
        )
    except (ImportError, RuntimeError) as error:
        LOGGER.debug("OpenTelemetry setup was skipped: %s", error)
    if not application_insights_connection_string:
        return
    try:
        from agent_framework.observability import enable_instrumentation
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(
            connection_string=application_insights_connection_string
        )
        enable_instrumentation(enable_message_events=False)
    except (ImportError, RuntimeError) as error:
        LOGGER.warning("Application Insights setup was skipped: %s", error)
