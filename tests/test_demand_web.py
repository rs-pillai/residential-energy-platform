"""Send real upload callback requests through Dash's local test client."""

from base64 import b64encode

from app import app

CSV = "timestamp,demand_kw\n2024-01-01T23:45,2\n2024-01-02T00:15,4"


def upload(text, step="auto"):
    client = app.server.test_client()
    client.get("/")
    contents = None if text is None else "data:text/csv;base64," + b64encode(text.encode()).decode()
    response = client.post("/_dash-update-component", json={
        "output": "..demand-filename.children...demand-output.children..",
        "outputs": [
            {"id": "demand-filename", "property": "children"},
            {"id": "demand-output", "property": "children"},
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
    return response.get_json()["response"]["demand-output"]["children"]


def test_upload_charts_show_measured_quantities():
    status, metrics, timeline, breakdowns = upload(CSV)
    assert status["props"]["role"] == "status"
    assert len(metrics["props"]["children"]) == 4
    charts = [timeline, *breakdowns["props"]["children"]]
    containers = [chart["props"]["children"][-1]["props"] for chart in charts]
    for container in containers:
        config = container["children"]["props"]["config"]
        assert "sendChartToCloud" in config["modeBarButtonsToRemove"]
    graphs = [container["children"]["props"]["figure"] for container in containers]
    load, daily, shares = [graph["data"][0] for graph in graphs]
    assert load["y"] == [2, 4, 4]  # final point closes the last step
    assert daily["y"] == [0.5, 2.5]
    assert round(sum(shares["y"]), 8) == 100


def test_invalid_replacement_and_clear_remove_prior_charts():
    assert len(upload(CSV)) == 4
    error = upload(CSV, step=15)
    assert error["props"]["role"] == "alert"
    assert "expected 15" in str(error)
    assert "Graph" not in str(error)
    assert upload(None) == []


def test_zero_consumption_does_not_plot_invalid_percentages():
    result = upload(CSV.replace(",2", ",0").replace(",4", ",0"))
    assert "undefined" in str(result)
    assert "NaN" not in str(result)
