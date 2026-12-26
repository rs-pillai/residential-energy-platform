"""Validate local uploads and translate weather providers to the engine contract."""

import base64
import csv
import io
import re
from datetime import UTC, datetime, timedelta

import pandas as pd
import requests
from pydantic import ValidationError

from engine.solar import PVSystem, Site, Weather, generate

COLUMNS = ("timestamp", "ghi_wm2", "dni_wm2", "dhi_wm2", "temp_air_c", "wind_ms")
ERA_FIELDS = ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation",
              "temperature_2m", "wind_speed_10m")
MAX_BYTES = 8 * 1024 * 1024
TIME = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:00)?(Z|\+00:00)?", re.ASCII)


class SolarError(ValueError):
    """A concise, safe message for the form."""


def validation_message(exc):
    error = exc.errors(include_input=False)[0]
    field, *index = error["loc"] or ("",)
    labels = {
        "capacity_kwp": "Array capacity (kWp)", "inverter_kw": "Inverter limit (kW)",
        "tilt_deg": "Tilt (°)", "azimuth_deg": "Azimuth (°)", "losses_pct": "DC losses (%)",
        "efficiency_pct": "Inverter efficiency (%)", "gamma_pct_c": "Power coefficient (%/°C)",
    }
    prefix = labels.get(field, field.replace("_", " ").capitalize())
    if index:
        prefix += f" at interval {index[0]+1}"
    reason = error["msg"].removeprefix("Value error, ").replace("Input should be", "must be")
    return (prefix + " " + reason).strip()


def parse_csv(data: bytes, site: Site) -> Weather:
    if len(data) > MAX_BYTES:
        raise SolarError("Choose a CSV no larger than 8 MiB.")
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(x.strip() for x in next(reader, [])) != COLUMNS:
            raise SolarError("Use the CSV template header " + ",".join(COLUMNS) + ".")
        starts = []
        values = {k: [] for k in COLUMNS[1:]}
        for row, fields in enumerate(reader, 2):
            if row > 110_001:
                raise SolarError("Upload at most 110,000 intervals.")
            if len(fields) != 6:
                raise SolarError(f"Row {row} needs six columns.")
            stamp = fields[0].strip()
            try:
                if not TIME.fullmatch(stamp):
                    raise ValueError
                starts.append(datetime.fromisoformat(stamp).replace(tzinfo=UTC))
            except ValueError:
                raise SolarError(f"Row {row} needs a UTC start such as YYYY-MM-DD HH:MM.") from None
            for name, value in zip(values, fields[1:]):
                try:
                    if "_" in value:
                        raise ValueError
                    values[name].append(float(value))
                except ValueError:
                    raise SolarError(f"Row {row} needs a number for {name}.") from None
        if len(starts) < 2:
            raise SolarError("Include at least two intervals.")
        return Weather(site=site, source="CSV", provenance="Uploaded weather",
                       starts=tuple(starts), **{k: tuple(v) for k, v in values.items()})
    except ValidationError as exc:
        raise SolarError(validation_message(exc)) from None
    except (UnicodeDecodeError, csv.Error):
        raise SolarError("Check CSV quoting and UTF-8 encoding.") from None


