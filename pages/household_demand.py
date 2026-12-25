"""Household demand controls. The panel stays mounted within the current tab."""

from calendar import month_abbr

import dash
from dash import dcc, html

from config import APP_NAME
from ui import INPUTS, icon

NAME = "Household Demand"

upload = dcc.Upload(
    id="demand-file",
    children=[
        html.Span(className="upload-icon", **{"aria-hidden": "true"}),
        html.Strong("Drop your CSV here"),
        html.Span("UTF-8  ·  Max 8 MiB  ·  110,000 readings"),
        html.Button("Choose CSV", type="button", className="choose-file"),
    ],
    multiple=False,
    className="drop-zone",
    className_active="drop-active",
)

settings = html.Div([
    html.Div([
        html.Label("Time zone for local timestamps", htmlFor="demand-zone"),
        dcc.Dropdown(["UTC", "Europe/London"], "UTC", id="demand-zone",
                     clearable=False, searchable=False),
    ]),
    html.Div([
        html.Label("Expected interval", htmlFor="demand-step"),
        dcc.Dropdown(
            [{"label": "Detect from file", "value": "auto"}] +
            [{"label": f"{m} min", "value": m} for m in (1, 5, 10, 15, 20, 30, 60)],
            "auto", id="demand-step", clearable=False, searchable=False,
        ),
    ]),
], className="demand-settings")

instructions = html.Div([
    html.H2("CSV format"),
    html.P("Use one of these two headers."),
    html.Div([html.Code("timestamp,demand_kwh"), html.Span("Interval energy")]),
    html.Div([html.Code("timestamp,demand_kw"), html.Span("Mean power")]),
    html.P(["Start each interval with ", html.Code("YYYY-MM-DD HH:MM"),
            ". Explicit ISO offsets override the selected time zone."]),
    html.P("Include at least two readings, 1–60 minutes apart. "
           "Keep a fixed interval, with no gaps, duplicates or negative values."),
], className="csv-format")


def month_choices(season, defaults):
    return html.Fieldset([
        html.Legend(season),
        dcc.Checklist(
            options=[{"label": month_abbr[m], "value": m} for m in range(1, 13)],
            value=defaults, id=f"{season.lower()}-months", className="month-choices",
        ),
    ], className=f"months {season.lower()}")


season_controls = html.Section([
    html.Div([
        html.H2("Seasonal profiles"),
        dcc.RadioItems(["All months", "Summer", "Winter"], "All months",
                       id="demand-season", className="season-toggle"),
    ], className="season-heading"),
    html.P("Filter the charts below by UTC calendar month. The load profile and file totals stay unchanged."),
    html.Details([
        html.Summary("Edit months"),
        html.P("Select months for each season. Leave other months unselected to include them only in All months."),
        month_choices("Summer", [6, 7, 8]),
        month_choices("Winter", [12, 1, 2]),
    ]),
    html.Div(id="season-summary", role="status"),
], className="season-controls")


layout = html.Div([
    html.Div([
        html.H1(NAME),
        html.P("Validated intervals stay in this tab for Simulation Results until you clear the file or refresh."),
    ]),
    html.A([icon("folder"), "CSV template"], download="household-demand.csv",
           href="data:text/csv;charset=utf-8,timestamp%2Cdemand_kwh%0A",
           className="template-link", title="Download a header-only energy template"),
], id="demand-heading", className="demand-title")

panel = html.Section([
    html.Div([
        html.Div([upload, settings], className="import-controls"),
        instructions,
    ], className="import-panel"),
    html.Div([
        html.Span(id="demand-filename"),
        html.Button([icon("close"), "Clear file"], id="demand-clear", type="button"),
    ], className="file-row"),
    dcc.Loading(
        html.Div(id="demand-output", **{"aria-live": "polite"}),
        type="circle", color="#185bce", delay_show=200,
    ),
    dcc.Store(id="demand-hourly", storage_type="memory"),
    season_controls,
    dcc.Loading(html.Div(id="season-charts"), type="circle", color="#185bce", delay_show=200),
], id="demand-panel", className="demand-page input-panel")

dash.register_page(
    __name__, path="/household-demand", name=NAME, title=f"{NAME} · {APP_NAME}",
    order=2, group=INPUTS, icon="house", available=True,
    summary="Upload a CSV and explore your load profile",
    input_panel=panel,
)
