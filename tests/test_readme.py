"""Check the published walkthrough with the same adapters as the dashboard."""
from pathlib import Path
import re

import pytest

from engine.balance import simulate
from engine.demand import ImportSettings
from engine.solar import PVSystem, Site, generate
from services.balance import demand_input, read_series, solar_input
from services.demand import parse_csv as demand_csv
from services.solar import parse_csv as weather_csv

ROOT = Path(__file__).resolve().parents[1]


def test_readme_first_study():
    text = (ROOT / "README.md").read_text()
    load, weather = re.findall(r"```csv\n(.*?)```", text, re.S)
    demand = demand_csv(load.encode(), ImportSettings(expected_minutes=30))
    site = Site(latitude=54.6, longitude=-5.93)
    met = weather_csv(weather.encode(), site)
    system = PVSystem(tilt_deg=0, azimuth_deg=180, capacity_kwp=2, inverter_kw=2,
                      efficiency_pct=100, losses_pct=0, gamma_pct_c=0)
    solar = generate(met, system)
    result = simulate(read_series(demand_input(demand)), read_series(solar_input(met, solar)))
    totals = result.intervals.sum()
    assert (demand.total_kwh, demand.mean_kw, demand.peak_kw) == pytest.approx((2, 1, 1.4))
    assert (totals.pv_kwh, totals.direct_kwh, totals.import_kwh, totals.export_kwh) == pytest.approx(
        (1.4, 1.1, .9, .3))


def test_repository_document_links():
    for file in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        text = file.read_text()
        assert text.count("```") % 2 == 0, file
        for href in re.findall(r'(?:\]\(|(?:href|src)=")([^")\s]+)', text):
            if href.startswith(("https://", "http://")):
                continue
            path, _, anchor = href.partition("#")
            target = file.parent / path if path else file
            assert target.is_file(), (file, href)
            if anchor:
                headings = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                assert anchor in {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                  for h in headings}, (file, href)
