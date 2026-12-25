"""Explicit analysis using the inputs retained in this tab."""

import dash
from dash import dcc, html

from config import APP_NAME
from ui import ANALYSIS

NAME = "Simulation Results"
dash.register_page(
    __name__, name=NAME, path="/simulation-results", title=f"{NAME} · {APP_NAME}",
    order=7, group=ANALYSIS, icon="chart", available=True,
    summary="Run energy, bill and investment analysis",
)


def layout(run=None, **kwargs):
    return html.Section([
        html.Div([
            html.Div([html.H1(NAME), html.P("Review your inputs and compare the selected system with grid supply.")]),
        ], className="demand-title"),
        html.Div(id="balance-inputs", className="balance-inputs"),
        html.Div([
            dcc.Checklist([{"label": "Allow partial demand coverage", "value": "overlap"}],
                          value=[], id="balance-overlap"),
            html.P("PV must cover the full demand period unless you opt into the shared UTC dates. "
                   "Investment returns need a complete year. Refreshing clears all inputs."),
            html.Div([
                html.Button("Run analysis", id="run-analysis", n_clicks=int(run == "1"), className="run-primary"),
                dcc.Link("Optimisation →", href="/optimisation", className="template-link"),
                dcc.Link("Save scenario →", href="/saved-scenarios", className="template-link"),
            ], className="run-row"),
        ], className="balance-switch"),
        dcc.Loading(html.Div(id="balance-output", **{"aria-live": "polite"}),
                    type="dot", delay_show=200, color="#185bce"),
        dcc.Loading([dcc.Download(id="sim-download"), html.Div(id="sim-feedback", role="status")],
                    type="dot", delay_show=250, color="#185bce"),
        dcc.Download(id="balance-download"),
        dcc.Download(id="bills-download"),
        dcc.Download(id="cash-download"),
    ])
