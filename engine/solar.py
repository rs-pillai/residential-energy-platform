"""Fixed-tilt PV from interval weather. All times and calendar bins are UTC."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Literal

import numpy as np
import pandas as pd
import pvlib
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Inputs(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", allow_inf_nan=False)


class Site(Inputs):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class PVSystem(Inputs):
    capacity_kwp: float = Field(gt=0, le=1000)
    inverter_kw: float = Field(gt=0, le=1000)
    tilt_deg: float = Field(ge=0, le=90)
    azimuth_deg: float = Field(ge=0, lt=360)
    losses_pct: float = Field(ge=0, lt=100)
    efficiency_pct: float = Field(gt=0, le=100)
    gamma_pct_c: float = Field(ge=-1, le=0)
    # Point-of-connection limit, enforced on surplus after household dispatch.
    export_limit_kw: float | None = Field(default=None, ge=0, le=1000)


Irradiance = Annotated[float, Field(ge=0, le=2000)]
Temperature = Annotated[float, Field(ge=-100, le=70)]
Wind = Annotated[float, Field(ge=0, le=150)]


class Weather(Inputs):
    site: Site
    source: Literal["CSV", "ERA5", "PVGIS"]
    provenance: str = Field(max_length=500)
    starts: tuple[AwareDatetime, ...] = Field(min_length=2, max_length=110_000)
    ghi_wm2: tuple[Irradiance, ...]
    dni_wm2: tuple[Irradiance, ...]
    dhi_wm2: tuple[Irradiance, ...]
    temp_air_c: tuple[Temperature, ...]
    wind_ms: tuple[Wind, ...]
    # PVGIS reports the irradiance sample offset from the nominal hour.
    offset_hours: float | None = Field(default=None, ge=-1, le=1)

    @property
    def minutes(self) -> int:
        return int((self.starts[1] - self.starts[0]).total_seconds() / 60)

    @model_validator(mode="after")
    def check_series(self):
        if any(len(col) != len(self.starts) for col in
               (self.ghi_wm2, self.dni_wm2, self.dhi_wm2, self.temp_air_c, self.wind_ms)):
            raise ValueError("Each timestamp needs all five weather values.")
        if (self.source == "PVGIS") != (self.offset_hours is not None):
            raise ValueError("Only PVGIS requires an irradiance time offset.")
        if any(t.utcoffset() != timedelta(0) or t.second or t.microsecond
               or not 1900 <= t.year <= 2100 for t in self.starts):
            raise ValueError("Use whole UTC minutes between 1900 and 2100.")
        step = self.minutes
        if not 1 <= step <= 60 or 60 % step or self.starts[0].minute % step:
            raise ValueError("Align intervals to the UTC hour using a step that divides 60 minutes.")
        delta = timedelta(minutes=step)
        for i, (a, b) in enumerate(zip(self.starts, self.starts[1:]), 2):
            if b - a != delta:
                raise ValueError(f"Check interval {i} for a gap, duplicate or out-of-order timestamp.")
        for i, (dhi, ghi) in enumerate(zip(self.dhi_wm2, self.ghi_wm2), 1):
            if dhi > ghi + 1:
                raise ValueError(f"Diffuse exceeds global horizontal irradiance at interval {i}.")
        return self


@dataclass(frozen=True)
class Generation:
    intervals: pd.DataFrame
    hours: float
    system: PVSystem

    @property
    def capacity_kwp(self) -> float:
        return self.system.capacity_kwp

    @property
    def energy_kwh(self) -> float:
        return float(self.intervals.ac_kwh.sum())

    @property
    def yield_kwh_kwp(self) -> float:
        return self.energy_kwh / self.capacity_kwp

    @property
    def poa_kwh_m2(self) -> float:
        return float(self.intervals.poa_wm2.sum() * self.hours / 1000)

    @property
    def mean_by_hour_kw(self) -> pd.Series:
        # Steps are regular and aligned within each UTC clock hour.
        power = self.intervals.ac_kw
        return power.groupby(power.index.hour).mean().reindex(range(24))

    @property
    def monthly_kwh(self) -> pd.Series:
        return self.intervals.ac_kwh.resample("MS").sum(min_count=1)


def generate(weather: Weather, system: PVSystem) -> Generation:
    """Model one unshaded array and one inverter at the AC output boundary."""
    starts = pd.DatetimeIndex(weather.starts, name="timestamp")
    hours = weather.minutes / 60
    offset = hours / 2 if weather.offset_hours is None else weather.offset_hours
    position = pvlib.solarposition.get_solarposition(
        starts + pd.Timedelta(hours=offset), weather.site.latitude, weather.site.longitude
    )
    zenith = position.apparent_zenith.to_numpy()
    ghi = np.asarray(weather.ghi_wm2)
    # Avoid projecting direct sunlight onto a steep face from below the horizon.
    dni = np.where(zenith < 90, weather.dni_wm2, 0)
    poa = pvlib.irradiance.get_total_irradiance(
        system.tilt_deg, system.azimuth_deg, zenith, position.azimuth.to_numpy(),
        dni, ghi, np.asarray(weather.dhi_wm2), albedo=0.2, model="isotropic",
    )["poa_global"]
    # A horizontal collector measures GHI directly, even for hourly averages.
    if system.tilt_deg == 0:
        poa = ghi
    poa = np.where(ghi > 0, poa, 0)
    cell = pvlib.temperature.faiman(
        poa, np.asarray(weather.temp_air_c), np.asarray(weather.wind_ms), u0=25, u1=6.84
    )
    gross = pvlib.pvsystem.pvwatts_dc(
        poa, cell, system.capacity_kwp * 1000, system.gamma_pct_c / 100
    )
    net_dc = np.maximum(gross, 0) / 1000 * (1 - system.losses_pct / 100)
    unconstrained = net_dc * system.efficiency_pct / 100
    ac = np.minimum(unconstrained, system.inverter_kw)
    frame = pd.DataFrame({
        "ghi_wm2": ghi, "dni_wm2": weather.dni_wm2, "dhi_wm2": weather.dhi_wm2,
        "temp_air_c": weather.temp_air_c, "wind_ms": weather.wind_ms,
        "poa_wm2": poa, "cell_c": cell, "net_dc_kw": net_dc,
        "ac_kw": ac, "ac_kwh": ac * hours, "clipped_kwh": (unconstrained - ac) * hours,
    }, index=starts)
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError("The PV model returned non-finite values. Check the site and weather.")
    return Generation(frame, hours, system)
