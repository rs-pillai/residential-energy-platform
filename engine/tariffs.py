"""Local civil-time prices applied to UTC AC energy flows."""

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, Self

import numpy as np
import pandas as pd
from pydantic import Field, model_validator

from engine.balance import Balance, Inputs

Rate = Annotated[float, Field(ge=-10000, le=10000)]
Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
DAYS = {"Daily": range(7), "Weekdays": range(5), "Weekends": range(5, 7)}


def minute(clock: str) -> int:
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


class Band(Inputs):
    days: Literal["Daily", "Weekdays", "Weekends"]
    start: Clock
    end: Clock
    import_rate: Rate
    export_rate: Rate


class Tariff(Inputs):
    """Rates in hundredths of a currency unit, inclusive of user-supplied taxes."""

    currency: Literal["GBP", "EUR", "USD"]
    zone: Literal["Europe/London", "UTC"]
    import_rate: Rate
    export_rate: Rate
    daily: float = Field(ge=0, le=100000)
    valid_from: date | None = None
    valid_to: date | None = None
    bands: tuple[Band, ...] = Field(default=(), max_length=3)

    def schedule(self) -> np.ndarray:
        """A weekly wall-clock lookup. Overnight bands belong to the start day."""
        rates = np.tile([self.import_rate, self.export_rate], (7 * 1440, 1))
        occupied = np.zeros(len(rates), dtype=bool)
        for band in self.bands:
            start, end = minute(band.start), minute(band.end)
            if start == end:
                raise ValueError("A time band needs different start and end times.")
            for day in DAYS[band.days]:
                slots = (day * 1440 + start + np.arange((end - start) % 1440)) % len(rates)
                if occupied[slots].any():
                    raise ValueError("Time bands overlap. Check overnight and weekend times.")
                occupied[slots] = True
                rates[slots] = (band.import_rate, band.export_rate)
        return rates.reshape(7, 1440, 2)

    def changes(self) -> tuple[np.ndarray, np.ndarray]:
        """Keep just transitions and the two ends of the local pricing week."""
        rates = self.schedule().reshape(-1, 2)
        transitions = np.flatnonzero(np.any(np.diff(rates, axis=0), axis=1)) + 1
        edges = np.r_[0, transitions, len(rates)]
        return edges, rates[np.minimum(edges, len(rates)-1)]

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.valid_from and self.valid_to and self.valid_from > self.valid_to:
            raise ValueError("Tariff end date precedes its start date.")
        self.schedule()
        return self


@dataclass(frozen=True)
class Pricing:
    rates: pd.DataFrame
    full_year: bool


def price_intervals(balance: Balance, tariff: Tariff) -> Pricing:
    """Minute-weighted prices, including clock changes and partial standing days."""
    f = balance.intervals
    local = f.index.tz_convert(tariff.zone)
    end = local[-1] + pd.Timedelta(minutes=int(f.minutes.iloc[-1]))
    if ((tariff.valid_from and local[0].date() < tariff.valid_from)
            or (tariff.valid_to and (end - pd.Timedelta(minutes=1)).date() > tariff.valid_to)):
        raise ValueError("Tariff dates must cover all simulated local dates.")
    # Prefix sums integrate any sub-hour band without expanding a year to minute rows.
    schedule = tariff.schedule()
    # Isolate positive payments before averaging across signed price bands.
    schedule = np.concatenate([schedule, np.maximum(schedule[:, :, 1:], 0.)], axis=2)
    cumulative = np.pad(schedule.cumsum(axis=1), ((0, 0), (1, 0), (0, 0)))
    duration = f.minutes.to_numpy()
    first = np.minimum(duration, 60 - f.index.minute.to_numpy())

    def part(times, minutes):
        day = times.day_of_week.to_numpy()
        start = times.hour.to_numpy() * 60 + times.minute.to_numpy()
        costs = cumulative[day, start + minutes] - cumulative[day, start]
        midnight = times.normalize()
        tomorrow = midnight + pd.DateOffset(days=1)
        day_minutes = (tomorrow - midnight).total_seconds().to_numpy() / 60
        return costs, minutes / day_minutes

    # UK and UTC offset changes fall on UTC hour boundaries. Each aligned
    # interval lasts at most one hour, so at most two pieces are required.
    prices, days = part(local, first)
    crosses = first < duration
    if crosses.any():
        after = local[crosses] + pd.to_timedelta(first[crosses], unit="min")
        extra, fractions = part(after, duration[crosses] - first[crosses])
        prices[crosses] += extra
        days[crosses] += fractions
    rates = pd.DataFrame(prices / duration[:, None] / 100, index=f.index,
                         columns=["import_per_kwh", "export_per_kwh", "positive_export_per_kwh"])
    rates["standing_cost"] = days * tariff.daily / 100
    full_year = local[0] == local[0].normalize() and end == local[0] + pd.DateOffset(years=1)
    return Pricing(rates, full_year)


def bills(balance: Balance, pricing: Pricing) -> pd.DataFrame:
    """Separate import charges and signed export credits for every comparison."""
    f, rates = balance.intervals, pricing.rates
    if not f.index.equals(rates.index):
        raise ValueError("Billing intervals must match the energy balance.")
    out = rates.copy()
    out["grid_import_cost"] = f.demand_kwh * rates.import_per_kwh
    out["pv_import_cost"] = f.baseline_import_kwh * rates.import_per_kwh
    out["pv_export_credit"] = f.baseline_export_kwh * rates.export_per_kwh
    out["system_import_cost"] = f.import_kwh * rates.import_per_kwh
    out["system_export_credit"] = f.export_kwh * rates.export_per_kwh
    out["grid_bill"] = out.grid_import_cost + out.standing_cost
    out["pv_bill"] = out.pv_import_cost + out.standing_cost - out.pv_export_credit
    out["system_bill"] = out.system_import_cost + out.standing_cost - out.system_export_credit
    out["bill_saving"] = out.grid_bill - out.system_bill
    return out
