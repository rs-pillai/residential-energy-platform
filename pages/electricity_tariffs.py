"""Flat and time-of-use electricity schedules."""

import dash
from dash import dcc, html

from config import APP_NAME
from economy_ui import choice, field, heading, panel
from ui import INPUTS

NAME = "Electricity Tariffs"

def time_band(number):
    key = f"band-{number}-"
    return html.Div([
        html.H3(f"Band {number}"),
        html.Div([
            choice(key+"days", "Applies on", ["Daily", "Weekdays", "Weekends"], "Daily"),
            field(key+"start", "Start", "", placeholder="HH:MM", text=True),
            field(key+"end", "End", "", placeholder="HH:MM", text=True),
            field(key+"import_rate", "Import", "/kWh"),
            field(key+"export_rate", "Export", "/kWh"),
        ], className="tariff-band"),
    ], id=f"band-{number}", hidden=True)


title, switches, status = heading(NAME, "Compare grid-only and solar bills on the same tariff.",
            "tariff", "Include electricity bills in analysis")
layout = html.Div(title, id="tariff-heading")

inputs = html.Section([
    switches, status,
    html.Div([
        panel("Standard rates", [
            field("tariff-import_rate", "Import rate", "/kWh", placeholder="Required"),
            field("tariff-export_rate", "Export credit", "/kWh", 0),
            field("tariff-daily", "Standing charge", "/day", 0),
            choice("tariff-currency", "Currency", ["GBP", "EUR", "USD"], "GBP"),
        ], "Use pence for GBP or cents for EUR and USD, including any taxes. "
           "For example, enter 25 for £0.25/kWh. Negative unit prices are allowed."),
        panel("Billing calendar", [
            choice("tariff-zone", "Local clock", ["Europe/London", "UTC"], "Europe/London"),
            choice("tariff-count", "Time bands", [{"label": "Flat rate", "value": 0}] + [
                {"label": f"{i} override" + ("s" if i > 1 else ""), "value": i} for i in (1, 2, 3)
            ], 0),
            field("tariff-valid_from", "Valid from", "", placeholder="YYYY-MM-DD", text=True),
            field("tariff-valid_to", "Valid through", "", placeholder="YYYY-MM-DD", text=True),
        ], "Both dates are optional and inclusive. Standing charges are prorated to the "
           "portion of each local day covered by the data."),
    ], className="solar-panels"),
    html.Section([
        html.H2("Time-of-use rates"),
        html.P("Choose time bands above to override both prices. Use 24-hour local time and the same "
               "pence or cents as standard rates. An overnight band belongs to its start day."),
        *[time_band(n) for n in (1, 2, 3)],
        html.Div(id="tariff-preview"),
    ], className="demand-chart"),
    html.Div([
        dcc.Link("Costs and Finance →", href="/costs-and-finance", className="template-link"),
        dcc.Link("Review inputs →", href="/simulation-results", className="template-link"),
    ], className="run-row"),
], id="tariff-panel", className="input-panel")

dash.register_page(__name__, name=NAME, path="/electricity-tariffs", order=5, group=INPUTS,
                   title=f"{NAME} · {APP_NAME}", icon="bolt", available=True,
                   summary="Price imports, exports and standing charges",
                   input_panel=inputs)
