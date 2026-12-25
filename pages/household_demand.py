from ui import INPUTS, register_page

register_page(
    __name__,
    name="Household Demand",
    path="/household-demand",
    order=2,
    group=INPUTS,
    symbol="house",
    summary="Electricity use and load profiles",
    scope=[
        ("Consumption", "Timestamped electricity use in kWh per interval or mean demand in kW."),
        ("Time basis", "Sampling interval, time zone and daylight saving conventions."),
        ("Data quality", "Missing intervals, duplicate timestamps and coverage checks."),
    ],
)
