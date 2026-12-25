"""Real, unlevered investment assumptions for the selected system."""

from datetime import UTC, datetime

import dash
from dash import dcc, html

from config import APP_NAME
from economy_ui import field, heading, panel
from ui import INPUTS

NAME = "Costs and Finance"

def cost(key, label, value=0, unit=""):
    return field("costs-" + key, label, unit, value, placeholder="Required" if value is None else None)


title, switches, status = heading(NAME, "Estimate the value of the selected system against grid-only supply.",
                "costs", "Include investment analysis")
layout = html.Div(title, id="costs-heading")

inputs = html.Section([
    switches, status,
    html.Div([
        panel("Upfront investment", [
            cost("pv_cost", "PV and inverter", None), cost("installation", "Installation"),
            cost("battery_cost", "Battery system"), cost("grant", "Upfront grant"),
        ], "Use total quoted costs in the tariff currency, in pounds, euros or dollars. "
           "Keep installation separate from equipment. Adjust grants to the selected system."),
        panel("Annual operation", [
            cost("annual_pv", "PV maintenance", 0, "/yr"),
            cost("annual_battery", "Battery maintenance", 0, "/yr"),
            cost("degradation_pct", "PV output decline", 0, "%/yr"),
            cost("escalation_pct", "Real import price growth", 0, "%/yr"),
            field("costs-export_growth_pct", "Real export price growth", "%/yr", placeholder="Same as import"),
        ], "Leave export growth blank to match import growth. Enter 0 for flat real export prices. PV decline scales AC "
           "generation before battery dispatch. Zero holds each assumption constant."),
        panel("Replacements", [
            cost("inverter_cost", "Inverter cost"), cost("inverter_every", "Replace every", 12, "years"),
            cost("replacement_cost", "Battery cost"), cost("battery_every", "Replace every", 10, "years"),
        ], "Set a cost to zero to omit it. Replacements fall at the end of each cycle before "
           "the final year. Battery costs apply only with storage enabled."),
        panel("Financial basis", [
            cost("price_year", "Price year", datetime.now(UTC).year),
            cost("years", "Project life", 20, "years"),
            cost("discount_pct", "Real discount rate", 4, "%/yr"),
        ], "Use constant price-year money and a real discount rate. The model assumes an outright "
           "purchase with no debt, tax relief or resale value. It needs one full local year."),
    ], className="solar-panels"),
    html.Div([
        dcc.Link("Electricity Tariffs →", href="/electricity-tariffs", className="template-link"),
        dcc.Link("Review inputs →", href="/simulation-results", className="template-link"),
    ], className="run-row"),
], id="costs-panel", className="input-panel")

dash.register_page(__name__, name=NAME, path="/costs-and-finance", order=6, group=INPUTS,
                   title=f"{NAME} · {APP_NAME}", icon="wallet", available=True,
                   summary="Set investment, maintenance and discount rates",
                   input_panel=inputs)
