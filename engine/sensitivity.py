"""Deterministic one-at-a-time sensitivity using the same physical and bill models."""

from dataclasses import dataclass, replace
from math import isclose
from typing import Literal, Self

import numpy as np
from pydantic import AwareDatetime, Field, model_validator

from engine.balance import Battery, EnergySeries, Inputs, simulate
from engine.finance import Costs, project
from engine.solar import PVSystem, Weather, generate
from engine.tariffs import Tariff, bills, price_intervals

# Only expose continuous fields whose meaning is unambiguous for a sweep.
PARAMETERS = {
    "load.scale": ("Demand scale", "% of profile"),
    "pv.capacity_kwp": ("PV capacity", "kWp"),
    "pv.inverter_kw": ("Inverter limit", "kW"),
    "pv.tilt_deg": ("Roof tilt", "°"),
    "pv.azimuth_deg": ("Azimuth", "°"),
    "pv.losses_pct": ("Other DC losses", "%"),
    "pv.efficiency_pct": ("Inverter efficiency", "%"),
    "battery.capacity_kwh": ("Battery capacity", "kWh"),
    "battery.charge_kw": ("Charge limit", "kW"),
    "battery.discharge_kw": ("Discharge limit", "kW"),
    "battery.charge_pct": ("Charge efficiency", "%"),
    "battery.discharge_pct": ("Discharge efficiency", "%"),
    "tariff.import_rate": ("Standard import rate", "minor/kWh"),
    "tariff.export_rate": ("Standard export credit", "minor/kWh"),
    "tariff.daily": ("Standing charge", "minor/day"),
    "costs.pv_cost": ("PV and inverter cost", "money"),
    "costs.battery_cost": ("Battery purchase cost", "money"),
    "costs.installation": ("Installation cost", "money"),
    "costs.annual_pv": ("PV maintenance", "money/year"),
    "costs.discount_pct": ("Real discount rate", "%"),
    "costs.escalation_pct": ("Real import rate growth", "%/year"),
    "costs.degradation_pct": ("PV output decline", "%/year"),
}


class Sweep(Inputs):
    parameter: str
    low: float
    high: float
    points: int = Field(ge=2, le=21)

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.parameter not in PARAMETERS:
            raise ValueError("Select a supported parameter.")
        if self.low >= self.high:
            raise ValueError("Minimum must be smaller than maximum.")
        return self

    def levels(self, reference: float) -> list[float]:
        values = np.linspace(self.low, self.high, self.points)
        if len(np.unique(values)) != self.points:
            raise ValueError("Choose a wider range to give distinct values.")
        # Include the exact reference once, even outside the requested range.
        nearest = int(np.argmin(abs(values - reference)))
        levels = values.tolist()
        if isclose(levels[nearest], reference, rel_tol=1e-12, abs_tol=1e-12):
            levels[nearest] = reference
        else:
            levels.append(reference)
        return sorted(levels)


class Point(Inputs):
    value: float
    reference: bool
    demand_kwh: float
    pv_kwh: float
    import_kwh: float
    export_kwh: float
    loss_kwh: float
    self_consumption_pct: float | None
    self_sufficiency_pct: float | None
    bill: float | None = None
    savings: float | None = None
    npv: float | None = None


class Study(Inputs):
    sweep: Sweep
    currency: Literal["GBP", "EUR", "USD"] | None
    price_year: int | None
    years: int | None
    start: AwareDatetime
    end: AwareDatetime
    rows: tuple[Point, ...] = Field(min_length=2, max_length=22)

    @property
    def coverage(self):
        return f"{self.start:%d %b %Y %H:%M} – {self.end:%d %b %Y %H:%M} UTC"

    @model_validator(mode="after")
    def check_reference(self) -> Self:
        if sum(r.reference for r in self.rows) != 1:
            raise ValueError("A study needs one reference case.")
        return self


@dataclass(frozen=True)
class Case:
    demand: EnergySeries
    generation: EnergySeries
    pv: PVSystem
    weather: Weather
    battery: Battery | None
    tariff: Tariff | None
    costs: Costs | None
    overlap_only: bool

    def variant(self, key: str, value: float) -> "Case":
        group, field = key.split(".")
        if group == "load":
            if not 0 <= value <= 1000:
                raise ValueError("Use a demand scale of 0–1,000%.")
            energy = tuple(v * (value / 100) for v in self.demand.kwh)
            scaled = EnergySeries(**{**self.demand.model_dump(), "kwh": energy})
            return replace(self, demand=scaled)
        model = getattr(self, group)
        if model is None:
            raise ValueError(f"Enable {group} before varying this parameter.")
        updated = type(model).model_validate({**model.model_dump(), field: value})
        return replace(self, **{group: updated})

    def evaluate(self, value: float, reference: bool, regenerate: bool):
        solar = self.generation
        if regenerate:
            ac = generate(self.weather, self.pv).intervals.ac_kwh
            solar = EnergySeries(source=self.weather.source, description=self.weather.provenance,
                                 start=self.weather.starts[0], minutes=self.weather.minutes,
                                 kwh=tuple(ac), system=self.pv)
        balance = simulate(self.demand, solar, self.battery, overlap_only=self.overlap_only)
        f = balance.intervals
        bill = saving = npv = None
        if self.tariff:
            pricing = price_intervals(balance, self.tariff)
            charges = bills(balance, pricing)
            bill, saving = charges.system_bill.sum(), charges.bill_saving.sum()
            if self.costs and pricing.full_year:
                npv = project(balance, pricing, self.costs).npv
        consumption, sufficiency = balance.self_consumption, balance.self_sufficiency
        return Point(
            value=value, reference=reference, demand_kwh=f.demand_kwh.sum(), pv_kwh=f.pv_kwh.sum(),
            import_kwh=f.import_kwh.sum(), export_kwh=f.export_kwh.sum(), loss_kwh=f.loss_kwh.sum(),
            self_consumption_pct=None if consumption is None else 100 * consumption,
            self_sufficiency_pct=None if sufficiency is None else 100 * sufficiency,
            bill=bill, savings=saving, npv=npv,
        )


def study(case: Case, sweep: Sweep) -> Study:
    key = sweep.parameter
    group, field = key.split(".")
    if case.costs and not case.tariff:
        raise ValueError("Enable Electricity Tariffs for investment analysis.")
    if key == "costs.battery_cost" and not case.battery:
        raise ValueError("Enable Battery Storage before varying its purchase cost.")
    if group != "load" and getattr(case, group) is None:
        raise ValueError(f"Enable {group} before varying this parameter.")
    base = 100. if group == "load" else getattr(getattr(case, group), field)
    levels = sweep.levels(base)
    reference = case.evaluate(base, True, False)
    if group == "costs" and reference.npv is None:
        raise ValueError("Cost sensitivity needs one full local year starting at midnight.")
    rows = []
    for level in levels:
        if level == base:
            rows.append(reference)
        else:
            variant = case.variant(key, level)
            rows.append(variant.evaluate(level, False, group == "pv"))
    start = max(case.demand.start, case.generation.start)
    end = min(case.demand.end, case.generation.end)
    return Study(sweep=sweep, rows=tuple(rows), currency=case.tariff.currency if case.tariff else None,
                 price_year=case.costs.price_year if case.costs else None,
                 years=case.costs.years if case.costs else None,
                 start=start, end=end)
