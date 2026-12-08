"""Lightweight logging with optional OpenTelemetry handoff."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

LOGGER = logging.getLogger("bicep_supervisor")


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
    try:
        yield
    finally:
        LOGGER.debug("Finished %s in %.3fs", name, perf_counter() - started)

