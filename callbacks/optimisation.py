"""Connect the catalogue search to the active project, results and explicit apply action."""

from decimal import Decimal

import dash_ag_grid as dag
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update, set_props
from pydantic import ValidationError

from callbacks.charts import chart
from callbacks.economics import message
from callbacks.solar import FIELDS
from engine.optimisation import GOALS, Solution
from engine.sizing import CapacityGrid
from services.economics import explain
from services.optimisation import offers, run_search
from services.pdf_reports import optimisation_pdf
from services.reports import optimisation_csv, rows

CONTROLS = ("opt-arrays", "opt-stores", "opt-budget", "opt-target", "opt-goal", "opt-allowance", "opt-consumption")
MODELS = ("balance-battery", "active-tariff", "active-costs")


AXIS_KEYS = ("minimum", "maximum", "step", "rate", "fixed")
RANGE_CONTROLS = ("opt-mode", *(f"opt-{tech}-{key}" for tech in ("pv", "battery") for key in AXIS_KEYS))


def decision_inputs(goal, allowance, minimum):
    return dict(goal=goal, npv_allowance=allowance if goal == "capital" else 0,
                min_consumption_pct=minimum)


def grid_from_form(mode, values, battery):
    if mode == "quotes":
        return None
    if mode != "range":
        raise ValueError("Select capacity ranges or equipment quotes.")
    n = len(AXIS_KEYS)
    try:
        return CapacityGrid(pv=dict(zip(AXIS_KEYS, values[:n], strict=True)),
                            battery=dict(zip(AXIS_KEYS, values[n:], strict=True)) if battery else None)
    except ValidationError as exc:
        raise ValueError(explain(exc).replace("Pv ", "PV ")) from None


def range_preview(grid):
    panels = len(grid.pv.sizes())
    packs = len(grid.battery.sizes()) if grid.battery else 0
    missing = grid.pv.rate is None or (grid.battery and grid.battery.rate is None)
    return (f"{panels:,} PV sizes × {packs:,} battery sizes + {panels:,} PV-only + 1 grid-only "
            f"= {panels*(packs+1)+1:,} options. "
            + ("Enter the unit costs to price the search." if missing else "Every pair will be simulated."))


def preview(arrays, stores, battery):
    try:
        panels = len(offers(arrays)) or 1
        packs = len(offers(stores, True))
    except ValueError as exc:
        return str(exc)
    if packs and not battery:
        return "Enable Battery Storage to include these quotes."
    packs = packs or int(bool(battery))
    count = panels * (1 + packs)
    if count > 64:
        return f"{count} equipment combinations exceed the limit of 64. Reduce your lists."
    return (f"Planned search · {panels} PV-only + {panels * packs} PV with battery + 1 grid-only "
            f"= {count+1} options. Only the listed or current sizes are tested.")


def capacity_map(solution, data):
    """One cell per installed design, including exclusions. Grid-only is the baseline."""
    pv = [str(a.kwp) for a in solution.search.arrays]
    stores = ["0", *[str(b.kwh) for b in solution.search.batteries]]
    stress = solution.search.decision.goal == "no_income"
    field = "npv_without_income" if stress else "npv"
    matrix = [data[1+i::len(stores)] for i in range(len(stores))]
    fig = go.Figure(go.Heatmap(
        x=pv, y=stores, z=[[row[field] for row in group] for group in matrix],
        text=[[row["status"] for row in group] for group in matrix],
        colorscale=[[0, "#bd4938"], [.5, "#f0f4fa"], [1, "#007664"]], zmid=0,
        colorbar=dict(title=solution.currency, thickness=11),
        hovertemplate="%{x} kWp · %{y} kWh<br>NPV %{z:,.2f}<br>%{text}<extra></extra>"))
    for selected, symbol, color in [(False, "x", "#515666"), (True, "star", "#ffbf25")]:
        group = [r for r in data[1:] if r["status"] != "Eligible" and (r["status"] == "Selected") == selected]
        if group:
            fig.add_scatter(x=[str(r["pv_kwp"]) for r in group],
                            y=[str(r["battery_kwh"] or 0) for r in group],
                            mode="markers", marker=dict(symbol=symbol, size=17 if selected else 7,
                            color=color, line=dict(width=1 if selected else 0, color="#233249")),
                            hoverinfo="skip", showlegend=False)
    note = ("Star = selected system." if solution.winner else "Grid-only supply wins at zero NPV.")
    title = "NPV without export income by system size" if stress else "NPV by system size"
    plot = chart(title, note + " Crosses mark excluded designs. "
                 "Zero storage means PV alone. Grid-only supply is shown in the table.",
                 fig, "Battery (kWh)", "timeline")
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(type="category", title="PV capacity (kWp)")
    fig.update_yaxes(type="category")
    return plot


