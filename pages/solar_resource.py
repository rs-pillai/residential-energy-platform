from ui import INPUTS, register_page

register_page(
    __name__,
    name="Solar Resource",
    path="/solar-resource",
    order=3,
    group=INPUTS,
    symbol="sun",
    summary="Irradiance and PV system settings",
    scope=[
        ("Weather data", "Location, source, timestamps and irradiance in W/m²."),
        ("Array geometry", "Roof tilt and azimuth in degrees, with a stated reference direction."),
        ("PV system", "Installed capacity in kWp, inverter rating in kW and system losses."),
    ],
)
