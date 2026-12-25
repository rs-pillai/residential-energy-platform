"""Exercise Dash's server routes without starting a second web server."""

import dash
import pytest

from app import app
from config import APP_NAME

ROUTES = {
    "/": "Overview",
    "/saved-scenarios": "Saved Scenarios",
    "/household-demand": "Household Demand",
    "/solar-resource": "Solar Resource",
    "/battery-storage": "Battery Storage",
    "/electricity-tariffs": "Electricity Tariffs",
    "/costs-and-finance": "Costs and Finance",
    "/simulation-results": "Simulation Results",
    "/sensitivity-analysis": "Sensitivity Analysis",
    "/optimisation": "Optimisation",
}


@pytest.fixture(scope="module")
def client():
    return app.server.test_client()


def components(node, kind):
    """Find components by type in the JSON layout sent to the browser."""
    if isinstance(node, list):
        for child in node:
            yield from components(child, kind)
    elif isinstance(node, dict) and "props" in node:
        if node["type"] == kind:
            yield node["props"]
        yield from components(node["props"].get("children"), kind)


def render_page(client, path):
    # A GET returns the same Dash shell even for unknown URLs. Also exercise
    # the Pages routing callback to check what the browser will actually mount.
    dependencies = client.get("/_dash-dependencies").get_json()
    output = next(d["output"] for d in dependencies if "_pages_content." in d["output"])
    response = client.post("/_dash-update-component", json={
        "output": output,
        "outputs": [
            {"id": "_pages_content", "property": "children"},
            {"id": "_pages_store", "property": "data"},
        ],
        "inputs": [
            {"id": "_pages_location", "property": "pathname", "value": path},
            {"id": "_pages_location", "property": "search", "value": ""},
        ],
        "changedPropIds": ["_pages_location.pathname"],
    })
    assert response.status_code == 200
    result = response.get_json()["response"]
    return result["_pages_content"]["children"], result["_pages_store"]["data"]["title"]


def test_registry_and_sidebar_match(client):
    pages = list(dash.page_registry.values())
    assert [(p["path"], p["name"]) for p in pages] == list(ROUTES.items())
    shell = client.get("/_dash-layout").get_json()
    links = list(components(shell, "NavLink"))
    assert [link["href"] for link in links] == list(ROUTES)
    assert all(link["active"] == "exact" for link in links)


@pytest.mark.parametrize("path, name", ROUTES.items())
def test_route_content(client, path, name):
    assert client.get(path).status_code == 200
    page, title = render_page(client, path)
    assert title == f"{name} · {APP_NAME}"
    heading = "Solar PV & Battery Storage" if path == "/" else name
    assert [h["children"] for h in components(page, "H1")] == [heading]
    labels = [span["children"] for span in components(page, "Span")]
    if path == "/":
        assert labels.count("Available") == 7
        assert labels.count("Not implemented") == 1
    elif path in ("/battery-storage", "/simulation-results", "/electricity-tariffs", "/costs-and-finance"):
        assert "Not implemented" not in labels
        assert list(components(page, "Checklist"))
    elif path == "/sensitivity-analysis":
        assert page["props"]["id"] == "sensitivity-heading"
    elif path in ("/household-demand", "/solar-resource"):
        assert "Not implemented" not in labels
        key = "demand" if path == "/household-demand" else "solar"
        assert page["props"]["id"] == key + "-heading"
        assert not list(components(page, "Upload"))
    else:
        assert labels.count("Not implemented") == 1
    assert not list(components(page, "Graph"))


def test_overview_links_to_each_module(client):
    page, _ = render_page(client, "/")
    links = [link["href"] for link in components(page, "Link")]
    assert links == [path for path in ROUTES if path not in ("/", "/saved-scenarios")]


def test_scenarios_start_empty(client):
    page, _ = render_page(client, "/saved-scenarios")
    grid, = components(page, "AgGrid")
    assert grid["rowData"] == []


@pytest.mark.parametrize("asset", ["style.css", "demand.css", "solar.css", "balance.css", "economics.css", "sensitivity.css", "icons.css", "house.svg", "solar.svg"])
def test_local_assets(client, asset):
    with client.get(f"/assets/{asset}") as response:
        assert response.status_code == 200
        assert response.data


def test_guide_covers_every_route(client):
    root = client.get("/_dash-layout").get_json()
    guide, = components(root, "Dialog")
    topics = list(components(guide["children"], "Details"))
    assert {topic["data-page"] for topic in topics} == set(ROUTES)
    assert all(list(components(topic["children"], "P")) for topic in topics)


def test_analysis_is_explicit_and_optimiser_is_deferred(client):
    page, _ = render_page(client, "/simulation-results")
    button, = [item for item in components(page, "Button") if item.get("id") == "run-analysis"]
    assert button["children"] == "Run analysis" and button["n_clicks"] == 0
    page, _ = render_page(client, "/optimisation")
    solver, = components(page, "Button")
    assert solver["disabled"] and solver["children"] == "Run optimisation"


def test_source_controls_are_mounted_once_outside_route_content(client):
    shell = client.get("/_dash-layout").get_json()
    main, = components(shell, "Main")
    router, demand, solar, sensitivity = main["children"]
    assert sensitivity["props"]["id"] == "sensitivity-panel"
    assert not list(components(router, "Upload"))
    for key, panel in (("demand", demand), ("solar", solar)):
        assert panel["props"]["id"] == key + "-panel"
        assert [u["id"] for u in components(panel, "Upload")] == [key + "-file"]
        assert key + "-clear" in [b.get("id") for b in components(panel, "Button")]
    assert len(list(components(shell, "Upload"))) == 2
    assert {s["id"] for s in components(main["children"], "Store")} >= {"solar-weather", "demand-hourly"}
