"""Lightweight logging with optional OpenTelemetry handoff."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from time import perf_counter

LOGGER = logging.getLogger("bicep_supervisor")

try:
    from opentelemetry import trace
except ImportError:
    trace = None


def configure(verbose: bool = False) -> None:
    """Configure console logging without requiring OpenTelemetry."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


@contextmanager
def span(name: str) -> Iterator[None]:
    """Yield a timed span; use an OpenTelemetry tracer when installed."""
    started = perf_counter()
    LOGGER.debug("Starting %s", name)
    otel_span = trace.get_tracer(__name__).start_as_current_span(name) if trace else nullcontext()
    with otel_span:
        try:
            yield
        finally:
            LOGGER.debug("Finished %s in %.3fs", name, perf_counter() - started)
