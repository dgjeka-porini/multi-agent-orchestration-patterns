"""Small async client for Open-Meteo geocoding and weather endpoints."""

from datetime import date, timedelta
from typing import Any

import httpx

from travel_planner.models import DailyWeather, WeatherReport

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
_DAILY_FIELDS = (
    "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"
)


class OpenMeteoClient:
    """Fetch forecasts and historical climate estimates without an API key."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def weather_for_dates(
        self, destination: str, start_date: date, end_date: date
    ) -> WeatherReport:
        """Return a forecast, or prior-year archive data when too far ahead."""
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=15.0)
        try:
            location = await self._geocode(client, destination)
            forecast_window = (start_date - date.today()).days <= 16
            if forecast_window:
                source = "forecast"
                requested_start, requested_end = start_date, end_date
                url = FORECAST_URL
                label = None
            else:
                source = "historical_archive"
                requested_start = start_date.replace(year=start_date.year - 1)
                requested_end = end_date.replace(year=end_date.year - 1)
                url = ARCHIVE_URL
                label = "climate estimate (same dates in the previous year)"

            payload = await self._get_weather(
                client,
                url,
                float(location["latitude"]),
                float(location["longitude"]),
                requested_start,
                requested_end,
            )
            daily = self._parse_daily(payload, date_shift=start_date - requested_start)
            return WeatherReport(
                destination=destination,
                source=source,
                estimate_label=label,
                daily=daily,
            )
        finally:
            if owns_client:
                await client.aclose()

    async def _geocode(
        self, client: httpx.AsyncClient, destination: str
    ) -> dict[str, Any]:
        response = await client.get(
            GEOCODING_URL,
            params={"name": destination, "count": 1, "language": "en", "format": "json"},
        )
        response.raise_for_status()
        results = response.json().get("results") or []
        if not results:
            raise ValueError(f"No Open-Meteo location found for {destination!r}.")
        return results[0]

    async def _get_weather(
        self,
        client: httpx.AsyncClient,
        url: str,
        latitude: float,
        longitude: float,
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:
        response = await client.get(
            url,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "daily": _DAILY_FIELDS,
                "timezone": "auto",
            },
        )
        response.raise_for_status()
        payload = response.json()
        if "daily" not in payload:
            raise ValueError("Open-Meteo returned no daily weather data.")
        return payload

    @staticmethod
    def _parse_daily(
        payload: dict[str, Any], date_shift: timedelta
    ) -> list[DailyWeather]:
        daily = payload["daily"]
        dates = daily["time"]
        maxima = daily["temperature_2m_max"]
        minima = daily["temperature_2m_min"]
        precipitation = daily["precipitation_sum"]
        codes = daily["weather_code"]
        return [
            DailyWeather(
                date=date.fromisoformat(day) + date_shift,
                temperature_max_c=float(maximum),
                temperature_min_c=float(minimum),
                precipitation_mm=float(rain),
                weather_code=int(code),
            )
            for day, maximum, minimum, rain, code in zip(
                dates, maxima, minima, precipitation, codes, strict=True
            )
        ]