def upload(contents, filename, site):
    if (not isinstance(filename, str) or not filename.lower().endswith(".csv")
            or len(filename) > 255 or any(c in filename for c in ("/", "\\", "\x00", "\r", "\n"))):
        raise SolarError("Choose a weather CSV file.")
    if not isinstance(contents, str) or len(contents) > 4 * ((MAX_BYTES + 2) // 3) + 256:
        raise SolarError("Choose a CSV no larger than 8 MiB.")
    prefix, _, payload = contents.partition(",")
    try:
        if not prefix.startswith("data:") or not prefix.endswith(";base64"):
            raise ValueError
        data = base64.b64decode(payload, validate=True)
    except ValueError:
        raise SolarError("Invalid upload. Choose the CSV again.") from None
    return parse_csv(data, site)


def era5(site, year):
    """Request the following midnight as well, to cover the final UTC hour."""
    start = datetime(year, 1, 1, tzinfo=UTC)
    end = start.replace(year=year+1)
    response = requests.get("https://archive-api.open-meteo.com/v1/archive", params={
        "latitude": site.latitude, "longitude": site.longitude,
        "start_date": start.date().isoformat(), "end_date": end.date().isoformat(),
        "hourly": ",".join(ERA_FIELDS), "timezone": "UTC", "wind_speed_unit": "ms",
        "models": "era5",
    }, timeout=(5, 30))
    response.raise_for_status()
    raw = response.json()
    units = raw["hourly_units"]
    if raw["utc_offset_seconds"] != 0 or [units[f] for f in ERA_FIELDS] != [
        "W/m²", "W/m²", "W/m²", "°C", "m/s"
    ]:
        raise ValueError
    frame = pd.DataFrame(raw["hourly"])
    times = pd.date_range(start, end, freq="h")
    if frame.time.iloc[:len(times)].tolist() != times.strftime("%Y-%m-%dT%H:%M").tolist():
        raise ValueError
    # Radiation is the mean for the preceding hour. Temperature and wind
    # are instantaneous at the hour, so average the bounding measurements.
    cols = {}
    for name, field in zip(COLUMNS[1:], ERA_FIELDS):
        x = frame[field].iloc[:len(times)]
        if not pd.api.types.is_numeric_dtype(x) or x.isna().any():
            raise ValueError
        if name in ("temp_air_c", "wind_ms"):
            x = (x + x.shift()) / 2
        cols[name] = tuple(x.iloc[1:])
    grid = Site(latitude=raw["latitude"], longitude=raw["longitude"])
    return Weather(site=site, source="ERA5", starts=tuple(times[:-1].to_pydatetime()),
                   provenance=f"Open-Meteo ERA5 · {year} historical · grid "
                              f"{grid.latitude:g}°, {grid.longitude:g}°", **cols)


def pvgis(site):
    """Read v5.3 TMY metadata and map the twelve selected months to 2001."""
    response = requests.get("https://re.jrc.ec.europa.eu/api/v5_3/tmy", params={
        "lat": site.latitude, "lon": site.longitude, "outputformat": "json",
    }, timeout=(5, 30))
    response.raise_for_status()
    raw = response.json()
    inputs = raw["inputs"]
    rows = raw["outputs"]["tmy_hourly"]
    if len(rows) != 8760:
        raise ValueError
    years = {m["month"]: m["year"] for m in raw["outputs"]["months_selected"]}
    starts = tuple(datetime.strptime(r["time(UTC)"], "%Y%m%d:%H%M").replace(tzinfo=UTC)
                   for r in rows)
    reference = datetime(2001, 1, 1, tzinfo=UTC)
    if any(t.year != years[t.month] or t.replace(year=2001) != reference + timedelta(hours=i)
           for i, t in enumerate(starts)):
        raise ValueError
    fields = ("G(h)", "Gb(n)", "Gd(h)", "T2m", "WS10m")
    selected = ", ".join(str(years[m]) for m in range(1, 13))
    offset = inputs["location"]["irradiance_time_offset"]
    return Weather(site=site, source="PVGIS", starts=tuple(t.replace(year=2001) for t in starts),
                   offset_hours=offset,
                   provenance=f"EC PVGIS 5.3 · {inputs['meteo_data']['radiation_db']} · "
                              f"typical year on 2001 calendar · offset {offset:g} h · "
                              f"Jan–Dec source years {selected}",
                   **{k: tuple(r[f] for r in rows) for k, f in zip(COLUMNS[1:], fields)})


def load_weather(source, latitude, longitude, year=None, contents=None, filename=None):
    try:
        site = Site(latitude=latitude, longitude=longitude)
    except ValidationError as exc:
        raise SolarError(validation_message(exc)) from None
    if source == "CSV":
        return upload(contents, filename, site)
    if source not in ("ERA5", "PVGIS"):
        raise SolarError("Choose a weather source.")
    if source == "ERA5" and (type(year) is not int or not 1940 <= year < datetime.now(UTC).year):
        raise SolarError("Choose a completed calendar year from 1940 onwards.")
    try:
        return era5(site, year) if source == "ERA5" else pvgis(site)
    except (requests.RequestException, ValueError, KeyError, TypeError, OverflowError, AttributeError):
        raise SolarError(f"{source} is temporarily unavailable or returned incomplete weather. "
                         "Retry later, choose another source or upload a CSV.") from None


def validated_generation(payload, settings):
    """Revalidate the page's in-memory store before using it for plots or export."""
    try:
        system = PVSystem.model_validate(settings)
        weather = Weather.model_validate_json(payload)
    except ValidationError as exc:
        raise SolarError(validation_message(exc)) from None
    return weather, generate(weather, system)


def calculate(payload, settings):
    return validated_generation(payload, settings)[1]
