"""LLM spoke for weather- and budget-aware activity suggestions."""

from typing import Any

from agent_framework import Agent

from travel_planner.models import ActivitiesReport


class ActivitiesAgent:
    """Generate structured activities through Microsoft Foundry."""

    name = "ActivitiesAgent"

    def __init__(self, agent: Agent) -> None:
        self._agent = agent

    @property
    def agent(self) -> Agent:
        """Expose the framework agent for hub agent-as-tool registration."""
        return self._agent

    async def run(
        self,
        destination: str,
        start_date: str,
        end_date: str,
        tier: str,
        weather_summary: str = "not yet available",
    ) -> ActivitiesReport:
        """Suggest destination activities in the required structured format."""
        prompt = (
            f"Destination: {destination}\nDates: {start_date} to {end_date}\n"
            f"Budget tier: {tier}\nWeather context: {weather_summary}\n"
            "Suggest a concise, realistic mix of indoor and outdoor activities. "
            "Estimated costs must be rough EUR values, not reservations."
        )
        response = await self._agent.run(
            prompt, options={"response_format": ActivitiesReport}
        )
        value: Any = response.value
        if not isinstance(value, ActivitiesReport):
            raise ValueError("ActivitiesAgent did not return an ActivitiesReport.")
        return value
