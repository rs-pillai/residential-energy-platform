"""Dash wiring for a parameter sweep and instant metric switching."""

import dash_ag_grid as dag
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update
from pydantic import ValidationError

from callbacks.charts import chart
from callbacks.solar import FIELDS
from engine.sensitivity import PARAMETERS, Study
from services.sensitivity import parameter_bounds, reference_value, run_study

METRICS = {
    "import_kwh": ("Grid import", "kWh"), "export_kwh": ("Grid export", "kWh"),
    "pv_kwh": ("PV generation", "kWh"), "demand_kwh": ("Demand", "kWh"),
    "self_consumption_pct": ("Self-consumption", "%"),
    "self_sufficiency_pct": ("Self-sufficiency", "%"),
    "loss_kwh": ("Battery losses", "kWh"), "bill": ("System bill", "money"),
    "savings": ("Bill savings", "money"), "npv": ("Net present value", "money"),
}


def units(unit, currency):
    minor = "p" if currency == "GBP" else "¢"
    return unit.replace("minor", minor).replace("money", currency or "currency")


def suggest(key, battery, tariff, costs, *pv):
    try:
        value = reference_value(key, battery, tariff, costs, dict(zip(FIELDS, pv)))
    except ValueError as exc:
        return None, None, str(exc)
    currency = tariff.get("currency") if isinstance(tariff, dict) else None
    unit = units(PARAMETERS[key][1], currency)
    spread = abs(value) * .2 or 1.
    low, high = value - spread, value + spread
    # Keep the suggested range inside the same constraints as the engine.
    lower, upper = parameter_bounds(key)
    low = max(lower, low)
    high = min(upper, high)
    detail = f"Current value · {value:,.6g} {unit}"
    if key in ("pv.capacity_kwp", "battery.capacity_kwh", "pv.inverter_kw"):
        detail += " · Equipment costs stay fixed across sizes."
    if key in ("tariff.import_rate", "tariff.export_rate"):
        detail += " · Time-of-use overrides stay fixed."
    return float(f"{low:.10g}"), float(f"{high:.10g}"), detail


def render(study, metric):
    label, raw_unit = METRICS[metric]
    unit = units(raw_unit, study.currency)
    name, raw_input_unit = PARAMETERS[study.sweep.parameter]
    parameter_unit = units(raw_input_unit, study.currency)
    reference = next(r for r in study.rows if r.reference)
    base = getattr(reference, metric)
    x = [r.value for r in study.rows]
    y = [getattr(r, metric) for r in study.rows]
    if all(v is None for v in y):
        return html.P("This result is undefined for every case.")
    change = [v - base if base is not None and v is not None else None for v in y]
    change_unit = "percentage points" if unit == "%" else unit
    fig = go.Figure()
    fig.add_scatter(x=x, y=y, name=label, mode="lines+markers",
                    line=dict(color="#185bce", width=2), marker=dict(size=8),
                    hovertemplate="%{y:,.5g} " + unit + "<extra></extra>")
    fig.add_vline(x=reference.value, line_dash="dot", line_color="#ab6800")
    if base is not None:
        fig.add_scatter(x=[reference.value], y=[base], mode="markers", name="Current system",
                        marker=dict(color="#b56c00", size=13, symbol="diamond"),
                        hovertemplate="%{y:,.5g} " + unit + "<extra></extra>")
    fig.update_xaxes(title=f"{name} ({parameter_unit})")
    fig.update_yaxes(rangemode="normal")

    def tile(title, v):
        formatted = "Undefined" if v is None else f"{v:,.6g} {unit}"
        return html.Div([html.Span(title), html.Strong(formatted)])

    defined = [v for v in y if v is not None]
    rows = [{"case": "Current" if r.reference else "Test", "input": r.value,
             "response": v, "change": delta} for r, v, delta in zip(study.rows, y, change)]
    grid = dag.AgGrid(
        rowData=rows,
        columnDefs=[{"field": "case", "width": 104, "pinned": "left"}] + [
            {"field": field, "headerName": heading, "minWidth": 170, "flex": 1,
             "type": "rightAligned", "valueFormatter": {
                 "function": "params.value == null ? '—' : d3.format(',.6~g')(params.value)"}}
            for field, heading in [("input", f"{name} ({parameter_unit})"),
                                   ("response", f"{label} ({unit})"), ("change", f"Change ({change_unit})")]],
        defaultColDef={"sortable": True, "resizable": True},
        style={"height": min(380, 82 + 43 * len(rows)), "width": "100%"},
    )
    return [
        html.Div([tile("Current system", base), tile("Lowest result", min(defined)),
                  tile("Highest result", max(defined))], className="demand-metrics study-metrics"),
        chart(label, "Each point is a model run. The dotted line marks the current input.",
              fig, unit, "timeline"),
        html.Section([html.H2("Case comparison"),
                      html.P(f"Change from the current system in {change_unit}. "
                             "A dash means the result or comparison is undefined."), grid],
                     className="demand-chart"),
    ]


