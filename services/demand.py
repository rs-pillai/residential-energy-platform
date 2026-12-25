"""Decode one in-memory CSV and validate its complete demand profile."""

import base64
import binascii
import csv
import io
import re
from datetime import datetime

from pydantic import ValidationError

from engine.demand import DemandProfile, ImportSettings, Reading

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 110_000
UNITS = {"demand_kwh": "kWh", "demand_kw": "kW"}
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(:00)?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


class DemandError(ValueError):
    """A validation failure with a message suitable for the upload form."""


def read_row(fields: list[str], line: int) -> Reading:
    if len(fields) != 2:
        raise DemandError(f"Row {line} needs exactly two comma-separated values.")
    timestamp, value = (field.strip() for field in fields)
    try:
        if not TIME.fullmatch(timestamp):
            raise ValueError
        start = datetime.fromisoformat(timestamp)
    except ValueError:
        raise DemandError(
            f"Row {line} needs a valid ISO timestamp on a whole minute, "
            "for example YYYY-MM-DD HH:MM."
        ) from None
    if not NUMBER.fullmatch(value):
        raise DemandError(f"Row {line} needs a numeric demand value.")
    demand = float(value)
    if demand == 0 and any(c in "123456789" for c in value.lower().split("e")[0]):
        raise DemandError(f"Row {line} has a demand value too small to represent.")
    try:
        return Reading(start=start, demand=demand)
    except ValidationError:
        raise DemandError(f"Row {line} needs finite, non-negative demand.") from None


def parse_csv(data: bytes, settings: ImportSettings) -> DemandProfile:
    if len(data) > MAX_BYTES:
        raise DemandError("Choose a CSV file no larger than 8 MiB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DemandError("Save the CSV using UTF-8 encoding.") from None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = [s.strip().lower() for s in next(reader, [])]
        if len(header) != 2 or header[0] != "timestamp" or header[1] not in UNITS:
            raise DemandError("Use the header timestamp,demand_kwh or timestamp,demand_kw.")
        rows = []
        for line, fields in enumerate(reader, start=2):
            if len(rows) >= MAX_ROWS:
                raise DemandError(f"Upload at most {MAX_ROWS:,} intervals.")
            rows.append(read_row(fields, line))
    except csv.Error:
        raise DemandError(f"Malformed CSV near line {reader.line_num}. Check quoting and field length.") from None
    if len(rows) < 2:
        raise DemandError("Include at least two readings to establish the sampling interval.")
    try:
        return DemandProfile(readings=tuple(rows), unit=UNITS[header[1]], settings=settings)
    except ValidationError as exc:
        message = exc.errors(include_input=False)[0]["msg"]
        raise DemandError(message.removeprefix("Value error, ")) from None


def load_upload(contents: str, filename: str, zone: str, minutes: int | None) -> DemandProfile:
    """Treat every value received from the browser as untrusted."""
    try:
        settings = ImportSettings(naive_zone=zone, expected_minutes=minutes)
    except ValidationError:
        raise DemandError("Choose a supported time zone and sampling interval.") from None
    if not isinstance(filename, str) or not filename.lower().endswith(".csv"):
        raise DemandError("Choose one file with a .csv extension.")
    if not isinstance(contents, str) or len(contents) > 4 * ((MAX_BYTES + 2) // 3) + 256:
        raise DemandError("Choose one CSV file no larger than 8 MiB.")
    prefix, _, payload = contents.partition(",")
    if not prefix.startswith("data:") or not prefix.endswith(";base64") or not payload:
        raise DemandError("The upload is empty or invalid. Select the CSV again.")
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise DemandError("The upload is corrupted. Select the CSV again.") from None
    return parse_csv(data, settings)
