"""Submit solar callbacks to the same local server used by the browser."""

import base64
import io

import pandas as pd
import pytest

from app import app

pytestmark = pytest.mark.usefixtures("authenticated_callbacks")

CSV = ("timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms\n"
       "2024-06-30 11:00,500,400,200,20,3\n2024-06-30 11:30,500,400,200,20,3")
SETTINGS = [4, 3.68, 0, 180, 10, 96, 0, None]


def callback(key, values, changed=0):
    client = app.server.test_client()
    client.get("/")
    spec = app.callback_map[key]
    outputs = spec["output"]
    if isinstance(outputs, list):
        outputs = [out.to_dict() for out in outputs]
    else:
        outputs = outputs.to_dict()
    args = [dict(item, value=value)
            for item, value in zip(spec["inputs"] + spec["state"], values, strict=True)]
    trigger = args[changed]
    size = len(spec["inputs"])
    response = client.post("/_dash-update-component", json={
        "output": key, "outputs": outputs, "inputs": args[:size], "state": args[size:],
        "changedPropIds": [trigger["id"] + "." + trigger["property"]],
    })
    assert response.status_code == 200
    return response.get_json()["response"]


def upload(text, changed=0):
    payload = "data:text/csv;base64," + base64.b64encode(text.encode()).decode()
    return callback("..solar-weather.data...solar-status.children..",
                    [1, "CSV", 54, -6, 2024, payload, "weather.csv", None, None], changed)


def test_display_and_export_agree():
    data = upload(CSV)["solar-weather"]["data"]
    page = callback("solar-output.children", [data, *SETTINGS])
    assert "Modelled PV generation" in str(page) and "1.73" in str(page)
    result = callback("solar-download.data", [1, data, *SETTINGS])
    table = pd.read_csv(io.StringIO(result["solar-download"]["data"]["content"]))
    assert table.timestamp.tolist() == ["2024-06-30T11:00Z", "2024-06-30T11:30Z"]
    assert table.ac_kwh.sum() == pytest.approx(2 * .9 * .96)
    changed_settings = [0, *SETTINGS[1:]]
    error = callback("solar-output.children", [data, *changed_settings], changed=1)
    assert "alert" in str(error) and "Graph" not in str(error)


def test_changing_site_or_upload_clears_results():
    assert upload(CSV, changed=2)["solar-weather"]["data"] is None
    bad = upload("invalid")
    assert bad["solar-weather"]["data"] is None and "alert" in str(bad)
    assert callback("solar-output.children", [None, *SETTINGS])["solar-output"]["children"] is None


def test_export_control_can_be_absent_on_initial_load():
    export = app.callback_map["solar-download.data"]["inputs"][0]
    assert export["id"] == "solar-export" and export["allow_optional"]


def test_clear_weather_removes_file_and_weather():
    data = upload(CSV, changed=7)
    assert data["solar-weather"]["data"] is None
    assert data["solar-status"]["children"] is None
