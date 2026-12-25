"""Shared Dash components. Page metadata is the single source for navigation."""

import dash
import dash_bootstrap_components as dbc
from dash import dcc, html

from config import APP_NAME

WORKSPACE = "Workspace"
INPUTS = "Model inputs"
ANALYSIS = "Analysis"


def icon(name):
    return html.Span(className=f"icon icon-{name}", **{"aria-hidden": "true"})


def pages_in(group):
    return [p for p in dash.page_registry.values() if p["group"] == group]


def sidebar():
    sections = []
    for group in (WORKSPACE, INPUTS, ANALYSIS):
        sections.append(html.H2(group))
        for page in pages_in(group):
            sections.append(
                dbc.NavLink(
                    [icon(page["icon"]), page["name"]],
                    id={"type": "navigation", "page": page["path"]},
                    href=page["relative_path"],
                    active="exact",
                )
            )
    return html.Aside(
        [
            html.Div([
                dcc.Link([html.Img(src="/assets/solar.svg", alt=""), APP_NAME],
                         href="/", className="brand"),
                html.Button(icon("close"), id="close-menu", title="Close navigation"),
            ], className="brand-row"),
            html.Nav(sections, **{"aria-label": "Main navigation"}),
            html.Div([icon("monitor"), "Local workspace"], className="local"),
        ],
        id="sidebar",
    )


def guide():
    return html.Dialog([
        html.Form(html.Button(icon("close"), title="Close guide"), method="dialog"),
        html.H2("Platform guide", id="guide-title"),
        html.P("Phase 3 covers Household Demand and Solar Resource. Other modules "
               "are still planned."),
        html.H3("Household Demand"),
        html.P("Upload a CSV of interval energy or mean power. Choose the time zone "
               "for local timestamps and check the detected interval. Charts use UTC. "
               "Leaving the page clears the upload."),
        html.H3("Solar Resource"),
        html.P("Enter coordinates and load weather from a provider or your CSV. "
               "Change PV settings to recalculate generation. Download the UTC "
               "intervals before leaving the page to keep your results."),
        html.H3("Analysis"),
        html.P("These pages describe the questions that simulation, sensitivity "
               "analysis and optimisation will address."),
        html.H3("Saved Scenarios"),
        html.P("Inspect the proposed scenario table. It contains no records."),
    ], id="guide", **{"aria-labelledby": "guide-title"})


def module_card(page):
    available = page.get("available", False)
    description = [html.H3(page["name"]), html.P(page["summary"])]
    if page["group"] == INPUTS:
        description.append(html.Span(
            "Available" if available else "Not implemented",
            className="status ready" if available else "status",
        ))
    return dcc.Link([
        html.Div(icon(page["icon"]), className="tile"),
        html.Div(description, className="card-description"),
        icon("arrow"),
    ], href=page["relative_path"], className=f'card {page["icon"]}')


def module_section(group):
    heading = [html.H2(group)]
    if group == ANALYSIS:
        heading.append(html.Span("Not implemented", className="status"))
    return html.Section([
        html.Div(heading, className="section-heading"),
        html.Div([module_card(page) for page in pages_in(group)],
                 className="cards inputs" if group == INPUTS else "cards analysis"),
    ])


def module_layout(name, symbol, summary, details):
    return html.Section([
        dcc.Link([icon("back"), "Overview"], href="/", className="back"),
        html.Div([
            html.Div(icon(symbol), className="tile"),
            html.Span("Not implemented", className="status"),
            html.H1(name),
            html.P(summary),
        ], className=f"module-heading {symbol}"),
        details,
    ])


def register_page(module, *, name, path, order, group, symbol, summary, scope):
    """Register a read-only page explaining the future module's scope."""
    details = html.Div([
        html.H2("Planned scope"),
        html.Dl([html.Div([html.Dt(label), html.Dd(description)])
                 for label, description in scope]),
    ], className="scope")
    dash.register_page(
        module, path=path, name=name, title=f"{name} · {APP_NAME}", order=order,
        group=group, icon=symbol, summary=summary,
        layout=module_layout(name, symbol, summary, details),
    )
