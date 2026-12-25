"""Exercise portable exports without a browser, network connection or PDF viewer."""

from datetime import UTC, datetime
from io import BytesIO, StringIO

import pandas as pd
import pytest
from pypdf import PdfReader

from engine.balance import EnergySeries
from services.pdf_reports import simulation_pdf
from services.reports import Simulation, simulation_csv


def sample(count=8760, years=20):
    def profile(source, energy):
        return EnergySeries(source=source, description="test", minutes=60, kwh=(energy,)*count,
                            start=datetime(2023, 1, 1, tzinfo=UTC)).model_dump_json()

    return Simulation(load=profile("Demand", 1), pv=profile("CSV", .5), selection=[], battery=None,
                      tariff=dict(zone="UTC", currency="GBP", daily=0, import_rate=40, export_rate=5),
                      costs=dict(years=years, price_year=2026, discount_pct=0, degradation_pct=0, escalation_pct=0,
                                 installation=0, grant=0, annual_pv=0, annual_battery=0, inverter_every=10,
                                 battery_every=10, replacement_cost=0, inverter_cost=0, pv_cost=2000, battery_cost=0))


def test_csv_combines_all_results_without_counting_totals_as_intervals():
    run, context = sample().replay()
    frame = pd.read_csv(StringIO(simulation_csv(run, context)))
    assert frame.record_type.isin(["assumption", "interval", "summary", "cash_flow"]).all()
    f = frame[frame.record_type == "interval"]
    assert len(f) == 8760 and f.timestamp_utc.iloc[-1] == "2023-12-31T23:00Z"
    assert f.demand_kwh.sum() == 8760 and f.import_kwh.sum() == 4380
    assert f.system_bill.sum() == pytest.approx(1752)
    flows = frame[frame.record_type == "cash_flow"]
    assert flows.year.tolist() == list(range(21))
    assert flows.cumulative_pv.iloc[-1] == pytest.approx(33040)
    summary = frame[frame.record_type == "summary"].set_index("key")
    assert float(summary.loc["npv", "value"]) == pytest.approx(33040)


@pytest.mark.parametrize("count,years,pages", [(8760, 1, 3), (8760, 20, 4), (8760, 50, 5), (12, 20, 2)])
def test_simulation_pdf_year_boundaries_and_incomplete_period(count, years, pages):
    run, context = sample(count, years).replay()
    doc = PdfReader(BytesIO(simulation_pdf(run, context)))
    assert len(doc.pages) == pages
    assert "Household energy balance" in doc.pages[0].extract_text()
    assert "Model assumptions" in doc.pages[-1].extract_text()
    if count == 8760:
        assert f"{1752*years-2000:,.2f}" in doc.pages[1].extract_text()
    else:
        assert "NPV unavailable" in doc.pages[0].extract_text()
        assert "cash_flow" not in simulation_csv(run, context)


def test_optional_financials_stay_absent():
    run, context = sample(2).model_copy(update={"tariff": None, "costs": None}).replay()
    text = PdfReader(BytesIO(simulation_pdf(run, context))).pages[-1].extract_text()
    assert "Electricity bills disabled" in text
    assert "npv" not in simulation_csv(run, context)
