"""Check the published walkthrough with the same adapters as the dashboard."""
from pathlib import Path
import re

import pytest

from engine.balance import Battery, simulate
from engine.demand import ImportSettings
from engine.solar import PVSystem, Site, generate
from engine.tariffs import Tariff, bills, price_intervals
from services.balance import demand_input, read_series, solar_input
from services.demand import parse_csv as demand_csv
from services.solar import parse_csv as weather_csv

ROOT = Path(__file__).resolve().parents[1]


def test_readme_first_study():
    text = (ROOT / "README.md").read_text()
    load, weather = re.findall(r"```csv\n(.*?)```", text, re.S)
    for filename, content in (("demand.csv", load), ("weather.csv", weather)):
        assert (ROOT / "docs" / "examples" / filename).read_text() == content
    demand = demand_csv(load.encode(), ImportSettings(expected_minutes=30))
    site = Site(latitude=54.6, longitude=-5.93)
    met = weather_csv(weather.encode(), site)
    system = PVSystem(tilt_deg=0, azimuth_deg=180, capacity_kwp=2, inverter_kw=2,
                      efficiency_pct=100, losses_pct=0, gamma_pct_c=0)
    solar = generate(met, system)
    demand_series = read_series(demand_input(demand))
    pv_series = read_series(solar_input(met, solar))
    result = simulate(demand_series, pv_series)
    totals = result.intervals.sum()
    assert (demand.total_kwh, demand.mean_kw, demand.peak_kw) == pytest.approx((2, 1, 1.4))
    assert (totals.pv_kwh, totals.direct_kwh, totals.import_kwh, totals.export_kwh) == pytest.approx(
        (1.4, 1.1, .9, .3))

    battery = Battery(capacity_kwh=5, min_pct=10, initial_pct=10, max_pct=100,
                      charge_kw=2.5, discharge_kw=2.5, charge_pct=95, discharge_pct=95)
    stored = simulate(demand_series, pv_series, battery)
    flows = stored.intervals
    assert flows.import_kwh.tolist() == pytest.approx([0, 0, .02925, .60])
    assert flows.soc_end_kwh.tolist() == pytest.approx([.6425, .785, .5, .5])
    assert (flows.discharge_kwh.sum(), flows.loss_kwh.sum(), flows.export_kwh.sum()) == pytest.approx(
        (.27075, .02925, 0))
    tariff = Tariff(currency="GBP", zone="UTC", import_rate=30, export_rate=5, daily=0)
    costs = bills(stored, price_intervals(stored, tariff)).sum()
    assert (costs.grid_bill, costs.pv_bill, costs.system_bill) == pytest.approx((.6, .255, .188775))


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
