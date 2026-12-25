"""Batch the same chronological surplus controller across storage capacities."""

from dataclasses import dataclass

import numpy as np

from engine.balance import Balance, Battery, limit_exports
from engine.finance import Costs
from engine.tariffs import Pricing


def _end_states(change, low, high, initial):
    """Evaluate s[i] = clip(s[i-1] + change[i], low[i], high[i]) in time order.

    Each row is a different capacity. Two consecutive clipped translations
    compose into one, with the first bounds translated and clipped by the
    second. Recursing on pairs gives every second state. Fill the intermediate
    states from their actual predecessors. No averaging or time sampling.
    """
    length = change.shape[-1]
    if length == 1:
        return np.clip(initial[:, None] + change, low, high)
    left, right = slice(0, length-1, 2), slice(1, length, 2)
    delta = change[..., right]
    ends = _end_states(change[..., left] + delta,
                       np.clip(low[:, left] + delta, low[:, right], high[:, right]),
                       np.clip(high[:, left] + delta, low[:, right], high[:, right]), initial)
    states = np.empty_like(high)
    states[:, right] = ends
    states[:, 0] = np.clip(initial + change[0], low[:, 0], high[:, 0])
    states[:, 2::2] = np.clip(ends[:, :(length-1)//2] + change[2::2], low[:, 2::2], high[:, 2::2])
    return states


def grid_flows(load, generation, hours, battery, usable, initial):
    """AC import, export and closing stock above reserve for each battery."""
    surplus = np.maximum(generation-load, 0.)
    deficit = np.maximum(load-generation, 0.)
    ec, ed = battery.charge_pct / 100, battery.discharge_pct / 100
    charge = np.minimum(surplus, hours*battery.charge_kw)
    discharge = np.minimum(deficit, hours*battery.discharge_kw)
    # A change exceeding the largest pack always saturates every pack.
    change = np.clip(charge*ec - discharge/ed, -usable.max(), usable.max())
    bounds = np.broadcast_to(usable[:, None], (len(usable), len(load)))
    states = _end_states(change, np.broadcast_to(0., bounds.shape), bounds, initial)
    before = np.empty_like(states)
    before[:, 0], before[:, 1:] = initial, states[:, :-1]
    taken = np.minimum(charge, (usable[:, None]-before)/ec)
    delivered = np.minimum(discharge, before*ed)
    if not np.allclose(before + taken*ec - delivered/ed, states, rtol=1e-11, atol=1e-10):
        raise ArithmeticError("Storage inventory did not balance.")
    return deficit-delivered, surplus-taken, states[:, -1].copy()


@dataclass(frozen=True)
class StorageResults:
    imports: np.ndarray
    exports: np.ndarray
    curtailed: np.ndarray
    savings: np.ndarray
    export_income_pv: np.ndarray
    operating_value: np.ndarray


def evaluate_storage(base: Balance, battery: Battery, capacities: np.ndarray,
                     pricing: Pricing, costs: Costs) -> StorageResults:
    """Use fixed power limits for this range. Return NPV before each purchase."""
    f = base.intervals
    hours = f.minutes.to_numpy()/60
    load, solar = f.demand_kwh.to_numpy(), f.pv_kwh.to_numpy()
    buy = pricing.rates.import_per_kwh.to_numpy()
    sell = pricing.rates.export_per_kwh.to_numpy()
    positive = pricing.rates.positive_export_per_kwh.to_numpy()
    income_pv = np.zeros_like(capacities)
    usable = capacities * ((battery.max_pct-battery.min_pct)/100)
    stock = np.zeros_like(usable)
    operating = np.zeros_like(usable)
    repeat = False
    for year in range(1, costs.years+1):
        if not repeat:
            generation = solar * (1-costs.degradation_pct/100)**(year-1)
            imports, exports, end = grid_flows(load, generation, hours, battery, usable, stock)
            delivered = limit_exports(exports, hours, base.export_limit_kw)
            avoided = ((load-imports)*buy).sum(axis=1)
            net_credit = (delivered*sell).sum(axis=1)
            income = (delivered*positive).sum(axis=1)
            if year == 1:
                first = (imports.sum(axis=1), delivered.sum(axis=1),
                         (exports-delivered).sum(axis=1), avoided+net_credit)
            # Identical input traces and identical opening stock give identical flows.
            repeat = costs.degradation_pct == 0 and np.array_equal(stock, end)
            stock = end
        buy_factor, sell_factor = costs.price_factors(year)
        net = avoided*buy_factor + net_credit*sell_factor - sum(costs.expenses(year, True))
        discount = (1+costs.discount_pct/100)**year
        operating += net / discount
        income_pv += income * sell_factor / discount
    return StorageResults(*first, income_pv, operating)
