<div align="center">
  <img src="assets/solar.svg" width="54" alt="">
  <h1>SolarLab</h1>
  <p><strong>Residential solar PV and battery techno-economic modelling</strong></p>
  <p><a href="docs/INSTALL.md">Install</a> · <a href="#first-study">First study</a> · <a href="docs/USER_GUIDE.md">User guide</a> · <a href="docs/METHODS.md">Equations</a> · <a href="docs/TAILSCALE_SETUP.md">Phone access</a> · <a href="docs/SECURITY.md">Security</a></p>
  <img src="assets/house.svg" width="480" alt="A rooftop photovoltaic system on a residential home">
  <p>Python 3.12 · Plotly Dash · pvlib · Pyomo · HiGHS</p>
</div>

**What size array and battery make sense for this household?** SolarLab combines a meter trace, site weather, equipment limits and prices to compare grid supply, PV alone and PV with storage. It tracks where each interval's energy goes, calculates bills and discounted cash flows, and checks whether a different design wins when export income disappears.

The dashboard runs on your own computer. The same modelling functions work in Python notebooks. Explore a short time series for energy flows, or load a full reference year for investment returns and sizing.

## Quick start

Already installed? Run **one command at a time** from the repository root. The launcher uses the existing `residential_solar_platform` Conda environment. It starts SolarLab in the background and prints the private address to open on your phone.

| Task | Command |
| --- | --- |
| Start SolarLab and private Tailscale Serve | `./solarlab start` |
| Check the listener and find the private HTTPS URL | `./solarlab status` |
| Disable SolarLab's Serve mapping, then stop the app | `./solarlab stop` |

