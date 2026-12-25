"""Live, transient energy analysis using the current tab's inputs."""

import dash
from dash import dcc, html

from config import APP_NAME
from ui import ANALYSIS

NAME = "Simulation Results"
dash.register_page(
    __name__, name=NAME, path="/simulation-results", title=f"{NAME} · {APP_NAME}",
    order=7, group=ANALYSIS, icon="chart", available=True,
    summary="Explore grid exchange and solar coverage",
)

layout = html.Section([
    html.Div([
        html.Div([html.H1(NAME), html.P("AC energy balance for the selected period. Financial modelling is planned.")]),
    ], className="demand-title"),
    html.Div(id="balance-inputs", className="balance-inputs"),
    html.Div([
        dcc.Checklist([{"label": "Allow partial demand coverage", "value": "overlap"}],
                      value=[], id="balance-overlap"),
        html.P("By default PV must cover all demand dates. Enable this to use only the shared UTC period. "
               "Refresh the tab to clear all inputs."),
    ], className="balance-switch"),
    dcc.Loading(html.Div(id="balance-output", **{"aria-live": "polite"}),
                type="dot", delay_show=200, color="#185bce"),
    dcc.Download(id="balance-download"),
])
