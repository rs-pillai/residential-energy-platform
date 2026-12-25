"""Sizing controls, kept mounted while users review their input pages."""

import dash
from dash import dcc, html

from config import APP_NAME
from ui import ANALYSIS

NAME = "Optimisation"
layout = html.Div([
    html.Div([html.H1(NAME), html.P("Find the highest net present value among your equipment quotes.")]),
    dcc.Link("Saved Scenarios →", href="/saved-scenarios", className="template-link"),
], id="opt-heading", className="demand-title")


def quotes(key, title, label, hint, detail):
    return html.Section([
        html.H2(title), html.Div([
            html.Label(label, htmlFor="opt-"+key),
            dcc.Textarea(id="opt-"+key, value="", rows=4, placeholder=hint, spellCheck=False),
        ]), html.P(detail),
    ], className="solar-panel")


panel = html.Section([
    html.Div(id="opt-inputs", className="opt-inputs"),
    html.Div([
        quotes("arrays", "PV and inverter", "kWp, total price, optional inverter kW",
               "One quote per line\nExample only\n3.6, 4800, 3.6",
               "Include the inverter in the price. Omit its kW to use the current inverter limit."),
        quotes("stores", "Battery storage", "kWh, total price, optional charge kW, discharge kW",
               "One quote per line\nExample only\n5, 2800, 2.5, 2.5",
               "Enable Battery Storage for these quotes. Omit both power limits to use the current settings."),
    ], className="solar-panels"),
    html.Section([
        html.H2("Selection criteria"),
        html.Div([
            html.Div([html.Label("Net upfront budget", htmlFor="opt-budget"),
                      html.Div(dcc.Input(id="opt-budget", type="number", step="any",
                                         placeholder="No limit"), className="solar-number")]),
            html.Div([html.Label("Minimum self-sufficiency (%)", htmlFor="opt-target"),
                      html.Div(dcc.Input(id="opt-target", type="number", min=0, max=100, value=0,
                                         step="any"), className="solar-number")]),
        ], className="solar-fields"),
        html.P("Blank lists use the current equipment and prices. Entered lists replace those choices. "
               "The search always includes PV alone and grid-only supply. Use major currency units. List zero prices explicitly."),
        html.Div(id="opt-preview", role="status"),
        html.Div([html.Button("Run optimisation", id="opt-run", className="run-primary"),
                  html.Small("Maximise NPV · Pyomo + HiGHS · Up to 64 equipment combinations")],
                 className="run-row"),
    ], className="solar-panel opt-limits"),
    html.Details([
        html.Summary("How sizing works"),
        html.P("Each quote is simulated for a full local year. PV charges the battery only from surplus. "
               "Every battery starts at reserve. The self-sufficiency target applies to year one. "
               "Installation, grant, maintenance and replacement costs stay fixed across installed sizes. "
               "Storage costs apply only with a battery. Use a grant valid for every PV option."),
        html.P("HiGHS selects one feasible design. An independent check compares all combinations. "
               "Ties favour lower investment. Only the sizes you supply are considered. "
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
                   summary="Choose PV and storage from real quotes")
