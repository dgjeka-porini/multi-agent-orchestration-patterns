"""TripOrchestrator hub backed by Microsoft Foundry."""

from __future__ import annotations

from datetime import date
from typing import Any

from agent_framework import Agent, tool
from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential

from travel_planner.agents.activities import ActivitiesAgent
from travel_planner.agents.budget import BudgetAgent
from travel_planner.agents.weather import WeatherAgent
from travel_planner.config import Settings
from travel_planner.models import PlanResult, TripRequest
from travel_planner.orchestration import OrchestrationRunner, research_destination
from travel_planner.tracing import TraceRecorder

_ACTIVITIES_INSTRUCTIONS = (
    "You are ActivitiesAgent. Suggest realistic, mixed indoor and outdoor "
    "activities. Do not claim that a booking, availability, weather, or price "
    "is guaranteed. Return only the requested structured report."
)

_HUB_INSTRUCTIONS = (
    "You are TripOrchestrator, the hub for a travel-planning workflow. "
    "Extract destination, dates, budget, and origin. Use the registered spoke "
    "tools for weather, activities, and cost facts. Never invent weather or "
    "costs. If a result is missing, say so explicitly. Budget retries are "
    "enforced by the budget tool (maximum two). Produce the final itinerary as "
    "clear Markdown with day-by-day weather notes, a cost breakdown, and a "
    "short note about any retries or degradation."
)


class TripOrchestrator:
    """Hub that extracts, coordinates, and synthesizes a complete trip plan."""

    def __init__(
        self,
        settings: Settings,
        *,
        hub_agent: Agent | None = None,
        weather_agent: WeatherAgent | None = None,
        budget_agent: BudgetAgent | None = None,
        activities_agent: ActivitiesAgent | None = None,
    ) -> None:
        self._settings = settings
        self._credential = DefaultAzureCredential()
        client = FoundryChatClient(
            project_endpoint=settings.foundry_project_endpoint,
            model=settings.model_deployment_name,
            credential=self._credential,
        )
        self._weather = weather_agent or WeatherAgent()
        self._budget = budget_agent or BudgetAgent()
        if activities_agent is None:
            activities_framework_agent = Agent(
                client=client,
                name="ActivitiesAgent",
                description="Suggests realistic activities for a trip.",
                instructions=_ACTIVITIES_INSTRUCTIONS,
            )
            activities_agent = ActivitiesAgent(activities_framework_agent)
        self._activities = activities_agent
        self._runner = OrchestrationRunner(
            self._weather,
            self._budget,
            self._activities,
            timeout=settings.spoke_timeout_seconds,
            max_budget_retries=settings.max_budget_retries,
        )
        self._trace = TraceRecorder()

        if hub_agent is None:
            hub_agent = Agent(
                client=client,
                name="TripOrchestrator",
                description="Coordinates weather, budget, and activity spokes.",
                instructions=_HUB_INSTRUCTIONS,
                tools=[
                    self._weather_tool,
                    self._budget_tool,
                    self._activities.agent.as_tool(
                        name="ActivitiesAgent",
                        description=(
                            "Suggest activities for a destination, date range, "
                            "tier, and weather context."
                        ),
                    ),
                    self._research_destination_tool,
                ],
            )
        self._hub_agent = hub_agent

    @property
    def trace(self) -> TraceRecorder:
        """Return the recorder used by the current run."""
        return self._trace

    async def plan(self, text: str) -> PlanResult:
        """Extract facts, run spokes, and synthesize final Markdown."""
        request = await self._extract_request(text)
        self._trace.record_decision(
            "Extract request", request.model_dump_json()
        )
        research, budget = await self._runner.run(request, self._trace)
        final = await self._synthesize(text, request, research, budget)
        retries = budget.retries if budget else 0
        self._trace.record_decision(
            "Budget retry outcome",
            (
                f"{retries} retries; within budget: "
                f"{budget.within_budget if budget else 'unknown'}"
            ),
        )
        return PlanResult(
            markdown=final,
            budget=budget,
            research=research,
            trace=self._trace.summary(retries, research.failures),
        )

    async def _extract_request(self, text: str) -> TripRequest:
        response = await self._hub_agent.run(
            "Extract the trip request. Do not call tools. Return only the "
            f"structured fields.\n\n{text}",
            options={"response_format": TripRequest},
        )
        request: Any = response.value
        self._record_usage(response)
        if not isinstance(request, TripRequest):
            raise ValueError("TripOrchestrator could not extract a valid request.")
        return request

    async def _synthesize(
        self,
        original_text: str,
        request: TripRequest,
        research: Any,
        budget: Any,
    ) -> str:
        context = {
            "request": request.model_dump(mode="json"),
            "weather": (
                research.weather.model_dump(mode="json")
                if research.weather
                else None
            ),
            "activities": (
                research.activities.model_dump(mode="json")
                if research.activities
                else None
            ),
            "budget": budget.model_dump(mode="json") if budget else None,
            "failures": [item.model_dump() for item in research.failures],
            "original_request": original_text,
        }
        response = await self._hub_agent.run(
            "Use only the following verified tool results. Do not call tools. "
            "Produce the final day-by-day itinerary in Markdown, label any "
            "weather climate estimate, include the exact cost breakdown, and "
            "clearly state missing information after degraded spoke failures.\n\n"
            f"{context}"
        )
        self._record_usage(response)
        if not response.text.strip():
            raise ValueError("TripOrchestrator returned an empty itinerary.")
        return response.text

    def _record_usage(self, response: Any) -> None:
        usage = getattr(response, "usage_details", None)
        if usage is None:
            return
        self._trace.add_tokens(
            getattr(usage, "input_token_count", 0) or 0,
            getattr(usage, "output_token_count", 0) or 0,
        )

    @tool(name="WeatherAgent")
    async def _weather_tool(
        self, destination: str, start_date: str, end_date: str
    ) -> str:
        """Fetch verified forecast or prior-year climate data."""
        report = await self._weather.run(
            destination, date.fromisoformat(start_date), date.fromisoformat(end_date)
        )
        return report.model_dump_json()

    @tool(name="BudgetAgent")
    async def _budget_tool(
        self,
        destination: str,
        origin: str,
        start_date: str,
        end_date: str,
        budget: float,
    ) -> str:
        """Estimate a trip budget with a maximum of two cheaper retries."""
        report = await self._budget.plan_with_retries(
            destination,
            origin,
            date.fromisoformat(start_date),
            date.fromisoformat(end_date),
            budget,
            self._settings.max_budget_retries,
        )
        return report.model_dump_json()

    @tool(name="research_destination")
    async def _research_destination_tool(
        self,
        destination: str,
        start_date: str,
        end_date: str,
        tier: str = "mid",
    ) -> str:
        """Run WeatherAgent and ActivitiesAgent in parallel and return both."""
        if tier not in {"budget", "mid", "premium"}:
            tier = "mid"
        result = await research_destination(
            destination,
            date.fromisoformat(start_date),
            date.fromisoformat(end_date),
            tier,  # type: ignore[arg-type]
            weather_spoke=self._weather,
            activities_spoke=self._activities,
            timeout_seconds=self._settings.spoke_timeout_seconds,
            trace=self._trace,
        )
        return result.model_dump_json()
