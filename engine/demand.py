"""Validated, fixed-interval household demand. All calculations use UTC."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property
from typing import Annotated, Literal, Self

import numpy as np
import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


class ImportSettings(Schema):
    naive_zone: Literal["UTC", "Europe/London"] = "UTC"
    expected_minutes: int | None = Field(default=None, ge=1, le=60)


class Reading(Schema):
    start: datetime
    demand: Annotated[float, Field(ge=0)]


@dataclass(frozen=True)
class SeasonalDemand:
    daily_kwh: pd.Series
    energy_by_hour: pd.Series
    hours_observed: pd.Series

    @property
    def mean_by_hour_kw(self) -> pd.Series:
        return self.energy_by_hour / self.hours_observed

    @property
    def hour_shares(self) -> pd.Series | None:
        total = self.energy_by_hour.sum()
        return self.energy_by_hour / total if total else None


class HourlyDemand(Schema):
    """Compact, contiguous UTC buckets, including any partial first and last hours."""

    start: AwareDatetime
    end: AwareDatetime
    kwh: tuple[Annotated[float, Field(ge=0)], ...] = Field(min_length=1, max_length=110_001)

    @model_validator(mode="after")
    def check_coverage(self) -> Self:
        for instant in (self.start, self.end):
            if instant.utcoffset() != timedelta(0) or instant.second or instant.microsecond:
                raise ValueError("Expected UTC timestamps on whole minutes.")
        first = self.start.replace(minute=0)
        bucket_count = (self.end - first + timedelta(minutes=59)) // timedelta(hours=1)
        if self.end <= self.start or bucket_count != len(self.kwh):
            raise ValueError("Hourly energy must match the covered time range.")
        return self

    def for_months(self, months: list[int]) -> SeasonalDemand:
        """Pool matching calendar months across years after splitting at UTC boundaries."""
        if not months or any(type(m) is not int or not 1 <= m <= 12 for m in months):
            raise ValueError("Choose one or more calendar months.")
        index = pd.date_range(self.start.replace(minute=0), periods=len(self.kwh), freq="h")
        energy = pd.Series(self.kwh, index=index)
        # All interior buckets are complete because upload validation rejects gaps.
        minutes = pd.Series(60, index=index)
        minutes.iloc[0] -= self.start.minute
        if self.end.minute:
            minutes.iloc[-1] -= 60 - self.end.minute
        selected = index.month.isin(months)
        energy = energy[selected]
        hours = energy.index.hour
        return SeasonalDemand(
            daily_kwh=energy.groupby(energy.index.date).sum(),
            energy_by_hour=energy.groupby(hours).sum(),
            hours_observed=minutes[selected].groupby(hours).sum() / 60,
        )


class DemandProfile(Schema):
    readings: tuple[Reading, ...] = Field(min_length=2)
    unit: Literal["kWh", "kW"]
    settings: ImportSettings = ImportSettings()

    @cached_property
    def starts_utc(self) -> pd.DatetimeIndex:
        times = [row.start for row in self.readings]
        aware = times[0].tzinfo is not None
        for line, start in enumerate(times, start=2):
            if (start.tzinfo is not None) != aware:
                raise ValueError(f"Row {line} mixes timestamps with and without UTC offsets.")
            if start.second or start.microsecond:
                raise ValueError(f"Row {line} must start on a whole minute.")
        try:
            if aware:
                return pd.DatetimeIndex(times, tz="UTC")
            local = pd.DatetimeIndex(times).tz_localize(self.settings.naive_zone)
            return local.tz_convert("UTC")
        except (ValueError, OverflowError) as exc:
            raise ValueError(
                "Invalid, ambiguous or nonexistent local time. Supply explicit UTC "
                "offsets throughout the file, especially across clock changes."
            ) from exc

    @cached_property
    def interval_minutes(self) -> int:
        elapsed = (self.starts_utc[1:] - self.starts_utc[:-1]).total_seconds() / 60
        step = self.settings.expected_minutes or elapsed[0]
        for line, minutes in enumerate(elapsed, start=3):
            if minutes == 0:
                raise ValueError(f"Row {line} duplicates the previous timestamp.")
            if minutes < 0:
                raise ValueError(f"Row {line} is out of order. Sort by time before uploading.")
            if minutes != step:
                raise ValueError(
                    f"Row {line} has a {minutes:g}-minute interval, expected {step:g}. "
                    "Check for gaps or irregular sampling."
                )
        if not 1 <= step <= 60 or not float(step).is_integer():
            raise ValueError("Use a regular interval of 1 to 60 whole minutes.")
        return int(step)

    @model_validator(mode="after")
    def check_series(self) -> Self:
        # Force validation before exposing even a partial result.
        try:
            if self.starts_utc[0].year < 1 or self.end_utc.year > 9999:
                raise ValueError("UTC dates must fit within years 1 to 9999.")
        except (OverflowError, pd.errors.OutOfBoundsDatetime) as exc:
            raise ValueError("Timestamp outside the supported date range.") from exc
        with np.errstate(over="ignore", invalid="ignore"):
            if not np.isfinite(self.total_kwh) or not np.isfinite(self.power_kw).all():
                raise ValueError("Demand is too large to represent in kW or kWh.")
            if np.any((self.energy_kwh == 0) & (self.values > 0)):
                raise ValueError("Demand is too small to represent in kWh.")
        return self

    @property
    def end_utc(self) -> pd.Timestamp:
        return self.starts_utc[-1] + timedelta(minutes=self.interval_minutes)

    @cached_property
    def values(self) -> np.ndarray:
        values = np.fromiter((r.demand for r in self.readings), dtype=float)
        values.flags.writeable = False
        return values

    @property
    def hours(self) -> float:
        return self.interval_minutes / 60

    @property
    def energy_kwh(self) -> np.ndarray:
        return self.values if self.unit == "kWh" else self.values * self.hours

    @property
    def power_kw(self) -> np.ndarray:
        return self.values if self.unit == "kW" else self.values / self.hours

    @property
    def total_kwh(self) -> float:
        return float(self.energy_kwh.sum())

    @property
    def mean_kw(self) -> float:
        return self.total_kwh / (len(self.readings) * self.hours)

    @property
    def peak_kw(self) -> float:
        return float(self.power_kw.max())

    @property
    def weights(self) -> np.ndarray | None:
        """Unit-sum interval energy shares, undefined for zero consumption."""
        total = self.total_kwh
        return self.energy_kwh / total if total else None

    @cached_property
    def hourly_kwh(self) -> pd.Series:
        """Split straddling intervals by elapsed minutes, assuming constant power."""
        starts = self.starts_utc
        fraction = np.minimum(60 - starts.minute.to_numpy(), self.interval_minutes)
        first = self.energy_kwh * (fraction / self.interval_minutes)
        hours = starts.floor("h")
        buckets = pd.Series(first, index=hours)
        crosses = fraction < self.interval_minutes
        remainder = pd.Series(
            self.energy_kwh[crosses] - first[crosses],
            index=hours[crosses] + pd.Timedelta(hours=1),
        )
        return pd.concat([buckets, remainder]).groupby(level=0).sum()

    @property
    def hourly(self) -> HourlyDemand:
        return HourlyDemand(
            start=self.starts_utc[0].to_pydatetime(),
            end=self.end_utc.to_pydatetime(),
            kwh=tuple(self.hourly_kwh),
        )

    @property
    def daily_kwh(self) -> pd.Series:
        return self.hourly_kwh.groupby(self.hourly_kwh.index.date).sum()

    @property
    def hour_shares(self) -> pd.Series | None:
        if not self.total_kwh:
            return None
        return self.hourly_kwh.groupby(self.hourly_kwh.index.hour).sum() / self.total_kwh
