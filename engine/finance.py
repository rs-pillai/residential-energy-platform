"""Unlevered, real annual project cash flows against grid-only supply."""

from dataclasses import dataclass
from typing import Annotated, Self

import numpy as np
import pandas as pd
from pydantic import Field, model_validator

from engine.balance import Balance, Inputs, dispatch
from engine.tariffs import Pricing

Cost = Annotated[float, Field(ge=0, le=1e9)]
Period = Annotated[int, Field(ge=1, le=100)]


class Costs(Inputs):
    price_year: int = Field(ge=1900, le=2100)
    years: int = Field(ge=1, le=50)
    discount_pct: float = Field(ge=-10, le=100)
    escalation_pct: float = Field(ge=-20, le=30)
    export_growth_pct: float | None = Field(default=None, ge=-20, le=30)
    degradation_pct: float = Field(ge=0, le=10)
    pv_cost: Cost
    installation: Cost
    battery_cost: Cost
    grant: Cost
    annual_pv: Cost
    annual_battery: Cost
    inverter_cost: Cost
    inverter_every: Period
    replacement_cost: Cost
    battery_every: Period

    @property
    def export_growth(self) -> float:
        return self.escalation_pct if self.export_growth_pct is None else self.export_growth_pct

    def price_factors(self, year: int) -> tuple[float, float]:
        return ((1 + self.escalation_pct / 100) ** (year - 1),
                (1 + self.export_growth / 100) ** (year - 1))

    def investment(self, storage: bool) -> float:
        return self.pv_cost + self.installation + (self.battery_cost if storage else 0) - self.grant

    def expenses(self, year: int, storage: bool) -> tuple[float, float]:
        maintenance = self.annual_pv + (self.annual_battery if storage else 0)
        replacement = 0.
        if year < self.years:
            if year % self.inverter_every == 0:
                replacement += self.inverter_cost
            if storage and year % self.battery_every == 0:
                replacement += self.replacement_cost
        return maintenance, replacement

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.investment(True) < 0:
            raise ValueError("The upfront grant exceeds installed cost.")
        return self


@dataclass(frozen=True)
class Projection:
    annual: pd.DataFrame

    @property
    def npv(self) -> float:
        return float(self.annual.cumulative_pv.iloc[-1])

    @property
    def export_income_pv(self) -> float:
        """Present value of positive payments. Negative charges stay in both cases."""
        return float(self.annual.discounted_export_income.sum())

    def payback(self, *, discounted: bool) -> int | None:
        """First non-negative year-end after which the balance stays non-negative."""
        column = self.annual.cumulative_pv if discounted else self.annual.cumulative_cash
        negative = np.flatnonzero(column.to_numpy() < -1e-9)
        year = int(negative[-1] + 1) if negative.size else 0
        return year if year < len(column) else None


def project(balance: Balance, pricing: Pricing, costs: Costs) -> Projection:
    """Repeat the reference chronology. Re-dispatch after scaling AC generation."""
    if not pricing.full_year:
        raise ValueError("Investment analysis needs one full local year starting at midnight.")
    storage = balance.battery is not None
    investment = costs.investment(storage)
    if investment < 0:
        raise ValueError("The grant exceeds the cost of the enabled equipment.")
    f, rates = balance.intervals, pricing.rates
    if not f.index.equals(rates.index):
        raise ValueError("Project pricing must match the energy intervals.")
    rows = [(0, -investment, 0., 0., 0., 0.)]
    current = f
    for year in range(1, costs.years + 1):
        if year > 1 and (storage or costs.degradation_pct):
            scaled = f[["minutes", "demand_kwh", "pv_kwh"]].copy()
            scaled["pv_kwh"] *= (1 - costs.degradation_pct / 100) ** (year - 1)
            current = dispatch(scaled, balance.battery, current.soc_end_kwh.iloc[-1],
                               export_limit_kw=balance.export_limit_kw).intervals
        # The identical standing charge cancels in the difference each year.
        buy_factor, sell_factor = costs.price_factors(year)
        saving = ((current.demand_kwh - current.import_kwh) * rates.import_per_kwh * buy_factor
                  + current.export_kwh * rates.export_per_kwh * sell_factor).sum()
        income = (current.export_kwh * rates.positive_export_per_kwh).sum() * sell_factor
        maintenance, replacement = costs.expenses(year, storage)
        rows.append((year, 0., saving, -maintenance, -replacement, income))
    table = pd.DataFrame(rows, columns=["year", "upfront", "bill_saving", "maintenance", "replacements", "export_income"])
    table["net_cash"] = table[["upfront", "bill_saving", "maintenance", "replacements"]].sum(axis=1)
    table["present_value"] = table.net_cash / (1 + costs.discount_pct / 100) ** table.year
    table["cumulative_cash"] = table.net_cash.cumsum()
    table["cumulative_pv"] = table.present_value.cumsum()
    table["discounted_export_income"] = table.export_income / (1 + costs.discount_pct / 100) ** table.year
    return Projection(table)
