"""Shared Plotly presentation for solar and energy-balance pages."""

from dash import dcc, html


def chart(title, note, figure, unit, size="breakdown"):
    figure.update_layout(
        template="plotly_white", margin=dict(l=8, r=10, t=8, b=8),
        font=dict(family="system-ui", color="#455874"), hovermode="x unified",
        yaxis=dict(title=unit, rangemode=figure.layout.yaxis.rangemode or "tozero",
                   gridcolor="#e6edf6", automargin=True),
        xaxis=dict(automargin=True, showgrid=False),
        legend=dict(orientation="h", y=1.02, yanchor="bottom"),
    )
    return html.Section([
        html.H2(title), html.P(note),
        html.Div(dcc.Graph(figure=figure, responsive=True, config={
            "displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "sendChartToCloud"],
        }), className=size),
    ], className="demand-chart")
