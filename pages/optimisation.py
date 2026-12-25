"""Sizing controls, kept mounted while users review their input pages."""

import dash
from dash import dcc, html

from config import APP_NAME
from economy_ui import field, choice
from engine.optimisation import GOALS
from ui import ANALYSIS

NAME = "Optimisation"
layout = html.Div([
    html.Div([html.H1(NAME), html.P("Compare household savings, export income and upfront investment.")]),
    dcc.Link("Saved Scenarios →", href="/saved-scenarios", className="template-link"),
], id="opt-heading", className="demand-title")


def quotes(key, title, label, hint, detail):
    return html.Section([
        html.H2(title), html.Div([
            html.Label(label, htmlFor="opt-"+key),
            dcc.Textarea(id="opt-"+key, value="", rows=4, placeholder=hint, spellCheck=False),
        ]), html.P(detail),
    ], className="solar-panel")


def capacity(key, title, unit, low, high, step):
    def number(field, label, value, suffix=""):
        name = f"opt-{key}-{field}"
        return html.Div([
            html.Label(label, htmlFor=name),
            html.Div([dcc.Input(id=name, type="number", step="any", min=0, value=value,
                                placeholder="Required" if value is None else None),
                      html.Span(suffix)], className="solar-number"),
        ])

    return html.Section([
        html.H2(title),
        html.Div([number("minimum", "Minimum", low, unit), number("maximum", "Maximum", high, unit),
                  number("step", "Step", step, unit)], className="opt-axis"),
        html.Div([number("rate", f"Cost per {unit}", None), number("fixed", "Fixed equipment cost", 0)],
                 className="solar-fields"),
        html.P(id=f"opt-{key}-detail"),
    ], id=f"opt-{key}-range", className="solar-panel")


panel = html.Section([
    html.Div(id="opt-inputs", className="opt-inputs"),
    dcc.RadioItems(id="opt-mode", value="range", className="solar-source opt-mode", options=[
        {"label": "Capacity ranges", "value": "range"}, {"label": "Equipment quotes", "value": "quotes"}]),
    html.Div([
        html.Div([
            capacity("pv", "Solar PV", "kWp", 0.5, 10, 0.5),
            capacity("battery", "Battery storage", "kWh", 1, 15, 1),
            html.Section([html.H2("Battery storage is off"),
                          html.P("Only PV sizes and grid supply will be compared."),
                          dcc.Link("Enable Battery Storage →", href="/battery-storage")],
                         id="opt-no-battery", className="solar-panel", hidden=True),
        ], className="solar-panels"),
        html.P("Equipment cost = fixed cost + size × unit cost. Use the tariff currency and include the inverter "
               "in PV costs. Installation and grants come from Costs and Finance. Both upper limits are tested, "
               "even if the last step is shorter.", className="opt-detail"),
    ], id="opt-ranges"),
    html.Div([
        quotes("arrays", "PV and inverter", "kWp, total price, optional inverter kW",
               "One quote per line\nExample only\n3.6, 4800, 3.6",
               "Include the inverter in the price. Omit its kW to use the current inverter limit."),
        quotes("stores", "Battery storage", "kWh, total price, optional charge kW, discharge kW",
               "One quote per line\nExample only\n5, 2800, 2.5, 2.5",
               "Enable Battery Storage for these quotes. Omit both power limits to use the current settings."),
    ], id="opt-quotes", className="solar-panels", hidden=True),
    html.Section([
        html.H2("Selection criteria"),
        html.Div([
            choice("opt-goal", "Optimisation objective",
                   [{"label": name, "value": key} for key, name in GOALS.items()], "npv"),
            html.Div(field("opt-allowance", "Maximum NPV to give up", "", 0),
                     id="opt-allowance-wrap", hidden=True),
        ], className="solar-fields"),
        html.P(id="opt-goal-help"),
        html.Div([
            html.Div([html.Label("Net upfront budget", htmlFor="opt-budget"),
                      html.Div(dcc.Input(id="opt-budget", type="number", step="any",
                                         placeholder="No limit"), className="solar-number")]),
            html.Div([html.Label("Minimum self-sufficiency (%)", htmlFor="opt-target"),
                      html.Div(dcc.Input(id="opt-target", type="number", min=0, max=100, value=0,
                                         step="any"), className="solar-number")]),
            field("opt-consumption", "Minimum self-consumption", "%", 0),
            html.Div(id="opt-site-info", className="opt-detail"),
        ], className="solar-fields"),
        html.P("Self-sufficiency measures household demand served by solar. Self-consumption measures available "
               "PV used directly or sent to storage. Curtailment counts as unused. Both thresholds apply to year one."),
        html.P("Leave the budget blank for no limit. A positive threshold excludes grid-only supply."),
        html.Div(id="opt-preview", role="status"),
        html.Div([html.Button("Run optimisation", id="opt-run", className="run-primary"),
                  html.Small("All combinations · Pyomo + HiGHS")],
                 className="run-row"),
    ], className="solar-panel opt-limits"),
    html.Details([
        html.Summary("How sizing works"),
        html.P("Each system is simulated for a full local year. PV charges the battery only from surplus. "
               "Every battery starts at reserve. The self-sufficiency target applies to year one. "
               "Installation, grant, maintenance and replacement costs stay fixed across installed sizes. "
               "Storage costs apply only with a battery. Use a grant valid for every PV option."),
        html.P("Ranges keep the current inverter and battery power limits. Without PV the battery cannot charge. "
               "Use Equipment quotes for different power limits or non-linear prices. Blank quote lists use current "
               "equipment and prices. Nonempty lists replace them. The quote limit is 64 installed designs."),
        html.P("HiGHS selects one feasible design. An independent check compares all combinations. "
               "Ties favour lower investment. Capacity ranges test every pair on your chosen steps, up to 10,000 installed designs. "
               "Long projects and fine time steps can take several minutes."),
    ], className="solar-method"),
    dcc.Store(id="opt-revision", data={"version": 0}), dcc.Store(id="opt-data"),
    html.Div([html.Button("Apply selected system", id="opt-apply", className="run-primary"),
              html.Button("Download comparison CSV", id="opt-export", className="template-link"),
              html.Button("Download optimisation PDF", id="opt-pdf", className="template-link"),
              dcc.Link("Save scenario →", href="/saved-scenarios", className="template-link")],
             className="run-row", id="opt-actions", hidden=True),
    dcc.Download(id="opt-report"), html.Div(id="opt-feedback", role="status"),
    dcc.Loading([dcc.Store(id="opt-answer"), html.Div(id="opt-result", **{"aria-live": "polite"})],
                type="dot", color="#185bce", show_initially=False),
    html.Div(id="opt-applied", role="status"), dcc.Download(id="opt-download"),
], id="opt-panel", className="input-panel")

dash.register_page(__name__, name=NAME, path="/optimisation", order=9, group=ANALYSIS,
                   title=f"{NAME} · {APP_NAME}", icon="target", available=True, input_panel=panel,
                   summary="Search PV and battery sizes or compare quotes")
