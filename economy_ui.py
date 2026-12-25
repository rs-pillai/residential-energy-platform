"""Small, accessible form components for the two financial input pages."""

from dash import dcc, html


def field(key, label, unit, value=None, *, placeholder=None, text=False):
    return html.Div([
        html.Label(label, htmlFor=key),
        html.Div([
            dcc.Input(id=key, type="text" if text else "number", value=value,
                      placeholder=placeholder, debounce=True, persistence=True,
                      persistence_type="memory", **({} if text else {"step": "any"})),
            html.Span(["p", unit], id=key+"-unit") if unit in ("/day", "/kWh")
            else html.Span(unit) if unit else None,
        ], className="solar-number"),
    ])


def choice(key, label, options, default):
    return html.Div([
        html.Label(label, htmlFor=key),
        dcc.Dropdown(options, default, id=key, clearable=False, searchable=False,
                     persistence=True, persistence_type="memory"),
    ])


def panel(title, fields, description):
    return html.Section([
        html.H2(title), html.Div(fields, className="solar-fields"), html.P(description),
    ], className="solar-panel")


def heading(title, description, key, toggle):
    return html.Div([
        html.Div([
            html.Div([html.H1(title), html.P(description)]),
            dcc.Link("Run analysis", href="/simulation-results?run=1", className="run-primary"),
        ], className="demand-title"),
        html.Div([
            dcc.Checklist([{"label": toggle, "value": "on"}], [], id=key+"-enabled",
                          persistence=True, persistence_type="memory"),
            html.P("Press Enter or leave a field to apply changes in this tab."),
        ], className="balance-switch"),
        html.Div(id=key+"-status", role="status"),
    ])
