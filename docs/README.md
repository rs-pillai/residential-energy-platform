[SolarLab](../README.md) / Documentation

# SolarLab handbook

SolarLab uses the timing of household electricity demand to test how much solar energy the home can use directly, store or export. It compares the resulting bills and investment returns with buying all electricity from the grid.

**[Read the illustrated handbook (PDF)](../output/pdf/SolarLab_User_and_Methods_Guide.pdf)** · [Download the example demand](examples/demand.csv) · [Download the example weather](examples/weather.csv)

| I want to… | Start here | Handbook |
| --- | --- | --- |
| Understand how the ten modules fit together | [System architecture](ARCHITECTURE.md) and [page map](ARCHITECTURE.md#pages-and-routes) | 3–4 |
| Install SolarLab on my computer | [Beginner setup](INSTALL.md) and [optional phone access](TAILSCALE_SETUP.md) | 5–6 |
| Try a study without a household dataset | [Two-hour exercise](#two-hour-exercise) | 7–10 |
| Prepare a meter file and interpret seasonal charts | [Demand formats](USER_GUIDE.md#import-household-demand) | 11–12 |
| Model a roof and select a weather source | [Solar Resource](USER_GUIDE.md#solar-resource-and-pv-generation) | 13–15, 37 |
| Check battery dispatch and energy losses | [Energy balance](USER_GUIDE.md#household-energy-balance) | 16–17 |
| Compare bills, cash flows and payback | [Tariffs and investment](USER_GUIDE.md#tariffs-and-investment) | 18–21 |
| Test assumptions or size a system | [Sensitivity](USER_GUIDE.md#sensitivity-analysis) and [optimisation](USER_GUIDE.md#pv-and-battery-sizing) | 22–27 |
| Understand why a larger array can win | [Belfast export comparisons](optimisation-research.md) | 28–31, 38 |
| Export, restore or troubleshoot a study | [Reports](USER_GUIDE.md#checking-search-coverage-and-exporting-reports) and [scenarios](USER_GUIDE.md#saved-scenarios) | 32–34 |
| Maintain the app or recover access | [Python files](ARCHITECTURE.md#file-guide), [accounts](AUTHENTICATION.md) and [security](SECURITY.md) | 35–36 |
| Review a calculation or write up a study | [Mathematical methods](METHODS.md) and [study record](#study-record) | 37–40 |

## Two-hour exercise

Use the two synthetic CSVs in `docs/examples/`. Both files cover 11:00 to 13:00 UTC on 1 June 2024. Open the dashboard in one tab. Use the sidebar to change pages. This exercise works without contacting a weather provider.

1. **Household Demand** — Select UTC and a 30-minute expected interval. Upload [demand.csv](examples/demand.csv). Expect four intervals, 2.00 kWh, 1.00 kW mean and 1.40 kW peak.
2. **Solar Resource** — Set latitude to 54.60 and longitude to −5.93. Select **Upload CSV**, choose [weather.csv](examples/weather.csv) and press **Validate weather**. Use 0° tilt, 180° azimuth, 2 kWp PV, a 2 kW inverter, 100% efficiency, zero other losses and a zero temperature coefficient. Leave the export limit blank.
3. **Simulation Results** — Disable storage, bills and finance. Keep full coverage. Choose **Run analysis**. Check that 1.40 kWh of generation splits into 1.10 kWh direct use and 0.30 kWh export.
4. **Battery Storage** — Enable 5 kWh storage with a 10% reserve, 10% starting charge, 100% maximum, 2.5 kW charge and discharge limits and 95% efficiency in each direction. Rerun the analysis.
5. **Electricity Tariffs** — Enable bills, choose GBP and UTC, set standard import to 30p/kWh, export to 5p/kWh and the daily charge to zero. Use no time bands. Run the analysis again. Download the simulation CSV and compare the unrounded values below.

| Supply | Imports (kWh) | Exports (kWh) | Net bill (£) | Demand served by PV |
| --- | ---: | ---: | ---: | ---: |
| Grid only | 2.00000 | 0.00 | 0.600000 | 0% |
| PV alone | 0.90000 | 0.30 | 0.255000 | 55.00% |
| PV and battery | 0.62925 | 0.00 | 0.188775 | 68.54% |

### Follow the energy

The first two intervals each leave 0.15 kWh after serving the home. Charging stores `0.30 × 0.95 = 0.285` kWh above reserve. At noon, the battery returns `0.285 × 0.95 = 0.27075` kWh. The remaining 0.02925 kWh of the noon deficit comes from the grid. At 12:30 the battery is back at reserve and the grid supplies the full 0.60 kWh deficit.

**Why does the bill fall by less than the value of the imports avoided?** The battery saves £0.081225 of imports but gives up £0.015 of export income. The net benefit over these two hours is £0.066225. The example excludes equipment cost and uses idealised PV conversion to make the arithmetic transparent.

## Move to a household study

Use your measured gross demand and historical weather covering the same dates. Restore the real roof, inverter, conversion losses, battery limits and tariff. Verify that annual consumption agrees with meter records and that generation is plausible for the roof. A typical meteorological year can support a separate PV estimate. It cannot establish how measured demand coincided with actual weather.

For investment and sizing use one full local year beginning at midnight and ending at the next anniversary. Start with **Run analysis** to establish a baseline. Save it, then use **Sensitivity Analysis** to vary one value or **Optimisation** to compare priced combinations. Keep the tariff and no-export-income winners together so the contribution from exports remains visible.

## Study record

Before sharing a conclusion, keep the following with the project in private storage.

- **Evidence** — Meter boundary and units, timestamps and time zone, weather source and returned coordinates, roof measurements, dated equipment quotes and tariff terms.
- **Assumptions** — Dispatch policy, initial and minimum charge, export limit, analysis dates, currency, price year, discount and growth rates, replacements and any exclusions.
- **Decision** — Objective, constraints, size steps or quote list, planned and feasible counts, winning and nearest alternatives, and how the answer changes under different export assumptions.
- **Reproduction** — Scenario JSON, simulation and comparison exports, code revision and [dependency versions](../requirements.txt). Confirm the winning installed system gives the same result after applying it and rerunning the analysis from reserve.

The browser library is specific to the device, browser profile and address. Use a private JSON backup to transfer a project. The PDF and CSV reports are records of results. They cannot restore the input forms.
