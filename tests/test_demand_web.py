"""Send real upload callback requests through Dash's local test client."""

from base64 import b64encode

import pytest

from app import app

pytestmark = pytest.mark.usefixtures("authenticated_callbacks")

CSV = "timestamp,demand_kw\n2024-01-01T23:45,2\n2024-01-02T00:15,4"


def upload(text, step="auto"):
    client = app.server.test_client()
    client.get("/")
    contents = None if text is None else "data:text/csv;base64," + b64encode(text.encode()).decode()
    response = client.post("/_dash-update-component", json={
        "output": "..demand-filename.children...demand-output.children...demand-hourly.data..",
        "outputs": [
            {"id": "demand-filename", "property": "children"},
            {"id": "demand-output", "property": "children"},
            {"id": "demand-hourly", "property": "data"},
        ],
        "inputs": [
            {"id": "demand-file", "property": "contents", "value": contents},
            {"id": "demand-file", "property": "filename", "value": "input.csv"},
            {"id": "demand-zone", "property": "value", "value": "UTC"},
            {"id": "demand-step", "property": "value", "value": step},
        ],
        "changedPropIds": ["demand-file.contents"],
    })
    assert response.status_code == 200
    result = response.get_json()["response"]
    return result["demand-output"]["children"], result["demand-hourly"]["data"]


def season_response(data, season="All months", summer=(6, 7, 8), winter=(12, 1, 2)):
    client = app.server.test_client()
    client.get("/")
    response = client.post("/_dash-update-component", json={
        "output": "..season-summary.children...season-charts.children..",
        "outputs": [
            {"id": "season-summary", "property": "children"},
            {"id": "season-charts", "property": "children"},
        ],
        "inputs": [
            {"id": "demand-hourly", "property": "data", "value": data},
            {"id": "demand-season", "property": "value", "value": season},
            {"id": "summer-months", "property": "value", "value": summer},
            {"id": "winter-months", "property": "value", "value": winter},
        ],
        "changedPropIds": ["demand-season.value"],
    })
    assert response.status_code == 200
    result = response.get_json()["response"]
    return result["season-summary"]["children"], result["season-charts"]["children"]


def test_upload_charts_show_measured_quantities():
    (status, metrics, timeline), data = upload(CSV)
    _, breakdowns = season_response(data)
    assert status["props"]["role"] == "status"
    assert len(metrics["props"]["children"]) == 4
    charts = [timeline, *breakdowns["props"]["children"]]
    assert [chart["props"]["children"][0]["props"]["children"] for chart in charts] == [
        "Load profile", "Average demand by hour", "Energy by hour",
    ]
    containers = [chart["props"]["children"][-1]["props"] for chart in charts]
    for container in containers:
        config = container["children"]["props"]["config"]
        assert "sendChartToCloud" in config["modeBarButtonsToRemove"]
    graphs = [container["children"]["props"]["figure"] for container in containers]
    load, average, shares = [graph["data"][0] for graph in graphs]
    assert load["y"] == [2, 4, 4]  # final point closes the last step
    assert average["y"] == [2.5 / 0.75, 2]
    assert round(sum(shares["y"]), 8) == 100


def test_invalid_replacement_and_clear_remove_prior_charts():
    assert upload(CSV)[1]
    error, data = upload(CSV, step=15)
    assert data is None
    assert season_response(data)[1] == []
    assert error["props"]["role"] == "alert"
    assert "expected 15" in str(error)
    assert "Graph" not in str(error)
    assert upload(None) == ([], None)


def test_zero_consumption_does_not_plot_invalid_percentages():
    _, data = upload(CSV.replace(",2", ",0").replace(",4", ",0"))
    _, result = season_response(data)
    assert "undefined" in str(result)
    assert "NaN" not in str(result)


def test_changing_season_and_custom_months():
    _, data = upload(CSV.replace("2024-01-01", "2024-05-31").replace("2024-01-02", "2024-06-01"))
    summary, charts = season_response(data, "Summer")
    assert "2.5 kWh" in summary
    assert "00:00" in str(charts)
    assert "23:00" not in str(charts)
    summary, charts = season_response(data, "Winter")
    assert "No readings" in summary and charts == []
    summary, charts = season_response(data, "Winter", winter=[5])
    assert "0.5 kWh" in summary
    assert "23:00" in str(charts)
    assert "00:00" not in str(charts)
    assert "3 kWh" in season_response(data)[0]


def test_invalid_months_and_damaged_hourly_data_hide_charts():
    _, data = upload(CSV)
    for months in [[], [1], [0], [13], [True], ["2"], "July"]:
        alert, charts = season_response(data, "Summer", summer=months)
        assert alert["props"]["role"] == "alert"
        assert charts == []
    for invalid in ["bad JSON", data.replace("23:45", "12:00")]:
        alert, charts = season_response(invalid)
        assert alert["props"]["role"] == "alert"
        assert charts == []
