"""Dash adapters and Plotly presentation for validated household demand."""

import plotly.graph_objects as go
from dash import Input, Output, dcc, html

from engine.demand import DemandProfile
from services.demand import DemandError, load_upload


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


def breakdowns(profile):
    daily = profile.daily_kwh
    daily_chart = chart(
        "Daily energy", "UTC calendar days, including any partial days.",
        go.Bar(x=[str(d) for d in daily.index], y=daily.to_list(), marker_color="#3979df",
               hovertemplate="%{x}<br>%{y:.5~g} kWh<extra></extra>"),
        "Energy (kWh)",
    )
    by_hour = profile.hour_shares
    if by_hour is None:
        return [daily_chart, html.Section([
            html.H2("Energy by hour"),
            html.P("The total is zero, so normalised energy shares are undefined."),
        ], className="demand-chart")]
    share_chart = chart(
        "Energy by hour", "Share of total energy by hour of day in UTC. Only observed hours are shown.",
        go.Bar(x=[f"{h:02d}:00" for h in by_hour.index],
               y=(by_hour * 100).to_list(), marker_color="#10967b",
               hovertemplate="%{x} UTC<br>%{y:.3f}%<extra></extra>"),
        "Share (%)",
    )
    return [daily_chart, share_chart]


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
        html.Div(breakdowns(profile), className="demand-breakdowns"),
    ]


def analyse(contents, filename, zone, step):
    if contents is None:
        return "", []
    try:
        profile = load_upload(contents, filename, zone, None if step == "auto" else step)
    except DemandError as exc:
        return filename if isinstance(filename, str) else "Invalid file", html.Div(
            [html.Strong("Check your upload"), html.Span(str(exc))],
            role="alert", className="validation invalid",
        )
    return filename, results(profile)


def register_callbacks(app):
    app.callback(
        Output("demand-filename", "children"), Output("demand-output", "children"),
        Input("demand-file", "contents"), Input("demand-file", "filename"),
        Input("demand-zone", "value"), Input("demand-step", "value"),
        prevent_initial_call=True,
    )(analyse)

    @app.callback(
        Output("demand-file", "contents"), Output("demand-file", "filename"),
        Input("demand-clear", "n_clicks"), prevent_initial_call=True,
    )
    def clear_file(_clicks):
        return None, None
