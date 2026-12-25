"""Validate tab state and build an isolated sensitivity case without provider calls."""

import numpy as np
from pydantic import ValidationError

from engine.balance import Battery
from engine.finance import Costs

from engine.sensitivity import Case, PARAMETERS, Sweep, study
from engine.solar import PVSystem, Weather, generate
from engine.tariffs import Tariff
from services.balance import read_series, validate_battery
from services.economics import costs_from, explain, tariff_from


def parameter_bounds(key):
    """Use the validated field limits to seed the range controls."""
    if key == "load.scale":
        return 0, 1000
    group, field = key.split(".")
    model = {"pv": PVSystem, "battery": Battery, "costs": Costs, "tariff": Tariff}[group]
    limits = model.model_json_schema()["properties"][field]
    upper = limits.get("maximum")
    if upper is None:
        upper = limits["exclusiveMaximum"] - .01
    return limits.get("minimum", 0), upper


def reference_value(key, battery, tariff, costs, system):
    if not isinstance(key, str) or key not in PARAMETERS:
        raise ValueError("Choose a parameter.")
    group, field = key.split(".")
    if group == "load":
        return 100.
    model = {"pv": system, "battery": battery, "tariff": tariff, "costs": costs}[group]
    if not isinstance(model, dict) or type(model.get(field)) not in (int, float):
        page = {"pv": "Solar Resource", "battery": "Battery Storage",
                "tariff": "Electricity Tariffs", "costs": "Costs and Finance"}[group]
        raise ValueError(f"Complete the settings in {page} first.")
    return model[field]


def run_study(key, low, high, points, overlap, load, solar, battery, tariff, costs, weather, system):
    if not load or not solar or not weather:
        raise ValueError("Load Household Demand and matching Solar Resource weather in this tab first.")
    if overlap not in ([], ["overlap"]):
        raise ValueError("Select a valid coverage policy.")
    try:
        sweep = Sweep(parameter=key, low=low, high=high, points=points)
        case = Case(read_series(load), read_series(solar), PVSystem.model_validate(system),
                    Weather.model_validate_json(weather), validate_battery(battery),
                    tariff_from(tariff), costs_from(costs), bool(overlap))
        if ((case.generation.system and case.generation.system.export_limit_kw != case.pv.export_limit_kw)
                or case.generation.source != case.weather.source or case.generation.start != case.weather.starts[0]
                or case.generation.minutes != case.weather.minutes
                or len(case.generation.kwh) != len(case.weather.starts)):
            raise ValueError("PV profile and weather do not match. Reload Solar Resource.")
        # A rapid settings change may leave the previous PV series in flight.
        # Verify that the reference is consistent before comparing variants.
        expected = generate(case.weather, case.pv).intervals.ac_kwh
        if not np.allclose(expected, case.generation.kwh, atol=1e-12, rtol=1e-10):
            raise ValueError("PV settings and generation differ. Wait for Solar Resource to update.")
        return study(case, sweep)
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None
