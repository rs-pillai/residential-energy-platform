"""Solar inputs and tab-local storage. No weather requests on page load."""

from datetime import UTC, datetime
from urllib.parse import quote

import dash
from dash import dcc, html

from config import APP_NAME
from services.solar import COLUMNS
from ui import INPUTS

NAME = "Solar Resource"


def number(key, label, unit, value, low, high):
    return html.Div([
        html.Label(label, htmlFor="solar-" + key),
        html.Div([
            dcc.Input(id="solar-" + key, type="number", value=value, min=low, max=high,
                      step="any", debounce=True),
            html.Span(unit),
        ], className="solar-number"),
    ])


def build_panel():
    weather = html.Section([
        html.H2("Weather source"),
        dcc.RadioItems(
            [{"label": "ERA5", "value": "ERA5"}, {"label": "PVGIS TMY", "value": "PVGIS"},
             {"label": "Upload CSV", "value": "CSV"}],
            value="ERA5", id="solar-source", className="solar-source",
        ),
        html.Div([
            number("lat", "Latitude", "° N", 54.60, -90, 90),
            number("lon", "Longitude", "° E", -5.93, -180, 180),
        ], className="solar-fields"),
        html.P("Belfast example. Use negative values for south and west."),
        html.Div([
            html.Label("Historical year", htmlFor="solar-year"),
            dcc.Dropdown(list(range(datetime.now(UTC).year-1, 1939, -1)), 2024,
                         id="solar-year", clearable=False),
            html.P(["Hourly ERA5 reanalysis via ",
                    html.A("Open-Meteo", href="https://open-meteo.com/en/docs/historical-weather-api",
                           target="_blank"), " · ",
                    html.A("CC BY 4.0", href="https://creativecommons.org/licenses/by/4.0/",
                           target="_blank"), ". Loading sends coordinates and year to Open-Meteo."]),
        ], id="solar-era"),
        html.Div([
            html.Strong("PVGIS temporarily unavailable at the last service check"),
            html.P("Retry to send coordinates to the European Commission’s PVGIS service. "
                   "A typical meteorological year combines representative months from different years."),
        ], id="solar-tmy", hidden=True),
        html.Div([
            dcc.Upload(id="solar-file", multiple=False, className="drop-zone",
                       children=[html.Strong(id="solar-filename", children="Drop your weather file"),
                                 html.Button("Choose CSV", className="choose-file")]),
            html.P("UTC interval starts. Mean GHI, DNI and DHI in W/m², air temperature "
                   "in °C and wind in m/s. Use equal steps dividing each hour. UTF-8, up to 8 MiB."),
        ], id="solar-csv", hidden=True),
        html.Div([
            html.Button("Load weather", id="solar-load", className="choose-file"),
            html.Button("Clear weather", id="solar-clear", className="template-link"),
        ], className="weather-actions"),
    ], className="solar-panel")

    array = html.Section([
        html.H2("PV system"),
        html.Div([
            number("capacity_kwp", "Array capacity", "kWp", 4, 0, 1000),
            number("inverter_kw", "Inverter limit", "kW AC", 3.68, 0, 1000),
            number("tilt_deg", "Roof tilt", "°", 35, 0, 90),
            number("azimuth_deg", "Azimuth", "°", 180, 0, 360),
        ], className="solar-fields"),
        html.P("Tilt from horizontal. Azimuth clockwise from north (0°), "
               "through east (90°), south (180°) and west (270°)."),
        html.Div([
            number("losses_pct", "Other DC losses", "%", 10, 0, 100),
            number("efficiency_pct", "Inverter efficiency", "%", 96, 0, 100),
            number("gamma_pct_c", "Power coefficient", "%/°C", -0.4, -1, 0),
            number("export_limit_kw", "Site export limit", "kW AC", None, 0, 1000),
        ], className="solar-fields"),
        html.P("Leave the site limit blank for unlimited export. Zero prevents export. Household demand "
               "and storage take priority. These charts show available PV before site curtailment."),
    ], className="solar-panel")

    return html.Div([
        html.Div([weather, array], className="solar-panels"),
        html.Details([
            html.Summary("How generation is calculated"),
            html.P("pvlib projects direct and diffuse sunlight onto the array using an isotropic "
                   "sky and 20% ground reflectance. The Faiman model estimates cell temperature "
                   "from air temperature, wind and irradiance. Online wind at 10 m approximates wind at the array."),
            html.P("PVWatts DC uses the power coefficient relative to 25 °C. Other DC losses "
                   "apply once before conversion. The inverter caps AC power after efficiency "
                   "losses. Interval energy equals AC power multiplied by elapsed hours. "
                   "No local shading, storage or household consumption is modelled."),
        ], className="solar-method"),
        dcc.Loading([dcc.Store(id="solar-weather"), dcc.Store(id="solar-restore"), html.Div(id="solar-status", role="status")],
                    type="dot", color="#185bce"),
        dcc.Loading(html.Div(id="solar-output", **{"aria-live": "polite"}), type="dot", color="#185bce"),
        dcc.Download(id="solar-download"),
    ], id="solar-panel", className="input-panel")


layout = html.Div([
    html.Div([html.H1(NAME), html.P("Model AC generation. Results stay in this tab for simulation until you refresh or replace them.")]),
    html.A("Weather CSV template", className="template-link",
           href="data:text/csv;charset=utf-8," + quote(",".join(COLUMNS) + "\n"),
           download="weather-template.csv"),
], id="solar-heading", className="demand-title")
panel = build_panel()

dash.register_page(
    __name__, path="/solar-resource", name=NAME, title=f"{NAME} · {APP_NAME}",
    order=3, group=INPUTS, icon="sun", available=True,
    summary="Explore weather and model PV generation",
    input_panel=panel,
)
