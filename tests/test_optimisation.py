"""Independent full-year sizing benchmarks with transparent synthetic inputs."""

from datetime import UTC, datetime

import pandas as pd
import pytest

from engine.balance import EnergySeries
from engine.optimisation import Solution
from engine.solar import Site, Weather
from services.optimisation import run_search


@pytest.fixture
def inputs():
    # Each two-hour block consumes 1 + 1 kWh and yields 1 kWh per kWp in hour one.
    start = datetime(2023, 1, 1, tzinfo=UTC)
    times = tuple(pd.date_range(start, periods=8760, freq="h").to_pydatetime())
    weather = Weather(starts=times, site=Site(latitude=0, longitude=0), source="CSV", provenance="fixture",
                      ghi_wm2=(1000., 0.) * 4380, dhi_wm2=(1000., 0.) * 4380,
                      dni_wm2=(0.,) * 8760, wind_ms=(1.,) * 8760, temp_air_c=(20.,) * 8760)
    demand = EnergySeries(source="Demand", start=start, description="test", minutes=60, kwh=(1.,)*8760)
    return dict(arrays="1,1000\n2,1400\n3,1700,2", stores="1,500\n2,800", budget=None, target=0,
                load=demand.model_dump_json(), weather=weather.model_dump_json(),
                system=dict(capacity_kwp=1, inverter_kw=3, tilt_deg=0, azimuth_deg=180,
                            losses_pct=0, efficiency_pct=100, gamma_pct_c=0),
                settings=dict(capacity_kwh=1, charge_kw=1, discharge_kw=1, charge_pct=100,
                              discharge_pct=100, min_pct=0, initial_pct=100, max_pct=100),
                plan=dict(zone="UTC", currency="GBP", import_rate=30, export_rate=0, daily=0),
                finance=dict(price_year=2026, years=1, discount_pct=0, escalation_pct=0, degradation_pct=0,
                             pv_cost=1000, battery_cost=500, installation=0, grant=0, annual_pv=0,
                             annual_battery=0, inverter_cost=0, replacement_cost=0,
                             inverter_every=10, battery_every=10))


def test_known_optimum_clipping_and_reserve(inputs):
    result = run_search(**inputs)
    choice = result.designs[result.winner]
    assert (choice.array.kwp, choice.storage.kwh) == (2, 1)
    assert choice.npv == pytest.approx(8760*.3 - 1900)
    assert choice.sufficiency_pct == 100 and choice.bill == 0
    assert len(result.designs) == 10
    assert result.designs[-1].generation_kwh == 8760
    assert result.designs[2].savings == pytest.approx(4380*.3)
    assert inputs["settings"]["initial_pct"] == 100
    assert Solution.model_validate_json(result.model_dump_json()) == result


def test_budget_and_infeasible_minimum(inputs):
    inputs.update(budget=1500)
    result = run_search(**inputs)
    winner = result.designs[result.winner]
    assert winner.array.kwp == 1 and winner.storage is None
    assert winner.npv == pytest.approx(314)
    inputs.update(target=51)
    with pytest.raises(ValueError, match="No option"):
        run_search(**inputs)


def test_grid_only_and_negative_required_investment(inputs):
    inputs.update(arrays="1,4000", stores="", settings=None)
    assert run_search(**inputs).winner == 0
    inputs["target"] = 40
    result = run_search(**inputs)
    assert result.winner == 1 and result.designs[1].npv < 0


def test_replacement_and_discounting(inputs):
    inputs.update(arrays="2,1400", stores="1,500,1,1")
    inputs["finance"].update(years=2, discount_pct=10, replacement_cost=200, battery_every=1)
    result = run_search(**inputs)
    assert result.designs[-1].npv == pytest.approx(-1900 + (2628-200)/1.1 + 2628/1.1**2)


def test_refuse_short_year(inputs):
    demand = EnergySeries.model_validate_json(inputs["load"])
    inputs["load"] = demand.model_copy(update={"kwh": (1., 1.)}).model_dump_json()
    with pytest.raises(ValueError, match="full local year"):
        run_search(**inputs)


@pytest.mark.parametrize("change", [
    dict(arrays="bad"), dict(arrays="1,2\n1,2"), dict(stores="3,-2"),
    dict(arrays="0,1"), dict(stores="1,2,3"), dict(budget=-1), dict(target=101),
    dict(arrays="1,4,0"), dict(plan=None), dict(settings=None), dict(weather=None),
])
def test_reject_invalid_catalogue(inputs, change):
    with pytest.raises(ValueError):
        run_search(**(inputs | change))


