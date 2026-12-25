from ui import ANALYSIS, register_page

register_page(
    __name__,
    name="Optimisation",
    path="/optimisation",
    order=9,
    group=ANALYSIS,
    symbol="target",
    summary="Find system configurations",
    scope=[
        ("Decisions", "Define feasible PV and battery sizes."),
        ("Objective", "Select a measurable goal and a consistent evaluation period."),
        ("Constraints", "Specify equipment limits, operating rules and feasibility checks."),
    ],
)
