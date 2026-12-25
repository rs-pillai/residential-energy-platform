"""UI events and interactive views for the per-tab energy balance."""

import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update, set_props

from callbacks.charts import chart
from callbacks.economics import billing_results, financial_links, projection_results
from services.economics import analyse
from services.pdf_reports import simulation_pdf
from services.reports import Simulation, simulation_csv
from services.balance import read_series, run_balance, validate_battery

BATTERY_FIELDS = ("capacity_kwh", "initial_pct", "min_pct", "max_pct",
                  "charge_kw", "discharge_kw", "charge_pct", "discharge_pct")
BLUE, GREEN, GOLD = "#185bce", "#087b69", "#b77104"


def notice(message, error=False):
    return html.Div(str(message), className="validation invalid" if error else "validation valid",
                    role="alert" if error else "status")


def configure(enabled, *values):
    settings = dict(zip(BATTERY_FIELDS, values)) if enabled == ["on"] else None
    # Preserve invalid enabled settings as well. Results must block a run in
    # that case, never silently fall back to a previous or disabled battery.
    set_props("balance-battery", {"data": settings})
    try:
        battery = validate_battery(settings)
    except ValueError as exc:
        return notice(exc, True)
    if battery is None:
        return notice("PV only · Enable the battery to include these settings.")
    return notice(f"Battery enabled · {battery.usable_kwh:,.3g} kWh usable · "
                  f"{battery.round_trip_pct:.2f}% round-trip efficiency")


def input_link(title, path, detail):
    return dcc.Link([html.H3(title + " →"), html.P(detail)], href=path)


def source_detail(payload, empty):
    if not payload:
        return empty
    profile = read_series(payload)
    return (f"{profile.description} · {profile.minutes} min · "
            f"{profile.start:%d %b %Y %H:%M} – {profile.end:%d %b %Y %H:%M} UTC")


def flow_chart(frame, battery):
    end = frame.index[-1] + pd.Timedelta(minutes=int(frame.minutes.iloc[-1]))
    times = frame.index.append(pd.DatetimeIndex([end])).strftime("%Y-%m-%d %H:%M").tolist()
    fig = go.Figure()
    trace = go.Scatter if len(frame) <= 12_000 else go.Scattergl
    columns = [("import_kwh", "Grid import", BLUE), ("export_kwh", "Grid export", GOLD)]
    if frame.curtailed_kwh.any():
        columns.append(("curtailed_kwh", "Curtailed PV", "#bf4d38"))
    if battery:
        columns += [("charge_kwh", "Charge", GREEN), ("discharge_kwh", "Discharge", "#8154c7")]
    for column, name, colour in columns:
        power = (frame[column] * 60 / frame.minutes).tolist()
        fig.add_trace(trace(x=times, y=power + [power[-1]], name=name, mode="lines",
                            line=dict(color=colour, shape="hv", width=1.5),
                            hovertemplate="%{y:.3f} kW<extra></extra>"))
    fig.update_xaxes(type="date", rangeslider=dict(visible=True, thickness=.12))
    charts = [chart("Power flows", "Interval means in UTC. Select a legend entry to toggle a flow.",
                    fig, "kW", "timeline")]
    if battery:
        soc = [frame.soc_start_kwh.iloc[0], *frame.soc_end_kwh.tolist()]
        fig = go.Figure(trace(x=times, y=soc, mode="lines", line=dict(color=GREEN, width=2),
                              fill="tozeroy", fillcolor="rgba(8,123,105,.09)",
                              hovertemplate="%{y:.3f} kWh<extra></extra>"))
        for pct in (battery.min_pct, battery.max_pct):
            fig.add_hline(y=battery.capacity_kwh * pct / 100, line_dash="dot", line_color="#687990")
        charts.append(chart("Battery state of charge",
                            "Stored energy at interval boundaries in UTC. Dotted lines mark the operating limits.",
                            fig, "kWh"))
    return charts


