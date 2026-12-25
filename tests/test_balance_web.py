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
    weather = invoke("solar-weather.data", 1, "CSV", 54, -6, 2024, encode(WEATHER), "weather.csv", None)
    solar = invoke("solar-output.children", weather["response"]["solar-weather"]["data"], *PV)
    return load["sideUpdate"]["balance-demand"]["data"], solar["sideUpdate"]["balance-pv"]["data"]


def test_integrated_profile_storage_dispatch_and_export(profiles):
    load, pv = profiles
    assert EnergySeries.model_validate_json(load).minutes == 30
    assert EnergySeries.model_validate_json(pv).kwh == (2, 2)
    battery = invoke("battery-status.children", ["on"], 5, 0, 0, 100, 3, 3, 90, 80)
    settings = battery["sideUpdate"]["balance-battery"]["data"]
    page = invoke("balance-output.children", 1, [], load, pv, settings, None, None)["response"]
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
    page = invoke("balance-output.children", 1, [], *profiles, settings, None, None)
    assert "Initial charge" in str(page) and "Graph" not in str(page)
    disabled = invoke("battery-status.children", [], 5, 0, 10, 100, 3, 3, 90, 80)
    assert disabled["sideUpdate"]["balance-battery"]["data"] is None
    page = invoke("balance-output.children", 1, [], *profiles, None, None, None)
    assert "PV alone" in str(page) and "Battery state of charge" not in str(page)


def test_invalid_replacement_and_clear(profiles):
    bad = invoke("demand-filename.children", encode(WEATHER), "invalid.csv", "UTC", "auto")
    assert bad["sideUpdate"]["balance-demand"]["data"] is None
    invalid_pv = invoke("solar-output.children", None, *PV)
    assert invalid_pv["sideUpdate"]["balance-pv"]["data"] is None
    assert "Graph" not in str(invoke("balance-output.children", 1, [], None, profiles[1], None, None, None))


def test_malformed_store_or_unknown_policy_is_rejected(profiles):
    with pytest.raises(ValueError, match="Invalid simulation input"):
        run_balance("{}", profiles[1], None, [])
    with pytest.raises(ValueError, match="alignment policy"):
        run_balance(*profiles, None, ["guess"])


def test_explicit_run_and_period_billing(profiles):
    tariff = invoke("tariff-status.children", ["on"], 0, 30, 5, 45, "GBP", "UTC", None, None,
                    *(["Daily", None, None, None, None]*3))["sideUpdate"]["active-tariff"]["data"]
    costs = invoke("costs-status.children", ["on"], 1000, 0, 0, 0, 0, 0, 0, 0, 0, 12, 0, 10,
                   2026, 20, 4, None, tariff)["sideUpdate"]["active-costs"]["data"]
    before = invoke("balance-output.children", 0, [], *profiles, None, tariff, costs)
    assert "Select Run analysis" in str(before) and "Graph" not in str(before)
    page = invoke("balance-output.children", 1, [], *profiles, None, tariff, costs)
    assert "Bill breakdown" in str(page) and "one full year" in str(page)
    assert "Net present value" not in str(page)
    csv = invoke("bills-download.data", 1, [], *profiles, None, tariff, costs)
    frame = pd.read_csv(StringIO(csv["response"]["bills-download"]["data"]["content"]))
    assert frame.bill_saving.sum() == pytest.approx(.35)
    assert frame.grid_bill.sum() == pytest.approx(.60 + .45/24)
    invalid = invoke("balance-output.children", 1, [], *profiles, None, None, costs)
    assert "Enable Electricity Tariffs" in str(invalid) and "Graph" not in str(invalid)


def test_complete_year_grid_matches_cash_flow_download():
    from datetime import UTC, datetime

    def profile(source):
        return EnergySeries(start=datetime(2023,1,1,tzinfo=UTC), minutes=60, source=source,
                            description="test", kwh=(1,)*8760).model_dump_json()

    tariff = invoke("tariff-status.children", ["on"], 1, 30, 5, 0, "GBP", "UTC", None, None,
                    "Daily", "00:00", "12:00", 10, 0,
                    *(["Daily", None, None, None, None]*2))["sideUpdate"]["active-tariff"]["data"]
    costs = invoke("costs-status.children", ["on"], 2000, 0, 0, 0, 0, 0, 0, 0, 0, 12, 0, 10,
                   2023, 2, 0, None, tariff)["sideUpdate"]["active-costs"]["data"]
    inputs = (1, [], profile("Demand"), profile("CSV"), None, tariff, costs)
    result = invoke("balance-output.children", *inputs)
    assert "AgGrid" in str(result) and "£1,504.00" in str(result)
    csv = invoke("cash-download.data", *inputs)
    frame = pd.read_csv(StringIO(csv["response"]["cash-download"]["data"]["content"]))
    assert frame.net_cash.tolist() == pytest.approx([-2000, 1752, 1752])
    assert frame.cumulative_pv.iloc[-1] == pytest.approx(1504)


def test_sensitivity_run_metric_switch_and_csv(profiles):
    weather = invoke("solar-weather.data", 1, "CSV", 54, -6, 2024, encode(WEATHER), "weather.csv", None)
    payload = weather["response"]["solar-weather"]["data"]
    result = invoke("sweep-answer.data", 1, {"version": 7}, "load.scale", 50, 150, 3, [], *profiles,
                    None, None, None, payload, *PV)["response"]["sweep-answer"]["data"]
    assert result["revision"] == 7
    study = result["study"]
    options = invoke("sweep-results.hidden", study)["response"]
    assert not options["sweep-results"]["hidden"]
    assert options["sweep-metric"]["value"] == "import_kwh"
    assert "npv" not in str(options)
    view = invoke("sweep-view.children", "demand_kwh", study)
    assert "Graph" in str(view) and "AgGrid" in str(view)
    download = invoke("sweep-download.data", 1, study)
    frame = pd.read_csv(StringIO(download["response"]["sweep-download"]["data"]["content"]))
    assert frame.reference.tolist() == [False, True, False]
    assert frame.demand_kwh.tolist() == [1, 2, 3]
    assert frame.import_kwh.tolist() == [0, 1, 2]
    assert frame.start_utc.iloc[0] == "2024-06-01T11:00:00+00:00"
    assert frame.npv.isna().all()


def test_sensitivity_error_hides_results():
    response = invoke("sweep-answer.data", 1, {"version": 1}, "load.scale", 0, 150, 3, [],
                      None, None, None, None, None, None, *PV)
    error = response["response"]["sweep-answer"]["data"]["study"]
    for invalid in (error, "{}", None):
        assert invoke("sweep-results.hidden", invalid)["response"]["sweep-results"]["hidden"]
        assert invoke("sweep-view.children", "bill", invalid)["response"]["sweep-view"]["children"] is None
    assert "Household Demand" in error["error"]
