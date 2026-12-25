"""Decode capacity ranges or explicit vendor quotes and validate the active sizing inputs."""

import re

from pydantic import ValidationError

from engine.optimisation import ArrayOffer, Decision, Search, StoreOffer, optimise
from engine.sizing import CapacityGrid
from engine.solar import PVSystem, Weather
from services.balance import read_series, validate_battery
from services.economics import costs_from, explain, tariff_from


def offers(text, battery=False):
    if text is None or text == "":
        return []
    if not isinstance(text, str) or len(text) > 8000:
        raise ValueError("Use up to 8,000 characters per catalogue.")
    items = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split(",")]
        if len(cells) not in (2, 4 if battery else 3) or not all(
                re.fullmatch(r"(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)", cell) for cell in cells):
            label = "Battery" if battery else "PV"
            raise ValueError(f"{label} row {n} needs size, price and optionally the power limits.")
        row = tuple(float(cell) for cell in cells)
        if not 0 < row[0] <= 1000 or any(not 0 < kw <= 1000 for kw in row[2:]):
            raise ValueError(f"Row {n} needs positive equipment ratings up to 1,000.")
        if row[1] > 1e9:
            raise ValueError(f"Row {n} exceeds the maximum supported price.")
        items.append(row)
    return items


def catalogue(arrays, stores, budget, target, pv, battery, costs):
    panels = offers(arrays)
    if not panels:
        if not costs.pv_cost:
            raise ValueError("Enter a PV quote. Specify zero explicitly in the list for existing equipment.")
        panels = [(pv.capacity_kwp, costs.pv_cost)]
    packs = offers(stores, True)
    if packs and battery is None:
        raise ValueError("Enable Battery Storage to compare battery quotes.")
    if battery and not packs:
        if not costs.battery_cost:
            raise ValueError("Enter a battery quote or explicitly list a zero price for existing storage.")
        packs = [(battery.capacity_kwh, costs.battery_cost)]
    return Search(
        arrays=tuple(ArrayOffer(kwp=row[0], price=row[1],
                                inverter_kw=row[2] if len(row) == 3 else pv.inverter_kw) for row in panels),
        batteries=tuple(StoreOffer(kwh=row[0], price=row[1],
                                   charge_kw=row[2] if len(row) == 4 else battery.charge_kw,
                                   discharge_kw=row[3] if len(row) == 4 else battery.discharge_kw)
                        for row in packs),
        budget=budget, minimum_pct=target,
    )


def range_search(grid, budget, target, pv, battery):
    grid = CapacityGrid.model_validate(grid)
    if grid.battery and not battery:
        raise ValueError("Enable Battery Storage to search battery sizes.")
    for label, axis in (("PV", grid.pv), ("battery", grid.battery)):
        if axis and axis.rate is None:
            raise ValueError(f"Enter a {label} unit price. Enter zero explicitly for a fixed price.")
    return Search(
        grid=grid, budget=budget, minimum_pct=target,
        arrays=tuple(ArrayOffer(kwp=k, price=grid.pv.price(k), inverter_kw=pv.inverter_kw)
                     for k in grid.pv.sizes()),
        batteries=tuple(StoreOffer(kwh=k, price=grid.battery.price(k), charge_kw=battery.charge_kw,
                                   discharge_kw=battery.discharge_kw)
                        for k in grid.battery.sizes()) if grid.battery else (),
    )


def run_search(arrays, stores, budget, target, load, weather, system, settings, plan, finance, grid=None, decision=None):
    if not load or not weather:
        raise ValueError("Load Household Demand and matching historical Solar Resource weather first.")
    if not plan or not finance:
        raise ValueError("Enable Electricity Tariffs and Costs and Finance before sizing.")
    try:
        demand = read_series(load)
        resource = Weather.model_validate_json(weather)
        pv = PVSystem.model_validate(system)
        battery = validate_battery(settings)
        tariff, costs = tariff_from(plan), costs_from(finance)
        search = (range_search(grid, budget, target, pv, battery) if grid is not None else
                  catalogue(arrays, stores, budget, target, pv, battery, costs))
        if decision is not None:
            search = search.model_copy(update={"decision": Decision.model_validate(decision)})
        return optimise(demand, resource, pv, battery, tariff, costs, search)
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None
