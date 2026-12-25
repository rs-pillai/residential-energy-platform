"""Dash adapters and Plotly presentation for validated household demand."""

from calendar import month_abbr

import plotly.graph_objects as go
from dash import Input, Output, dcc, html, set_props

from engine.demand import DemandProfile, SeasonalDemand
from services.balance import demand_input
from services.demand import DemandError, load_upload, seasonal_demand


def chart(title, caption, trace, unit, *, timeline=False):
    figure = go.Figure(trace)
    figure.update_layout(
        template="plotly_white", showlegend=False, hovermode="x",
        font={"family": "system-ui, sans-serif", "size": 12, "color": "#455874"},
        margin={"l": 60, "r": 18, "t": 14, "b": 48}, dragmode="zoom",
        yaxis={"title": unit, "rangemode": "tozero", "gridcolor": "#e8edf5"},
        xaxis={"showgrid": False, "automargin": True,
               "rangeslider": {"visible": timeline, "thickness": .14}},
    )
    return html.Section([
        html.H2(title), html.P(caption),
        # Responsive Dash graphs use 100% height. Size the parent independently.
        html.Div(dcc.Graph(
            figure=figure, responsive=True,
            config={
                "displaylogo": False,
                "modeBarButtonsToRemove": ["select2d", "lasso2d", "sendChartToCloud"],
            },
        ), className="timeline" if timeline else "breakdown"),
    ], className="demand-chart")


def load_chart(profile):
    # Repeat the final height at the exclusive end to draw the last full interval.
    starts = profile.starts_utc
    power = profile.power_kw
    weights = profile.weights
    hover = "%{x|%d %b %Y %H:%M} UTC<br>%{y:.5~g} kW"
    if weights is not None:
        hover += "<br>%{customdata:.3%} of total energy"
    trace = go.Scatter(
        x=starts.insert(len(starts), profile.end_utc).tz_localize(None),
        y=[*power, power[-1]],
        customdata=[*weights, weights[-1]] if weights is not None else None,
        line={"shape": "hv", "color": "#2565d4", "width": 1.8},
        mode="lines", fill="tozeroy", fillcolor="rgba(37,101,212,.09)",
        hovertemplate=hover + "<extra></extra>",
    )
    return chart("Load profile", "Mean power by interval in UTC. Drag to zoom or use the range slider.",
                 trace, "Power (kW)", timeline=True)


def breakdowns(profile: SeasonalDemand):
    labels = [f"{h:02d}:00" for h in profile.energy_by_hour.index]
    average = chart(
        "Average demand by hour", "Mean power over the time observed in each UTC hour.",
        go.Bar(x=labels, y=profile.mean_by_hour_kw.to_list(), marker_color="#3979df",
               customdata=profile.hours_observed.to_list(),
               hovertemplate="%{x} UTC<br>%{y:.4~g} kW<br>%{customdata:.4~g} h observed<extra></extra>"),
        "Mean power (kW)",
    )
    shares = profile.hour_shares
    if shares is None:
        share_chart = html.Section([
            html.H2("Energy by hour"),
            html.P("Selected demand is zero, so normalised energy shares are undefined."),
        ], className="demand-chart")
    else:
        share_chart = chart(
            "Energy by hour", "Each UTC hour’s share of the selected months’ total energy.",
            go.Bar(x=labels, y=(shares * 100).to_list(), marker_color="#10967b",
                   hovertemplate="%{x} UTC<br>%{y:.3f}%<extra></extra>"),
            "Share (%)",
        )
    return html.Div([average, share_chart], className="demand-breakdowns")


def filter_season(data, season, summer, winter):
    try:
        months, profile = seasonal_demand(data, season, summer, winter)
    except DemandError as exc:
        return html.Div(str(exc), className="validation invalid", role="alert"), []
    selection = season
    if season != "All months":
        selection += " · " + ", ".join(month_abbr[m] for m in sorted(months))
    if profile is None:
        return f"{selection} · Upload a valid CSV to view these charts.", []
    days = len(profile.daily_kwh)
    if not days:
        return f"{selection} · No readings in these months. Edit months or choose another season.", []
    summary = f"{selection} · {days:,} UTC {'day' if days == 1 else 'days'} · {profile.daily_kwh.sum():,.6g} kWh"
    return summary, breakdowns(profile)


def metric(label, value, unit):
    return html.Div([html.Span(label), html.Strong(value), html.Small(unit)])


def results(profile: DemandProfile):
    count = len(profile.readings)
    coverage = f"{profile.starts_utc[0]:%d %b %Y %H:%M} – {profile.end_utc:%d %b %Y %H:%M} UTC"
    return [
        html.Div([
            html.Strong(f"{count:,} readings validated"),
            html.Span(f"{coverage} · Input in {profile.unit}"),
        ], className="validation valid", role="status"),
        html.Div([
            metric("Total energy", f"{profile.total_kwh:,.6g}", "kWh"),
            metric("Mean demand", f"{profile.mean_kw:,.5g}", "kW"),
            metric("Peak demand", f"{profile.peak_kw:,.5g}", "kW"),
            metric("Interval", str(profile.interval_minutes), "min"),
        ], className="demand-metrics"),
        load_chart(profile),
    ]


def analyse(contents, filename, zone, step):
    # Invalidate an earlier profile even when its replacement fails.
    set_props("balance-demand", {"data": None})
    if contents is None:
        return "", [], None
    try:
        profile = load_upload(contents, filename, zone, None if step == "auto" else step)
    except DemandError as exc:
        return filename if isinstance(filename, str) else "Invalid file", html.Div(
            [html.Strong("Check your upload"), html.Span(str(exc))],
            role="alert", className="validation invalid",
        ), None
    output = results(profile)
    try:
        set_props("balance-demand", {"data": demand_input(profile)})
    except ValueError:
        output[0].children.append(html.Span("Outside the supported simulation range."))
    else:
        output[0].children.append(dcc.Link("Use in Simulation Results →", href="/simulation-results"))
    return filename, output, profile.hourly.model_dump_json()


def register_callbacks(app):
    app.callback(
        Output("demand-filename", "children"), Output("demand-output", "children"),
        Output("demand-hourly", "data"),
        Input("demand-file", "contents"), Input("demand-file", "filename"),
        Input("demand-zone", "value"), Input("demand-step", "value"),
        prevent_initial_call=True,
    )(analyse)

    # Changing a season only needs the hourly buckets, never the original CSV.
    app.callback(
        Output("season-summary", "children"), Output("season-charts", "children"),
        Input("demand-hourly", "data"), Input("demand-season", "value"),
        Input("summer-months", "value"), Input("winter-months", "value"),
    )(filter_season)

    @app.callback(
        Output("demand-file", "contents"), Output("demand-file", "filename"),
        Input("demand-clear", "n_clicks"), prevent_initial_call=True,
    )
    def clear_file(_clicks):
        return None, None
