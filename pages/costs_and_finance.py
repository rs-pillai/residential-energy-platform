from ui import INPUTS, register_page

register_page(
    __name__,
    name="Costs and Finance",
    path="/costs-and-finance",
    order=6,
    group=INPUTS,
    symbol="wallet",
    summary="System costs and financial assumptions",
    scope=[
        ("Capital costs", "PV, battery and installation costs with currency and price year."),
        ("Operating costs", "Maintenance schedules and replacement assumptions."),
        ("Financial basis", "Analysis horizon in years, discount rate and inflation basis."),
    ],
)
