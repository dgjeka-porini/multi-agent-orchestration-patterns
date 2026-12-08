"""Pydantic contracts shared by the hub and spoke agents."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

AccommodationTier = Literal["budget", "mid", "premium"]


class TripRequest(BaseModel):
    """Structured facts extracted from the user's request."""

    destination: str
    origin: str
    start_date: date
    end_date: date
    budget: float = Field(gt=0)


class DailyWeather(BaseModel):
    """A single day's weather summary."""

    date: date
    temperature_max_c: float
    temperature_min_c: float
    precipitation_mm: float
    weather_code: int


class WeatherReport(BaseModel):
    """Weather forecast or clearly labelled historical climate estimate."""

    destination: str
    source: Literal["forecast", "historical_archive"]
    estimate_label: str | None = None
    daily: list[DailyWeather]


class BudgetBreakdown(BaseModel):
    """Itemized trip costs in EUR."""

    travel: float
    accommodation: float
    food: float
    local_transport: float


class BudgetReport(BaseModel):
    """Deterministic budget estimate and constraint result."""

    destination: str
    origin: str
    nights: int = Field(ge=0)
    tier: AccommodationTier
    breakdown: BudgetBreakdown
    total: float
    budget: float
    within_budget: bool
    overrun: float
    retries: int = Field(ge=0, le=2)


class Activity(BaseModel):
    """One proposed itinerary activity."""

    name: str
    description: str
    estimated_cost_eur: float = Field(ge=0)
    weather_sensitive: bool = False


class ActivitiesReport(BaseModel):
    """Weather- and budget-aware activity suggestions."""

    destination: str
    tier: AccommodationTier
    activities: list[Activity]


class SpokeFailure(BaseModel):
    """A spoke failure represented in a degraded plan."""

    spoke: str
    reason: str


class ResearchResult(BaseModel):
    """Parallel weather and activities fan-in result."""

    weather: WeatherReport | None = None
    activities: ActivitiesReport | None = None
    failures: list[SpokeFailure] = Field(default_factory=list)


class TraceEventRecord(BaseModel):
    """Serializable detail for one verbose trace event."""

    kind: str
    name: str
    arguments: dict[str, object] = Field(default_factory=dict)
    duration_seconds: float
    result: str | None = None
    error: str | None = None


class TraceSummary(BaseModel):
    """Runtime summary displayed after a plan."""

    spokes_called: list[str] = Field(default_factory=list)
    parallel_groups: int = 0
    retries: int = 0
    total_time_seconds: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    failures: list[SpokeFailure] = Field(default_factory=list)
    events: list[TraceEventRecord] = Field(default_factory=list)


class PlanResult(BaseModel):
    """Final response plus diagnostics for the CLI."""

    markdown: str
    budget: BudgetReport | None = None
    research: ResearchResult
    trace: TraceSummary
