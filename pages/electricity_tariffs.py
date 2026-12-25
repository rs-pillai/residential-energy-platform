from ui import INPUTS, register_page

register_page(
    __name__,
    name="Electricity Tariffs",
    path="/electricity-tariffs",
    order=5,
    group=INPUTS,
    symbol="bolt",
    summary="Import and export rates",
    scope=[
        ("Import", "Unit prices by time period in currency per kWh."),
        ("Export", "Compensation for energy delivered to the grid in currency per kWh."),
        ("Standing charges", "Fixed daily charges, currency and applicable dates."),
    ],
)
