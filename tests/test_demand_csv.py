"""CSV boundary tests, including time zone transitions and upload limits."""

from base64 import b64encode

import pytest

from engine.demand import ImportSettings
from services import demand
from services.demand import DemandError, load_upload, parse_csv

HEADER = b"timestamp,demand_kwh\n"
VALID = HEADER + b"2025-01-01 00:00,1\n2025-01-01 00:30,2\n"
URI = "data:text/csv;base64," + b64encode(VALID).decode()


def test_bom_and_offset_free_london_summer():
    content = b"\xef\xbb\xbfTimestamp, demand_kW\r\n2024-06-01T02:00,1\r\n2024-06-01T02:15,3\r\n"
    p = parse_csv(content, ImportSettings(naive_zone="Europe/London"))
    assert p.starts_utc[0].isoformat() == "2024-06-01T01:00:00+00:00"
    assert p.total_kwh == 1


@pytest.mark.parametrize("rows", [
    b"2024-10-27 01:00+01:00,1\n2024-10-27 01:00+00:00,2",
    b"2024-03-31 00:00Z,1\n2024-03-31 02:00+01:00,2",
])
def test_explicit_clock_change_is_continuous(rows):
    p = parse_csv(HEADER + rows, ImportSettings(expected_minutes=60))
    assert p.total_kwh == 3
    assert list(p.starts_utc.hour) == [0, 1]


@pytest.mark.parametrize("date", ["2024-03-31", "2024-10-27"])
def test_ambiguous_or_nonexistent_clock_time_is_not_guessed(date):
    rows = f"{date} 01:00,1\n{date} 02:00,2".encode()
    with pytest.raises(DemandError, match="offsets"):
        parse_csv(HEADER + rows, ImportSettings(naive_zone="Europe/London"))


@pytest.mark.parametrize("data,reason", [
    (b"", "header"), (b"\xff", "UTF-8"), (b"timestamp,power\n", "header"),
    (b"timestamp,demand_kw,extra\n", "header"), (HEADER, "two readings"),
    (HEADER + b"2024-01-01 00:00,2", "two readings"),
    (VALID + b"\n", "Row 4"), (VALID + b'"malformed', "Malformed"),
    (VALID + b"2025-01-01 01:00,2,3", "two comma"),
    (VALID + b"2025-01-01 00:30,1", "duplicates"),
    (VALID + b"2025-01-01 00:15,2", "out of order"),
    (VALID + b"2025-01-01 01:30,2", "gaps"),
    (VALID + b"2025-01-01 01:00+01:00,1", "mixes"),
    (HEADER + b"2024-07-01T01:00+01:00,1\n2024-07-01T00:00Z,2", "duplicates"),
    (HEADER + b"9999-12-31 23:00,1\n9999-12-31 23:30,2", "9999"),
])
def test_bad_file(data, reason):
    with pytest.raises(DemandError, match=reason):
        parse_csv(data, ImportSettings())


@pytest.mark.parametrize("value", ["", "-1", "nan", "inf", "1e400", "1e-400", "1_0", "=2+3", "1 kWh"])
def test_bad_value_reports_row(value):
    with pytest.raises(DemandError, match="Row 4"):
        parse_csv(VALID + f"2025-01-01 01:00,{value}".encode(), ImportSettings())


@pytest.mark.parametrize("timestamp", [
    "2025-02-29 01:00", "01/01/25 01:00", "2025-01-01 01:00:30",
    "2025-01-01 01:00+01:60", "2025-01-01", "2025-01-01 24:00", "",
])
def test_bad_time_reports_row(timestamp):
    with pytest.raises(DemandError, match="Row 4"):
        parse_csv(VALID + f"{timestamp},1".encode(), ImportSettings())


def test_detect_and_override():
    p = load_upload(URI, "demand.CSV", "UTC", None)
    assert p.interval_minutes == 30
    with pytest.raises(DemandError, match="expected 15"):
        load_upload(URI, "demand.csv", "UTC", 15)


@pytest.mark.parametrize("contents,name,zone,step", [
    (URI, "input.xlsx", "UTC", 30), (URI, None, "UTC", 30),
    (URI, "x.csv", "Mars", 30), (URI, "x.csv", "UTC", False),
    ("data:text/csv;base64,!", "x.csv", "UTC", 30), ("", "x.csv", "UTC", 30),
    ([URI], "x.csv", "UTC", 30), ("data:text/csv,abc", "x.csv", "UTC", 30),
])
def test_invalid_upload(contents, name, zone, step):
    with pytest.raises(DemandError):
        load_upload(contents, name, zone, step)


def test_limits(monkeypatch):
    monkeypatch.setattr(demand, "MAX_ROWS", 1)
    with pytest.raises(DemandError, match="intervals"):
        parse_csv(VALID, ImportSettings())
    monkeypatch.setattr(demand, "MAX_BYTES", 5)
    with pytest.raises(DemandError, match="8 MiB"):
        load_upload(URI, "a.csv", "UTC", None)
