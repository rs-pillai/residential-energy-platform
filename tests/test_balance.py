"""Hand-calculated reference flows and independent energy closure checks."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from pydantic import ValidationError

from engine.balance import Battery, EnergySeries, align, simulate

T = datetime(2024, 2, 29, 23, tzinfo=UTC)


def series(values, step=60, start=T, source="Demand"):
    return EnergySeries(source=source, description="test", start=start, minutes=step,
                        kwh=tuple(values))


def pv(values, *args):
    return series(values, *args, source="CSV")


def storage(**changes):
    return Battery(**(dict(capacity_kwh=4, charge_kw=4, discharge_kw=4, charge_pct=80,
                           discharge_pct=75, min_pct=0, initial_pct=0, max_pct=100) | changes))


def test_pv_only_reference():
    b = simulate(series([1, 3, 0]), pv([3, 0, 1]))
    f = b.intervals
    assert f.direct_kwh.tolist() == [1, 0, 0]
    assert f.import_kwh.tolist() == [0, 3, 0]
    assert f.export_kwh.tolist() == [2, 0, 1]
    assert b.self_sufficiency == b.self_consumption == .25
    assert not f.loss_kwh.any()


def test_half_hour_demand_hourly_pv_is_not_netted_before_dispatch():
    b = simulate(series([0, 2, 0, 2], 30), pv([2, 2]))
    assert b.intervals.import_kwh.sum() == b.intervals.export_kwh.sum() == 2
    assert b.intervals.demand_kwh.sum() == b.intervals.pv_kwh.sum() == 4


def test_offset_and_uneven_boundaries():
    start = T + timedelta(minutes=10)
    f = align(series([1, 2, 3], 30, start), pv([6, 12]))
    assert f.minutes.tolist() == [30, 20, 10, 30]
    np.testing.assert_allclose(f.demand_kwh, [1, 4/3, 2/3, 3])
    np.testing.assert_allclose(f.pv_kwh, [3, 2, 2, 6])
    assert f.index[2].day == 1


def test_require_explicit_partial_coverage_and_reject_tmy():
    demand = series([1, 1, 1])
    with pytest.raises(ValueError, match="only part"):
        align(demand, pv([4, 4]))
    assert align(demand, pv([4, 4]), overlap_only=True).demand_kwh.sum() == 2
    with pytest.raises(ValueError, match="No UTC overlap"):
        align(demand, pv([1, 1], 60, T+timedelta(hours=3)), overlap_only=True)
    with pytest.raises(ValueError, match="typical year"):
        align(demand, series([1, 1, 1], source="PVGIS"), overlap_only=True)


def test_losses_and_state_trajectory():
    b = simulate(series([1, 3]), pv([5, 0]), storage())
    f = b.intervals
    np.testing.assert_allclose(f.soc_end_kwh, [3.2, 0], atol=1e-12)
    np.testing.assert_allclose(f.loss_kwh, [.8, .8])
    np.testing.assert_allclose(f.discharge_kwh, [0, 2.4])
    assert f.import_kwh.sum() == pytest.approx(.6)
    assert b.self_consumption == 1
    assert b.self_sufficiency == pytest.approx(.85)


def test_full_battery_and_non_solar_initial_energy():
    b = simulate(series([0, 4]), pv([2, 0]), storage(initial_pct=90, min_pct=10, max_pct=90))
    f = b.intervals
    assert f.export_kwh.sum() == 2
    assert f.initial_to_load_kwh.sum() == pytest.approx(2.4)
    assert f.soc_end_kwh.iloc[-1] == pytest.approx(.4)
    assert b.self_consumption == b.self_sufficiency == 0


def test_limits_scale_with_time_and_end_inventory_is_carried():
    b = simulate(series([0, 4], 15), pv([5, 0], 15), storage(discharge_kw=1))
    f = b.intervals
    assert f.charge_kwh.sum() == 1
    assert f.discharge_kwh.sum() == .25
    assert f.soc_end_kwh.iloc[-1] == pytest.approx(.8 - .25/.75)


def test_zero_inputs():
    b = simulate(series([0, 0]), pv([0, 0]), storage())
    assert b.self_consumption is None and b.self_sufficiency is None
    assert b.intervals.drop(columns="minutes").sum().sum() == 0


def test_conservation_across_noncommensurate_steps():
    rng = np.random.default_rng(127)
    d, g = rng.random(900), rng.random(700)
    f = simulate(series(d, 7), pv(g, 9), storage(min_pct=10, max_pct=85, initial_pct=45)).intervals
    assert f.demand_kwh.sum() == pytest.approx(d.sum())
    assert f.pv_kwh.sum() == pytest.approx(g.sum())
    assert (f >= 0).all().all()
    assert f.soc_end_kwh.between(.4, 3.4).all()
    assert not (f.import_kwh * f.export_kwh).any()
    assert not (f.charge_kwh * f.discharge_kwh).any()
    np.testing.assert_allclose(f.soc_start_kwh.iloc[1:], f.soc_end_kwh.iloc[:-1])
    np.testing.assert_allclose(f.import_kwh + f.pv_kwh + f.discharge_kwh,
                               f.demand_kwh + f.charge_kwh + f.export_kwh, atol=1e-12)
    np.testing.assert_allclose(f.soc_start_kwh + f.charge_kwh,
                               f.soc_end_kwh + f.discharge_kwh + f.loss_kwh, atol=1e-12)


@pytest.mark.parametrize("changes", [
    {"min_pct": 30}, {"max_pct": 0}, {"charge_pct": 101}, {"discharge_pct": 0},
    {"capacity_kwh": 0}, {"charge_kw": -1}, {"initial_pct": True}, {"discharge_kw": float("nan")},
])
def test_invalid_battery(changes):
    with pytest.raises(ValidationError):
        storage(**changes)


def test_complete_leap_year_preserves_both_profiles():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    load = series([.25] * 17568, 30, start)
    solar = series([0, 1] * 4392, 60, start, "ERA5")
    f = simulate(load, solar, storage()).intervals
    assert len(f) == 17568
    assert f.index[-1] == datetime(2024, 12, 31, 23, 30, tzinfo=UTC)
    assert f.demand_kwh.sum() == f.pv_kwh.sum() == 4392
    assert f.soc_end_kwh.iloc[-1] + f.loss_kwh.sum() + f.export_kwh.sum() == pytest.approx(
        f.import_kwh.sum(), abs=1e-9
    )