def export_analysis(solution):
    pick = solution.designs[solution.winner]
    standard = solution.best("npv")
    stress = solution.best("npv_without_income")
    currency = solution.currency

    def size(d):
        if not d.array:
            return "Grid only"
        return f"{d.array.kwp:g} kWp + {d.storage.kwh:g} kWh" if d.storage else f"{d.array.kwp:g} kWp PV only"

    table = html.Table([
        html.Thead(html.Tr([html.Th(k) for k in ("Comparison", "System", "Investment", "Tariff NPV", "No income NPV")])),
        html.Tbody([html.Tr([html.Th(label), html.Td(size(d)), html.Td(f"{d.investment:,.2f}"),
                            html.Td(f"{d.npv:,.2f}"), html.Td(f"{d.npv_without_income:,.2f}")])
                    for label, d in (("Selected", pick), ("Best tariff NPV", standard),
                                     ("Best without income", stress))]),
    ], className="balance-table")
    notes = [html.P(f"Discounted export income contributes {currency} {pick.export_income_pv:,.2f} "
                    "to the selected system. The stress test removes positive export payments for the full "
                    "project, keeping export charges and dispatch unchanged.")]
    if pick.array:
        share = "undefined" if pick.consumption_pct is None else f"{pick.consumption_pct:.1f}%"
        notes.append(html.P(f"Year 1 · {share} on-site use · {pick.export_kwh:,.1f} kWh exported · "
                            f"{pick.curtailed_kwh:,.1f} kWh curtailed."))
    if solution.search.decision.goal == "capital":
        floor = standard.npv - solution.search.decision.npv_allowance
        notes.append(html.P(f"Minimum tariff NPV for the investment comparison · {currency} {floor:,.2f}. "
                            "Both benchmarks use your budget and targets before applying this minimum."))
    if pick.npv >= 0 and pick.npv_without_income < -1e-7:
        notes.append(html.P("Without positive export payments this system has a negative NPV.",
                            className="finance-warning"))
    previous = solution.smaller_pv()
    if previous:
        caveat = " The smaller system fails a budget or energy limit." if previous.violations(solution.search) else ""
        notes.append(html.P(f"Compared with {previous.array.kwp:g} kWp at the same storage size, "
                            f"the last PV step changes investment by {currency} {pick.investment-previous.investment:+,.2f}, "
                            f"tariff NPV by {currency} {pick.npv-previous.npv:+,.2f} and NPV without export income "
                            f"by {currency} {pick.npv_without_income-previous.npv_without_income:+,.2f}.{caveat}"))
    return html.Section([html.H2(f"How much do exports matter? ({currency})"),
                         html.P("Scroll across to see investment and both NPVs.", className="opt-scroll-hint"),
                         html.Div(table, className="bill-scroll"), *notes], className="demand-chart opt-evidence")


