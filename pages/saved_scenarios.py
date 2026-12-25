"""An explicit, local browser library of reproducible projects."""

import dash
import dash_ag_grid as dag
from dash import dcc, html

from config import APP_NAME
from ui import WORKSPACE

NAME = "Saved Scenarios"
layout = html.Div([
    html.Div([html.H1(NAME), html.P("Keep named copies of a system and compare their calculated results.")]),
    dcc.Link("Optimisation →", href="/optimisation", className="template-link"),
], id="library-heading", className="demand-title")

COLUMNS = [
    ("name", "Scenario"), ("pv", "PV (kWp)"), ("battery", "Battery (kWh)"), ("npv", "NPV"),
    ("currency", "Currency"), ("bill", "Period bill"), ("imports", "Grid (kWh)"),
    ("demand", "Demand (kWh)"), ("source", "Weather"), ("start", "Start (UTC)"),
    ("end", "End (UTC)"), ("years", "Years"), ("price_year", "Price year"),
    ("notes", "Notes"), ("created", "Created"), ("revision", "Code revision"),
]

panel = html.Section([
    html.Div([
        html.Section([
            html.H2("Create scenario"),
            html.Div([html.Label("Scenario name", htmlFor="library-name"),
                      dcc.Input(id="library-name", maxLength=80, placeholder="Choose a unique name")]),
            html.Div([html.Label("Notes (optional)", htmlFor="library-notes"),
                      dcc.Textarea(id="library-notes", rows=2, maxLength=500,
                                   placeholder="What changed in this configuration?")]),
            html.P("Saves the current inputs, weather and sizing settings. To save an optimised design, "
                   "apply it in Optimisation first."),
            html.Button("Save scenario", id="library-save", className="run-primary"),
        ], className="solar-panel"),
        html.Section([
            html.H2("Scenario library"),
            html.Div([html.Label("Saved on this browser", htmlFor="library-choice"),
                      dcc.Dropdown(id="library-choice", options=[], placeholder="Select a scenario",
                                   clearable=False)]),
            html.P("Loading replaces the active inputs in this tab. Save any changes you want to keep first."),
            html.Div([
                html.Button("Load scenario", id="library-load", className="run-primary"),
                html.Button("Export JSON", id="library-export", className="template-link"),
                dcc.ConfirmDialogProvider(html.Button("Delete", className="template-link"),
                                          id="library-delete", message="Delete the selected saved scenario?"),
            ], className="run-row"),
            dcc.Upload(html.Button("Import scenario JSON", className="template-link"),
                       id="library-import", multiple=False, accept=".json"),
        ], className="solar-panel"),
    ], className="solar-panels"),
    dcc.Loading([dcc.Store(id="library-save-data"), dcc.Store(id="library-restore"),
                 html.Div(id="library-feedback", role="status"),
                 html.Div(id="library-applied", role="status")], type="dot", color="#185bce"),
    html.Section([
        html.H2("Compare scenarios"),
        html.P("Scroll across for dates, notes and financial basis. Compare like periods, tariffs, currencies "
               "and project lives. Blank financial results are unavailable."),
        dag.AgGrid(id="library-grid", rowData=[], columnDefs=[
            {"field": key, "headerName": label, "width": 235 if key in ("start", "end", "notes", "created") else 155,
             **({"pinned": "left"} if key == "name" else {}),
             **({"valueFormatter": {"function": "params.value == null ? '—' : d3.format(',.2f')(params.value)"}}
                if key in ("bill", "imports", "demand", "npv") else {})}
            for key, label in COLUMNS], defaultColDef={"sortable": True, "resizable": True},
            dashGridOptions={"localeText": {"noRowsToShow": "No saved scenarios"}},
            style={"height": 270, "width": "100%"}),
    ], className="demand-chart"),
    html.P("Local storage includes household readings, location and prices. Only save on a trusted device. "
           "Clearing browser data can remove scenarios. Export a private JSON backup for other devices.",
           className="library-privacy"),
    dcc.Download(id="library-download"),
], id="library-panel", className="input-panel")

dash.register_page(__name__, path="/saved-scenarios", name=NAME, title=f"{NAME} · {APP_NAME}",
                   order=1, group=WORKSPACE, icon="folder", available=True, input_panel=panel)