def metric(label, value, unit):
    return html.Div([html.Span(label), html.Strong("—" if value is None else f"{value:,.4g}"),
                     html.Small(unit if value is not None else "undefined")])


def results(balance):
    f, battery = balance.intervals, balance.battery
    end = f.index[-1] + pd.Timedelta(minutes=int(f.minutes.iloc[-1]))
    total = f.sum()
    rows = [
        ("Demand", total.demand_kwh, total.demand_kwh),
        ("Available PV", total.pv_kwh, total.pv_kwh),
        ("Site curtailment", total.baseline_curtailed_kwh, total.curtailed_kwh),
        ("Direct PV to home", total.direct_kwh, total.direct_kwh),
        ("Grid import", total.baseline_import_kwh, total.import_kwh),
        ("Grid export", total.baseline_export_kwh, total.export_kwh),
    ]
    if battery:
        rows += [
            ("Charge from PV", 0, total.charge_kwh),
            ("Discharge to home", 0, total.discharge_kwh),
            ("Battery losses", 0, total.loss_kwh),
            ("Initial stored energy", 0, f.soc_start_kwh.iloc[0]),
            ("Final stored energy", 0, f.soc_end_kwh.iloc[-1]),
            ("Opening stock delivered to home", 0, total.initial_to_load_kwh),
        ]
    columns = ["Energy (kWh)", "PV alone"] + (["With battery"] if battery else [])
    table = html.Table([
        html.Thead(html.Tr([html.Th(label, scope="col") for label in columns])),
        html.Tbody([html.Tr([html.Th(name, scope="row"), html.Td(f"{base:,.3f}")] +
                            ([html.Td(f"{actual:,.3f}")] if battery else []))
                    for name, base, actual in rows]),
    ], className="balance-table")
    consumption, sufficiency = balance.self_consumption, balance.self_sufficiency
    return [
        html.Div([
            html.Div([html.H2("PV and battery" if battery else "PV alone"),
                      html.P(f"{f.index[0]:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M} UTC "
                             f"· {len(f):,} aligned intervals")]),
            html.Button("Download balance CSV", id="balance-export", className="template-link"),
        ], className="solar-results"),
        html.Div([
            metric("Grid import", total.import_kwh, "kWh"),
            metric("Grid export", total.export_kwh, "kWh"),
            metric("Self-consumption", 100 * consumption if consumption is not None else None, "%"),
            metric("Self-sufficiency", 100 * sufficiency if sufficiency is not None else None, "%"),
        ], className="demand-metrics"),
        html.Details([
            html.Summary("How to read these percentages"),
            html.P("Self-consumption is the share of available PV used directly or sent to storage, including "
                   "later losses and retained charge. Curtailed PV is excluded from on-site use. Self-sufficiency is the share of demand met "
                   "by direct PV and discharge from this period’s PV. Opening energy is drawn first "
                   "and excluded. A zero denominator makes a percentage undefined."),
        ], className="solar-method"),
        html.Div([
            html.Section([html.H2("Energy balance"), table], className="demand-chart"),
            chart("Supply to the home", "AC energy delivered over the simulated period.",
                  go.Figure(go.Bar(
                      x=["Direct PV", "Battery", "Grid"] if battery else ["Direct PV", "Grid"],
                      y=[total.direct_kwh, total.discharge_kwh, total.import_kwh]
                      if battery else [total.direct_kwh, total.import_kwh],
                      marker_color=[GOLD, GREEN, BLUE] if battery else [GOLD, BLUE],
                      hovertemplate="%{y:,.3f} kWh<extra></extra>",
                  )), "kWh", "timeline" if battery else "breakdown"),
        ], className="demand-breakdowns"),
        *flow_chart(f, battery),
    ]


