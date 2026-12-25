"""Validate projects before saving or applying any changes to mounted forms."""

from uuid import uuid4

from dash import ClientsideFunction, Input, Output, State, ctx, no_update, set_props

from callbacks.balance import BATTERY_FIELDS
from callbacks.economics import BAND, COSTS, TARIFF, message
from callbacks.optimisation import CONTROLS, MODELS, RANGE_CONTROLS, decision_inputs, grid_from_form
from callbacks.solar import FIELDS
from services.scenarios import capture, decode, import_file


def restore(project, profiles):
    p, weather = project, profiles.weather
    # Publish validated inputs in the same response as the controls. The user
    # can run a study immediately, even while Plotly rebuilds the source charts.
    set_props("balance-demand", {"data": profiles.demand})
    set_props("balance-pv", {"data": profiles.generation})
    set_props("solar-weather", {"data": weather.model_dump_json()})
    for store, model, fields in (("balance-battery", p.battery, BATTERY_FIELDS),
                                 ("active-tariff", p.tariff, (*TARIFF, "bands")),
                                 ("active-costs", p.costs, COSTS)):
        payload = None
        if model:
            data = model.model_dump(mode="json")
            payload = {key: data[key] for key in fields}
        set_props(store, {"data": payload})
    values = {
        "demand-zone": p.zone, "demand-step": p.interval, "demand-season": p.season,
        "summer-months": list(p.summer), "winter-months": list(p.winter),
        "solar-source": weather.source, "solar-lat": p.site.latitude, "solar-lon": p.site.longitude,
        "opt-goal": p.decision.goal, "opt-allowance": p.decision.npv_allowance,
        "opt-consumption": p.decision.min_consumption_pct,
        "opt-arrays": p.arrays, "opt-stores": p.stores, "opt-budget": p.budget, "opt-target": p.target,
        "library-notes": p.notes, "library-name": p.name,
    }
    values["opt-mode"] = "range" if p.grid else "quotes"
    for tech in ("pv", "battery"):
        axis = getattr(p.grid, tech) if p.grid else None
        if axis:
            values.update({f"opt-{tech}-{k}": v for k, v in axis.model_dump().items()})
        else:
            values[f"opt-{tech}-rate"] = None
            values[f"opt-{tech}-fixed"] = 0
    if p.archive:
        values["solar-year"] = weather.starts[0].year
    for prefix, model in (("battery", p.battery), ("costs", p.costs), ("tariff", p.tariff), ("solar", p.system)):
        if prefix != "solar":
            values[prefix+"-enabled"] = ["on"] if model else []
        if model:
            values.update({prefix+"-"+key: value for key, value in model.model_dump(mode="json").items()
                           if prefix != "tariff" or key in TARIFF})
    bands = p.tariff.bands if p.tariff else ()
    values["tariff-count"] = len(bands)
    for i in range(3):
        for key in BAND:
            values[f"band-{i+1}-{key}"] = (getattr(bands[i], key) if i < len(bands)
                                           else "Daily" if key == "days" else None)
    for key, value in values.items():
        set_props(key, {"value": value})
    set_props("demand-file", {"contents": p.demand_csv, "filename": p.demand_name})
    set_props("solar-file", {"contents": p.solar_csv, "filename": p.solar_name})
    # Signal restoration explicitly. A site change by itself must still clear weather.
    set_props("solar-restore", {"data": {"token": uuid4().hex, "weather": weather.model_dump_json()}})


def register_callbacks(app):
    @app.callback(Output("library-save-data", "data"),
                  Input("library-save", "n_clicks"), Input("library-import", "contents"),
                  State("library-name", "value"), State("library-notes", "value"),
                  State("demand-file", "contents"), State("demand-file", "filename"),
                  *[State(k, "value") for k in ("demand-zone", "demand-step", "demand-season",
                                                "summer-months", "winter-months")],
                  State("solar-weather", "data"), State("solar-file", "contents"), State("solar-file", "filename"),
                  *[State(k, "data") for k in MODELS], *[State(k, "value") for k in (*CONTROLS, *RANGE_CONTROLS)],
                  *[State("solar-"+k, "value") for k in FIELDS], prevent_initial_call=True,
                  running=[(Output("library-save", "disabled"), True, False)])
    def save(_, contents, name, notes, demand, filename, zone, interval, season, summer, winter,
             weather, solar, solar_name, battery, tariff, costs, arrays, stores, budget, target, goal, allowance, minimum, mode, *values):
        try:
            if ctx.triggered_id == "library-import":
                if not contents:
                    return no_update
                project, summary, _ = import_file(contents)
                set_props("library-import", {"contents": None, "filename": None})
            else:
                n = len(RANGE_CONTROLS)-1
                grid = grid_from_form(mode, values[:n], battery)
                pv = values[n:]
                project, summary = capture(name, notes, demand, filename, zone, interval, season, summer,
                                           winter, weather, solar, solar_name, dict(zip(FIELDS, pv)),
                                           battery, tariff, costs, arrays, stores, budget, target, grid,
                                           decision_inputs(goal, allowance, minimum))
            return {"summary": summary, "payload": project.model_dump_json()}
        except (ValueError, ArithmeticError) as exc:
            return {"error": str(exc)}

    app.clientside_callback(
        ClientsideFunction(namespace="solarlab", function_name="library"),
        Output("library-grid", "rowData"), Output("library-choice", "options"),
        Output("library-choice", "value"), Output("library-feedback", "children"),
        Output("library-restore", "data"), Output("library-download", "data"),
        Input("library-save-data", "data"), Input("library-load", "n_clicks"),
        Input("library-export", "n_clicks"), Input("library-delete", "submit_n_clicks"),
        Input("url", "pathname"), State("library-choice", "value"),
    )

    @app.callback(Output("library-applied", "children"), Input("library-restore", "data"),
                  prevent_initial_call=True)
    def apply(data):
        if not data:
            return None
        try:
            project, _, profiles = decode(data["payload"])
            restore(project, profiles)
            return message(f"Loaded {project.name}. Review the inputs or select Run analysis.")
        except (ValueError, ArithmeticError) as exc:
            return message(str(exc), True)
