from ui import ANALYSIS, register_page

register_page(
    __name__,
    name="Simulation Results",
    path="/simulation-results",
    order=7,
    group=ANALYSIS,
    symbol="chart",
    summary="Energy flows and financial metrics",
    scope=[
        ("Energy balance", "Interval demand, PV output, storage flows and grid exchange."),
        ("Performance", "Self-consumption and self-sufficiency with explicit denominators."),
        ("Financial outcomes", "Cash flows and bill changes against a defined baseline."),
    ],
)
