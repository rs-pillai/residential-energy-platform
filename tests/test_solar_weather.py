"""Offline checks of the data adapters, including both provider calendars."""

import base64
from unittest.mock import patch

import pandas as pd
import pytest
import requests

from engine.solar import Site
from services.solar import COLUMNS, ERA_FIELDS, SolarError, load_weather, parse_csv

SITE = Site(latitude=54.6, longitude=-5.93)
CSV = (",".join(COLUMNS) + "\n2024-06-01 11:00,500,450,120,20,3\n"
       "2024-06-01 11:30,550,520,100,20,4\n2024-06-01 12:00,600,520,140,20,5")


@pytest.mark.parametrize("old,new", [
    ("timestamp", "date"), ("11:30", "11:00"), ("12:00", "12:30"),
    ("12:00", "10:00"), ("11:00", "11:00+01:00"), ("11:00", "11:00:01"),
    ("11:00", "10:58"), ("500", "NaN"), ("500", "-1"), ("500", "1_2"),
    ("500", ""), ("500", "0,3"), ("500", "invalid"), ("500", "2e900"),
])
def test_bad_csv(old, new):
    with pytest.raises(SolarError):
        parse_csv(CSV.replace(old, new).encode(), SITE)


def test_browser_upload_validation():
    payload = "data:text/csv;base64," + base64.b64encode(CSV.encode()).decode()
    assert load_weather("CSV", 2, 3, contents=payload, filename="weather.CSV").minutes == 30
    for content, name in [(payload, "file.txt"), ("data:;base64,!", "file.csv"), (None, None)]:
        with pytest.raises(SolarError):
            load_weather("CSV", 2, 3, contents=content, filename=name)
    with pytest.raises(SolarError):
        parse_csv(b"x" * (8*1024*1024 + 1), SITE)


@pytest.mark.parametrize("args", [
    ("ERA5", 91, 2, 2020), ("ERA5", 0, -181, 2020), ("ERA5", 0, 0, 2100),
    ("ERA5", 0, 0, 2020.5), ("unknown", 0, 0, 2020),
])
def test_invalid_settings_never_contact_provider(args):
    with patch("services.solar.requests.get") as get, pytest.raises(SolarError):
        load_weather(*args)
    get.assert_not_called()


@patch("services.solar.requests.get")
def test_era5_end_labels_and_leap_day(get):
    hours = pd.date_range("2024-01-01", "2025-01-01", freq="h")
    data = {field: [0.0]*len(hours) for field in ERA_FIELDS}
    data["time"] = hours.strftime("%Y-%m-%dT%H:%M").tolist()
    data["shortwave_radiation"][:2] = [120, 50]
    data["shortwave_radiation"][-1] = 60
    data["temperature_2m"][:2] = [8, 10]
    data["wind_speed_10m"][:2] = [2, 6]
    get.return_value.json.return_value = {
        "hourly": data, "latitude": 0, "longitude": 180, "utc_offset_seconds": 0,
        "hourly_units": dict(zip(ERA_FIELDS, ["W/m²", "W/m²", "W/m²", "°C", "m/s"])),
    }
    w = load_weather("ERA5", 0, 180, 2024)
    assert get.call_args.kwargs["params"]["end_date"] == "2025-01-01"
    assert len(w.starts) == 8784
    assert w.starts[-1].isoformat() == "2024-12-31T23:00:00+00:00"
    assert (w.ghi_wm2[0], w.ghi_wm2[-1], w.temp_air_c[0], w.wind_ms[0]) == (50, 60, 9, 4)
    data["time"][1] = data["time"][0]
    with pytest.raises(SolarError):
        load_weather("ERA5", 0, 180, 2024)


@patch("services.solar.requests.get")
def test_pvgis_mixed_years_and_irradiance_offset(get):
    years = {m: 2019 if m < 7 else 2022 for m in range(1, 13)}
    hours = pd.date_range("2001-01-01", freq="h", periods=8760)
    rows = [{"time(UTC)": t.replace(year=years[t.month]).strftime("%Y%m%d:%H%M"),
             "G(h)": 0, "Gb(n)": 0, "Gd(h)": 0, "T2m": 15, "WS10m": 3} for t in hours]
    get.return_value.json.return_value = {
        "inputs": {"location": {"irradiance_time_offset": 0.18},
                   "meteo_data": {"radiation_db": "PVGIS-SARAH3"}},
        "outputs": {"tmy_hourly": rows, "months_selected": [
            {"month": m, "year": y} for m, y in years.items()]},
    }
    w = load_weather("PVGIS", 54, -6)
    assert w.offset_hours == pytest.approx(.18)
    assert w.starts[0].year == w.starts[-1].year == 2001
    assert "2019" in w.provenance and "2022" in w.provenance
    rows.pop()
    with pytest.raises(SolarError):
        load_weather("PVGIS", 54, -6)


@pytest.mark.parametrize("error", [requests.Timeout(), ValueError("maintenance HTML")])
def test_provider_outage_does_not_substitute_data(error):
    with patch("services.solar.requests.get") as get:
        get.return_value.json.side_effect = error
        with pytest.raises(SolarError, match="temporarily unavailable"):
            load_weather("PVGIS", 54, -6)
        assert get.call_count == 1
