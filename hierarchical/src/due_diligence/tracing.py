import logging
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

LOGGER = logging.getLogger("due_diligence")
P = ParamSpec("P")
R = TypeVar("R")


def configure_tracing(
    enabled: bool, applicationinsights_connection_string: str | None = None
) -> None:
    if enabled and not isinstance(trace.get_tracer_provider(), TracerProvider):
        provider = TracerProvider()
        exporter = None
        if applicationinsights_connection_string:
            try:
                from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter

                exporter = AzureMonitorTraceExporter(
                    connection_string=applicationinsights_connection_string
                )
            except ImportError as exc:
                raise RuntimeError(
                    "Install the 'telemetry' extra to export traces to Application Insights"
                ) from exc
        provider.add_span_processor(SimpleSpanProcessor(exporter or ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)


def traced(name: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            tracer = trace.get_tracer(__name__)
            with tracer.start_as_current_span(name):
                return await function(*args, **kwargs)  # type: ignore[misc]

        return wrapped  # type: ignore[return-value]

    return decorate
