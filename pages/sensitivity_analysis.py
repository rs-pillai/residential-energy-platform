"""One-at-a-time sensitivity controls and a tab-local set of calculated cases."""

import dash
from dash import dcc, html

from config import APP_NAME
from engine.sensitivity import PARAMETERS
from ui import ANALYSIS

NAME = "Sensitivity Analysis"
layout = html.Div([
    html.Div([
        html.H1(NAME),
        html.P("Vary one assumption and compare each result with your current system."),
    ]),
    dcc.Link("Simulation Results →", href="/simulation-results", className="template-link"),
], id="sensitivity-heading", className="demand-title")


def numeric(key, title, **kwargs):
    return html.Div([
        html.Label(title, htmlFor=key),
        html.Div(dcc.Input(id=key, type="number", **kwargs), className="solar-number"),
    ])


panel = html.Section([
    html.Section([
        html.H2("Parameter range"),
        html.Div([
            html.Div([
                html.Label("Change one input", htmlFor="sweep-key"),
                dcc.Dropdown([{"value": k, "label": v[0]} for k, v in PARAMETERS.items()],
                             "load.scale", id="sweep-key", clearable=False),
            ]),
            numeric("sweep-low", "Minimum", step="any"),
            numeric("sweep-high", "Maximum", step="any"),
            numeric("sweep-count", "Points", value=5, min=2, max=21, step=1),
        ], className="sweep-fields"),
        html.Div(id="sweep-reference", role="status"),
        dcc.Checklist([{"label": "Allow partial demand coverage", "value": "overlap"}],
                      value=[], id="sweep-overlap"),
        html.Div([
            html.Button("Run sensitivity", id="sweep-run", className="run-primary"),
            html.P("Choose 2–21 evenly spaced values. The current value is always included."),
        ], className="run-row"),
    ], className="solar-panel sweep-controls"),
    html.Details([
        html.Summary("What stays fixed?"),
        html.P("The study uses the same demand dates and weather for every case. Changing a PV "
               "setting reruns generation, including clipping. Changing capacity leaves equipment "
               "quotes and power limits fixed. Changing a standard rate leaves time bands fixed."),
        html.P("Enable storage, tariffs or finance on their input pages to test those assumptions. "
               "Bills use the simulated period. NPV needs one complete local year. "
               "Changing an input clears previous results. The study never changes your system."),
    ], className="solar-method"),
    dcc.Store(id="sweep-revision", data={"version": 0}),
    dcc.Loading([
        dcc.Store(id="sweep-answer"),
        dcc.Store(id="sweep-data"),
        html.Div(id="sweep-status", role="status"),
    ], type="dot", color="#185bce"),
    html.Div([
        html.Div([
            html.Div([
                html.Label("Compare results", htmlFor="sweep-metric"),
                dcc.Dropdown(id="sweep-metric", clearable=False, searchable=False),
            ]),
            html.Button("Download study CSV", className="template-link", id="sweep-export"),
        ], className="sweep-actions"),
        html.Div(id="sweep-view", **{"aria-live": "polite"}),
    ], id="sweep-results", hidden=True),
    dcc.Download(id="sweep-download"),
], className="input-panel", id="sensitivity-panel")

dash.register_page(
    __name__, path="/sensitivity-analysis", name=NAME, title=f"{NAME} · {APP_NAME}",
    order=8, group=ANALYSIS, icon="sliders", available=True, input_panel=panel,
    summary="Test how one input changes energy and returns",
)