def test_size_price_tie_and_grid_fallback(inputs):
    inputs.update(arrays="1,1314", stores="", settings=None)
    assert run_search(**inputs).winner == 0
    inputs.update(arrays="", target=50)
    choice = run_search(**inputs)
    assert choice.designs[choice.winner].array.kwp == inputs["system"]["capacity_kwp"]


def test_attractive_export_price_and_power_limit(inputs):
    inputs.update(arrays="2,300", stores="1,100,0.5,0.5")
    inputs["plan"]["export_rate"] = 35
    solution = run_search(**inputs)
    assert solution.winner == 1
    assert solution.designs[-1].import_kwh == 2190
    assert solution.designs[-1].export_kwh == 2190
    assert solution.designs[-1].sufficiency_pct == 75


def test_stop_when_solver_does_not_certify(inputs, monkeypatch):
    from types import SimpleNamespace
    from engine.optimisation import Highs, TerminationCondition

    inputs.update(arrays="2,1000", stores="", settings=None)
    monkeypatch.setattr(Highs, "solve", lambda *_: SimpleNamespace(
        termination_condition=TerminationCondition.maxTimeLimit))
    with pytest.raises(ValueError, match="certify"):
        run_search(**inputs)


def test_excessive_search_size_is_rejected(inputs):
    inputs["arrays"] = "\n".join(f"{i},1000" for i in range(1, 24))
    with pytest.raises(ValueError, match="64"):
        run_search(**inputs)


def test_zero_storage_price_requires_explicit_offer(inputs):
    inputs.update(stores="", arrays="2,1000")
    inputs["finance"]["battery_cost"] = 0
    with pytest.raises(ValueError, match="battery quote"):
        run_search(**inputs)
    inputs.update(stores="1,0")
    result = run_search(**inputs)
    assert result.designs[result.winner].storage.price == 0


def test_complete_catalogue_against_independent_dispatch_and_billing(inputs):
    """Recompute every hourly flow without calling any SolarLab model functions."""
    from itertools import product

    inputs.update(arrays="1,1000,2\n2,1400,3\n3,1700,2", stores="1,500,1,1\n2,800,1,1")
    inputs["settings"].update(charge_pct=85, discharge_pct=90)
    inputs["plan"].update(export_rate=6, daily=20)
    result = run_search(**inputs)
    expected = {(0, 0): 0}
    for (kwp, inverter, price), (capacity, cost) in product(
            [(1, 2, 1000), (2, 3, 1400), (3, 2, 1700)], [(0, 0), (1, 500), (2, 800)]):
        soc = imports = exports = 0.
        for hour in range(8760):
            generation = min(inverter, kwp) if hour % 2 == 0 else 0.
            extra = max(0, generation - 1)
            deficit = max(0, 1 - generation)
            charge = min(extra, 1, (capacity - soc) / .85)
            discharge = min(deficit, 1, soc * .90)
            soc = min(capacity, max(0, soc + charge * .85 - discharge / .90))
            imports += deficit - discharge
            exports += extra - charge
        bill = imports * .30 - exports * .06 + 365 * .20
        expected[kwp, capacity] = 8760 * .30 + 365 * .20 - bill - price - cost
    actual = {(d.array.kwp if d.array else 0, d.storage.kwh if d.storage else 0): d.npv
              for d in result.designs}
    assert actual == pytest.approx(expected, abs=1e-6)
    assert len(actual) == len(result.designs) == 10
    assert result.designs[result.winner].npv == pytest.approx(max(expected.values()))
    assert result.context.intervals == 8760


def test_resolution_matters_even_with_identical_annual_demand(inputs):
    baseline = run_search(**inputs)
    d = EnergySeries.model_validate_json(inputs["load"])
    inputs["load"] = d.model_copy(update={"kwh": (2., 0.) * 4380}).model_dump_json()
    shifted = run_search(**inputs)
    assert shifted.context.demand_kwh == baseline.context.demand_kwh
    assert shifted.designs[shifted.winner].storage is None
    assert baseline.designs[baseline.winner].storage.kwh == 1


