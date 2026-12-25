"""Exact discrete sizing under SolarLab's existing self-consumption policy."""

from math import isclose
from threading import Lock
from typing import Annotated, Self

import numpy as np
import pyomo.environ as pe
from pydantic import Field, model_validator
from pyomo.contrib.appsi.base import TerminationCondition
from pyomo.contrib.appsi.solvers import Highs

from engine.balance import Battery, EnergySeries, Inputs, dispatch, simulate
from engine.context import RunContext
from engine.finance import Cost, Costs, project
from engine.range_dispatch import evaluate_storage
from engine.sizing import MAX_COMBINATIONS, CapacityGrid
from engine.solar import PVSystem, Weather, generate
from engine.tariffs import Tariff, bills, price_intervals

Size = Annotated[float, Field(gt=0, le=1000)]
# Pyomo's native output capture is process-wide. Serialise just the solver calls.
_SOLVE_LOCK = Lock()


class ArrayOffer(Inputs):
    kwp: Size
    price: Cost
    inverter_kw: Size


class StoreOffer(Inputs):
    kwh: Size
    price: Cost
    charge_kw: Size
    discharge_kw: Size


class Search(Inputs):
    arrays: tuple[ArrayOffer, ...] = Field(min_length=1, max_length=MAX_COMBINATIONS)
    batteries: tuple[StoreOffer, ...] = Field(max_length=MAX_COMBINATIONS-1)
    grid: CapacityGrid | None = None
    budget: Cost | None = None
    minimum_pct: float = Field(ge=0, le=100, default=0)

    @model_validator(mode="after")
    def validate_offers(self) -> Self:
        if self.grid:
            for axis, items, field in ((self.grid.pv, self.arrays, "kwp"),
                                       (self.grid.battery, self.batteries, "kwh")):
                sizes = axis.sizes() if axis else ()
                if tuple(getattr(item, field) for item in items) != sizes or any(
                        item.price != axis.price(size) for item, size in zip(items, sizes)):
                    raise ValueError("Equipment sizes and prices must match the whole capacity range.")
        elif len(self.arrays) * (1 + len(self.batteries)) > 64:
            raise ValueError("Use at most 64 PV and storage combinations, counting PV alone.")
        if any(len(set(items)) != len(items) for items in (self.arrays, self.batteries)):
            raise ValueError("Remove duplicate equipment quotes.")
        return self


class Design(Inputs):
    array: ArrayOffer | None
    storage: StoreOffer | None
    investment: float
    npv: float
    bill: float
    savings: float
    generation_kwh: float
    import_kwh: float
    export_kwh: float
    sufficiency_pct: float

    def violations(self, search: Search) -> list[str]:
        reasons = []
        if self.investment < 0:
            reasons.append("Grant exceeds cost")
        if search.budget is not None and self.investment > search.budget + 1e-8:
            reasons.append("Over budget")
        if self.sufficiency_pct + 1e-9 < search.minimum_pct:
            reasons.append("Below target")
        return reasons


class Solution(Inputs):
    search: Search
    context: RunContext | None = None
    designs: tuple[Design, ...] = Field(min_length=1, max_length=MAX_COMBINATIONS+1)
    winner: int = Field(ge=0)
    currency: str = Field(pattern="^(GBP|EUR|USD)$")
    price_year: int
    years: int

    @model_validator(mode="after")
    def check_index(self) -> Self:
        if self.winner >= len(self.designs):
            raise ValueError("Missing selected design.")
        expected = [(None, None)] + [(a, b) for a in self.search.arrays
                                   for b in (None, *self.search.batteries)]
        if [(d.array, d.storage) for d in self.designs] != expected:
            raise ValueError("Incomplete catalogue. Every equipment combination must occur once.")
        if self.designs[self.winner].violations(self.search):
            raise ValueError("The selected design violates the search limits.")
        return self

    @property
    def feasible_count(self) -> int:
        return sum(not d.violations(self.search) for d in self.designs)


def choose(designs: list[Design], search: Search) -> int:
    """Binary selection over fully simulated, mutually exclusive equipment bundles."""
    feasible = [i for i, d in enumerate(designs) if not d.violations(search)]
    if not feasible:
        raise ValueError("No option meets both limits. Increase the budget or lower the target.")
    model = pe.ConcreteModel()
    model.pick = pe.Var(range(len(designs)), domain=pe.Binary)
    model.one = pe.Constraint(expr=sum(model.pick.values()) == 1)

    def total(field):
        return sum(getattr(d, field) * model.pick[i] for i, d in enumerate(designs))

    if search.budget is not None:
        model.budget = pe.Constraint(expr=total("investment") <= search.budget)
    model.coverage = pe.Constraint(expr=total("sufficiency_pct") >= search.minimum_pct)
    model.value = pe.Objective(expr=total("npv"), sense=pe.maximize)
    solver = Highs()
    solver.config.load_solution = False
    solver.highs_options.update(threads=1, random_seed=0, mip_rel_gap=0., mip_abs_gap=0.,
                                mip_feasibility_tolerance=1e-9)
    with _SOLVE_LOCK:
        if not solver.available():
            raise ValueError("HiGHS is unavailable. Check the highspy installation.")
        result = solver.solve(model)
        if result.termination_condition != TerminationCondition.optimal:
            raise ValueError("HiGHS did not certify an optimum. No recommendation was made.")
        solver.load_vars()
    selected = [i for i in model.pick if pe.value(model.pick[i]) > .5]
    # A second calculation independent of the MILP validates feasibility and
    # objective. Resolve numerical ties by capital required, then input order.
    best = max(designs[i].npv for i in feasible)
    tied = [i for i in feasible if isclose(designs[i].npv, best, rel_tol=0., abs_tol=1e-7)]
    if len(selected) != 1 or selected[0] not in tied:
        raise ArithmeticError("The solver and the independent catalogue check disagree.")
    return min(tied, key=lambda i: (designs[i].investment, i))


