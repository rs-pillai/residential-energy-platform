"""Input feedback, energy prices and financial presentation. No pricing logic."""

import dash_ag_grid as dag
import plotly.graph_objects as go
from dash import Input, Output, State, dcc, html, no_update, set_props

from callbacks.charts import chart
from services.economics import analyse, costs_from, tariff_from

TARIFF = ("import_rate", "export_rate", "daily", "currency", "zone", "valid_from", "valid_to")
BAND = ("days", "start", "end", "import_rate", "export_rate")
COSTS = ("pv_cost", "installation", "battery_cost", "grant", "annual_pv", "annual_battery",
         "degradation_pct", "escalation_pct", "inverter_cost", "inverter_every",
         "replacement_cost", "battery_every", "price_year", "years", "discount_pct", "export_growth_pct")
BLUE, GREEN = "#185bce", "#087b69"
SYMBOLS = {"GBP": "£", "EUR": "€", "USD": "$"}


def message(text, error=False):
    return html.Div(str(text), className="validation invalid" if error else "validation valid",
                    role="alert" if error else "status")


def tariff_label(plan):
    count = len(plan.bands)
    return ("Flat rate", "1 override", "2 overrides", "3 overrides")[count]


def week_plot(tariff, unit):
    edges, rates = tariff.changes()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    stamps = [f"{days[m // 1440 % 7]} {m // 60 % 24:02d}:{m % 60:02d}" for m in edges]
    figure = go.Figure()
    for i, (label, colour) in enumerate((("Import", BLUE), ("Export", GREEN))):
        figure.add_scatter(x=edges, y=rates[:, i], name=label, mode="lines", customdata=stamps,
                           line={"shape": "hv", "color": colour},
                           hovertemplate="%{customdata} · %{y:,.3f}<extra></extra>")
    figure.update_xaxes(tickvals=[day*1440 for day in range(7)], ticktext=days,
                        range=[0, 10080], fixedrange=False)
    return chart("Weekly rates", f"Local clock · {tariff.zone}. Hover at a change to inspect the time.",
                 figure, unit + "/kWh")


def tariff_form(enabled, count, *values):
    if type(count) is not int or count not in range(4):
        set_props("active-tariff", {"data": {"bands": None}})
        return message("Select a valid number of time bands.", True), [], True, True, True
    hidden = [n > count for n in (1, 2, 3)]
    data = dict(zip(TARIFF, values))
    parts = values[len(TARIFF):]
    data["bands"] = [dict(zip(BAND, parts[i*len(BAND):])) for i in range(count)]
    active = enabled == ["on"]
    set_props("active-tariff", {"data": data if active else None})
    if not active:
        return (html.P("Bills are off. Enable them above to apply this tariff."), [], *hidden)
    try:
        t = tariff_from(data)
    except ValueError as exc:
        return message(exc, True), [], *hidden
    unit = "p" if t.currency == "GBP" else "¢"
    rows = [("Standard", "All other times", t.import_rate, t.export_rate)] + [
        (b.days, f"{b.start} – {b.end}", b.import_rate, b.export_rate) for b in t.bands]
    preview = html.Table([
        html.Thead(html.Tr([html.Th(title) for title in
                            ("Days", "Local time", f"Import ({unit})", f"Export ({unit})")])),
        html.Tbody([html.Tr([html.Td(val) for val in row]) for row in rows]),
    ], className="balance-table")
    return (message(f"{t.currency} · {t.zone} · {t.daily:g}{unit} per day · "
                    f"{tariff_label(t)}"), [preview, week_plot(t, unit)] if t.bands else preview, *hidden)


def costs_form(enabled, *values):
    settings = dict(zip(COSTS, values))
    battery, tariff = values[len(COSTS):]
    active = enabled == ["on"]
    set_props("active-costs", {"data": settings if active else None})
    if not active:
        return html.P("Investment analysis is off. Enable it above to apply these costs.")
    try:
        costs = costs_from(settings)
        plan = tariff_from(tariff)
        if plan is None:
            return message("Enable Electricity Tariffs to include investment returns.", True)
        upfront = costs.investment(battery is not None)
        if upfront < 0:
            return message("The grant exceeds the cost of the enabled equipment.", True)
        mode = "PV and battery" if battery is not None else "PV alone"
        return message(f"{mode} · Net investment {plan.currency} {upfront:,.2f} · "
                       f"{costs.years} years · {costs.price_year} prices")
    except ValueError as exc:
        return message(exc, True)