def test_optimisation_reports_cover_all_designs_and_assumptions(inputs):
    from io import BytesIO, StringIO

    from pypdf import PdfReader
    from services.reports import optimisation_csv
    from services.pdf_reports import optimisation_pdf

    inputs["budget"] = 1500
    result = run_search(**inputs)
    rows = pd.read_csv(StringIO(optimisation_csv(result)))
    assert len(rows) == 10 and rows.status.eq("Selected").sum() == 1
    assert rows.status.eq("Over budget").sum() == 6
    assert rows.initial_pct.eq(0).all() and rows.demand_kwh.eq(8760).all()
    assert rows.import_rate.eq(30).all()
    document = PdfReader(BytesIO(optimisation_pdf(result)))
    assert "10 evaluated" in document.pages[0].extract_text()
    assert "314.00" in document.pages[0].extract_text()
    assert document.pages[1].extract_text().count("Over budget") == 6
    assert "Minimum 0% " in document.pages[-1].extract_text()


def test_catalogue_cannot_silently_skip_or_repeat_a_design(inputs):
    solution = run_search(**inputs)
    data = solution.model_dump()
    for rows in (solution.designs[:-1], solution.designs[:-1]+(solution.designs[1],)):
        with pytest.raises(ValueError, match="Incomplete catalogue"):
            Solution.model_validate(dict(data, designs=rows))


def ranges():
    return dict(pv=dict(minimum=0, maximum=3, step=.25, rate=700, fixed=0),
                battery=dict(minimum=0, maximum=2, step=.25, rate=500, fixed=0))


def test_capacity_search_full_product_and_household_timing(inputs):
    from itertools import product

    inputs.update(grid=ranges(), arrays="", stores="")
    solution = run_search(**inputs)
    assert Solution.model_validate_json(solution.model_dump_json()) == solution
    assert len(solution.designs) == 109
    keys = [(d.array.kwp, d.storage.kwh if d.storage else 0) for d in solution.designs[1:]]
    assert keys == list(product([i/4 for i in range(1, 13)], [i/4 for i in range(9)]))
    for (pv, battery), design in zip(keys, solution.designs[1:], strict=True):
        direct = min(1, pv)
        discharge = min(1, max(0, pv-1), battery)
        assert design.import_kwh == pytest.approx((2-direct-discharge)*4380)
        assert design.export_kwh == pytest.approx((pv-direct-discharge)*4380)
        assert design.npv == pytest.approx((direct+discharge)*4380*.30-pv*700-battery*500)
    assert keys[solution.winner-1] == (2., 1.)
    assert solution.designs[solution.winner].npv == pytest.approx(728.)
    profile = EnergySeries.model_validate_json(inputs["load"])
    inputs["load"] = profile.model_copy(update={"kwh": (2., 0.)*4380}).model_dump_json()
    moved = run_search(**inputs)
    assert moved.context.demand_kwh == solution.context.demand_kwh
    assert keys[moved.winner-1] == (2., 0.)
    assert moved.designs[moved.winner].npv == pytest.approx(1228.)


def test_range_matches_every_individually_priced_system(inputs):
    from io import StringIO, BytesIO
    from pypdf import PdfReader
    from services.reports import optimisation_csv
    from services.pdf_reports import optimisation_pdf

    grid = dict(pv=dict(minimum=1.1, maximum=2.3, step=.8, rate=600, fixed=100),
                battery=dict(minimum=.5, maximum=1.2, step=.6, rate=250, fixed=50))
    inputs["settings"].update(charge_pct=86, discharge_pct=91, min_pct=10, max_pct=95,
                              initial_pct=70, charge_kw=.8, discharge_kw=.6)
    inputs["system"].update(inverter_kw=2.2, export_limit_kw=.25)
    inputs["plan"].update(daily=20, export_rate=4, bands=[
        dict(days="Weekdays", start="21:45", end="03:10", import_rate=11, export_rate=-2)])
    inputs["finance"].update(years=4, degradation_pct=1, export_growth_pct=-5, escalation_pct=3, discount_pct=4,
                             annual_battery=6, grant=150, installation=200, battery_every=2,
                             replacement_cost=200, inverter_every=3, inverter_cost=100)
    inputs.update(budget=1600, target=40, arrays="1.1,760\n1.9,1240\n2.3,1480",
                  stores=".5,175\n1.1,325\n1.2,350")
    result = run_search(**inputs, grid=grid)
    catalogue = run_search(**inputs)
    assert result.winner == catalogue.winner
    for candidate, row in zip(result.designs, catalogue.designs, strict=True):
        assert candidate.array == row.array and candidate.storage == row.storage
        for field in ("investment", "npv", "bill", "savings", "generation_kwh",
                      "import_kwh", "export_kwh", "sufficiency_pct", "export_income_pv",
                      "curtailed_kwh", "npv_without_income", "consumption_pct"):
            assert getattr(candidate, field) == pytest.approx(getattr(row, field), abs=1e-7)
    rows = pd.read_csv(StringIO(optimisation_csv(result)))
    assert len(rows) == 13 and rows.pv_range_step.eq(.8).all()
    assert rows.battery_range_rate.eq(250).all()
    assert rows.status.str.contains("Over budget").any()
    page = PdfReader(BytesIO(optimisation_pdf(result))).pages[0].extract_text()
    assert "Capacity search" in page and "1.1 to 2.3 kWp" in page and "250 per kWh" in page


