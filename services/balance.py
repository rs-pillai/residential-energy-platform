"""Page-independent conversion and validation of in-memory simulation inputs."""

from pydantic import ValidationError

from engine.balance import Battery, EnergySeries, simulate
from engine.demand import DemandProfile
from engine.solar import Generation, Weather


def demand_input(profile: DemandProfile) -> str:
    return EnergySeries(
        source="Demand", description="Household CSV", start=profile.starts_utc[0].to_pydatetime(),
        minutes=profile.interval_minutes, kwh=tuple(profile.energy_kwh),
    ).model_dump_json()


def solar_input(weather: Weather, generation: Generation) -> str:
    return EnergySeries(
        source=weather.source, site=weather.site, system=generation.system,
        description=f"{weather.provenance} · {generation.capacity_kwp:g} kWp",
        start=weather.starts[0], minutes=weather.minutes,
        kwh=tuple(generation.intervals.ac_kwh),
    ).model_dump_json()


def validate_battery(settings) -> Battery | None:
    if settings is None:
        return None
    try:
        return Battery.model_validate(settings)
    except ValidationError as error:
        first = error.errors(include_input=False)[0]
        label = " ".join(str(key) for key in first["loc"]).replace("_", " ")
        reason = first["msg"].removeprefix("Value error, ").replace("Input should", "must")
        raise ValueError(f"{label.capitalize()} {reason}".strip()) from None


def read_series(payload) -> EnergySeries:
    try:
        return EnergySeries.model_validate_json(payload)
    except ValidationError:
        raise ValueError("Invalid simulation input. Reload the demand or solar data.") from None


def run_balance(load, solar, settings, selection):
    if selection not in ([], ["overlap"]):
        raise ValueError("Choose a valid alignment policy.")
    return simulate(read_series(load), read_series(solar), validate_battery(settings),
                    overlap_only=bool(selection))
