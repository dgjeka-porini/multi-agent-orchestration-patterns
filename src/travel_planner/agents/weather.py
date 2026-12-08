"""Weather spoke wrapping the Open-Meteo tool."""

from datetime import date

from travel_planner.models import WeatherReport
from travel_planner.tools.open_meteo import OpenMeteoClient


class WeatherAgent:
    """Fetch weather facts without making up missing values."""

    name = "WeatherAgent"

    def __init__(self, client: OpenMeteoClient | None = None) -> None:
        self._client = client or OpenMeteoClient()

    async def run(
        self, destination: str, start_date: date, end_date: date
    ) -> WeatherReport:
        """Return a dated report for the requested destination."""
        return await self._client.weather_for_dates(
            destination, start_date, end_date
        )

