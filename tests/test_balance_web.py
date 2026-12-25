"""Cross-page simulation contract, transient stores, validation and export."""

from base64 import b64encode
from io import StringIO

import pandas as pd
import pytest

from app import app
from engine.balance import EnergySeries
from services.balance import run_balance

DEMAND = "timestamp,demand_kwh\n2024-06-01 11:00,0\n2024-06-01 11:30,2"
WEATHER = ("timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms\n"
           "2024-06-01 11:00,500,400,200,20,3\n2024-06-01 12:00,500,400,200,20,3")
PV = [4, 4, 0, 180, 0, 100, 0]


def invoke(output, *values):
    client = app.server.test_client()
    client.get("/")
    key, = [k for k in app.callback_map if output in k]
    spec = app.callback_map[key]
    out = spec["output"]
    args = [dict(item, value=value)
            for item, value in zip(spec["inputs"]+spec["state"], values, strict=True)]
    n = len(spec["inputs"])
    response = client.post("/_dash-update-component", json={
        "output": key, "outputs": [o.to_dict() for o in out] if isinstance(out, list) else out.to_dict(),
        "inputs": args[:n], "state": args[n:],
        "changedPropIds": [args[0]["id"] + "." + args[0]["property"]],
    })
    assert response.status_code == 200
    return response.get_json()


def encode(text):
    return "data:text/csv;base64," + b64encode(text.encode()).decode()


@pytest.fixture
def profiles():
    load = invoke("demand-filename.children", encode(DEMAND), "load.csv", "UTC", "auto")
    weather = invoke("solar-weather.data", 1, "CSV", 54, -6, 2024, encode(WEATHER), "weather.csv")
    solar = invoke("solar-output.children", weather["response"]["solar-weather"]["data"], *PV)
    return load["sideUpdate"]["balance-demand"]["data"], solar["sideUpdate"]["balance-pv"]["data"]


def test_integrated_profile_storage_dispatch_and_export(profiles):
    load, pv = profiles
    assert EnergySeries.model_validate_json(load).minutes == 30
    assert EnergySeries.model_validate_json(pv).kwh == (2, 2)
    battery = invoke("battery-status.children", ["on"], 5, 0, 0, 100, 3, 3, 90, 80)
    settings = battery["sideUpdate"]["balance-battery"]["data"]
    page = invoke("balance-output.children", [], load, pv, settings)["response"]
    assert "Battery state of charge" in str(page)
    assert "PV alone" in str(page)
    download = invoke("balance-download.data", 1, [], load, pv, settings)
    data = download["response"]["balance-download"]["data"]
    frame = pd.read_csv(StringIO(data["content"]))
    assert frame.minutes.tolist() == [30, 30]
    assert frame.baseline_import_kwh.sum() == 1
    assert frame.import_kwh.sum() == pytest.approx(.28)
    assert frame.loss_kwh.sum() == pytest.approx(.28)
    assert frame.export_kwh.sum() == 0
    assert frame.timestamp.iloc[-1] == "2024-06-01T11:30Z"


def test_invalid_battery_blocks_run_and_disabling_restores_baseline(profiles):
    invalid = invoke("battery-status.children", ["on"], 5, 0, 10, 100, 3, 3, 90, 80)
    settings = invalid["sideUpdate"]["balance-battery"]["data"]
    page = invoke("balance-output.children", [], *profiles, settings)
    assert "Initial charge" in str(page) and "Graph" not in str(page)
    disabled = invoke("battery-status.children", [], 5, 0, 10, 100, 3, 3, 90, 80)
    assert disabled["sideUpdate"]["balance-battery"]["data"] is None
    page = invoke("balance-output.children", [], *profiles, None)
    assert "PV alone" in str(page) and "Battery state of charge" not in str(page)


def test_invalid_replacement_and_clear(profiles):
    bad = invoke("demand-filename.children", encode(WEATHER), "invalid.csv", "UTC", "auto")
    assert bad["sideUpdate"]["balance-demand"]["data"] is None
    invalid_pv = invoke("solar-output.children", None, *PV)
    assert invalid_pv["sideUpdate"]["balance-pv"]["data"] is None
    for key, payload in zip(("demand", "pv"), profiles):
        retained = invoke(key + "-retained.hidden", None, None, payload)
        assert retained["response"][key + "-retained"]["hidden"] is False
        cleared = invoke(key + "-retained.hidden", 1, None, payload)
        assert cleared["sideUpdate"]["balance-" + key]["data"] is None
    assert "Graph" not in str(invoke("balance-output.children", [], None, profiles[1], None))


def test_malformed_store_or_unknown_policy_is_rejected(profiles):
    with pytest.raises(ValueError, match="Invalid simulation input"):
        run_balance("{}", profiles[1], None, [])
    with pytest.raises(ValueError, match="alignment policy"):
        run_balance(*profiles, None, ["guess"])
