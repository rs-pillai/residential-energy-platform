"""Reference calculations that require no Dash imports or web server."""

from datetime import datetime, timedelta

import numpy as np
import pytest
from pydantic import ValidationError

from engine.demand import DemandProfile, ImportSettings, Reading

START = datetime(2024, 2, 28, 23, 45)


def profile(unit, values, minutes=30):
    return DemandProfile(
        unit=unit,
        readings=tuple(
            Reading(start=START + timedelta(minutes=i * minutes), demand=v)
            for i, v in enumerate(values)
        ),
    )


@pytest.mark.parametrize("unit, values", [("kW", [2, 4, 0]), ("kWh", [1, 2, 0])])
def test_midnight_and_leap_day_conserve_energy(unit, values):
    demand = profile(unit, values)
    assert demand.interval_minutes == 30
    assert demand.end_utc.isoformat() == "2024-02-29T01:15:00+00:00"
    assert demand.total_kwh == pytest.approx(3)
    assert demand.mean_kw == pytest.approx(2)
    assert demand.peak_kw == pytest.approx(4)
    np.testing.assert_allclose(demand.power_kw, [2, 4, 0])
    np.testing.assert_allclose(demand.energy_kwh, [1, 2, 0])
    np.testing.assert_allclose(demand.daily_kwh, [0.5, 2.5])
    assert demand.hour_shares.to_dict() == pytest.approx({23: 1/6, 0: 5/6, 1: 0})


@pytest.mark.parametrize("minutes", [1, 5, 7, 15, 30, 45, 60])
def test_conservation_and_normalisation(minutes):
    values = np.arange(1000) % 11
    demand = profile("kW", values.tolist(), minutes)
    expected = sum(values) * minutes / 60
    for total in (demand.total_kwh, demand.hourly_kwh.sum(), demand.daily_kwh.sum()):
        assert total == pytest.approx(expected, rel=1e-12)
    assert demand.weights.sum() == pytest.approx(1, abs=1e-12)
    assert demand.hour_shares.sum() == pytest.approx(1, abs=1e-12)
    np.testing.assert_allclose(demand.weights * expected, values * minutes / 60, rtol=1e-12)


def test_normalised_profile_is_invariant_to_scaling():
    base = profile("kWh", [0, 2, 3, 5])
    scaled = profile("kWh", [0, 20, 30, 50])
    np.testing.assert_allclose(base.weights, [0, 0.2, 0.3, 0.5])
    np.testing.assert_allclose(scaled.weights, base.weights)


def test_zero_profile_has_no_normalisation():
    demand = profile("kWh", [0, 0])
    assert demand.total_kwh == demand.mean_kw == demand.peak_kw == 0
    assert demand.weights is None
    assert demand.hour_shares is None
    assert demand.daily_kwh.sum() == 0


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True, "12"])
def test_schema_rejects_bad_demand(value):
    with pytest.raises(ValidationError):
        Reading(start=START, demand=value)


@pytest.mark.parametrize("settings", [
    {"naive_zone": "unknown"}, {"expected_minutes": 0}, {"expected_minutes": 61},
    {"expected_minutes": True}, {"expected_minutes": "30"}, {"unexpected": 1},
])
def test_settings_reject_invalid_values(settings):
    with pytest.raises(ValidationError):
        ImportSettings(**settings)


@pytest.mark.parametrize("unit,values,minutes", [
    ("W", [1, 2], 15), ("kWh", [1], 15), ("kW", [], 15),
    ("kWh", [1, 2], 0), ("kWh", [1, 2], -1), ("kWh", [1, 2], 61),
    ("kWh", [1e308, 1e308], 1), ("kW", [5e-324, 1], 1),
])
def test_schema_rejects_invalid_profiles(unit, values, minutes):
    with pytest.raises(ValidationError):
        profile(unit, values, minutes)