The host must stay awake and connected. Start and stop leave the Tailscale client itself alone. For a Mac-only session with Serve off, use `conda activate residential_solar_platform`, then `python app.py`. Open [127.0.0.1:8050](http://127.0.0.1:8050/) and press **Control-C** in Terminal when finished.

> [!IMPORTANT]
> For a new installation, follow [macOS](docs/INSTALL.md#macos), [Linux](docs/INSTALL.md#linux) or [Windows](docs/INSTALL.md#windows). Create your own administrator with `python scripts/create_user.py` once. No default account exists. Remote access requires both Tailscale and the SolarLab login. Keep Funnel off.

## First study

Start with **PV alone** so the relationship between demand timing and solar generation is visible. These four-row synthetic inputs let you check the workflow offline. Save each block as a separate UTF-8 CSV.

<details>
<summary><strong>1. Household Demand · demand.csv</strong></summary>

```csv
timestamp,demand_kwh
2024-06-01T11:00Z,0.30
2024-06-01T11:30Z,0.45
2024-06-01T12:00Z,0.55
2024-06-01T12:30Z,0.70
```

Choose 30 minutes. The readings cover 11:00–13:00 UTC. They sum to **2.00 kWh**, with a mean of **1.00 kW** and an interval peak of **1.40 kW**.
</details>

<details>
<summary><strong>2. Solar Resource · weather.csv</strong></summary>

```csv
timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms
2024-06-01T11:00Z,450,0,450,16,3
2024-06-01T11:30Z,600,0,600,17,3
2024-06-01T12:00Z,250,0,250,17,4
2024-06-01T12:30Z,100,0,100,16,4
```

Select **Upload CSV** and validate the file. For an easy arithmetic check set tilt to 0°, capacity to 2 kWp, inverter to 2 kW, efficiency to 100%, other losses and temperature coefficient to zero. Leave the export limit blank. These idealised values isolate the energy balance.
</details>

**3.** In **Simulation Results**, choose **Run analysis** with storage and finance disabled. The example produces 1.40 kWh of available PV, 1.10 kWh of direct use, 0.90 kWh imported and 0.30 kWh exported. Demand equals direct use plus imported energy.

**4.** Enable **Battery Storage** with some headroom, start at reserve and run again. Compare the smaller midday export with energy discharged during the later deficit. Check losses and ending charge.

**5.** Replace the example with your own demand and matching weather. Enter realistic equipment settings, tariff and cost assumptions. **Save a baseline** before running sensitivity or sizing.

The short example cannot provide annual returns. Use exactly one local year from midnight to the next anniversary, positive demand and matching historical weather for optimisation.

## Explore the ten modules

| Module | What you supply or select | What you get |
| --- | --- | --- |
| [Overview](pages/overview.py) | A study task | Navigation and a contextual platform guide |
| [Household Demand](docs/USER_GUIDE.md#import-household-demand) | Meter CSV, interval, time zone, seasonal months | Validated profile, total, mean, peak and seasonal hourly charts |
| [Solar Resource](docs/USER_GUIDE.md#solar-resource-and-pv-generation) | Weather, location, roof, array, inverter and export limit | Irradiance, cell temperature, AC production, clipping and specific yield |
| [Battery Storage](docs/USER_GUIDE.md#dispatch-and-accounting) | Capacity, power, state-of-charge limits and efficiencies | Usable capacity and chronological charge/discharge settings |
| [Electricity Tariffs](docs/USER_GUIDE.md#billing-method) | Import and export rates, daily charge, local time bands | Comparable grid-only, PV-only and system bills |
| [Costs and Finance](docs/USER_GUIDE.md#investment-method) | Quotes, grant, upkeep, replacements, real rates and project life | Investment, annual cash flows, NPV and payback |
| [Simulation Results](docs/USER_GUIDE.md#household-energy-balance) | One active design and a coverage policy | Energy balance, storage inventory, bill and investment reports |
| [Sensitivity Analysis](docs/USER_GUIDE.md#sensitivity-analysis) | One parameter, range and reference design | Response curve and changes from the reference |
| [Optimisation](docs/USER_GUIDE.md#pv-and-battery-sizing) | Capacity grid or equipment offers, limits and objective | Verified discrete winner, heatmap in range mode, exclusions and alternatives |
| [Saved Scenarios](docs/USER_GUIDE.md#saved-scenarios) | Named inputs, notes or JSON backup | Local comparison library and repeatable scenario restore |

## How sizing works

SolarLab simulates the **whole chronology** for every entered equipment combination. With 20 PV sizes and 15 battery sizes it evaluates **321 options** including 20 PV-only systems and grid supply. Range mode allows 10,000 installed designs plus grid-only. Quote mode allows 64 installed designs plus grid-only.

The controller serves the house first, charges storage from surplus, then exports up to the site limit. The engine prices the resulting flows. Pyomo and HiGHS select a feasible design and an exhaustive ranking checks the objective independently.

| Decision | Select this objective |
| --- | --- |
| Which system has the highest lifetime value at my tariff? | Highest NPV |
| Which system wins if export payments disappear but charges remain? | Highest NPV without export income |
| How much upfront investment can I save if I give up some NPV? | Lowest investment near best NPV |

Check the final PV step if the largest array wins. A high export price can make that step profitable. [Read the eight controlled comparisons](docs/optimisation-research.md) or [follow the complete mathematical model](docs/METHODS.md).

**Scope.** Sizing optimises the equipment choices you supply under the existing self-consumption controller. It does not schedule tariff arbitrage, search continuous capacities, model battery ageing or predict future weather and prices. Review roof constraints, inverter compatibility, actual quotes and connection limits separately.

## Outputs and reproducibility

| Download | Contents |
| --- | --- |
| Solar, balance, bills and cash-flow CSVs | Individual tables for further analysis |
| Simulation CSV and PDF | Assumptions, energy, available economics and charts. Filter CSV rows by `record_type` before summing. |
| Sensitivity CSV | Each parameter level and the reference case with coverage and units |
| Sizing CSV and PDF | Candidate designs, constraints, costs, tariff NPV, export dependence and selected hardware |
| Scenario JSON | Inputs, archived weather, settings, versions and notes for offline replay |

**Save before refreshing or signing out.** Sidebar navigation retains active inputs in the current tab. Explicit saves use that browser's IndexedDB. The Mac and phone have separate libraries. Transfer private scenario JSON between devices and keep reports outside Git. [Data handling and account recovery](docs/AUTHENTICATION.md)

## Documentation

- [Installation and configuration](docs/INSTALL.md) · [Private networking](docs/TAILSCALE_SETUP.md) · [Security checks](docs/SECURITY.md)
- [User guide and CSV formats](docs/USER_GUIDE.md) · [Model equations](docs/METHODS.md) · [Optimisation research](docs/optimisation-research.md)
- [30-page illustrated methods guide](output/pdf/SolarLab_User_and_Methods_Guide.pdf) · Use the current installation guide for startup and security.
- [Code architecture and tests](docs/ARCHITECTURE.md) · [Development conventions](AGENTS.md) · [Pinned Python dependencies](requirements.txt)

## Verify a checkout

```bash
conda activate residential_solar_platform
python -m pytest -v
python -m pip check
```

Tests use temporary administrator databases and offline numerical fixtures. No live Serve changes or private household datasets are needed.
