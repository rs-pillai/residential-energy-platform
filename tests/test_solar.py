"""Reference cases for the fixed-tilt array and the AC energy boundary."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from pydantic import ValidationError

from engine.solar import PVSystem, Site, Weather, generate


def system(**changes):
    base = dict(capacity_kwp=4, inverter_kw=6, tilt_deg=0, azimuth_deg=180,
                losses_pct=0, efficiency_pct=100, gamma_pct_c=-0.4)
    return PVSystem(**(base | changes))


def weather(**changes):
    # 1000 W/m², zero wind and -15 °C ambient give a Faiman temperature of 25 °C.
    t = datetime(2024, 3, 20, 11, 30, tzinfo=UTC)
    base = dict(starts=(t, t+timedelta(minutes=30)), site=Site(latitude=0, longitude=0),
                source="CSV", provenance="Test", ghi_wm2=(1000, 1000), dni_wm2=(900, 900),
                dhi_wm2=(100, 100), temp_air_c=(-15, -15), wind_ms=(0, 0))
    return Weather(**(base | changes))


def test_reference_and_temperature():
    ref = generate(weather(), system())
    assert ref.energy_kwh == pytest.approx(4, abs=1e-10)
    assert ref.yield_kwh_kwp == pytest.approx(1)
    assert ref.poa_kwh_m2 == pytest.approx(1)
    assert ref.intervals.cell_c.tolist() == [25, 25]
    hot = generate(weather(temp_air_c=(10, 10)), system())
    assert hot.energy_kwh == pytest.approx(3.6)  # 25 °C hotter at -0.4% per °C


def test_clipping_and_conversion_losses_are_counted_once():
    result = generate(weather(), system(losses_pct=10, efficiency_pct=95, inverter_kw=3))
    f = result.intervals
    np.testing.assert_allclose(f.net_dc_kw, 3.6)
    np.testing.assert_allclose(f.ac_kw, 3)
    assert f.clipped_kwh.sum() == pytest.approx(0.42)
    np.testing.assert_allclose(f.ac_kwh + f.clipped_kwh, f.net_dc_kw * .95 * .5)


def test_zero_sun_and_orientation():
    dark = weather(ghi_wm2=(0, 0), dni_wm2=(0, 0), dhi_wm2=(0, 0))
    assert generate(dark, system(tilt_deg=45)).energy_kwh == 0
    site = Site(latitude=52, longitude=0)
    south = generate(weather(site=site), system(tilt_deg=50))
    north = generate(weather(site=site), system(tilt_deg=50, azimuth_deg=0))
    assert south.energy_kwh > north.energy_kwh > 0
    # A vertical face sees half the diffuse sky and half the ground.
    diffuse = weather(dni_wm2=(0, 0), dhi_wm2=(1000, 1000))
    assert generate(diffuse, system(tilt_deg=90)).poa_kwh_m2 == pytest.approx(0.6)


def test_partial_months_and_hourly_means():
    t = datetime(2024, 2, 29, 23, 45, tzinfo=UTC)
    w = weather(starts=(t, t+timedelta(minutes=15)), site=Site(latitude=0, longitude=180),
                ghi_wm2=(1000, 500))
    result = generate(w, system(gamma_pct_c=0))
    assert result.monthly_kwh.tolist() == [1, .5]
    assert result.monthly_kwh.sum() == pytest.approx(result.energy_kwh)
    assert result.mean_by_hour_kw.dropna().to_dict() == {0: 2, 23: 4}


@pytest.mark.parametrize("bad", [
    {"tilt_deg": 91}, {"azimuth_deg": 360}, {"losses_pct": 100}, {"gamma_pct_c": .1},
    {"capacity_kwp": 0}, {"inverter_kw": False}, {"efficiency_pct": 0},
    {"efficiency_pct": 101}, {"capacity_kwp": float("nan")}, {"inverter_kw": float("inf")},
])
def test_invalid_array(bad):
    with pytest.raises(ValidationError):
        system(**bad)


@pytest.mark.parametrize("bad", [
    {"wind_ms": (-1, 0)}, {"temp_air_c": (71, 0)}, {"ghi_wm2": (1,)},
    {"dni_wm2": (float("nan"), 2)}, {"dhi_wm2": (1200, 0)},
    {"starts": (datetime(2024, 1, 1), datetime(2024, 1, 2))},
])
def test_invalid_conditions(bad):
    with pytest.raises(ValidationError):
        weather(**bad)
