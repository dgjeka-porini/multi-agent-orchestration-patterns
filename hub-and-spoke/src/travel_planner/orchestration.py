"""Resilient fan-out, fan-in, and retry orchestration for the spokes."""

from __future__ import annotations

import asyncio
from datetime import date
from time import perf_counter
from typing import Any, Protocol

from travel_planner.models import (
    AccommodationTier,
    ActivitiesReport,
    BudgetReport,
    ResearchResult,
    SpokeFailure,
    TripRequest,
    WeatherReport,
)
from travel_planner.tracing import TraceRecorder


class WeatherSpoke(Protocol):
    """Weather spoke surface used by orchestration and tests."""

    async def run(
        self, destination: str, start_date: date, end_date: date
    ) -> WeatherReport: ...


class BudgetSpoke(Protocol):
    """Budget spoke surface used by orchestration and tests."""

    async def plan_with_retries(
        self,
        destination: str,
        origin: str,
        start_date: date,
        end_date: date,
        budget: float,
        max_retries: int = 2,
    ) -> BudgetReport: ...


class ActivitiesSpoke(Protocol):
    """Activities spoke surface used by orchestration and tests."""

    async def run(
        self,
        destination: str,
        start_date: str,
        end_date: str,
        tier: str,
        weather_summary: str = "not yet available",
    ) -> ActivitiesReport: ...


def _failure_reason(error: BaseException) -> str:
    if isinstance(error, asyncio.TimeoutError):
        return "timed out"
    return str(error) or type(error).__name__


async def _timed_call(
    name: str,
    operation: Any,
    *,
    arguments: dict[str, Any],
    timeout_seconds: float,
    trace: TraceRecorder,
) -> tuple[Any | None, SpokeFailure | None]:
    started = perf_counter()
    try:
        result = await asyncio.wait_for(operation, timeout=timeout_seconds)
    except (Exception, asyncio.CancelledError) as error:
        reason = _failure_reason(error)
        trace.record_call(
            name,
            arguments=arguments,
            duration=perf_counter() - started,
            error=reason,
        )
        return None, SpokeFailure(spoke=name, reason=reason)
    trace.record_call(
        name,
        arguments=arguments,
        duration=perf_counter() - started,
        result=result,
    )
    return result, None


async def research_destination(
    destination: str,
    start_date: date,
    end_date: date,
    tier: AccommodationTier,
    *,
    weather_spoke: WeatherSpoke,
    activities_spoke: ActivitiesSpoke,
    timeout_seconds: float,
    trace: TraceRecorder,
) -> ResearchResult:
    """Fan out to weather and activities, then fan in with partial results."""
    trace.record_parallel_group()
    weather_task = _timed_call(
        "WeatherAgent",
        weather_spoke.run(destination, start_date, end_date),
        arguments={
            "destination": destination,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        timeout_seconds=timeout_seconds,
        trace=trace,
    )
    activities_task = _timed_call(
        "ActivitiesAgent",
        activities_spoke.run(
            destination,
            start_date.isoformat(),
            end_date.isoformat(),
            tier,
            (
                "Use the trip dates and destination; include indoor fallbacks. "
                "The hub will reconcile these suggestions with verified weather."
            ),
        ),
        arguments={
            "destination": destination,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "tier": tier,
        },
        timeout_seconds=timeout_seconds,
        trace=trace,
    )
    (weather, weather_failure), (activities, activities_failure) = (
        await asyncio.gather(weather_task, activities_task)
    )
    failures = [
        failure
        for failure in (weather_failure, activities_failure)
        if failure is not None
    ]
    return ResearchResult(
        weather=weather,
        activities=activities,
        failures=failures,
    )


class OrchestrationRunner:
    """Run all spoke work with strict timeouts and bounded retries."""

    def __init__(
        self,
        weather_spoke: WeatherSpoke,
        budget_spoke: BudgetSpoke,
        activities_spoke: ActivitiesSpoke,
        *,
        timeout: float = 20.0,
        max_budget_retries: int = 2,
    ) -> None:
        self.weather_spoke = weather_spoke
        self.budget_spoke = budget_spoke
        self.activities_spoke = activities_spoke
        self.timeout = timeout
        self.max_budget_retries = min(max_budget_retries, 2)

    async def run(
        self, request: TripRequest, trace: TraceRecorder
    ) -> tuple[ResearchResult, BudgetReport | None]:
        """Run research and budget work concurrently and degrade on failure."""
        research_task = research_destination(
            request.destination,
            request.start_date,
            request.end_date,
            "mid",
            weather_spoke=self.weather_spoke,
            activities_spoke=self.activities_spoke,
            timeout_seconds=self.timeout,
            trace=trace,
        )
        budget_task = _timed_call(
            "BudgetAgent",
            self.budget_spoke.plan_with_retries(
                request.destination,
                request.origin,
                request.start_date,
                request.end_date,
                request.budget,
                self.max_budget_retries,
            ),
            arguments={
                "destination": request.destination,
                "origin": request.origin,
                "start_date": request.start_date.isoformat(),
                "end_date": request.end_date.isoformat(),
                "budget": request.budget,
                "max_retries": self.max_budget_retries,
            },
            timeout_seconds=self.timeout,
            trace=trace,
        )
        research, (budget, budget_failure) = await asyncio.gather(
            research_task, budget_task
        )
        if budget_failure is not None:
            research.failures.append(budget_failure)
        return research, budget