def display(clicks, selection, load, pv, settings, tariff, costs):
    links = []
    try:
        battery = validate_battery(settings)
        storage = (f"{battery.capacity_kwh:g} kWh · {battery.round_trip_pct:.2f}% round trip"
                   if battery else "Optional · PV alone")
    except ValueError:
        storage = "Check battery settings"
    try:
        links = [
            input_link("Household Demand", "/household-demand", source_detail(load, "Upload a demand CSV")),
            input_link("Solar Resource", "/solar-resource", source_detail(pv, "Load matching weather")),
            input_link("Battery Storage", "/battery-storage", storage),
        ]
        links.extend(financial_links(tariff, costs))
        if not load or not pv:
            return links, html.P("Load both demand and solar data in this tab to see results.",
                                 className="balance-empty")
        if not clicks or ctx.triggered_id == "balance-overlap":
            return links, html.P("Select Run analysis to calculate the current configuration.",
                                 className="balance-empty")
        run = analyse(load, pv, settings, selection, tariff, costs)
        sections = results(run.balance)
        financial = billing_results(run) if run.charges is not None else []
        if run.costs:
            financial.extend(projection_results(run))
        snapshot = Simulation(load=load, pv=pv, battery=settings, selection=selection, tariff=tariff, costs=costs)
        exports = html.Div([
            html.Div([html.H2("Simulation report"), html.P("Assumptions, energy flows and available financial results")]),
            html.Div([
                html.Button("Download simulation CSV", id="sim-csv", className="template-link"),
                html.Button("Download simulation PDF", id="sim-pdf", className="run-primary"),
            ], className="report-buttons"),
            dcc.Store(id="sim-snapshot", data=snapshot.model_dump_json()),
        ], className="report-bar")
        return links, [exports] + sections[:3] + financial + sections[3:]
    except (ValueError, ArithmeticError) as exc:
        return links, notice(exc, True)


def register_callbacks(app):
    app.callback(Output("battery-status", "children"), Input("battery-enabled", "value"),
                 *[Input("battery-" + key, "value") for key in BATTERY_FIELDS])(configure)

    inputs = (State("balance-demand", "data"), State("balance-pv", "data"),
              State("balance-battery", "data"))
    app.callback(Output("balance-inputs", "children"), Output("balance-output", "children"),
                 Input("run-analysis", "n_clicks"), Input("balance-overlap", "value"), *inputs,
                 State("active-tariff", "data"), State("active-costs", "data"),
                 running=[(Output("run-analysis", "disabled"), True, False)])(display)

    @app.callback(Output("balance-download", "data"),
                  Input("balance-export", "n_clicks", allow_optional=True),
                  State("balance-overlap", "value"), *inputs, prevent_initial_call=True)
    def export(clicks, selection, load, pv, settings):
        if not clicks:
            return no_update
        try:
            run = run_balance(load, pv, settings, selection)
        except (ValueError, ArithmeticError):
            return no_update
        return dcc.send_data_frame(run.intervals.to_csv, "energy-balance.csv", date_format="%Y-%m-%dT%H:%MZ")

    @app.callback(Output("sim-download", "data"), Output("sim-feedback", "children"),
                  Input("sim-csv", "n_clicks", allow_optional=True),
                  Input("sim-pdf", "n_clicks", allow_optional=True),
                  State("sim-snapshot", "data", allow_optional=True), prevent_initial_call=True)
    def report(csv_clicks, pdf_clicks, snapshot):
        if not (csv_clicks or pdf_clicks):
            return no_update, no_update
        try:
            run, context = Simulation.model_validate_json(snapshot).replay()
            if ctx.triggered_id == "sim-pdf":
                return dcc.send_bytes(simulation_pdf(run, context), "simulation.pdf", type="application/pdf"), None
            return dcc.send_string(simulation_csv(run, context), "simulation.csv", type="text/csv"), None
        except (ValueError, ArithmeticError):
            return no_update, notice("Could not verify the simulation. Run analysis again before exporting.", True)
