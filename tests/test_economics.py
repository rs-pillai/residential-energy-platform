"""Independent billing, daylight-saving and discounted cash flow examples."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from pydantic import ValidationError

from engine.balance import Battery, EnergySeries, simulate
from engine.finance import Costs, project
from engine.tariffs import Band, Tariff, bills, price_intervals
from services.economics import costs_from, tariff_from

JAN = datetime(2023, 1, 1, tzinfo=UTC)


def run(load, pv, start=JAN, battery=None):
    def series(source, values):
        return EnergySeries(source=source, description="test", start=start, minutes=60, kwh=tuple(values))
    return simulate(series("Demand", load), series("CSV", pv), battery)


def price(**kw):
    return Tariff(**(dict(currency="GBP", zone="Europe/London", import_rate=30,
                          export_rate=5, daily=60) | kw))


def band(start, end, days="Daily"):
    return Band(days=days, start=start, end=end, import_rate=10, export_rate=15)


def costs(**kw):
    return Costs(**(dict(price_year=2026, years=2, discount_pct=10, escalation_pct=0,
                         degradation_pct=0, pv_cost=100, installation=20, grant=10,
                         annual_pv=10, annual_battery=4, battery_cost=50,
                         inverter_cost=0, inverter_every=1, replacement_cost=20, battery_every=1) | kw))


def test_flat_grid_baseline_export_and_partial_day():
    b = run([2, 0], [1, 2])
    c = bills(b, price_intervals(b, price()))
    assert c.grid_bill.sum() == pytest.approx(.65)
    assert c.pv_bill.sum() == pytest.approx(.25)
    assert c.bill_saving.sum() == pytest.approx(.40)


def test_weekend_midnight_split_and_signed_rates():
    b = run([1, 0], [0, 1], JAN + timedelta(hours=23, minutes=45))
    p = price(bands=(band("23:50", "00:10", "Weekends"),), export_rate=-5)
    c = bills(b, price_intervals(b, p))
    assert c.import_per_kwh.iloc[0] == pytest.approx((40*.30 + 20*.10)/60)
    assert c.system_export_credit.iloc[1] == pytest.approx(-.05)
    assert c.system_bill.iloc[1] == pytest.approx(.075)


@pytest.mark.parametrize("start,n,cheap", [
    (datetime(2024, 3, 31, tzinfo=UTC), 23, 0),
    (datetime(2024, 10, 26, 23, tzinfo=UTC), 25, 2),
])
def test_actual_local_day_and_repeated_hour(start, n, cheap):
    b = run([1]*n, [0]*n, start)
    p = price(bands=(band("01:00", "02:00"),))
    c = bills(b, price_intervals(b, p))
    assert c.standing_cost.sum() == pytest.approx(.6)
    assert c.grid_import_cost.sum() == pytest.approx((n-cheap)*.30 + cheap*.10)


def test_overnight_conflicts_and_invalid_dates():
    with pytest.raises(ValueError, match="overlap"):
        price(bands=(band("22:00","06:00","Weekends"), band("05:00","07:00","Weekdays")))
    with pytest.raises(ValueError, match="different"):
        price(bands=(band("00:00","00:00"),))
    with pytest.raises(ValueError, match="dates"):
        price_intervals(run([1,1], [0,0]), price(valid_from=JAN.date()+timedelta(days=1)))
    with pytest.raises(ValueError, match="YYYY"):
        tariff_from({"valid_from": "2023-02-29"})


def test_no_extrapolation_for_short_period():
    b = run([2, 2], [1, 1])
    with pytest.raises(ValueError, match="full local year"):
        project(b, price_intervals(b, price()), costs())


def test_reference_npv_and_payback():
    # 110 kWh saved at £1/kWh, £10 annual maintenance and £110 net investment.
    load = [1]*110 + [0]*(8760-110)
    b = run(load, load)
    p = price_intervals(b, price(import_rate=100))
    r = project(b, p, costs())
    assert r.annual.net_cash.tolist() == [-110, 100, 100]
    assert r.npv == pytest.approx(-110 + 100/1.1 + 100/1.1**2)
    assert r.payback(discounted=False) == r.payback(discounted=True) == 2
    assert r.annual.bill_saving.iloc[1] == pytest.approx(bills(b,p).bill_saving.sum())


def test_leap_year_degradation_growth_replacements_and_pv_only():
    x = [1]*8784
    b = run(x, x, datetime(2024,1,1,tzinfo=UTC))
    p = price_intervals(b, price(import_rate=100))
    r = project(b, p, costs(years=3, degradation_pct=5, escalation_pct=10, inverter_cost=30))
    np.testing.assert_allclose(r.annual.bill_saving, [0,8784,8784*.95*1.1,8784*(.95*1.1)**2])
    assert r.annual.replacements.tolist() == [0,-30,-30,0]
    assert r.annual.maintenance.tolist() == [0,-10,-10,-10]


def test_battery_opening_stock_not_repeated_and_no_terminal_replacement():
    battery = Battery(capacity_kwh=2, charge_kw=1, discharge_kw=1, charge_pct=100, discharge_pct=100,
                      min_pct=0, initial_pct=100, max_pct=100)
    b = run([1]*8760, [0]*8760, battery=battery)
    p = price_intervals(b, price(import_rate=100))
    r = project(b, p, costs())
    assert r.annual.bill_saving.tolist() == [0,2,0]
    assert r.annual.net_cash.tolist() == [-160,-32,-14]
    assert r.payback(discounted=True) is None


@pytest.mark.parametrize("bad", [dict(years=0), dict(price_year=2024.5), dict(pv_cost=-1),
                                 dict(grant=1000), dict(discount_pct=float("nan"))])
def test_invalid_assumptions(bad):
    with pytest.raises(ValidationError):
        costs(**bad)


def test_invalid_browser_settings():
    for value in ({}, [], {"bands": "wrong"}):
        with pytest.raises(ValueError):
            tariff_from(value)
        with pytest.raises(ValueError):
            costs_from(value)
