"""Scope of the next phase. No solver or synthetic recommendations."""

import dash
from dash import dcc, html

from config import APP_NAME
from ui import ANALYSIS

NAME = "Optimisation"
dash.register_page(__name__, name=NAME, path="/optimisation", order=9, group=ANALYSIS,
                   title=f"{NAME} · {APP_NAME}", icon="target", available=False,
                   summary="Compare candidate system sizes")

layout = html.Section([
    html.Div([
        html.Div([html.H1(NAME), html.P("System sizing is planned for the next phase.")]),
        html.Span("Not implemented", className="status"),
    ], className="demand-title"),
    html.Section([
        html.H2("Run optimisation"),
        html.P("The optimiser will need a goal, candidate PV and battery sizes, equipment limits "
               "and a cost model for each size. No search or recommendations are available yet."),
        html.P("You can already evaluate one fixed configuration using the demand, solar, "
               "battery, tariff and cost settings in this tab."),
        html.Div([
            html.Button("Run optimisation", disabled=True, className="run-primary"),
            dcc.Link("Run analysis", href="/simulation-results?run=1", className="template-link"),
        ], className="run-row"),
    ], className="demand-chart"),
])
