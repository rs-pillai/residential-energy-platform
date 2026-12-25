"""Reference comparisons for controlled parameter sweeps and their Dash adapters."""

from datetime import UTC, datetime

import pandas as pd
import pytest
from pydantic import ValidationError

from engine.balance import EnergySeries
from engine.sensitivity import Study, Sweep
from engine.solar import PVSystem, Site, Weather, generate
from services.balance import solar_input
from services.economics import analyse
from services.sensitivity import run_study

PV = dict(capacity_kwp=4, inverter_kw=3, tilt_deg=0, azimuth_deg=180,
          losses_pct=0, efficiency_pct=100, gamma_pct_c=0)
BATTERY = dict(capacity_kwh=1, charge_kw=4, discharge_kw=4, charge_pct=100,
               discharge_pct=100, min_pct=0, initial_pct=0, max_pct=100)
TARIFF = dict(currency="GBP", zone="UTC", import_rate=30, export_rate=5, daily=24)
COSTS = dict(price_year=2026, years=2, discount_pct=5, escalation_pct=0, degradation_pct=0,
             pv_cost=1000, battery_cost=100, grant=0, installation=100, annual_pv=10,
             annual_battery=0, inverter_cost=0, replacement_cost=0, inverter_every=10, battery_every=10)


def case_inputs(annual=False):
    start = datetime(2023, 1, 1, 0 if annual else 12, tzinfo=UTC)
    n = 8760 if annual else 2
    w = Weather(starts=tuple(pd.date_range(start, periods=n, freq="h").to_pydatetime()),
                site=Site(latitude=0, longitude=0), source="CSV", provenance="test",
                ghi_wm2=(1000., 0.) * (n//2), dhi_wm2=(1000., 0.) * (n//2),
                dni_wm2=(0.,)*n, wind_ms=(1.,)*n, temp_air_c=(20.,)*n)
    d = EnergySeries(source="Demand", description="test", minutes=60, start=start,
                     kwh=(1., 3.)*(n//2))
    return dict(load=d.model_dump_json(), solar=solar_input(w, generate(w, PVSystem(**PV))),
                battery=None, tariff=TARIFF.copy(), costs=None, weather=w.model_dump_json(),
                system=PV.copy())


def test_capacity_recalculates_clipping_and_includes_reference_once():
    data = case_inputs()
    result = run_study("pv.capacity_kwp", 2, 6, 3, [], **data)
    assert [r.pv_kwh for r in result.rows] == [2, 3, 3]
    assert [r.reference for r in result.rows] == [False, True, False]
    assert result.rows[1].bill == pytest.approx(3*.3 - 2*.05 + .24/12)
    assert data["system"] == PV
    assert Study.model_validate_json(result.model_dump_json()) == result


def test_battery_and_demand_are_isolated():
    data = case_inputs()
    data["battery"] = BATTERY.copy()
    study = run_study("battery.capacity_kwh", .5, 2, 4, [], **data)
    assert [r.import_kwh for r in study.rows] == [2.5,2,1.5,1]
    assert data["battery"] == BATTERY
    response = run_study("load.scale", 0, 50, 2, [], **data)
    assert [r.value for r in response.rows] == [0, 50, 100]
    assert response.rows[0].self_sufficiency_pct is None
    assert response.rows[2].self_sufficiency_pct == 50


def test_tariff_changes_only_standard_rates():
    data = case_inputs()
    data["tariff"]["bands"] = [dict(days="Daily", start="13:00", end="14:00",
                                    import_rate=10, export_rate=5)]
    answer = run_study("tariff.import_rate", 0, 60, 3, [], **data)
    assert [r.bill for r in answer.rows] == pytest.approx([.22]*3)
    assert [r.savings for r in answer.rows] == pytest.approx([.1, .4, .7])
    assert data["tariff"]["import_rate"] == 30


def test_cash_flow_matches_single_analysis_and_investment_difference():
    data = case_inputs(True)
    data["costs"] = COSTS.copy()
    ref = analyse(data["load"], data["solar"], None, [], data["tariff"], COSTS)
    result = run_study("costs.pv_cost", 800, 1200, 3, [], **data)
    assert result.rows[1].npv == pytest.approx(ref.projection.npv)
    assert result.rows[1].bill == pytest.approx(ref.charges.system_bill.sum())
    assert result.rows[0].npv - result.rows[2].npv == pytest.approx(400.)
    assert data["costs"] == COSTS


@pytest.mark.parametrize("args", [
    ("unknown", 1, 2, 2), ("load.scale", 100, 100, 2), ("load.scale", 2, 1, 2),
    ("pv.capacity_kwp", 1, 4, 1), ("pv.capacity_kwp", 1, 4, 22),
    ("pv.capacity_kwp", 1, 4, 2.5), ("pv.capacity_kwp", 1, float("inf"), 4),
])
def test_range_validation(args):
    with pytest.raises(ValidationError):
        Sweep(parameter=args[0],low=args[1],high=args[2],points=args[3])


def test_invalid_case_and_missing_dependencies():
    data = case_inputs()
    with pytest.raises(ValueError, match="battery"):
        run_study("battery.charge_kw", 1, 3, 3, [], **data)
    with pytest.raises(ValueError, match="greater"):
        run_study("pv.capacity_kwp", -1, 3, 3, [], **data)
    data["costs"] = COSTS.copy()
    with pytest.raises(ValueError, match="full local year"):
        run_study("costs.discount_pct", 3, 6, 4, [], **data)
    data["solar"] = None
    with pytest.raises(ValueError, match="Household Demand"):
        run_study("load.scale", 80, 120, 3, [], **data)


def test_inconsistent_or_stale_pv_is_rejected():
    data = case_inputs()
    data["system"]["capacity_kwp"] = 1
    with pytest.raises(ValueError, match="generation differ"):
        run_study("pv.capacity_kwp", 2, 6, 3, [], **data)


def test_suggestions_cover_every_parameter_and_respect_bounds():
    from callbacks.sensitivity import suggest
    from callbacks.solar import FIELDS
    from engine.sensitivity import PARAMETERS

    for key in PARAMETERS:
        low, high, label = suggest(key, BATTERY, TARIFF, COSTS, *(PV.get(k) for k in FIELDS))
        assert low < high
        assert "Current value" in label
    assert suggest("costs.discount_pct", None, TARIFF, dict(COSTS, discount_pct=-10))[0] == -10
    assert suggest("battery.charge_pct", BATTERY, None, None)[1] == 100


def test_overlap_requires_consent_and_reports_exact_period():
    data = case_inputs()
    d = EnergySeries.model_validate_json(data["load"])
    data["load"] = d.model_copy(update={"kwh": (1., 3., 8.)}).model_dump_json()
    with pytest.raises(ValueError):
        run_study("load.scale", 80, 120, 3, [], **data)
    result = run_study("load.scale", 80, 120, 3, ["overlap"], **data)
    assert result.rows[1].demand_kwh == 4
    assert result.start == d.start and result.end == d.end
