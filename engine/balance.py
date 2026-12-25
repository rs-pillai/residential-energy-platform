"""Interval alignment, AC energy balance and self-consumption dispatch."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Literal, Self

import numpy as np
import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from engine.solar import PVSystem, Site


class Inputs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, allow_inf_nan=False)


class EnergySeries(Inputs):
    """A compact regular time axis. Values are AC energy for each half-open interval."""

    source: Literal["Demand", "ERA5", "PVGIS", "CSV"]
    description: str = Field(max_length=800)
    # Keep the actual generation assumptions attached to the AC vector.
    system: PVSystem | None = None
    site: Site | None = None
    start: AwareDatetime
    minutes: int = Field(ge=1, le=60)
    kwh: tuple[Annotated[float, Field(ge=0)], ...] = Field(min_length=2, max_length=110_000)

    @property
    def end(self):
        return self.start + timedelta(minutes=self.minutes * len(self.kwh))

    @model_validator(mode="after")
    def check_axis(self) -> Self:
        if self.start.utcoffset() != timedelta(0) or self.start.second or self.start.microsecond:
            raise ValueError("Use whole UTC minutes.")
        if not 1900 <= self.start.year <= 2100 or self.end.year > 2101:
            raise ValueError("Use data within the solar model date range.")
        if sum(self.kwh) > 1e12:
            raise ValueError("Total energy exceeds the residential model range. Check units.")
        return self


class Battery(Inputs):
    capacity_kwh: float = Field(gt=0, le=1000)
    charge_kw: float = Field(gt=0, le=1000)
    discharge_kw: float = Field(gt=0, le=1000)
    charge_pct: float = Field(gt=0, le=100)
    discharge_pct: float = Field(gt=0, le=100)
    min_pct: float = Field(ge=0, lt=100)
    initial_pct: float = Field(ge=0, le=100)
    max_pct: float = Field(gt=0, le=100)

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if self.min_pct >= self.max_pct:
            raise ValueError("Minimum charge must be below maximum charge.")
        if not self.min_pct <= self.initial_pct <= self.max_pct:
            raise ValueError("Initial charge must lie within the operating limits.")
        return self

    @property
    def usable_kwh(self) -> float:
        return self.capacity_kwh * (self.max_pct - self.min_pct) / 100

    @property
    def round_trip_pct(self) -> float:
        return self.charge_pct * self.discharge_pct / 100


def align(demand: EnergySeries, pv: EnergySeries, *, overlap_only: bool = False) -> pd.DataFrame:
    """Split at every source boundary, retaining the finer of the two changes."""
    if demand.source != "Demand" or pv.source == "Demand":
        raise ValueError("Select a demand profile and a PV generation profile.")
    if pv.source == "PVGIS":
        raise ValueError("A typical year cannot be matched to measured demand. "
                         "Load historical ERA5 or matching CSV weather.")
    start, end = max(demand.start, pv.start), min(demand.end, pv.end)
    if start >= end:
        raise ValueError("No UTC overlap. Choose weather and demand covering the same dates.")
    if (start != demand.start or end != demand.end) and not overlap_only:
        raise ValueError("PV covers only part of the demand. Load matching weather or "
                         "select the overlapping period explicitly.")
    # Work in integer minutes from the common start to avoid floating point time drift.
    def boundaries(series):
        offset = (series.start - start) // timedelta(minutes=1)
        return offset + np.arange(len(series.kwh) + 1) * series.minutes

    load_edges, solar_edges = boundaries(demand), boundaries(pv)
    edges = np.union1d(load_edges, solar_edges)
    edges = edges[(edges >= 0) & (edges <= (end - start) // timedelta(minutes=1))]
    durations = np.diff(edges)

    def split(series, axis):
        indices = (edges[:-1] - axis[0]) // series.minutes
        return np.asarray(series.kwh)[indices] * (durations / series.minutes)

    index = pd.DatetimeIndex(pd.Timestamp(start) + pd.to_timedelta(edges[:-1], unit="min"),
                             name="timestamp")
    return pd.DataFrame({"minutes": durations, "demand_kwh": split(demand, load_edges),
                         "pv_kwh": split(pv, solar_edges)}, index=index)


@dataclass(frozen=True)
class Balance:
    intervals: pd.DataFrame
    battery: Battery | None
    export_limit_kw: float | None = None

    @property
    def self_consumption(self) -> float | None:
        """PV retained on site, including energy charged, divided by PV generated."""
        f = self.intervals
        total = f.pv_kwh.sum()
        return float((f.direct_kwh + f.charge_kwh).sum() / total) if total else None

    @property
    def self_sufficiency(self) -> float | None:
        """Demand met by PV, excluding delivered energy attributed to opening stock."""
        f = self.intervals
        total = f.demand_kwh.sum()
        supplied = f.direct_kwh + (f.discharge_kwh - f.initial_to_load_kwh)
        return float(supplied.sum() / total) if total else None


def simulate(demand: EnergySeries, pv: EnergySeries, battery: Battery | None = None,
             *, overlap_only: bool = False) -> Balance:
    """Serve demand first, charge from surplus and discharge only to cover deficits."""
    return dispatch(align(demand, pv, overlap_only=overlap_only), battery,
                    export_limit_kw=pv.system.export_limit_kw if pv.system else None)


def limit_exports(surplus, hours, limit_kw):
    """Limit net injections after on-site use. Zero is a non-export connection."""
    return surplus if limit_kw is None else np.minimum(surplus, hours * limit_kw)


def dispatch(aligned: pd.DataFrame, battery: Battery | None,
             opening_kwh: float | None = None, *, export_limit_kw: float | None = None) -> Balance:
    """Dispatch another reference year with optional carried inventory."""
    f = aligned[["minutes", "demand_kwh", "pv_kwh"]].copy()
    direct = np.minimum(f.demand_kwh, f.pv_kwh)
    deficit = f.demand_kwh - direct
    surplus = f.pv_kwh - direct
    f["direct_kwh"] = direct
    f["baseline_import_kwh"] = deficit
    durations = f.minutes / 60
    f["baseline_export_kwh"] = limit_exports(surplus, durations, export_limit_kw)
    f["baseline_curtailed_kwh"] = surplus - f.baseline_export_kwh

    charge, discharge, losses, opening, closing, initial_load = np.zeros((6, len(f)))
    if battery is not None:
        low = battery.capacity_kwh * battery.min_pct / 100
        high = battery.capacity_kwh * battery.max_pct / 100
        soc = battery.capacity_kwh * battery.initial_pct / 100
        if opening_kwh is not None:
            if not low <= opening_kwh <= high:
                raise ValueError("Opening inventory lies outside the battery limits.")
            soc = opening_kwh
        eta_c, eta_d = battery.charge_pct / 100, battery.discharge_pct / 100
        # Attribute opening inventory first so it never counts as this period's solar.
        initial_ac = (soc - low) * eta_d
        for i, (extra, need, hours) in enumerate(zip(surplus, deficit, f.minutes / 60)):
            opening[i] = soc
            if extra > 0:
                charge[i] = min(extra, battery.charge_kw * hours, (high - soc) / eta_c)
                soc += charge[i] * eta_c
                losses[i] = charge[i] * (1 - eta_c)
            elif need > 0:
                discharge[i] = min(need, battery.discharge_kw * hours, (soc - low) * eta_d)
                initial_load[i] = min(initial_ac, discharge[i])
                initial_ac -= initial_load[i]
                withdrawn = discharge[i] / eta_d
                soc -= withdrawn
                losses[i] = withdrawn - discharge[i]
            # Avoid a machine-rounding excursion at an exactly binding limit.
            soc = min(high, max(low, soc))
            closing[i] = soc

    f["charge_kwh"], f["discharge_kwh"] = charge, discharge
    f["import_kwh"] = deficit - discharge
    f["export_kwh"] = limit_exports(surplus - charge, durations, export_limit_kw)
    f["curtailed_kwh"] = surplus - charge - f.export_kwh
    f["loss_kwh"] = losses
    f["soc_start_kwh"], f["soc_end_kwh"] = opening, closing
    f["initial_to_load_kwh"] = initial_load
    if not np.allclose(f.pv_kwh + f.import_kwh + opening,
                       f.demand_kwh + f.export_kwh + f.curtailed_kwh + losses + closing, rtol=1e-11, atol=1e-10):
        raise ArithmeticError("The energy balance failed to close.")
    return Balance(f, battery, export_limit_kw)
