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


@pytest.fixture
def client(signed_browser):
    return signed_browser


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
    assert "Not implemented" not in labels
    if path == "/":
        hero = next(section for section in components(page, "Section") if section.get("className") == "hero")
        assert hero["children"][0]["type"] == "H1"
        assert labels.count("Available") == 8
    elif path == "/simulation-results":
        assert list(components(page, "Checklist"))
    else:
        prefix = {"/battery-storage": "battery", "/household-demand": "demand",
                  "/solar-resource": "solar", "/costs-and-finance": "costs",
                  "/electricity-tariffs": "tariff", "/optimisation": "opt",
                  "/saved-scenarios": "library", "/sensitivity-analysis": "sensitivity"}[path]
        assert page["props"]["id"] == prefix + "-heading"
        assert not list(components(page, "Upload"))
        shell = client.get("/_dash-layout").get_json()
        panel, = [
            c for c in next(components(shell, "Main"))["children"][1:]
            if c["props"]["id"] == prefix + "-panel"]
        if prefix in ("battery", "tariff", "costs"):
            assert list(components(panel, "Checklist"))
    assert not list(components(page, "Graph"))


def test_overview_links_to_each_module(client):
    page, _ = render_page(client, "/")
    links = [link["href"] for link in components(page, "Link")]
    assert links == [path for path in ROUTES if path not in ("/", "/saved-scenarios")]


def test_scenarios_start_empty(client):
    grid, = components(client.get("/_dash-layout").get_json(), "AgGrid")
    assert grid["id"] == "library-grid"
    assert grid["rowData"] == []


@pytest.mark.parametrize("asset", ["style.css", "demand.css", "solar.css", "balance.css", "economics.css", "sensitivity.css", "optimisation.css", "scenarios.js", "icons.css", "house.svg", "solar.svg"])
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


def test_analysis_and_optimisation_are_explicit(client):
    page, _ = render_page(client, "/simulation-results")
    button, = [item for item in components(page, "Button") if item.get("id") == "run-analysis"]
    assert button["children"] == "Run analysis" and button["n_clicks"] == 0
    shell = client.get("/_dash-layout").get_json()
    solver, = [item for item in components(shell, "Button") if item.get("id") == "opt-run"]
    assert not solver.get("disabled") and solver["children"] == "Run optimisation"
    assert app.callback_map["opt-answer.data"]["inputs"] == [{"id": "opt-run", "property": "n_clicks"}]


def test_source_controls_are_mounted_once_outside_route_content(client):
    shell = client.get("/_dash-layout").get_json()
    main, = components(shell, "Main")
    router, *mounted = main["children"]
    panels = {c["props"]["id"]: c for c in mounted}
    assert len(mounted) == len(panels) == 8
    demand, solar = panels["demand-panel"], panels["solar-panel"]
    assert not list(components(router, "Upload"))
    for key, panel in (("demand", demand), ("solar", solar)):
        assert panel["props"]["id"] == key + "-panel"
        assert [u["id"] for u in components(panel, "Upload")] == [key + "-file"]
        assert key + "-clear" in [b.get("id") for b in components(panel, "Button")]
    assert sorted(u["id"] for u in components(shell, "Upload")) == ["demand-file", "library-import", "solar-file"]
    assert {s["id"] for s in components(main["children"], "Store")} >= {"solar-weather", "demand-hourly"}


def test_optimisation_ranges_mounted_and_edits_invalidate(client):
    shell = client.get("/_dash-layout").get_json()
    options = next(c for c in components(shell, "RadioItems") if c["id"] == "opt-mode")
    assert options["value"] == "range"
    assert {o["value"] for o in options["options"]} == {"range", "quotes"}
    fields = {f"opt-{tech}-{key}" for tech in ("pv", "battery")
              for key in ("minimum", "maximum", "step", "fixed", "rate")}
    assert fields <= {c["id"] for c in components(shell, "Input")}
    keys = fields | {"opt-mode"}
    assert keys <= {s["id"] for s in app.callback_map["opt-answer.data"]["state"]}
    assert keys <= {s["id"] for s in app.callback_map["opt-revision.data"]["inputs"]}
    assert keys <= {s["id"] for s in app.callback_map["library-save-data.data"]["state"]}
