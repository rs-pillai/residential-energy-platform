"""Page-local controls with transient, per-tab settings."""

import dash
from dash import dcc, html

from config import APP_NAME
from ui import INPUTS

NAME = "Battery Storage"

def field(key, label, unit, value, maximum=100):
    return html.Div([
        html.Label(label, htmlFor="battery-" + key),
        html.Div([
            dcc.Input(id="battery-" + key, type="number", value=value, min=0, max=maximum,
                      step="any", debounce=True, persistence=True, persistence_type="memory"),
            html.Span(unit),
        ], className="solar-number"),
    ])


layout = html.Div([
    html.Div([
        html.Div([html.H1(NAME), html.P("Store surplus PV to meet later household demand.")]),
        dcc.Link("Simulation Results →", href="/simulation-results", className="template-link"),
    ], className="demand-title"),
], id="battery-heading")

panel = html.Section([
    html.Div([
        dcc.Checklist([{"label": "Include a battery in this simulation", "value": "on"}], [],
                      id="battery-enabled", persistence=True, persistence_type="memory"),
        html.P("Settings apply in this tab. Press Enter or leave a field to update."),
    ], className="balance-switch"),
    html.Div([
        html.Section([
            html.H2("Storage capacity"),
            html.Div([
                field("capacity_kwh", "Nominal capacity", "kWh", 5, 1000),
                field("initial_pct", "Initial charge", "%", 10),
                field("min_pct", "Minimum charge", "%", 10),
                field("max_pct", "Maximum charge", "%", 100),
            ], className="solar-fields"),
            html.P("Percentages refer to nominal capacity. Energy below the minimum stays in reserve."),
        ], className="solar-panel"),
        html.Section([
            html.H2("Power and losses"),
            html.Div([
                field("charge_kw", "Charge limit", "kW", 2.5, 1000),
                field("discharge_kw", "Discharge limit", "kW", 2.5, 1000),
                field("charge_pct", "Charge efficiency", "%", 95),
                field("discharge_pct", "Discharge efficiency", "%", 95),
            ], className="solar-fields"),
            html.P("Limits are AC power at the household connection. Each efficiency applies once."),
        ], className="solar-panel"),
    ], className="solar-panels"),
    html.Div(id="battery-status", role="status"),
    html.Details([
        html.Summary("How the battery operates"),
        html.P("PV serves the house first. Surplus charges the battery before export. "
               "The battery covers deficits before the grid. Grid charging and battery "
               "export are disabled. The final charge is reported without forcing a reset."),
    ], className="solar-method"),
], id="battery-panel", className="input-panel")

dash.register_page(
    __name__, name=NAME, path="/battery-storage", title=f"{NAME} · {APP_NAME}",
    order=4, group=INPUTS, icon="battery", available=True,
    summary="Set battery limits and compare grid use",
    input_panel=panel,
)
