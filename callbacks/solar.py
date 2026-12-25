"""Translate the Solar Resource form into validated requests and Plotly views."""

import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update, set_props

from callbacks.charts import chart
from engine.solar import Weather
from services.balance import solar_input
from services.solar import SolarError, calculate, load_weather, validated_generation

BLUE = "#185bce"
GOLD = "#c07505"
FIELDS = ("capacity_kwp", "inverter_kw", "tilt_deg", "azimuth_deg", "losses_pct",
          "efficiency_pct", "gamma_pct_c", "export_limit_kw")


def timeline(generation, columns):
    frame = generation.intervals
    fig = go.Figure()
    x = frame.index.strftime("%Y-%m-%d %H:%M").tolist()
    end = frame.index[-1] + pd.Timedelta(hours=generation.hours)
    x.append(end.strftime("%Y-%m-%d %H:%M"))
    # SVG draws the range preview. Use WebGL for long sub-hourly series.
    trace = go.Scatter if len(frame) <= 12_000 else go.Scattergl
    for column, name, colour in columns:
        values = frame[column].tolist()
        fig.add_trace(trace(
            x=x, y=values + [values[-1]], mode="lines", name=name,
            line=dict(color=colour, width=1.5, shape="hv"), hovertemplate="%{y:.3f}<extra></extra>",
        ))
    fig.update_xaxes(type="date", rangeslider=dict(visible=True, thickness=0.14))
    return fig


def results(generation):
    frame = generation.intervals
    monthly = generation.monthly_kwh
    monthly_plot = go.Figure(go.Bar(
        x=monthly.index.strftime("%b %Y").tolist(), y=monthly.to_numpy(),
        marker_color=BLUE, hovertemplate="%{y:,.2f} kWh<extra></extra>",
    ))
    monthly_plot.update_xaxes(type="category")
    hourly = generation.mean_by_hour_kw
    hourly_plot = go.Figure(go.Bar(
        x=list(range(24)), y=hourly.to_numpy(), marker_color=GOLD,
        hovertemplate="%{y:,.3f} kW<extra></extra>",
    ))
    hourly_plot.update_xaxes(dtick=3, ticksuffix="h")
    metrics = [
        ("Roof irradiation", generation.poa_kwh_m2, "kWh/m²"),
        ("AC generation", generation.energy_kwh, "kWh"),
        ("Specific yield", generation.yield_kwh_kwp, "kWh/kWp"),
        ("Peak AC power", frame.ac_kw.max(), "kW"),
    ]
    return [
        html.Div([
            html.Div([html.H2("Modelled PV generation"),
                      html.P(f"Full loaded period · {frame.clipped_kwh.sum():,.3f} kWh lost to clipping")]),
            dcc.Link("Simulation Results →", href="/simulation-results", className="balance-link"),
            html.Button("Download intervals", id="solar-export", className="template-link"),
        ], className="solar-results"),
        html.Div([html.Div([html.Span(label), html.Strong(f"{value:,.2f}"), html.Small(unit)])
                  for label, value, unit in metrics], className="demand-metrics"),
        chart("PV power", "UTC interval starts. Drag to zoom or use the slider.",
              timeline(generation, [("net_dc_kw", "Net DC", GOLD), ("ac_kw", "AC output", BLUE)]),
              "kW", "timeline"),
        html.Div([
            chart("Monthly generation", "AC energy for observed intervals only.", monthly_plot, "kWh"),
            chart("Average generation by hour", "Mean AC power by UTC hour across the loaded period.",
                  hourly_plot, "kW"),
        ], className="demand-breakdowns"),
        chart("Solar irradiance", "Global horizontal (GHI) and plane of array (POA) in UTC.",
              timeline(generation, [("ghi_wm2", "Horizontal", BLUE), ("poa_wm2", "On roof", GOLD)]),
              "W/m²", "timeline"),
    ]


def alert(message):
    return html.Div(str(message), className="validation invalid", role="alert")


def register_callbacks(app):
    @app.callback(Output("solar-era", "hidden"), Output("solar-tmy", "hidden"),
                  Output("solar-csv", "hidden"), Output("solar-load", "children"),
                  Output("solar-filename", "children"),
                  Input("solar-source", "value"), Input("solar-file", "filename"))
    def source_controls(source, filename):
        labels = {"CSV": "Validate weather", "PVGIS": "Retry PVGIS", "ERA5": "Load weather"}
        return (source != "ERA5", source != "PVGIS", source != "CSV",
                labels.get(source, "Load weather"), filename or "Drop your weather file")

    @app.callback(
        Output("solar-weather", "data"), Output("solar-status", "children"),
        Input("solar-load", "n_clicks"), Input("solar-source", "value"),
        Input("solar-lat", "value"), Input("solar-lon", "value"), Input("solar-year", "value"),
        Input("solar-file", "contents"), Input("solar-file", "filename"), Input("solar-clear", "n_clicks"),
        Input("solar-restore", "data"),
        prevent_initial_call=True, running=[(Output("solar-load", "disabled"), True, False)],
    )
    def load(_, source, lat, lon, year, contents, filename, clear, snapshot):
        if ctx.triggered_id == "solar-clear":
            set_props("solar-file", {"contents": None, "filename": None})
        try:
            if "solar-restore.data" in ctx.triggered_prop_ids and isinstance(snapshot, dict):
                weather = Weather.model_validate_json(snapshot.get("weather"))
                if (source, lat, lon) != (weather.source, weather.site.latitude, weather.site.longitude):
                    raise SolarError("Check the restored weather location.")
            elif ctx.triggered_id == "solar-load":
                weather = load_weather(source, lat, lon, year, contents, filename)
            else:
                return None, None
        except ValueError as exc:
            return None, alert(exc)
        site = weather.site
        status = (f"{weather.provenance} · site {site.latitude:g}°, {site.longitude:g}° · "
                  f"{len(weather.starts):,} × {weather.minutes} min · interval starts "
                  f"{weather.starts[0]:%d %b %Y %H:%M} – {weather.starts[-1]:%d %b %Y %H:%M} UTC")
        return weather.model_dump_json(), html.Div(status, className="validation valid")

    @app.callback(Output("solar-output", "children"), Input("solar-weather", "data"),
                  *[Input("solar-" + field, "value") for field in FIELDS], prevent_initial_call=True)
    def update(payload, *settings):
        set_props("balance-pv", {"data": None})
        if not payload:
            return None
        try:
            weather, generation = validated_generation(payload, dict(zip(FIELDS, settings)))
            set_props("balance-pv", {"data": solar_input(weather, generation)})
            return results(generation)
        except ValueError as exc:
            return alert(exc)

    # The export control exists only while a valid result is displayed.
    @app.callback(Output("solar-download", "data"),
                  Input("solar-export", "n_clicks", allow_optional=True),
                  State("solar-weather", "data"), *[State("solar-" + field, "value") for field in FIELDS],
                  prevent_initial_call=True)
    def download(clicks, payload, *settings):
        if not clicks or not payload:
            return no_update
        try:
            generation = calculate(payload, dict(zip(FIELDS, settings)))
        except ValueError:
            return no_update
        return dcc.send_data_frame(generation.intervals.to_csv, "solar-generation.csv",
                                   date_format="%Y-%m-%dT%H:%MZ")
