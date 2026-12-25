"""Decode user settings, revalidate browser state and orchestrate one analysis."""

from dataclasses import dataclass
from datetime import date

import pandas as pd
from pydantic import ValidationError

from engine.balance import Balance
from engine.finance import Costs, Projection, project
from engine.tariffs import Band, Tariff, bills, price_intervals
from services.balance import run_balance


def explain(exc: ValidationError) -> str:
    issue = exc.errors(include_input=False)[0]
    key = " ".join(str(i) for i in issue["loc"]).replace("_", " ")
    reason = issue["msg"].removeprefix("Value error, ").replace("Input should", "must")
    if key in ("start", "end"):
        reason = "must use HH:MM from 00:00 to 23:59"
    labels = {"pv cost": "PV and inverter cost", "daily": "Standing charge",
              "annual pv": "PV maintenance", "annual battery": "Battery maintenance",
              "years": "Project life", "inverter every": "Inverter replacement interval",
              "battery every": "Battery replacement interval", "discount pct": "Real discount rate",
              "escalation pct": "Real unit rate growth", "degradation pct": "PV output decline"}
    return f"{labels.get(key, key.capitalize())} {reason}".strip()


def tariff_from(data) -> Tariff | None:
    if data is None:
        return None
    try:
        if not isinstance(data, dict):
            raise ValueError("Check the tariff inputs.")
        settings = data.copy()
        for field in ("valid_from", "valid_to"):
            value = settings.get(field)
            if value in (None, ""):
                settings[field] = None
            else:
                try:
                    parsed = date.fromisoformat(value)
                    if value != parsed.isoformat():
                        raise ValueError
                    settings[field] = parsed
                except (ValueError, TypeError):
                    raise ValueError("Use YYYY-MM-DD for validity dates or leave them empty.") from None
        bands = settings.pop("bands", [])
        if not isinstance(bands, list) or len(bands) > 3:
            raise ValueError("Choose up to three tariff bands.")
        validated = []
        for i, row in enumerate(bands, 1):
            try:
                validated.append(Band.model_validate(row))
            except ValidationError as exc:
                raise ValueError(f"Band {i} · {explain(exc)}") from None
        return Tariff(**settings, bands=tuple(validated))
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None


def costs_from(data) -> Costs | None:
    try:
        return None if data is None else Costs.model_validate(data)
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None


@dataclass(frozen=True)
class Analysis:
    balance: Balance
    tariff: Tariff | None
    costs: Costs | None
    charges: pd.DataFrame | None = None
    projection: Projection | None = None


def analyse(load, pv, battery, selection, tariff_data, cost_data) -> Analysis:
    tariff = tariff_from(tariff_data)
    costs = costs_from(cost_data)
    if costs and not tariff:
        raise ValueError("Enable Electricity Tariffs to calculate investment returns.")
    balance = run_balance(load, pv, battery, selection)
    result = Analysis(balance, tariff, costs)
    if not tariff:
        return result
    prices = price_intervals(balance, tariff)
    charges = bills(balance, prices)
    projection = project(balance, prices, costs) if costs and prices.full_year else None
    return Analysis(balance, tariff, costs, charges, projection)