def financial_links(tariff, costs):
    try:
        plan = tariff_from(tariff)
        price = f"{plan.currency} · {plan.zone} · {tariff_label(plan)}" if plan else "Optional · Bills off"
    except ValueError:
        price = "Check tariff settings"
    try:
        basis = costs_from(costs)
        life = f"{basis.years} years · {basis.discount_pct:g}% real discount" if basis else "Optional · Returns off"
    except ValueError:
        life = "Check investment settings"
    return [dcc.Link([html.H3(name + " →"), html.P(detail)], href=href) for name, detail, href in (
        ("Electricity Tariffs", price, "/electricity-tariffs"),
        ("Costs and Finance", life, "/costs-and-finance"))]


def financial_metric(label, value):
    return html.Div([html.Span(label), html.Strong(value)])


def billing_results(run):
    c = run.charges.sum()
    symbol = SYMBOLS[run.tariff.currency]
    storage = run.balance.battery is not None
    labels = ["Grid only", "PV alone"] + (["With battery"] if storage else [])
    imports = [c.grid_import_cost, c.pv_import_cost, c.system_import_cost][:len(labels)]
    credits = [0., c.pv_export_credit, c.system_export_credit][:len(labels)]
    totals = [c.grid_bill, c.pv_bill, c.system_bill][:len(labels)]
    rows = [("Import cost", imports), ("Export credit", credits),
            ("Standing charge", [c.standing_cost]*len(labels)), ("Net bill", totals)]
    table = html.Table([
        html.Thead(html.Tr([html.Th(name) for name in [run.tariff.currency] + labels])),
        html.Tbody([html.Tr([html.Th(label, scope="row")] +
                            [html.Td(f"{v:,.2f}") for v in numbers]) for label, numbers in rows]),
    ], className="balance-table")
    return [
        html.Div([html.Div([html.H2("Electricity bills"),
                            html.P(f"Simulated period · {run.tariff.zone} · same tariff for every case")]),
                  html.Button("Download bills CSV", id="bills-export", className="template-link")],
                 className="solar-results financial-title"),
        html.Div([
            financial_metric("Grid-only bill", f"{symbol}{c.grid_bill:,.2f}"),
            financial_metric("Selected system", f"{symbol}{c.system_bill:,.2f}"),
            financial_metric("Bill savings", f"{symbol}{c.bill_saving:,.2f}"),
            financial_metric("Export credit", f"{symbol}{c.system_export_credit:,.2f}"),
        ], className="demand-metrics"),
        html.Section([html.H2("Bill breakdown"),
                      html.P("Net bill equals imports plus standing charges less export credits. "
                             "Negative bills indicate a net credit. Savings exclude system costs."),
                      html.Div(table, className="bill-scroll")], className="demand-chart"),
    ]


