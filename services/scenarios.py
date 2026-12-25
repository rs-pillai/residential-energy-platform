"""Versioned portable projects. The browser owns storage, Python validates and replays."""

import base64
import binascii
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, ValidationError

from engine.balance import Battery, Inputs
from engine.finance import Costs
from engine.optimisation import Decision
from engine.sizing import CapacityGrid
from engine.solar import PVSystem, Site, Weather, generate
from engine.tariffs import Tariff
from services.balance import demand_input, solar_input, validate_battery
from services.demand import load_upload, seasonal_demand
from services.economics import analyse, costs_from, explain, tariff_from
from services.optimisation import offers
from services.solar import upload

MAX_JSON = 32 * 1024 * 1024


class Project(Inputs):
    schema_version: Literal[1, 2, 3]
    decision: Decision = Decision()
    grid: CapacityGrid | None = None
    name: str = Field(min_length=1, max_length=80)
    notes: str = Field(max_length=500)
    created: AwareDatetime
    revision: str = Field(max_length=100)
    packages: dict[str, str]
    demand_csv: str
    demand_name: str = Field(max_length=512)
    zone: Literal["UTC", "Europe/London"]
    interval: int | Literal["auto"]
    season: str
    summer: tuple[int, ...]
    winter: tuple[int, ...]
    site: Site
    solar_csv: str | None
    solar_name: str | None = Field(max_length=512)
    archive: Weather | None
    system: PVSystem
    battery: Battery | None
    tariff: Tariff | None
    costs: Costs | None
    arrays: str = Field(max_length=8000)
    stores: str = Field(max_length=8000)
    budget: float | None = Field(ge=0, le=1e9)
    target: float = Field(ge=0, le=100)


@dataclass(frozen=True)
class Profiles:
    weather: Weather
    demand: str
    generation: str


def revision():
    try:
        return subprocess.check_output(
            ["git", "describe", "--always", "--dirty"], cwd=Path(__file__).resolve().parents[1],
            stderr=subprocess.DEVNULL, timeout=2, text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def capture(name, notes, demand_csv, demand_name, zone, interval, season, summer, winter,
            weather, solar_csv, solar_name, system, battery, tariff, costs, arrays, stores, budget, target, grid=None, decision=None):
    if not demand_csv or not weather:
        raise ValueError("Load a demand CSV and matching historical weather before saving.")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Give the scenario a name.")
    try:
        w = Weather.model_validate_json(weather)
        project = Project(
            schema_version=3, grid=grid, decision=decision if decision is not None else Decision(),
            name=name.strip(), notes=notes or "", created=datetime.now(UTC),
            revision=revision(), packages={k: version(k) for k in
                                          ("numpy", "pandas", "pvlib", "pydantic", "pyomo", "highspy")},
            demand_csv=demand_csv, demand_name=demand_name, zone=zone, interval=interval,
            season=season, summer=tuple(summer or []), winter=tuple(winter or []),
            site=w.site, solar_csv=solar_csv if w.source == "CSV" else None,
            solar_name=solar_name if w.source == "CSV" else None,
            archive=w if w.source != "CSV" else None, system=PVSystem.model_validate(system),
            battery=validate_battery(battery), tariff=tariff_from(tariff), costs=costs_from(costs),
            arrays=arrays or "", stores=stores or "", budget=budget, target=target,
        )
        summary, resource = replay(project)
        if resource.weather != w:
            raise ValueError("Weather has changed. Validate it again before saving.")
        return project, summary
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None


def replay(project: Project):
    """Rebuild the numerical inputs. Never trust a result embedded in an import."""
    p = project
    if p.schema_version < 3 and (p.decision != Decision() or p.system.export_limit_kw is not None
                                 or (p.costs and p.costs.export_growth_pct is not None)):
        raise ValueError("Export and sizing preferences require a version 3 scenario.")
    if p.schema_version < 3 and (p.schema_version == 2) != (p.grid is not None):
        raise ValueError("Scenario version and sizing mode do not match.")
    if not p.name.strip():
        raise ValueError("Give the scenario a name.")
    seasonal_demand(None, p.season, list(p.summer), list(p.winter))
    profile = load_upload(p.demand_csv, p.demand_name, p.zone, None if p.interval == "auto" else p.interval)
    if p.archive is None:
        weather = upload(p.solar_csv, p.solar_name, p.site)
    else:
        weather = p.archive
        if weather.source != "ERA5" or weather.site != p.site or p.solar_csv or p.solar_name:
            raise ValueError("Use matching archived ERA5 weather or a weather CSV.")
    # A saved design may have storage turned off while keeping battery quotes
    # for a future search. Validate the lists separately from run prerequisites.
    arrays, stores = offers(p.arrays), offers(p.stores, True)
    if max(len(arrays), 1) * (1 + len(stores)) > 64:
        raise ValueError("Use at most 64 combinations in the sizing catalogue.")
    profiles = Profiles(weather, demand_input(profile), solar_input(weather, generate(weather, p.system)))
    run = analyse(profiles.demand, profiles.generation,
                  p.battery.model_dump() if p.battery else None, [],
                  p.tariff.model_dump(mode="json") if p.tariff else None,
                  p.costs.model_dump() if p.costs else None)
    summary = dict(name=p.name, notes=p.notes, created=p.created.isoformat(),
                   start=profile.starts_utc[0].isoformat(), end=profile.end_utc.isoformat(),
                   source=weather.source, demand=profile.total_kwh, pv=p.system.capacity_kwp,
                   battery=p.battery.capacity_kwh if p.battery else 0,
                   imports=float(run.balance.intervals.import_kwh.sum()),
                   currency=p.tariff.currency if p.tariff else None,
                   bill=float(run.charges.system_bill.sum()) if run.charges is not None else None,
                   npv=run.projection.npv if run.projection else None,
                   years=p.costs.years if p.costs else None, price_year=p.costs.price_year if p.costs else None,
                   revision=p.revision)
    return summary, profiles


def decode(payload):
    if not isinstance(payload, str) or len(payload) > MAX_JSON:
        raise ValueError("Choose a SolarLab scenario up to 32 MiB.")
    try:
        project = Project.model_validate_json(payload)
        summary, resource = replay(project)
        return project, summary, resource
    except ValidationError as exc:
        raise ValueError("Invalid scenario. " + explain(exc)) from None


def import_file(contents):
    if not isinstance(contents, str) or len(contents) > 4*((MAX_JSON+2)//3)+256:
        raise ValueError("Choose a scenario JSON up to 32 MiB.")
    try:
        raw = base64.b64decode(contents.partition(",")[2], validate=True)
        if len(raw) > MAX_JSON:
            raise ValueError("Scenario exceeds 32 MiB.")
        return decode(raw.decode("utf-8"))
    except (binascii.Error, UnicodeError):
        raise ValueError("Choose a valid UTF-8 scenario JSON.") from None
