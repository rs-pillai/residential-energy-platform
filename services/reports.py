"""Tab-local run snapshots and rectangular, unrounded CSV exports."""

from csv import writer
from io import StringIO
from typing import Literal

import pandas as pd

from engine.balance import Inputs
from engine.context import RunContext
from engine.optimisation import GOALS, Solution, below_floor, npv_floor
from services.balance import read_series
from services.economics import Analysis, analyse


class Simulation(Inputs):
    """Keep only the source vectors and settings used by this successful run."""

    load: str
    pv: str
    battery: dict | None
    selection: list[Literal["overlap"]]
    tariff: dict | None
    costs: dict | None

    def replay(self) -> tuple[Analysis, RunContext]:
        run = analyse(self.load, self.pv, self.battery, self.selection, self.tariff, self.costs)
        demand, solar = read_series(self.load), read_series(self.pv)
        f = run.balance.intervals
        start = f.index[0]
        end = f.index[-1] + pd.Timedelta(minutes=int(f.minutes.iloc[-1]))
        ctx = RunContext(start=start, end=end, demand_kwh=f.demand_kwh.sum(), intervals=len(f),
                         demand_minutes=demand.minutes, weather_minutes=solar.minutes,
                         source=solar.source, site=solar.site, system=solar.system,
                         battery=run.balance.battery, tariff=run.tariff, costs=run.costs,
                         partial=start != demand.start or end != demand.end)
        return run, ctx


def assumptions(c: RunContext, sizing=False):
    """For sizing, capacities, power limits and purchase quotes belong to each row."""
    fields = dict(start_utc=c.start.isoformat(), end_utc_exclusive=c.end.isoformat(),
                  demand_minutes=c.demand_minutes, weather_minutes=c.weather_minutes,
                  aligned_intervals=c.intervals, weather_source=c.source, partial_coverage=c.partial,
                  dispatch="PV surplus only", rate_units="hundredths of currency per kWh or day")
    if c.site:
        fields.update(c.site.model_dump())
    if c.system:
        fields.update(c.system.model_dump(exclude={"capacity_kwp", "inverter_kw"} if sizing else set()))
    if c.battery:
        fields.update(c.battery.model_dump(exclude={"capacity_kwh", "charge_kw", "discharge_kw"}
                                          if sizing else set()))
        if sizing:
            fields["initial_pct"] = c.battery.min_pct
    if c.tariff:
        fields.update(c.tariff.model_dump(exclude={"bands"}))
        for i, band in enumerate(c.tariff.bands, 1):
            fields.update({f"band_{i}_{k}": v for k, v in band.model_dump().items()})
    if c.costs:
        fields.update(c.costs.model_dump(exclude={"pv_cost", "battery_cost"} if sizing else set()))
    return fields


def summary(run: Analysis):
    balance = run.balance
    f = balance.intervals
    data = f.drop(columns=["minutes", "soc_start_kwh", "soc_end_kwh"]).sum().to_dict()
    data.update(soc_start_kwh=f.soc_start_kwh.iloc[0], soc_end_kwh=f.soc_end_kwh.iloc[-1])
    for key in ("self_consumption", "self_sufficiency"):
        ratio = getattr(balance, key)
        data[key+"_pct"] = None if ratio is None else 100*ratio
    if run.charges is not None:
        data.update(run.charges.drop(columns=["import_per_kwh", "export_per_kwh", "positive_export_per_kwh"]).sum().to_dict())
    if run.projection:
        p = run.projection
        data.update(npv=p.npv, npv_without_income=p.npv-p.export_income_pv, export_income_pv=p.export_income_pv,
                    investment=-p.annual.upfront.iloc[0],
                    simple_payback_year=p.payback(discounted=False),
                    discounted_payback_year=p.payback(discounted=True))
    return data


def simulation_csv(run: Analysis, context: RunContext) -> str:
    """One header. Filter on record_type to recover each table without mixed totals."""
    frame = run.balance.intervals
    if run.charges is not None:
        frame = frame.join(run.charges)
    annual = run.projection.annual if run.projection else None
    columns = list(frame.columns)
    if annual is not None:
        columns.extend(k for k in annual.columns if k not in columns)
    stream = StringIO()
    out = writer(stream)
    out.writerow(["record_type", "key", "value", "timestamp_utc", *columns])
    for kind, data in (("assumption", assumptions(context)), ("summary", summary(run))):
        for k, v in data.items():
            out.writerow([kind, k, v, "", *([""] * len(columns))])
    if annual is not None:
        for row in annual.to_dict("records"):
            out.writerow(["cash_flow", "", "", "", *(row.get(k) for k in columns)])
    padding = [""] * (len(columns)-len(frame.columns))
    for t, values in zip(frame.index.strftime("%Y-%m-%dT%H:%MZ"), frame.itertuples(index=False, name=None)):
        out.writerow(["interval", "", "", t, *values, *padding])
    return stream.getvalue()


def rows(solution: Solution):
    floor = npv_floor(solution.designs, solution.search)
    for i, design in enumerate(solution.designs):
        a, b = design.array, design.storage
        reasons = design.violations(solution.search)
        if not reasons and below_floor(design, floor):
            reasons.append("Below NPV floor")
        yield dict(status="Selected" if i == solution.winner else ", ".join(reasons) or "Eligible",
                   pv_kwp=a.kwp if a else 0, battery_kwh=b.kwh if b else 0,
                   investment=design.investment, npv=design.npv, npv_without_income=design.npv_without_income,
                   consumption_pct=design.consumption_pct,
                   **design.model_dump(exclude={"array", "storage", "investment", "npv"}),
                   inverter_kw=a.inverter_kw if a else 0, pv_price=a.price if a else 0,
                   battery_price=b.price if b else 0, charge_kw=b.charge_kw if b else 0,
                   discharge_kw=b.discharge_kw if b else 0)


def optimisation_csv(result: Solution) -> str:
    decision = result.search.decision
    common = dict(currency=result.currency, min_consumption_pct=decision.min_consumption_pct,
                  npv_allowance=decision.npv_allowance, best_tariff_npv=result.best("npv").npv,
                  best_no_income_npv=result.best("npv_without_income").npv_without_income,
                  price_year=result.price_year, years=result.years,
                  budget=result.search.budget, target_pct=result.search.minimum_pct,
                  objective=GOALS[decision.goal], solver="HiGHS", options_evaluated=len(result.designs),
                  feasible_count=result.feasible_count, pv_offers=len(result.search.arrays),
                  battery_offers=len(result.search.batteries))
    grid = result.search.grid
    common["search_mode"] = "capacity_ranges" if grid else "quotes"
    if grid:
        for name, axis in (("pv", grid.pv), ("battery", grid.battery)):
            if axis:
                common.update({f"{name}_range_{k}": v for k, v in axis.model_dump().items()})
    if result.context:
        common.update(assumptions(result.context, sizing=True), demand_kwh=result.context.demand_kwh)
    return pd.DataFrame([{**row, **common} for row in rows(result)]).to_csv(index=False)