def projection_results(run):
    r = run.projection
    if not r:
        return [html.P("Investment analysis requires exactly one full year from local midnight "
                       "to the next anniversary. The bills above cover only the simulated dates.",
                       className="finance-warning", role="status")]
    costs = run.costs
    annual = r.annual
    symbol = SYMBOLS[run.tariff.currency]
    fig = go.Figure()
    for field, name, colour in [("cumulative_cash", "Undiscounted", GREEN),
                                ("cumulative_pv", "Discounted", BLUE)]:
        fig.add_scatter(x=annual.year, y=annual[field], name=name, line=dict(color=colour),
                        mode="lines+markers", hovertemplate="%{y:,.2f}<extra></extra>")
    fig.update_xaxes(title="Project year", dtick=max(1, costs.years // 10))
    fig.add_hline(y=0, line_color="#72849a", line_dash="dot")

    def payback(discounted):
        year = r.payback(discounted=discounted)
        return f"Year {year}" if year is not None else "Not reached"

    grid = dag.AgGrid(
        rowData=annual.to_dict("records"),
        columnDefs=[{"field": "year", "pinned": "left", "width": 86}] + [
            {"field": name, "headerName": ("Cumulative NPV" if name == "cumulative_pv"
                                           else name.replace("_", " ").title()),
             "type": "rightAligned", "width": 158,
             "valueFormatter": {"function": "d3.format(',.2f')(params.value)"}}
            for name in annual.columns[1:]],
        defaultColDef={"resizable": True, "sortable": True},
        style={"height": min(360, 75 + len(annual)*43), "width": "100%"},
    )
    return [
        html.Div([html.Div([html.H2("Investment returns"),
                            html.P(f"{costs.years} years · {costs.price_year} {run.tariff.currency} · "
                                   f"{costs.discount_pct:g}% real discount rate · grid-only baseline")]),
                  html.Button("Download cash flows", id="cash-export", className="template-link")],
                 className="solar-results financial-title"),
        html.Div([
            financial_metric("Net investment", f"{symbol}{-annual.upfront.iloc[0]:,.2f}"),
            financial_metric("Net present value", f"{symbol}{r.npv:,.2f}"),
            financial_metric("Simple payback", payback(False)),
            financial_metric("Discounted payback", payback(True)),
        ], className="demand-metrics"),
        html.P(f"NPV without positive export payments · {symbol}{r.npv-r.export_income_pv:,.2f}. "
               "This stress test keeps any export charges and the same dispatch.", className="opt-detail"),
        chart("Cumulative cash flow", "Payback is the first year-end that stays non-negative through "
              "the horizon, including replacements.", fig, run.tariff.currency, "timeline"),
        html.Section([html.H2("Annual cash flows"),
                      html.P("Year 0 is the purchase. Export income is already included in bill savings."),
                      grid], className="demand-chart"),
    ]


def register_callbacks(app):
    unit_keys = ["tariff-import_rate", "tariff-export_rate", "tariff-daily"] + [
        f"band-{n}-{key}" for n in (1, 2, 3) for key in ("import_rate", "export_rate")]

    @app.callback(*[Output(key+"-unit", "children") for key in unit_keys],
                  Input("tariff-currency", "value"))
    def price_units(currency):
        unit = "p" if currency == "GBP" else "¢"
        return [unit + ("/day" if key == "tariff-daily" else "/kWh") for key in unit_keys]

    app.callback(
        Output("tariff-status", "children"), Output("tariff-preview", "children"),
        *[Output(f"band-{i}", "hidden") for i in (1, 2, 3)],
        Input("tariff-enabled", "value"), Input("tariff-count", "value"),
        *[Input("tariff-"+name, "value") for name in TARIFF],
        *[Input(f"band-{i}-{name}", "value") for i in (1, 2, 3) for name in BAND],
    )(tariff_form)
    app.callback(Output("costs-status", "children"), Input("costs-enabled", "value"),
                 *[Input("costs-"+name, "value") for name in COSTS],
                 State("balance-battery", "data"), State("active-tariff", "data"))(costs_form)
    for kind in ("bills", "cash"):
        register_download(app, kind)


def register_download(app, kind):
    @app.callback(Output(kind+"-download", "data"),
                  Input(kind+"-export", "n_clicks", allow_optional=True),
                  State("balance-overlap", "value"), State("balance-demand", "data"),
                  State("balance-pv", "data"), State("balance-battery", "data"),
                  State("active-tariff", "data"), State("active-costs", "data"),
                  prevent_initial_call=True)
    def download(clicks, selection, load, pv, battery, tariff, costs):
        if not clicks:
            return no_update
        try:
            run = analyse(load, pv, battery, selection, tariff, costs if kind == "cash" else None)
        except (ValueError, ArithmeticError):
            return no_update
        if kind == "bills" and run.charges is not None:
            data = run.charges.join(run.balance.intervals[["minutes", "demand_kwh", "import_kwh", "export_kwh"]])
            return dcc.send_data_frame(data.to_csv, f"bills-{run.tariff.currency}.csv",
                                       date_format="%Y-%m-%dT%H:%MZ")
        if run.projection:
            return dcc.send_data_frame(run.projection.annual.to_csv,
                                       f"cash-flows-{run.tariff.currency}-{run.costs.price_year}.csv", index=False)
        return no_update
