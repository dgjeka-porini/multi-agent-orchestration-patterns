"""Deterministic budget spoke backed by local cost profiles."""

from __future__ import annotations

import json
from datetime import date, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

from travel_planner.models import (
    AccommodationTier,
    BudgetBreakdown,
    BudgetReport,
)

_TIERS: tuple[AccommodationTier, ...] = ("mid", "budget")


class BudgetAgent:
    """Estimate costs from a local, reviewable JSON data set."""

    name = "BudgetAgent"

    def __init__(self, profiles_path: Path | None = None) -> None:
        path = profiles_path or self._default_profiles_path()
        self._profiles: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _default_profiles_path() -> Path:
        packaged = files("travel_planner").joinpath("data/cost_profiles.json")
        if isinstance(packaged, Path) and packaged.exists():
            return packaged
        return Path(__file__).resolve().parents[3] / "data" / "cost_profiles.json"

    async def run(
        self,
        destination: str,
        origin: str,
        start_date: date,
        end_date: date,
        budget: float,
        tier: AccommodationTier = "mid",
        retries: int = 0,
    ) -> BudgetReport:
        """Calculate an itemized estimate for one proposed trip shape."""
        city = destination.casefold()
        if city not in self._profiles:
            raise ValueError(
                f"No cost profile for {destination!r}; supported cities: "
                f"{', '.join(sorted(self._profiles))}."
            )
        profile = self._profiles[city]
        origin_key = origin.casefold()
        travel_cost = profile["travel_from"].get(origin_key)
        if travel_cost is None:
            raise ValueError(
                f"No travel estimate from {origin!r} to {destination!r}."
            )

        trip_days = (end_date - start_date).days + 1
        nights = max(trip_days - 1, 0)
        breakdown = BudgetBreakdown(
            travel=float(travel_cost),
            accommodation=float(profile["accommodation_per_night"][tier] * nights),
            food=float(profile["daily_food"] * trip_days),
            local_transport=float(profile["daily_transport"] * trip_days),
        )
        total = round(
            breakdown.travel
            + breakdown.accommodation
            + breakdown.food
            + breakdown.local_transport,
            2,
        )
        return BudgetReport(
            destination=destination,
            origin=origin,
            nights=nights,
            tier=tier,
            breakdown=breakdown,
            total=total,
            budget=budget,
            within_budget=total <= budget,
            overrun=round(max(total - budget, 0), 2),
            retries=retries,
        )

    async def plan_with_retries(
        self,
        destination: str,
        origin: str,
        start_date: date,
        end_date: date,
        budget: float,
        max_retries: int = 2,
    ) -> BudgetReport:
        """Try a cheaper tier, then one fewer night, with a strict retry cap."""
        retries = 0
        tier: AccommodationTier = _TIERS[0]
        proposed_end = end_date
        while True:
            report = await self.run(
                destination,
                origin,
                start_date,
                proposed_end,
                budget,
                tier,
                retries,
            )
            if report.within_budget or retries >= min(max_retries, 2):
                return report
            retries += 1
            if retries == 1:
                tier = "budget"
            else:
                proposed_end = max(
                    start_date, proposed_end - timedelta(days=1)
                )