def test_range_no_battery_grid_only_and_infeasible(inputs):
    inputs.update(settings=None, grid=dict(pv=dict(minimum=.2, maximum=.2, step=1, rate=1e5)))
    result = run_search(**inputs)
    assert result.winner == 0 and len(result.designs) == 2
    inputs.update(target=20)
    with pytest.raises(ValueError, match="No option"):
        run_search(**inputs)


@pytest.mark.parametrize("changes", [dict(minimum=-1), dict(maximum=.0), dict(maximum=1001),
                                     dict(minimum=5), dict(step=0), dict(step=-1), dict(step=1e-100),
                                     dict(rate=-1), dict(rate=None), dict(rate=float("nan")),
                                     dict(fixed=-1), dict(rate=1e9), dict(step=.001)])
def test_bad_ranges_rejected_before_simulation(inputs, changes):
    grid = ranges()
    grid["pv"].update(changes)
    with pytest.raises(ValueError):
        run_search(**inputs, grid=grid)


def test_capacity_endpoints_do_not_duplicate_or_drift():
    from engine.sizing import CapacityRange
    assert CapacityRange(minimum=.1, maximum=.35, step=.1).sizes() == (.1, .2, .3, .35)
    assert CapacityRange(minimum=.1, maximum=.3, step=.1).sizes() == (.1, .2, .3)
    assert CapacityRange(minimum=0, maximum=.1, step=2).sizes() == (.1,)


def test_batched_dispatch_matches_irregular_chronology_and_opening_stock():
    import numpy as np
    from engine.balance import Battery, dispatch
    from engine.range_dispatch import grid_flows

    random = np.random.default_rng(123)
    battery = Battery(capacity_kwh=4, charge_kw=1.7, discharge_kw=1.1, min_pct=10,
                      max_pct=90, initial_pct=10, charge_pct=93, discharge_pct=89)
    usable = np.array([.08, 3.2, 8.0])
    for count in (1, 2, 5, 181, 8760):
        load = random.uniform(0, .6, count)
        solar = random.uniform(0, .7, count)
        minutes = random.integers(1, 61, count)
        initial = usable * [0, .5, 1]
        buys, sells, end = grid_flows(load, solar, minutes/60, battery, usable, initial)
        frame = pd.DataFrame(dict(minutes=minutes, demand_kwh=load, pv_kwh=solar))
        for i, size in enumerate([.1, 4, 10]):
            pack = battery.model_copy(update={"capacity_kwh": size})
            f = dispatch(frame, pack, size*.1 + initial[i]).intervals
            np.testing.assert_allclose(buys[i], f.import_kwh, atol=1e-10)
            np.testing.assert_allclose(sells[i], f.export_kwh, atol=1e-10)
            assert end[i] == pytest.approx(f.soc_end_kwh.iloc[-1] - size*.1, abs=1e-10)


@pytest.fixture
def exporting(inputs):
    inputs.update(arrays="1,1000\n2,1400\n3,1800", stores="", settings=None)
    inputs["plan"]["export_rate"] = 15
    return inputs