def _base(demand, weather, pv, array):
    system = pv.model_copy(update={"capacity_kwp": array.kwp, "inverter_kw": array.inverter_kw})
    generation = generate(weather, system)
    series = EnergySeries(source=weather.source, description=weather.provenance,
                          start=weather.starts[0], minutes=weather.minutes,
                          kwh=tuple(generation.intervals.ac_kwh))
    return simulate(demand, series)


def _single_design(base, array, offer, battery, pricing, costs):
    balance = base
    if offer is not None:
        # Start at reserve so buying more storage never creates free usable energy.
        store = battery.model_copy(update={"capacity_kwh": offer.kwh, "charge_kw": offer.charge_kw,
                                            "discharge_kw": offer.discharge_kw,
                                            "initial_pct": battery.min_pct})
        balance = dispatch(base.intervals, store)
    quote = Costs.model_validate({**costs.model_dump(), "pv_cost": array.price,
                                  "battery_cost": offer.price if offer else 0.})
    charges = bills(balance, pricing)
    projection = project(balance, pricing, quote)
    f = balance.intervals
    return Design(
        array=array, storage=offer, investment=quote.investment(offer is not None),
        npv=projection.npv, bill=charges.system_bill.sum(), savings=charges.bill_saving.sum(),
        generation_kwh=f.pv_kwh.sum(), import_kwh=f.import_kwh.sum(),
        export_kwh=f.export_kwh.sum(), sufficiency_pct=100 * balance.self_sufficiency,
    )


def _capacity_designs(base, array, offers, battery, pricing, costs, grid_bill):
    # Bound temporary matrix sizes independently of the size of the requested grid.
    batch = max(1, 500_000 // len(base.intervals))
    total = base.intervals.demand_kwh.sum()
    generation = base.intervals.pv_kwh.sum()
    for start in range(0, len(offers), batch):
        group = offers[start:start+batch]
        results = evaluate_storage(base, battery, np.array([b.kwh for b in group]), pricing, costs)
        for i, offer in enumerate(group):
            quote = costs.model_copy(update={"pv_cost": array.price, "battery_cost": offer.price})
            investment = quote.investment(True)
            yield Design(array=array, storage=offer, investment=investment,
                         npv=results.operating_value[i]-investment, bill=grid_bill-results.savings[i],
                         savings=results.savings[i], generation_kwh=generation,
                         import_kwh=results.imports[i], export_kwh=results.exports[i],
                         sufficiency_pct=100*(1-results.imports[i]/total))


def optimise(demand: EnergySeries, weather: Weather, pv: PVSystem, battery: Battery | None,
             tariff: Tariff, costs: Costs, search: Search) -> Solution:
    if search.batteries and battery is None:
        raise ValueError("Enable Battery Storage before adding storage quotes.")
    if search.grid and (any(a.inverter_kw != pv.inverter_kw for a in search.arrays) or
                        any(b.charge_kw != battery.charge_kw or b.discharge_kw != battery.discharge_kw
                            for b in search.batteries)):
        raise ValueError("Capacity ranges require the active inverter and storage power limits.")
    if not any(demand.kwh):
        raise ValueError("Self-sufficiency requires positive total demand.")
    if costs.grant > min(a.price for a in search.arrays) + costs.installation:
        raise ValueError("The grant exceeds the smallest PV-only installed cost. Check the grant or minimum size.")
    designs = []
    for array in search.arrays:
        base = _base(demand, weather, pv, array)
        if not designs:
            pricing = price_intervals(base, tariff)
            if not pricing.full_year:
                raise ValueError("Sizing requires one full local year of demand starting at midnight.")
            grid_bill = float(bills(base, pricing).grid_bill.sum())
            designs.append(Design(array=None, storage=None, investment=0., npv=0.,
                                  bill=grid_bill, savings=0., generation_kwh=0.,
                                  import_kwh=sum(demand.kwh), export_kwh=0., sufficiency_pct=0.))
        designs.append(_single_design(base, array, None, battery, pricing, costs))
        if search.grid and search.batteries:
            designs.extend(_capacity_designs(base, array, search.batteries, battery, pricing, costs, grid_bill))
        else:
            designs.extend(_single_design(base, array, offer, battery, pricing, costs)
                           for offer in search.batteries)
    winner = choose(designs, search)
    chosen = designs[winner]
    if search.grid and chosen.storage:
        # Replay independently through the same scalar path as Run analysis.
        check = _single_design(_base(demand, weather, pv, chosen.array), chosen.array,
                               chosen.storage, battery, pricing, costs)
        for key in ("npv", "bill", "savings", "import_kwh", "export_kwh", "sufficiency_pct"):
            if not isclose(getattr(chosen, key), getattr(check, key), rel_tol=1e-10, abs_tol=1e-7):
                raise ArithmeticError("Capacity search disagrees with the single-system simulation.")
    context = RunContext(start=demand.start, end=demand.end, demand_kwh=designs[0].import_kwh,
                         demand_minutes=demand.minutes, weather_minutes=weather.minutes,
                         intervals=len(base.intervals), source=weather.source, site=weather.site,
                         system=pv, battery=battery, tariff=tariff, costs=costs)
    return Solution(search=search, designs=tuple(designs), context=context, winner=winner,
                    currency=tariff.currency, price_year=costs.price_year, years=costs.years)