def render(solution):
    data = list(rows(solution))
    pick = data[solution.winner]
    currency = solution.currency
    def amount(v):
        return f"{currency} {v:,.2f}"

    decision = solution.search.decision
    score = "npv_without_income" if decision.goal == "no_income" else "npv"
    others = [r[score] for r in data if r["status"] == "Eligible"]
    comparison = (f"Lead on selected objective · {amount(max(0., pick[score] - max(others)))}"
                  if others else "Only one option meets the limits.")
    if decision.goal == "capital":
        best = solution.best("npv")
        comparison = (f"Upfront saving vs maximum NPV · {amount(best.investment-pick['investment'])} · "
                      f"NPV given up {amount(best.npv-pick['npv'])} of {amount(decision.npv_allowance)} allowed")
    detail = (f"Inverter {pick['inverter_kw']:g} kW · Battery charge {pick['charge_kw']:g} kW · "
              f"Discharge {pick['discharge_kw']:g} kW" if pick["pv_kwp"]
              else "Grid supply has no equipment to apply. Your active system is unchanged.")
    name = (f"{pick['pv_kwp']:g} kWp PV · {pick['battery_kwh']:g} kWh storage"
            if pick["pv_kwp"] else "Grid only · no purchase")
    fig = go.Figure()
    for title, color, symbol in (("Excluded", "#8d99ae", "x"), ("Eligible", "#2565d4", "circle"),
                                 ("Selected", "#06785f", "diamond")):
        subset = [r for r in data if (r["status"] if r["status"] in ("Eligible", "Selected")
                                      else "Excluded") == title]
        if subset:
            fig.add_scatter(x=[r["investment"] for r in subset], y=[r["npv"] for r in subset],
                            name=title, mode="markers", marker=dict(size=14, color=color, symbol=symbol),
                            text=[f"{r['pv_kwp']:g} kWp · {r['battery_kwh']:g} kWh · {r['status']}" for r in subset],
                            hovertemplate="%{text}<br>Capex %{x:,.2f}<br>NPV %{y:,.2f}<extra></extra>")
    fig.update_xaxes(title=f"Net investment ({currency})")
    headings = {"pv_kwp": "PV (kWp)", "battery_kwh": "Battery (kWh)", "sufficiency_pct": "Self-sufficiency (%)",
                "npv_without_income": "NPV without income", "consumption_pct": "Self-consumption (%)",
                "export_income_pv": "Discounted export income", "npv": "Tariff NPV", "bill": "Year 1 bill", "savings": "Year 1 savings"}
    grid = dag.AgGrid(rowData=sorted(data, key=lambda r: (r["status"] != "Selected", -r["npv"])),
                      columnDefs=[{"field": "status", "width": 160, "wrapText": True, "autoHeight": True, "pinned": "left"}] + [
                          dict(field=k, headerName=headings.get(k, k.replace("_", " ").replace("kwh", "kWh")
                                                              .replace("kw", "kW").capitalize()),
                               width=184, type="rightAligned",
                               valueFormatter={"function": "params.value == null ? '—' : d3.format(',.6~g')(params.value)"})
                          for k in data[0] if k != "status"],
                      defaultColDef={"sortable": True, "resizable": True},
                      style={"width": "100%", "height": min(420, 85+43*len(data))})
    grid_mode = solution.search.grid is not None
    label = "sizes" if grid_mode else "offers"
    boundary = []
    if grid_mode:
        if pick["pv_kwp"] == solution.search.grid.pv.maximum:
            boundary.append("PV")
        if solution.search.grid.battery and pick["battery_kwh"] == solution.search.grid.battery.maximum:
            boundary.append("battery")
    return [
        message(f"{name} · Verified optimum across {len(data)} options · "
                f"{GOALS[decision.goal]} · {solution.years} years in {solution.price_year} prices"),
        html.P(f"{len(solution.search.arrays)} PV {label} × "
               f"({len(solution.search.batteries)} battery {label} + PV alone) + grid only. "
               f"{solution.feasible_count} feasible, {len(data)-solution.feasible_count} excluded. "
               + (f"Each equipment option used {solution.context.intervals:,} aligned intervals "
                  f"and {solution.context.demand_kwh:,.2f} kWh of demand in year one."
                  if solution.context else ""), className="opt-detail"),
        html.P("The winner reaches the " + " and ".join(boundary) + " upper limit. "
               "Check the last step and export assumptions below before widening the range.", className="finance-warning") if boundary else None,
        html.P(detail + " · " + comparison, className="opt-detail"),
        html.P("The selected objective is negative. Compare with grid-only supply before investing.",
               className="finance-warning") if pick[score] < -1e-7 else None,
        html.Div([html.Div([html.Span(label), html.Strong(value)]) for label, value in (
            ("Tariff NPV", amount(pick["npv"])), ("Investment", amount(pick["investment"])),
            ("Year 1 savings", amount(pick["savings"])), ("Self-sufficiency", f"{pick['sufficiency_pct']:.2f}%"),
        )], className="demand-metrics"),
        export_analysis(solution),
        capacity_map(solution, data) if grid_mode else None,
        chart("Investment and tariff NPV", "Each point represents an installed system or grid-only supply.",
              fig, f"NPV ({currency})", "timeline"),
        html.Section([html.H2("All options"), html.P(f"Year 1 energy and bills · Prices in {currency}. "
                     "Scroll across for equipment details. Zero PV means grid-only supply."), grid],
                     className="demand-chart"),
    ]