def register_callbacks(app):
    system = [State("solar-" + key, "value") for key in FIELDS]
    names = ("balance-demand", "balance-pv", "balance-battery", "active-tariff", "active-costs")
    # The panel stays mounted. Use small change signals to discard stale cases
    # without sending weather to the server when editing the range.
    @app.callback(
        Output("sweep-low", "value"), Output("sweep-high", "value"),
        Output("sweep-reference", "children"),
        Input("sweep-key", "value"), *[Input(n, "data") for n in names[2:]],
        *[Input("solar-" + key, "value") for key in FIELDS],
        State("sweep-reference", "children"),
    )
    def defaults(key, battery, tariff, costs, *args):
        low, high, detail = suggest(key, battery, tariff, costs, *args[:-1])
        if ctx.triggered_id != "sweep-key" and detail == args[-1]:
            return no_update, no_update, no_update
        return low, high, detail

    # Stamp each run with its input revision. A late response from an earlier
    # configuration cannot repopulate the chart after the inputs have changed.
    app.clientside_callback(
        """function(...args) {
            const previous = args.pop();
            // Optional pages publish their settings again on every visit.
            // Compare those small values, but only track timestamps for profiles.
            const signature = JSON.stringify(args);
            if (previous.signature === signature) return window.dash_clientside.no_update;
            return {signature, version: previous.version + 1};
        }""",
        Output("sweep-revision", "data"),
        Input("sweep-key", "value"), Input("sweep-low", "value"), Input("sweep-high", "value"),
        Input("sweep-count", "value"), Input("sweep-overlap", "value"),
        *[Input(n, "modified_timestamp") for n in (*names[:2], "solar-weather")],
        *[Input(n, "data") for n in names[2:]],
        *[Input("solar-" + key, "value") for key in FIELDS],
        State("sweep-revision", "data"), prevent_initial_call=True,
    )
    app.clientside_callback(
        """function(answer, revision) {
            return answer && answer.revision === revision.version ? answer.study : null;
        }""",
        Output("sweep-data", "data"), Input("sweep-answer", "data"), Input("sweep-revision", "data"),
    )

    @app.callback(
        Output("sweep-answer", "data"), Input("sweep-run", "n_clicks"),
        State("sweep-revision", "data"),
        *[State("sweep-"+key, "value") for key in ("key", "low", "high", "count", "overlap")],
        *[State(n, "data") for n in names], State("solar-weather", "data"), *system,
        prevent_initial_call=True, running=[(Output("sweep-run", "disabled"), True, False)],
    )
    def calculate(_, revision, key, low, high, count, overlap, demand, pv, battery,
                  tariff, costs, weather, *settings):
        if not isinstance(revision, dict) or type(revision.get("version")) is not int:
            return no_update
        try:
            result = run_study(key, low, high, count, overlap, demand, pv, battery, tariff,
                               costs, weather, dict(zip(FIELDS, settings)))
            payload = result.model_dump_json()
        except (ValueError, ArithmeticError) as exc:
            payload = {"error": str(exc)}
        return {"revision": revision["version"], "study": payload}

    @app.callback(Output("sweep-results", "hidden"), Output("sweep-status", "children"),
                  Output("sweep-metric", "options"), Output("sweep-metric", "value"),
                  Input("sweep-data", "data"))
    def options(data):
        if not data:
            return True, None, [], None
        if isinstance(data, dict):
            return True, html.Div(str(data.get("error")), className="validation invalid", role="alert"), [], None
        try:
            result = Study.model_validate_json(data)
        except ValidationError:
            return True, html.P("Invalid study. Run sensitivity again.", role="alert"), [], None
        available = [k for k in METRICS if any(getattr(r, k) is not None for r in result.rows)]
        group = result.sweep.parameter.split(".")[0]
        preferred = {"costs": "npv", "tariff": "bill", "pv": "pv_kwh"}.get(group, "import_kwh")
        status = f"{len(result.rows)} cases including the current system · {result.coverage}"
        if result.years:
            status += (f" · {result.years} years in {result.price_year} prices" if "npv" in available
                       else " · NPV needs one complete local year")
        choices = [{"label": METRICS[k][0], "value": k} for k in available]
        return False, html.Div(status, className="validation valid"), choices, preferred

    @app.callback(Output("sweep-view", "children"), Input("sweep-metric", "value"),
                  Input("sweep-data", "data"))
    def view(metric, data):
        if not isinstance(data, str) or metric not in METRICS:
            return None
        try:
            return render(Study.model_validate_json(data), metric)
        except ValidationError:
            return None

    @app.callback(Output("sweep-download", "data"), Input("sweep-export", "n_clicks"),
                  State("sweep-data", "data"), prevent_initial_call=True)
    def export(clicks, data):
        if not clicks or not isinstance(data, str):
            return no_update
        try:
            result = Study.model_validate_json(data)
        except ValidationError:
            return no_update
        frame = pd.DataFrame([r.model_dump() for r in result.rows])
        key = result.sweep.parameter
        frame.insert(0, "parameter", key)
        frame.insert(1, "unit", units(PARAMETERS[key][1], result.currency))
        frame["start_utc"] = result.start.isoformat()
        frame["end_utc_exclusive"] = result.end.isoformat()
        frame["currency"] = result.currency
        frame["price_year"] = result.price_year
        frame["project_years"] = result.years
        return dcc.send_data_frame(frame.to_csv, "sensitivity.csv", index=False)
