from ui import INPUTS, register_page

register_page(
    __name__,
    name="Battery Storage",
    path="/battery-storage",
    order=4,
    group=INPUTS,
    symbol="battery",
    summary="Capacity and operating limits",
    scope=[
        ("Energy capacity", "Usable capacity in kWh and initial state of charge."),
        ("Power limits", "Maximum charge and discharge power in kW."),
        ("Operation", "Efficiency, state of charge limits and dispatch rules."),
    ],
)
