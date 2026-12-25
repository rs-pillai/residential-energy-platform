"""Versioning, private browser snapshots and offline replay of physical inputs."""

import base64
import json
from unittest.mock import patch

import pytest

from engine.solar import Site
from services.scenarios import capture, decode, import_file
from services.solar import upload


def encoded(text):
    return "data:text/csv;base64," + base64.b64encode(text.encode()).decode()


@pytest.fixture
def settings():
    site = Site(latitude=54, longitude=-6)
    contents = encoded("timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms\n"
                       "2024-06-01 11:00,500,400,200,20,3\n2024-06-01 12:00,500,400,200,20,3")
    weather = upload(contents, "weather.csv", site)
    return dict(name="Summer quote", notes="test", demand_csv=encoded(
                "timestamp,demand_kwh\n2024-06-01 11:00,0\n2024-06-01 11:30,2"), demand_name="load.csv",
                zone="UTC", interval="auto", season="Summer", summer=[6, 7], winter=[12, 1],
                weather=weather.model_dump_json(), solar_csv=contents, solar_name="weather.csv",
                system=dict(capacity_kwp=4, inverter_kw=4, tilt_deg=0, azimuth_deg=180,
                            losses_pct=0, efficiency_pct=100, gamma_pct_c=0),
                battery=None, tariff=dict(currency="GBP", zone="UTC", import_rate=30, export_rate=5,
                                          daily=0, bands=[dict(days="Daily", start="11:30", end="12:00",
                                                              import_rate=10, export_rate=5)]),
                costs=None, arrays="4,3000", stores="", budget=5000, target=30)


def test_csv_export_and_import_reproduce_bill(settings, tmp_path):
    project, summary = capture(**settings)
    assert summary["imports"] == 1
    assert summary["bill"] == pytest.approx(.05)
    assert summary["npv"] is None
    backup = tmp_path / "scenario.json"
    backup.write_text(project.model_dump_json())
    restored, recalculated, resource = import_file(encoded(backup.read_text()))
    assert project == restored and summary == recalculated
    assert resource.weather.source == "CSV" and restored.summer == (6, 7)
    assert restored.tariff.bands[0].import_rate == 10


def test_archived_weather_is_offline(settings):
    original = json.loads(settings["weather"])
    original.update(source="ERA5", provenance="offline fixture")
    settings.update(weather=json.dumps(original), tariff=None)
    with patch("requests.get", side_effect=AssertionError("No network during replay")):
        project, summary = capture(**settings)
        restored, replayed, w = decode(project.model_dump_json())
        assert restored.solar_csv is None and w.weather.source == "ERA5"
        assert replayed == summary and summary["bill"] is None


@pytest.mark.parametrize("change", [
    {"schema_version": 2}, {"name": "   "}, {"winter": [6]}, {"solar_csv": "bad"},
    {"demand_csv": encoded("bad")}, {"target": 104}, {"npv": 1000}, {"arrays": "bad"},
])
def test_invalid_import_never_restores_a_partial_project(settings, change):
    project, _ = capture(**settings)
    payload = project.model_dump(mode="json") | change
    with pytest.raises(ValueError):
        decode(json.dumps(payload))


def test_invalid_import_format():
    with pytest.raises(ValueError):
        import_file("data:application/json;base64,???")


def test_range_scenario_replays_and_rejects_damaged_axes(settings):
    settings["grid"] = dict(pv=dict(minimum=.45, maximum=8, step=.45, rate=600, fixed=200))
    project, summary = capture(**settings)
    assert project.schema_version == 3
    restored, replayed, _ = decode(project.model_dump_json())
    assert restored == project and replayed == summary
    assert restored.grid.pv.sizes()[-1] == 8
    payload = project.model_dump(mode="json")
    payload["grid"]["pv"]["step"] = 0
    with pytest.raises(ValueError):
        decode(json.dumps(payload))


@pytest.mark.parametrize("legacy", [1, 2])
def test_older_exports_and_new_preferences(settings, legacy):
    if legacy == 2:
        settings["grid"] = dict(pv=dict(minimum=1, maximum=3, step=.5, rate=700))
    project, _ = capture(**settings)
    old = project.model_dump(mode="json")
    old.pop("decision")
    old["system"].pop("export_limit_kw")
    restored, _, _ = decode(json.dumps(old | dict(schema_version=legacy)))
    assert restored.system.export_limit_kw is None
    assert restored.decision.goal == "npv"
    settings["system"]["export_limit_kw"] = 0
    settings["decision"] = dict(goal="capital", npv_allowance=400, min_consumption_pct=55)
    project, _ = capture(**settings)
    restored, _, _ = decode(project.model_dump_json())
    assert restored == project and restored.system.export_limit_kw == 0
    assert restored.decision.npv_allowance == 400