@pytest.mark.parametrize("decision,winner", [
    ({}, 3), (dict(goal="no_income"), 1), (dict(min_consumption_pct=50), 2),
    (dict(goal="capital", npv_allowance=256.99), 3),
    (dict(goal="capital", npv_allowance=257), 2),
    (dict(goal="capital", npv_allowance=514), 1),
    (dict(goal="capital", npv_allowance=828), 0),
])
def test_export_objectives_and_exact_boundaries(exporting, decision, winner):
    # 4380 solar hours. Each extra kWp adds 657 in revenue at a cost of 400.
    result = run_search(**exporting, decision=decision)
    assert [d.npv for d in result.designs] == pytest.approx([0, 314, 571, 828])
    assert [d.npv_without_income for d in result.designs] == pytest.approx([0, 314, -86, -486])
    assert result.winner == winner
    assert result.best("npv_without_income").array.kwp == 1
    assert result.designs[2].consumption_pct == pytest.approx(50)
    assert Solution.model_validate_json(result.model_dump_json()) == result
    with pytest.raises(ValueError):
        Solution.model_validate(result.model_dump() | dict(winner=(winner+1) % 4))


def test_export_limit_curtailment_and_annual_recalculation(exporting):
    exporting["system"]["export_limit_kw"] = .75
    exporting["finance"].update(years=2, discount_pct=10, degradation_pct=10,
                                export_growth_pct=-10, escalation_pct=5)
    choice = run_search(**exporting).designs[2]
    # Year two has 1.8 kWh of PV per sunny interval. Still enough to hit 0.75.
    income = 4380*.75*.15*(1/1.1 + .9/1.1**2)
    assert choice.export_income_pv == pytest.approx(income)
    assert choice.npv_without_income == pytest.approx(4380*.3*(1/1.1+1.05/1.1**2)-1400)
    assert choice.export_kwh == pytest.approx(4380*.75)
    assert choice.curtailed_kwh == pytest.approx(4380*.25)
    assert choice.consumption_pct == pytest.approx(50)
    exporting["system"]["export_limit_kw"] = 0
    result = run_search(**exporting)
    assert result.winner == 1
    assert result.designs[3].curtailed_kwh == pytest.approx(8760)
    assert result.designs[3].export_kwh == result.designs[3].export_income_pv == 0


def test_charging_precedes_half_hour_site_limit(inputs):
    from engine.balance import Battery, dispatch

    pack = Battery(**inputs["settings"])
    data = pd.DataFrame(dict(minutes=[30], demand_kwh=[1.], pv_kwh=[3.]))
    f = dispatch(data, pack, opening_kwh=0, export_limit_kw=1).intervals.iloc[0]
    assert f.baseline_export_kwh == f.export_kwh == .5
    assert f.charge_kwh == .5
    assert f.baseline_curtailed_kwh == 1.5
    assert f.curtailed_kwh == 1
    assert f.direct_kwh + f.charge_kwh + f.export_kwh + f.curtailed_kwh == f.pv_kwh


def test_stress_keeps_export_charges_even_inside_a_signed_hour(exporting):
    exporting["plan"].update(export_rate=10, bands=[
        dict(days="Daily", start="00:00", end="00:30", import_rate=30, export_rate=-10)])
    d = run_search(**exporting, decision=dict(goal="no_income")).designs[2]
    assert d.export_income_pv == pytest.approx((4380-365*.5)*.1)
    assert d.npv_without_income == pytest.approx(314-400-365*.5*.1)


@pytest.mark.parametrize("group,key,value", [
    ("system", "export_limit_kw", -1), ("finance", "export_growth_pct", -21),
    ("decision", "goal", "bad"), ("decision", "npv_allowance", 1),
    ("decision", "min_consumption_pct", 101), ("decision", "min_consumption_pct", -1),
])
def test_invalid_export_preferences(exporting, group, key, value):
    exporting.setdefault(group, {})[key] = value
    with pytest.raises(ValueError):
        run_search(**exporting)


def test_capital_floor_and_no_income_csv_pdf(exporting):
    from io import BytesIO, StringIO
    from pypdf import PdfReader
    from services.reports import optimisation_csv
    from services.pdf_reports import optimisation_pdf

    result = run_search(**exporting, decision=dict(goal="capital", npv_allowance=257))
    assert result.feasible_count == 2
    rows = pd.read_csv(StringIO(optimisation_csv(result)))
    assert rows.status.tolist() == ["Below NPV floor"]*2 + ["Selected", "Eligible"]
    assert rows.npv_without_income.tolist() == pytest.approx([0, 314, -86, -486])
    document = PdfReader(BytesIO(optimisation_pdf(result)))
    assert "Lowest investment near best NPV" in document.pages[0].extract_text()
    assert "Best without income" in document.pages[-2].extract_text()
    assert "257.00" in document.pages[0].extract_text()
