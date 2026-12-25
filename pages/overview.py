"""The landing page links to registered modules without running any models."""

import dash
from dash import html

from config import APP_NAME
from ui import ANALYSIS, INPUTS, WORKSPACE, module_section

dash.register_page(__name__, path="/", name="Overview", title=f"Overview · {APP_NAME}",
                   order=0, group=WORKSPACE, icon="overview")


def layout(**kwargs):
    # Wait until all other pages have been discovered before building the cards.
    return html.Div([
        html.Section([
            html.Div("Phase 7 · Optimisation and scenarios", className="phase"),
            html.H1("Solar PV & Battery Storage"),
            html.P("A techno-economic modelling platform for residential energy systems."),
        ], className="hero"),
        module_section(INPUTS),
        module_section(ANALYSIS),
    ])
