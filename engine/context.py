"""Compact, immutable assumptions for one evaluated period."""

from typing import Literal

from pydantic import AwareDatetime, Field

from engine.balance import Battery, Inputs
from engine.finance import Costs
from engine.solar import PVSystem, Site
from engine.tariffs import Tariff


class RunContext(Inputs):
    start: AwareDatetime
    end: AwareDatetime
    demand_kwh: float = Field(ge=0)
    demand_minutes: int = Field(ge=1, le=60)
    weather_minutes: int = Field(ge=1, le=60)
    intervals: int = Field(gt=0)
    source: Literal["CSV", "ERA5"]
    site: Site | None
    system: PVSystem | None
    battery: Battery | None
    tariff: Tariff | None
    costs: Costs | None
    partial: bool = False