def register_callbacks(app):
    @app.callback(Output("opt-allowance-wrap", "hidden"), Output("opt-goal-help", "children"),
                  Output("opt-site-info", "children"), Input("opt-goal", "value"),
                  Input("solar-export_limit_kw", "value"), Input("active-costs", "data"))
    def goal_help(goal, limit, costs):
        help_text = {
            "npv": "Maximise lifetime value at your tariff. Profitable exports can favour the largest PV size.",
            "no_income": "Choose the system with the best NPV if positive export payments disappear. "
                         "Exports remain possible. The results also show returns at your entered tariff.",
            "capital": "Choose the lowest upfront cost within your allowed reduction from the best tariff "
                       "NPV. Enter the amount in the tariff currency. Zero allows only tied designs.",
        }
        site = "Unlimited" if limit is None else f"{limit:g} kW"
        rate = (costs or {}).get("export_growth_pct")
        growth = "matches imports" if rate is None else f"{rate:g}% per year"
        return goal != "capital", help_text.get(goal), [
            dcc.Link(f"Site export · {site}", href="/solar-resource"), html.Br(),
            dcc.Link(f"Export price growth · {growth}", href="/costs-and-finance")]

    @app.callback(Output("opt-preview", "children"), Output("opt-ranges", "hidden"),
                  Output("opt-quotes", "hidden"), Output("opt-battery-range", "hidden"),
                  Output("opt-no-battery", "hidden"), Output("opt-pv-detail", "children"),
                  Output("opt-battery-detail", "children"),
                  Input("opt-arrays", "value"), Input("opt-stores", "value"),
                  Input("balance-battery", "data"), Input("active-tariff", "data"),
                  Input("solar-inverter_kw", "value"), *[Input(k, "value") for k in RANGE_CONTROLS])
    def preview_search(arrays, stores, battery, plan, inverter, mode, *values):
        currency = (plan or {}).get("currency", "tariff currency")
        pv_note = f"Prices in {currency}. Inverter fixed at {inverter or '—'} kW AC."
        bat_note = (f"Prices in {currency}. Charge {(battery or {}).get('charge_kw') or '—'} kW, "
                    f"discharge {(battery or {}).get('discharge_kw') or '—'} kW. Starts at reserve.")
        try:
            grid = grid_from_form(mode, values, battery)
            text = range_preview(grid) if grid else preview(arrays, stores, battery)
        except ValueError as exc:
            text = message(exc, True)
        return text, mode != "range", mode != "quotes", not battery, bool(battery), pv_note, bat_note

    @app.callback(Output("opt-inputs", "children"),
                  Input("balance-demand", "modified_timestamp"), Input("solar-weather", "modified_timestamp"),
                  *[Input(k, "data") for k in MODELS], State("balance-demand", "data"), State("solar-weather", "data"))
    def inputs(_, __, battery, plan, costs, demand, weather):
        return [dcc.Link([html.Span(label), html.Strong(value)], href=path)
                for label, value, path in (
                    ("Demand", "Loaded" if demand else "Upload CSV", "/household-demand"),
                    ("Weather", "Loaded" if weather else "Load weather", "/solar-resource"),
                    ("Battery", "Enabled" if battery else "PV only", "/battery-storage"),
                    ("Tariff", (plan or {}).get("currency", "Enable bills"), "/electricity-tariffs"),
                    ("Finance", "Enabled" if costs else "Enable costs", "/costs-and-finance"))]

    app.clientside_callback(
        """function(...args) {
            const previous = args.pop(), signature = JSON.stringify(args);
            if (previous.signature === signature) return window.dash_clientside.no_update;
            return {signature, version: previous.version + 1};
        }""",
        Output("opt-revision", "data"), *[Input(k, "value") for k in (*CONTROLS, *RANGE_CONTROLS)],
        Input("balance-demand", "modified_timestamp"), Input("solar-weather", "modified_timestamp"),
        *[Input(k, "data") for k in MODELS], *[Input("solar-"+k, "value") for k in FIELDS],
        State("opt-revision", "data"),
    )
    app.clientside_callback(
        """function(answer, rev) {
            if (!answer) return null;
            if (answer.version === rev.version) return answer.data;
            if (window.dash_clientside.callback_context.triggered_id === 'opt-answer') {
                return {error: 'Inputs changed during the search. Review the loaded profiles and run again.'};
            }
            return null;
        }""",
        Output("opt-data", "data"), Input("opt-answer", "data"), Input("opt-revision", "data"),
    )

    @app.callback(Output("opt-answer", "data"), Input("opt-run", "n_clicks"),
                  State("opt-revision", "data"), *[State(k, "value") for k in (*CONTROLS, *RANGE_CONTROLS)],
                  State("balance-demand", "data"), State("solar-weather", "data"),
                  *[State(k, "data") for k in MODELS], *[State("solar-"+k, "value") for k in FIELDS],
                  prevent_initial_call=True, running=[(Output("opt-run", "disabled"), True, False)])
    def run(_, revision, arrays, stores, budget, target, goal, allowance, minimum, mode, *values):
        n = len(RANGE_CONTROLS)-1
        demand, weather, battery, plan, costs, *pv = values[n:]
        try:
            grid = grid_from_form(mode, values[:n], battery)
            solution = run_search(arrays, stores, budget, target, demand, weather, dict(zip(FIELDS, pv)),
                                  battery, plan, costs, grid, decision_inputs(goal, allowance, minimum))
            data = solution.model_dump_json()
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            data = {"error": str(exc)}
        return {"version": revision["version"], "data": data}

    @app.callback(Output("opt-result", "children"), Output("opt-actions", "hidden"),
                  Output("opt-apply", "disabled"), Input("opt-data", "data"))
    def show(data):
        if not data:
            return [], True, True
        if isinstance(data, dict):
            return message(data.get("error"), True), True, True
        try:
            solution = Solution.model_validate_json(data)
            return render(solution), False, solution.designs[solution.winner].array is None
        except ValidationError:
            return message("Run optimisation again.", True), True, True

    @app.callback(Output("opt-download", "data"), Input("opt-export", "n_clicks"),
                  State("opt-data", "data"), prevent_initial_call=True)
    def export(_, data):
        try:
            result = Solution.model_validate_json(data)
        except ValidationError:
            return no_update
        return dcc.send_string(optimisation_csv(result), "sizing.csv", type="text/csv")

    @app.callback(Output("opt-report", "data"), Output("opt-feedback", "children"),
                  Input("opt-pdf", "n_clicks"), State("opt-data", "data"), prevent_initial_call=True)
    def report(clicks, data):
        if not clicks:
            return no_update, no_update
        try:
            solution = Solution.model_validate_json(data)
            return dcc.send_bytes(optimisation_pdf(solution), "optimisation.pdf", type="application/pdf"), None
        except ValueError:
            return no_update, message("Run optimisation again before exporting.", True)

    @app.callback(Output("opt-applied", "children"), Input("opt-apply", "n_clicks"),
                  Input("opt-run", "n_clicks"), State("opt-data", "data"),
                  State("battery-min_pct", "value"), prevent_initial_call=True)
    def apply(_, run_clicks, data, reserve):
        if ctx.triggered_id == "opt-run":
            return None
        try:
            result = Solution.model_validate_json(data)
        except ValidationError:
            return no_update
        selected = result.designs[result.winner]
        a, b = selected.array, selected.storage
        if a is None:
            return no_update
        values = {"solar-capacity_kwp": a.kwp, "solar-inverter_kw": a.inverter_kw, "costs-pv_cost": a.price,
                  "battery-enabled": ["on"] if b else [], "costs-battery_cost": b.price if b else 0.}
        if b:
            values.update({"battery-capacity_kwh": b.kwh, "battery-charge_kw": b.charge_kw,
                           "battery-discharge_kw": b.discharge_kw, "battery-initial_pct": reserve})
        # Freeze inherited limits before changing the current inverter or battery.
        # A repeat search should evaluate the very same catalogue.
        def lines(items):
            return "\n".join(", ".join(format(Decimal(str(v)), "f")
                                        for v in item.model_dump().values()) for item in items)

        if result.search.grid is None:
            values["opt-arrays"] = lines(result.search.arrays)
            values["opt-stores"] = lines(result.search.batteries)
        for key, value in values.items():
            set_props(key, {"value": value})
        return message("Selection applied to this tab. Review the updated inputs or save a scenario.")
