# SolarLab · Residential Solar PV and Battery Storage

A Python and Plotly Dash workspace for residential techno-economic modelling.

**Phase 7 adds PV and storage sizing with Pyomo and HiGHS, plus a local scenario
library.** The optimiser searches capacity ranges or compares equipment quotes
under the existing self-consumption controller. Scenarios can be exported and restored offline.

The [SolarLab user and methods guide](output/pdf/SolarLab_User_and_Methods_Guide.pdf)
covers all ten pages, input units, calculations and worked examples. For a first
run, start on page 3. To check how many designs the optimiser evaluates and
verify the winning NPV, see pages 17 to 24. Page 30 explains export exposure.
The [sizing research note](docs/optimisation-research.md) compares methods,
explains upper-limit solutions and reports eight controlled searches.

## Launch on macOS

Use your existing Conda environment. Install the pinned requirements if
upgrading, then create your own administrator once at the hidden Terminal
prompts. Skip account creation on later launches.

```bash
cd ~/Documents/residential-energy-platform
conda activate residential_solar_platform
python -m pip install -r requirements.txt  # on upgrade
python scripts/create_user.py            # once only
python app.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050) in your browser. The Python
process serves the app locally. Leave Terminal running while you use it.
Press **Control-C** in that Terminal to stop the server. After editing Python
files, stop and restart the server, then refresh the page. Debug mode is off.

For private access from a phone or iPad, use [Tailscale Serve](docs/TAILSCALE_SETUP.md).
Start with `python app.py --tailscale` instead of the local-only launch.
Both modes use Waitress on **127.0.0.1:8050 only**. Use the exact loopback
address on the Mac and the private HTTPS name on other approved devices.
Leave Funnel disabled. Review [authentication and password recovery](docs/AUTHENTICATION.md)
and the [security checks and limitations](docs/SECURITY.md). A separate
browser origin has a separate scenario library. Use a private JSON backup
to transfer saved projects. These instructions supersede launch and access
guidance in the earlier modelling PDF.

### Environment and dependencies

The existing Conda environment has Python 3.12.16 and the packages in
`requirements.txt`. They only need to be installed again if the environment
changes. With the environment activated, verify the interpreter before installing.

```bash
python -c "import sys; print(sys.executable)"
python -m pip install -r requirements.txt
python -m pip check
```

The executable should end in `envs/residential_solar_platform/bin/python`.
Using `python -m pip` installs into the same interpreter that runs the app.
The requirements file pins the direct dependencies tested on an Apple
silicon Mac. It does not lock every transitive package.

## Import household demand

Open [Household Demand](http://127.0.0.1:8050/household-demand). Download
**CSV template** for an empty energy file or prepare your own. Use UTF-8,
comma separators and exactly two columns in the order shown.

| Header | Meaning of each reading |
| --- | --- |
| `timestamp,demand_kwh` | Electricity consumed over the interval in kWh |
| `timestamp,demand_kw` | Mean power during the interval in kW |

Use household consumption, excluding any export. Cumulative meter registers,
instantaneous power samples and signed net flows need preparation before upload.
The app cannot infer the physical meaning of a mislabeled column.

1. Supply 2–110,000 rows and at most 8 MiB. Values must be finite and
   non-negative, with a decimal point when needed. Timestamps mark the
   **start** of each interval. The final reading covers one full interval.
2. Enter times such as `2024-02-29 12:30` or `2024-02-29T12:30:00Z`.
   Use whole minutes and a consistent format with or without offsets.
   For offset-free times, select UTC (default) or Europe/London. For UK clock
   changes, use explicit offsets throughout, e.g. `2024-10-27T01:00+01:00`
   followed an hour later by `2024-10-27T01:00+00:00`. These are distinct instants.
3. Set **Expected interval** if the meter resolution is known. Automatic mode
   infers the first gap and checks all subsequent gaps against it. A consistently
   missing alternate reading can look like a longer interval in automatic mode.
   Supply regular readings at intervals of 1 to 60 whole minutes.
4. Drop the CSV or click **Choose CSV**. Changing either setting revalidates
   the file. Invalid files replace previous charts with a correction message.
   Fix the source file and upload again. The app never silently sorts, fills
   gaps or removes records.
5. Check the validated row count, UTC coverage and units. Hover for interval
   demand and its share of energy. Drag to zoom, adjust the slider, or
   double-click to restore the view. Zoom affects only the selected chart.
   The file summary and load profile always use the entire upload.
6. Under **Seasonal profiles**, switch between **All months**, **Summer**
   (June–August) and **Winter** (December–February). **Edit months** lets
   you select any non-overlapping sets, including months across New Year.
   Unassigned months remain in **All months**. Your choices apply immediately
   and reset on a full browser refresh.

The browser sends the file to the local Dash server for in-memory processing.
The app does not save uploads to disk or Git. **Clear file** removes the
active demand input. Sidebar navigation preserves the file and charts in the current tab.

### Calculation conventions

For a step of `m` minutes, `E_i = P_i × m / 60` in kWh. Every interval is
half-open, including its start and excluding its end. Mean power is total
energy divided by covered hours. Peak power is the highest interval mean.
The normalised shape is `w_i = E_i / sum(E)`. Its weights sum to one and
`w_i × sum(E)` reconstructs the original interval energy. All-zero files
have valid absolute quantities and undefined energy shares.

### Reading the seasonal charts

The filter pools the selected UTC calendar months across every year in the
file. Intervals crossing an hour, midnight or a month boundary are split by
elapsed minutes before filtering, assuming constant power within each interval.
Only observed periods contribute. No annual extrapolation is performed.

| Chart | Calculation for the selected months |
| --- | --- |
| Average demand by hour (kW) | Energy in each UTC hour of day divided by the total time observed in that hour. A 15-minute fragment contributes 0.25 hours to the denominator. |
| Energy by hour (%) | Energy in each UTC hour of day divided by total selected energy, multiplied by 100. Shares sum to 100% unless total consumption is zero, when they are undefined. |

The summary reports the selected energy and count of observed dates, including
partial dates. A month with no observations contributes no days. The page keeps
hourly totals in memory so changing months does not reparse the CSV.

The engine also works from a notebook in the project root. For a local,
half-hourly file with offset-free UK timestamps, use the following.

```python
from pathlib import Path
from engine.demand import ImportSettings
from services.demand import parse_csv

settings = ImportSettings(naive_zone="Europe/London", expected_minutes=30)
profile = parse_csv(Path("data/household.csv").read_bytes(), settings)
print(profile.total_kwh, profile.peak_kw, profile.daily_kwh)
winter = profile.hourly.for_months([12, 1, 2])
print(winter.mean_by_hour_kw, winter.hour_shares, winter.daily_kwh)
```

## Solar Resource and PV generation

Open [Solar Resource](http://127.0.0.1:8050/solar-resource). The initial
coordinates are a Belfast example. Replace them with the site in decimal
degrees, using negative values for south and west. Choose one source.

- **ERA5** loads a completed calendar year from the
  [Open-Meteo historical archive](https://open-meteo.com/en/docs/historical-weather-api)
  ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Click **Load
  weather** to send the coordinates and year. The page reports the returned
  grid coordinates separately. This is gridded reanalysis. The adapter shifts
  preceding-hour radiation back one hour and averages adjacent instantaneous
  temperature and wind readings. It requests the following midnight for the
  final interval. Expect 8,760 hours or 8,784 in a leap year.
- **PVGIS TMY** is temporarily unavailable during maintenance. **Retry PVGIS**
  sends the coordinates to the [EC PVGIS 5.3 typical year service](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/pvgis-5-tools/pvgis-typical-meteorological-year-tmy-generator_en).
  The adapter checks the selected months and places all 8,760 nominal hours on
  a 2001 calendar. It uses the supplied irradiance time offset for solar
  position. The source years appear in the status line. A TMY represents
  typical conditions across several years. Keep it distinct from actual
  weather for the year of a household meter trace.
- **Upload CSV** works offline. Download **Weather CSV template**, populate
  the file, choose it and click **Validate weather**. Coordinates stay on the
  local server and browser. No provider request occurs.

The weather CSV is UTF-8, up to 8 MiB and 2–110,000 time-ordered records.
Use this exact header and interval means.

```csv
timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms
```

| Column | Definition |
| --- | --- |
| `timestamp` | UTC interval start from 1900–2100, e.g. `2024-06-01T12:30Z`. Without an offset, UTC is assumed. |
| `ghi_wm2`, `dni_wm2`, `dhi_wm2` | Global horizontal, direct normal and diffuse horizontal irradiance in W/m², each 0–2,000. DHI may exceed GHI by at most 1 W/m² for rounding. |
| `temp_air_c` | Ambient air temperature in °C, −100 to 70. |
| `wind_ms` | Wind speed in m/s, 0–150. Prefer measurements at array height. |

Use uniform whole-minute steps that divide 60 and align with the UTC hour,
such as 5, 15, 30 or 60 minutes. The first gap determines the step. Gaps,
duplicates and missing fields fail validation. Check that the weather matches
the site and time convention. Range checks cannot detect every instrument
error, mislabeled unit or consistent time shift.

### PV calculations

Edit the system fields and press Enter or leave the field. Dash sends the
validated weather stored in page memory back to the local Python callback.
The service revalidates it and reruns the engine without fetching weather.
Changing the location, source, year or file clears the previous weather.
Navigation preserves loaded weather. **Clear weather** removes it and the associated PV output. **Download intervals** exports
the weather, roof irradiance, estimated cell temperature, net DC, AC power,
AC energy and clipped energy. Record the source, coordinates and settings
separately for reproducibility.

1. For one fixed plane, set tilt from horizontal (0–90°) and azimuth clockwise
   from north (0° inclusive to 360° exclusive). The default 180° faces south.
   Solar position is evaluated at the midpoint for ERA5 and CSV. The
   [pvlib transposition model](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.get_total_irradiance.html)
   combines projected direct radiation, isotropic sky diffuse and ground
   reflection with albedo 0.20. Direct radiation below the horizon is excluded.
   A horizontal plane uses GHI directly. Zero GHI gives zero output.
2. The [Faiman temperature model](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.temperature.faiman.html)
   estimates cell temperature as `T_air + POA / (25 + 6.84 × wind)` in °C.
   Provider wind at 10 m is a proxy for array-height wind. Roof ventilation
   can differ from the assumptions behind these coefficients.
3. [PVWatts DC](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_dc.html)
   gives `kWp × POA / 1000 × (1 + gamma × (T_cell − 25))` in kW.
   Enter gamma in %/°C (−1 to 0), divided by 100 internally. Floor power
   at zero. Apply other DC losses once (0% to below 100%).
4. Multiply net DC by constant inverter efficiency (above 0% to 100%), then
   cap at the inverter's AC rating. Both ratings must exceed zero and be at
   most 1,000 in their respective units. Clipping is the excess after conversion.
   Multiply kW by interval hours to obtain kWh. The model omits local shading,
   degradation and detailed inverter behaviour. Coarse weather intervals can
   smooth peaks and underestimate clipping.
5. The summary covers the full loaded period. Specific yield divides total
   AC kWh by installed kWp. Monthly bars sum observed AC energy. The hourly
   profile averages AC kW over observed readings at each UTC hour. Missing
   hours stay blank and partial files are never extrapolated. Zooming changes
   the plot view only.

For a notebook run using your own file, use the same engine and conventions.

```python
from pathlib import Path
from engine.solar import PVSystem, Site, generate
from services.solar import parse_csv

site = Site(latitude=54.6, longitude=-5.93)
weather = parse_csv(Path("data/weather.csv").read_bytes(), site)
pv = PVSystem(capacity_kwp=4, inverter_kw=3.68, tilt_deg=35, azimuth_deg=180,
              losses_pct=10, efficiency_pct=96, gamma_pct_c=-0.4)
generation = generate(weather, pv)
print(generation.monthly_kwh, generation.yield_kwh_kwp)
```

## Phase 4 · Household energy balance

1. In **Household Demand**, load a complete household consumption profile.
   Seasonal display filters have no effect on the simulation.
2. In **Solar Resource**, load historical ERA5 or CSV weather for the same
   dates and set the array and inverter parameters. PVGIS typical years are
   excluded because their nominal dates do not identify observed weather
   for the meter year.
3. Open [Simulation Results](http://127.0.0.1:8050/simulation-results)
   for PV alone. The input links show the active sources, UTC coverage
   and optional settings. Choose **Run analysis** to calculate results.
4. Optionally open [Battery Storage](http://127.0.0.1:8050/battery-storage),
   enable the battery, enter its settings and return to Simulation Results.
   A comparison table shows the same demand and PV inputs with and without
   storage. Press Enter or leave a field to apply edits. If enabled settings
   are invalid, the results page blocks the run.
5. **Download balance CSV** exports the aligned interval starts, durations,
   AC demand and PV, direct use, baseline and simulated grid flows, charge,
   discharge, losses, opening and closing stored energy, and the contribution
   from opening stock. Energy fields are in kWh. Use the minutes column when
   converting to power. The plots show mean power and boundary state of charge.

### What stays in memory

Use Dash links within the same tab. The application shell owns five memory
stores outside the page container. Successful imports publish validated kWh
vectors, a UTC start, interval length and a source description. The battery, tariff and investment pages publish their current settings. The demand and solar panels remain mounted outside the page container.
Dash Pages changes the heading and CSS shows the corresponding panel. Uploads,
month filters, weather, PV settings and charts survive navigation without
another weather request. **Clear file** and **Clear weather** act independently. Replacing an input
with invalid data also clears it. A full refresh or closing the tab clears
the active simulation. Saved scenarios are shared across tabs at the same
browser origin. No server-side user cache or scenario file is created.

### Time alignment

The default horizon is the complete demand period. PV outside that period is
excluded. If PV only partially covers demand, **Allow partial demand coverage**
explicitly restricts the horizon to the intersection. The end is exclusive.
Disjoint periods are rejected. Every change of either source starts a new
interval. At each split, allocate energy in proportion to elapsed minutes,
assuming uniform power within each original reading. This conserves energy
over the shared period and preserves fine meter changes. It cannot recover
sub-hourly weather fluctuations from hourly data.

### Dispatch and accounting

The default is PV alone. The editable battery example has 5 kWh nominal
capacity, 10–100% operating limits, 10% initial charge, 2.5 kW AC limits
in both directions and 95% efficiency in each direction. This gives 4.5 kWh
usable storage and 90.25% round-trip efficiency. Neither a full starting
battery nor a cyclic terminal condition is assumed. The initial setting
applies at the first simulated instant, even for a partial period.

For each interval of duration `h` hours, direct supply is the smaller of
demand and AC PV. The greedy controller charges from surplus PV only and
discharges to the house only. Let `S` be stored kWh and `ηc`, `ηd` the
one-way efficiencies expressed as fractions.

```text
charge    = min(surplus, charge_limit_kW × h, (Smax − S) / ηc)
discharge = min(deficit, discharge_limit_kW × h, (S − Smin) × ηd)
S_next    = S + charge × ηc − discharge / ηd
export    = min(surplus − charge, site_limit_kW × h)  # blank means unlimited
curtailed = surplus − charge − export
import    = deficit − discharge
loss      = charge × (1 − ηc) + discharge × (1 / ηd − 1)
```

All flows are non-negative. Each interval must satisfy
`PV + import + S = demand + export + curtailed + loss + S_next`. No grid charging,
battery export, battery degradation, standby consumption or tariff
optimisation are included. Ending inventory remains in storage. Account for
inventory changes when comparing short periods.

- **Self-consumption** divides direct PV plus battery charging by PV generation.
  This includes storage losses and PV retained at the end.
- **Self-sufficiency** divides direct PV plus discharge attributable to this
  period's PV by demand. Usable opening inventory is withdrawn first. Its
  delivered energy appears separately and is excluded from the numerator.
- A zero denominator is shown as undefined. Calculations use unrounded values.

For example, 4 kWh of surplus at 80% charging efficiency stores 3.2 kWh.
At 75% discharge efficiency it can subsequently deliver 2.4 kWh to the house,
assuming sufficient power and capacity. The two conversions lose 1.6 kWh.

## Phase 5 · Tariffs and investment

**Platform guide** opens at the current page. Expand any of the ten topics for
required inputs, time conventions and limitations. **Run analysis** evaluates
one configuration. **Run optimisation** compares equipment combinations
using the same physical and financial calculations.

### Workflow

1. Load demand and solar data in the same tab. Configure storage if required.
2. In [Electricity Tariffs](http://127.0.0.1:8050/electricity-tariffs) enable
   bills. Supply a standard import price, export credit and standing charge.
   Use **pence** for GBP and **cents** for EUR or USD. For instance 24.5 means
   £0.245/kWh in GBP. The app performs no foreign exchange or tax calculation.
   Enter the prices applicable to the site, inclusive of any taxes. Negative
   unit rates are supported. A negative export credit is a charge.
3. Choose the local clock. Optionally enter inclusive contract dates in
   `YYYY-MM-DD`. Use flat prices or up to three non-overlapping bands for
   every day, weekdays or weekends. For each override enter both unit prices,
   an inclusive start and an exclusive end in local `HH:MM`. Midnight is
   `00:00`. A band crossing midnight follows its starting day. The preview
   shows the ordinary weekly schedule. Check overlaps and clock settings.
4. In [Costs and Finance](http://127.0.0.1:8050/costs-and-finance), optionally
   enable investment analysis. Enter total equipment and installation quotes
   in **major currency units** at the chosen price year. Include grants,
   maintenance and replacement costs. Zero means the item costs nothing.
   Review the editable assumptions, particularly the battery quote if enabled.
   The price year is a label for a common purchasing-power basis. Changing
   currency or price year never converts values.
5. Select **Run analysis** on either financial page or on Simulation Results.
   The results page opens in review mode when accessed through the sidebar.
   Changing partial coverage clears the previous output. Run again to apply
   the change. Disable investment to analyse bills alone, or disable both
   financial sections to run only the energy balance.

### Billing method

The [Ofgem description of rates and standing charges](https://www.ofgem.gov.uk/your-energy-supply/your-energy-bill/energy-price-cap-unit-rates-and-standing-charges)
illustrates the distinction between daily charges and energy unit rates.
SolarLab uses the contract values supplied by the user. It does not retrieve
market prices. One tariff must cover the simulated dates and is shared across
all comparisons. Grid-only purchases all demand. PV alone uses the balance
before storage. The selected system includes the battery when enabled.

For every aligned UTC interval, the model integrates local prices by elapsed
minute, assuming uniform import and export power within that interval. UTC
hour boundaries divide clock changes. The repeated UK autumn hour is billed
twice and the missing spring hour contributes no energy. A full local day
incurs one standing charge even on a 23- or 25-hour day. Partial days use the
elapsed fraction of that civil day. This proration is a modelling choice.
Supplier-specific rounding, net metering, tiered charges and demand charges
are outside this model.

`net bill = import cost + standing cost − export credit`

`bill saving = grid-only bill − selected system bill`

**Download bills CSV** includes UTC starts, minutes, kWh, effective unit rates
in major currency/kWh, standing cost, bill components, totals and savings.
The currency appears in the filename. Prices and results are rounded only
for display. Displayed components may differ from the total by a penny.

### Investment method

Returns require exactly one continuous local year from midnight to the next
anniversary. Incomplete or longer periods still produce period bills. Each
project year repeats that year's chronology, including the original tariff
bands and number of days. Contract validity is checked for the reference
period. The projection assumes continuation of its pricing structure.

The model scales AC PV by `(1 − annual decline)^(year − 1)` and runs the same
storage controller carrying forward ending inventory. Real export price growth
follows import growth unless entered separately in Costs and Finance. Zero
holds export rates flat in real terms. Identical standing charges
cancel. The controller continues to prioritise self-consumption regardless
of price. It does not optimise arbitrage or model changing battery capacity.

Year zero records the negative investment net of grant. Later year-end cash
flows are bill savings minus annual maintenance and replacements. Replacement
costs apply at multiples of the cycle length strictly before the horizon.
The battery's purchase, maintenance and replacement costs are excluded with
storage off. Cash flows are in constant price-year units, with no general
inflation adjustment, borrowing, taxes on income, salvage or terminal energy
credit. Investment analysis compares the selected system to grid-only supply.

The [NPV convention](https://numpy.org/numpy-financial/latest/_api_stubs/numpy_financial.npv.html)
places the initial cash flow at time zero. For real discount rate `r`,
`NPV = sum(net_cash[t] / (1 + r)^t)` for years 0 through the chosen horizon.
Simple and discounted payback report the first year-end from which cumulative
cash or present value remains non-negative through the horizon. A late
replacement can therefore delay payback. The cash flow grid and its CSV
include the annual components and both cumulative balances. In the CSV,
`cumulative_pv` means cumulative present value.

A reference test uses £110 initial investment, £110 annual bill savings and
£10 annual maintenance for two years. At 10% real discount the expected NPV
is `−110 + 100/1.1 + 100/1.1²`, approximately £63.55. Both paybacks occur
in year two. Other tests cover signed rates, midnight bands, clock changes,
leap years, replacement timing, opening inventory, invalid inputs and CSVs.

## Phase 6 · Sensitivity analysis

Open [Sensitivity Analysis](http://127.0.0.1:8050/sensitivity-analysis) with
demand and historical weather loaded in this tab. Enable any optional inputs
on the battery, tariff and cost pages first. There is no need to run a separate
simulation first. Choose the same coverage policy on both pages to compare them.

1. Choose one of 22 parameters and enter a minimum and maximum in the
   displayed unit. Suggested bounds start around the current setting.
   For **Demand scale**, 100% preserves every original reading.
2. Choose 2–21 points. **Run sensitivity** evaluates evenly spaced inputs
   including the endpoints, plus the exact current configuration once if
   needed. For example, 80–120% with five points gives 80, 90, 100, 110
   and 120%. A range of 50–80% also includes 100% as a separate reference.
3. Select a response metric. The chart and sortable table use the same
   computed cases. Changes are test minus current, in percentage points for
   ratios. Missing denominators produce gaps or dashes. **Download study CSV**
   includes all metrics, reference flags, input unit, UTC coverage with
   exclusive end, currency, price year and project duration when applicable.

The engine reruns dispatch over the same period for every case. PV sweeps
recompute AC generation from the loaded weather and retain inverter clipping.
Equipment quotes and other power limits stay fixed during capacity sweeps.
Battery charge limits expressed as percentages still refer to nominal capacity.
Standard rate sweeps preserve time-of-use overrides. Bills cover the actual
period. Cost sweeps and NPV require tariffs, investment settings and one
complete local year. A change in an installed quote affects year-zero cost,
leaving maintenance and replacement assumptions unchanged.

This is a deterministic comparison. It does not estimate probabilities, vary
multiple assumptions jointly or recommend a system size. Runs leave the
original inputs unchanged. Changing study inputs invalidates old results,
including a run still in progress. Download before refreshing or closing the tab.

## Phase 7 · PV and battery sizing

Open [Optimisation](http://127.0.0.1:8050/optimisation). Supply positive total
demand spanning one full local year starting at midnight. Load historical
weather covering all of it. Enable tariffs and investment analysis and enter
a valid current configuration. Enable storage to include batteries.

### Search capacity ranges

The default **Capacity ranges** mode generates sizes automatically. Enter the
minimum installed size, maximum and positive step for PV in kWp and for
enabled storage in nominal kWh. The step starts at the minimum. The upper
endpoint is always included even if it needs a shorter final step. A zero
minimum starts the installed choices at the first positive step. Grid-only
supply and PV alone are always eligible subject to your constraints.
A battery with no PV would start at reserve and never charge under this policy.

Enter the cost per kWp including the inverter, cost per battery kWh and
optional fixed equipment costs in the tariff currency. For each technology
the purchase cost is fixed cost plus size times unit cost. Supply zero
explicitly if a purchase is entirely fixed-price. These prices replace the
current purchase quotes during the search. Enter installation separately
on Costs and Finance. Verify that the same grant applies to all designs.
The inverter AC rating, storage power limits, efficiencies, reserve and
orientation stay fixed. Use **Equipment quotes** for different hardware
ratings or nonlinear prices.

For example, PV from 0.5 to 10 kWp in 0.5 kWp steps and storage from 1 to
15 kWh in 1 kWh steps give 300 paired systems, 20 PV-only systems and one
grid-only baseline. Check the planned count, then select **Run optimisation**.
The heatmap includes every installed design. Crosses mark exclusions and a
star marks an installed winner. Inspect the table for grid-only supply.
Consider smaller steps or a wider range if the winner reaches a limit.
The comparison CSV includes the limits, steps, rates and fixed costs.

For a given PV size the engine processes packs in memory-bounded groups.
It represents each interval as a translation of stored energy followed by
clipping to the pack limits. Composing consecutive pairs recursively and
recovering intermediate states preserves every chronological step. Repeated
years reuse flows only for unchanged generation and identical opening stock.
A winning range-based battery design is simulated again using the ordinary
single-system controller to cross-check NPV, bill, savings, imports, exports
and self-sufficiency.

### Enter equipment offers

Select **Equipment quotes** to use vendor prices directly.

Each row is one offer. Prices are total equipment costs in major currency
units in the selected price year. Use decimal points and no thousands separators.
The following rows illustrate the syntax only. Replace them with compatible quotes.

| List | Example row | Interpretation |
| --- | --- | --- |
| PV and inverter | `4, 5000, 3.6` | 4 kWp with 3.6 kW inverter for 5,000 |
| Battery | `5, 2500, 2, 3` | 5 kWh with 2 kW charge and 3 kW discharge for 2,500 |

Omit the power fields to inherit current limits. A blank list uses the
corresponding current configuration. Enter a zero price explicitly for
equipment with no purchase cost. A nonempty list replaces the corresponding
current offer. Include the current offer as a row if you want it in the search.
Keep installation separate. Check roof area, inverter compatibility and the
eligibility of every offer for the same grant. Common maintenance, replacement
quotes, installation and grant stay fixed for installed systems. Storage costs
apply only with storage. A grant exceeding any PV-only quote plus installation
invalidates the search. Enter compatible offers or revise the grant.

### Model and verification

For P arrays and B batteries the search runs P × (B + 1) equipment combinations
(up to 10,000 in range mode or 64 in quote mode), plus a grid-only
option with zero investment and zero NPV. All
combinations use the full interval chronology. The limit keeps a local
synchronous run bounded. Large catalogues and long horizons can take minutes.

1. Recompute PV generation per array and inverter. Align demand and weather
   and calculate the common tariff schedule. Each design uses its own surplus,
   clipping, charge and discharge limits, reserve and conversion losses.
2. Run the Phase 4 controller and Phase 5 projection. Batteries start at minimum
   charge, with no usable opening inventory. Inventory carries between years.
   Year-one self-sufficiency uses delivered energy. There is no grid charging,
   tariff arbitrage, battery fade, continuous interpolation or perfect foresight.
3. On Solar Resource set the site AC export limit in kW. Leave blank for
   unrestricted exports or enter zero for no export. Available PV is measured
   before curtailment. A positive minimum self-consumption requires a specified
   percentage of available PV to serve loads directly or charge storage in
   year one. Curtailed energy never counts. Grid-only fails a positive minimum.
4. For each design i, compute NPV Vᵢ, net investment Cᵢ and first-year
   self-sufficiency Sᵢ. A binary decision xᵢ selects the complete design.
   [Pyomo's HiGHS interface](https://pyomo.readthedocs.io/en/stable/api/pyomo.contrib.appsi.solvers.highs.Highs.html)
   passes this mixed-integer linear model to [HiGHS](https://highs.dev/).

```text
maximise  Σ Vᵢ xᵢ                        default objective
subject to Σ xᵢ = 1                       xᵢ ∈ {0,1}
           Σ Cᵢ xᵢ ≤ budget              if supplied
           Σ Sᵢ xᵢ ≥ minimum share (%)   default 0
```

Choose the objective in **Optimisation → Selection criteria**.

- **Highest NPV** uses your signed tariff. Profitable exports can favour the
  largest feasible PV size. Compare the last PV increment at fixed storage.
- **Highest NPV without export income** maximises Vᵢ minus positive discounted
  export receipts. Physical flows and export charges remain. Removing positive
  minutes before averaging preserves charges even in mixed-price intervals.
- **Lowest investment near best NPV** minimises Cᵢ among feasible designs within
  your absolute NPV allowance of the best feasible tariff NPV. Zero permits
  tied designs. Equal investments favour greater tariff NPV, then input order.

Designs failing the minimum on-site share or the applicable NPV floor are
fixed out of the selection. Both benchmark columns use your budget and energy
targets before the floor. Simulation always uses the active tariff. Export
income is included in bill savings and shown separately for audit.

The solver uses one thread, seed zero and zero absolute and relative MIP gap
targets. A recommendation requires optimal termination and agreement with a
separate direct comparison across every feasible design. NPV ties within
1e-7 currency units favour lower investment, then input order. The check
validates the selection given the modelled outcomes. Uncertainty in weather,
demand and prices remains. The optimum applies only to the evaluated sizes,
assumptions and dispatch policy.

The result includes the objective margin or upfront saving, the full
comparison and a CSV. Grid-only supply can win. A binding energy
target can require negative NPV. **Apply selected system** updates equipment
and purchase prices in the active forms, starts storage at reserve, and makes
inherited power limits explicit in your lists. Re-enable storage before
repeating a search with battery quotes after applying PV alone.
Export comparisons before editing. Applying a system invalidates the old run.

An independent benchmark has 4,380 two-hour blocks per year. Both hours use
1 kWh and the first produces 1 kWh per kWp. With lossless storage, a one-year
horizon, 0.30 import price, no export credit and no discount, a 2 kWp array
and 1 kWh battery meet all load. A combined price of 1,900 gives
NPV = 8,760 × 0.30 − 1,900 = 728. With a budget of 1,500 the test catalogue
instead selects 1 kWp alone for 1,000 and NPV 314.

### Checking search coverage and exporting reports

The live preview counts equipment combinations before solving. With three
array offers and two storage offers, the optimiser evaluates six pairs,
three PV-only systems and one grid-only alternative. In quote mode, blank
lists yield only two options without storage or three with storage. The controller steps
through the supplied chronology. HiGHS selects among the resulting designs.
The result reports aligned interval count, total demand, feasible options and
exclusions. No unlisted capacity or alternative operating schedule is searched.

- **Simulation Results** offers Download simulation CSV and Download simulation
  PDF after a successful analysis. The CSV has one header. Filter `record_type`
  to `assumption` or `summary` for key/value pairs, `interval` for timestamped
  energy and optional billing columns, or `cash_flow` for annual results.
  Interval timestamps denote UTC starts. The individual balance, bills and
  cash flow downloads remain available. The PDF includes calendar-month
  energy or consecutive blocks for shorter or longer records, period totals,
  settings and available cash flows. Investment results require a full local year.
- **Optimisation** offers Download comparison CSV and Download optimisation
  PDF. The CSV has one row per design, including the grid reference and any
  excluded options. Common inputs describe the search. A battery setting
  only applies to rows with storage, and installation and grant apply only to
  installed systems. Quote prices and power limits are specific to each row.
  The PDF includes search scope, selected hardware, NPV, constraint outcomes,
  a comparison plot and all candidate rows. Download before applying a design.
- PDF and CSV generation runs in memory. The simulation export replays the
  captured inputs of the displayed run. The sizing export uses the validated
  completed solution. Financial figures are in the tariff currency. Input
  rates use hundredths of a currency unit, and calculated charges are in
  major units. Keep exports private because they include location and energy use.

### Saved Scenarios

[Saved Scenarios](http://127.0.0.1:8050/saved-scenarios) stores explicit,
uniquely named snapshots in [IndexedDB](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API).
This browser database accepts large profiles without exposing a shared
server-side library to other people on the network. Browser profile, protocol,
hostname and port determine which library is visible. Use the same address
each time. A phone has a separate library.

- Save an active system with demand and matching historical weather.
  Version 3 saves the objective, allowance, on-site target, export limit and
  price growth. Version 1 quotes and version 2 ranges load with the original
  highest NPV objective, unlimited export and linked price growth. Each snapshot includes
  the original CSV inputs or archived ERA5 series, site, seasons,
  PV, enabled models, quote lists, constraints, creation time, Git description
  and numerical package versions. A separate index holds the calculated summary.
  Sensitivity runs and detailed result tables are transient. Export them separately.
- Loading replaces active inputs. Recreate the charts and repeat analysis
  with the installed model. Import validates and recalculates a JSON backup
  before saving it under its original name. Existing names cannot be overwritten.
  Save variants under new names. Compare equivalent periods and financial bases.
- Save on trusted devices only. Browser storage and portable JSON are unencrypted
  and contain household readings, location and prices. Browser storage may be
  cleared or unavailable. Keep a private JSON backup (up to 32 MiB) and use
  **Import scenario JSON** to move a project. Delete requires confirmation.
  The Dash server processes these data in memory. No new weather request is
  required on restore.

## How a page opens

1. Running `app.py` creates a Dash application. Its underlying Flask server
   responds to browser requests. With `use_pages=True`, Dash discovers the
   modules under `pages/` and builds a page registry.
2. A **layout** is a tree of Python component objects. For example, `html.H1`
   becomes a heading. Dash sends the tree as JSON and the browser renders it.
   The sidebar sits outside `dash.page_container`, so it stays on screen as
   the content changes. All input, study and library pages register an
   `input_panel` mounted once beside the page container. The route heading
   selects the visible panel through CSS. This preserves uploads, form values
   and charts while navigating, without saving files to disk.
3. Select **Household Demand**. Its Bootstrap `NavLink` changes the address
   to `/household-demand`. Dash Pages finds the matching layout in the registry
   and updates the page container. The same address works on a fresh browser load.
4. A **callback** connects an input property to one or more output properties.
   In `callbacks/navigation.py`, `page_name` receives the new URL path and
   returns the text for the header. The small-screen menu also uses a callback.
   The guide opens with a browser-side callback so the native dialog can manage
   keyboard focus and Escape.
5. The upload component exposes the file contents and name as Dash properties.
   The `analyse` callback sends these and the selected settings to `load_upload`.
   The service decodes the file, parses rows and constructs a validated profile.
   The callback then returns either a user-facing error or interactive Plotly
   figures. The engine has no dependency on the web server or browser.

## File guide

| Path | Responsibility |
| --- | --- |
| `app.py` | Creates Dash, assembles the persistent shell, registers callbacks and starts the local server. |
| `config.py` | Stores the app name and fixed loopback address and port. |
| `ui.py` | Builds shared icons, sidebar, guide, Overview cards and read-only module layouts. Its `register_page` helper delegates to Dash Pages. |
| `platform_guide.py` | Provides the ten in-app guide topics keyed by route. |
| `economy_ui.py` | Builds reusable input controls and navigation for the two financial pages. |
| `auth/` | Flask login, administrator storage, permissions, request guards and login assets. |
| `scripts/` | Local account creation, recovery and guarded Serve management. |
| `tests/test_security.py` | Authentication, access, session, isolation and deployment checks. |
| `engine/tariffs.py` | Validates weekly price bands and computes local-time bills and credits. |
| `engine/finance.py` | Projects annual cash flows, inventory carry-over, NPV and payback. |
| `services/economics.py` | Validates browser settings and combines the physical and financial models. |
| `callbacks/economics.py` | Renders the forms, tariff preview, bills, cash flow chart, grid and CSVs. |
| `assets/economics.css` | Styles the pricing controls, analysis buttons, financial tables and guide. |
| `tests/test_economics.py` | Checks time-of-use pricing, calendar boundaries and numerical investment cases. |
| `engine/sensitivity.py` | Validates ranges, builds isolated cases and compares responses against the reference. |
| `services/sensitivity.py` | Checks the current profiles, weather, system and optional settings for a study. |
| `callbacks/sensitivity.py` | Suggests ranges, runs studies, discards stale results and builds the plot, table and CSV. |
| `assets/sensitivity.css` | Lays out study controls and comparison metrics on large and small screens. |
| `tests/test_sensitivity.py` | Checks reference parity, clipping, battery sizing, pricing, NPV and invalid cases. |
| `engine/context.py` | Captures dates, resolution, coverage and equipment and financial assumptions. |
| `services/reports.py` | Replays the simulation snapshot and builds both CSV exports. |
| `services/pdf_reports.py` | Draws A4 tables and vector charts using ReportLab. |
| `tests/test_reports.py` | Checks CSV totals, PDF pagination, short runs and disabled economics using pypdf. |
| `engine/sizing.py` | Validates capacity ranges, decimal steps, price functions and counts. |
| `engine/range_dispatch.py` | Evaluates storage sizes in parallel across the full chronology. |
| `engine/optimisation.py` | Evaluates discrete designs, builds the Pyomo problem, solves and checks the optimum. |
| `services/optimisation.py` | Parses price lists and validates sizing prerequisites. |
| `callbacks/optimisation.py` | Handles explicit sizing, stale results, chart, CSV and applying a design. |
| `services/scenarios.py` | Validates schema v1, archives source data and replays imported configurations. |
| `callbacks/scenarios.py` | Captures and restores mounted form inputs through Dash callbacks. |
| `assets/scenarios.js` | Handles local IndexedDB transactions, listing and backup download. |
| `assets/optimisation.css` | Styles the sizing and library panels and selects the active form. |
| `tests/test_optimisation.py` | Benchmarks yearly designs, constraints, infeasibility and solver termination. |
| `tests/test_scenarios.py` | Tests portable backups, offline replay, bill parity and malformed imports. |
| `callbacks/__init__.py` | Identifies the Python package for UI event handlers. |
| `callbacks/navigation.py` | Updates the breadcrumb, toggles the narrow-screen drawer and opens the guide. |
| `callbacks/demand.py` | Handles uploads, clear actions, validation feedback, summary metrics and Plotly charts. |
| `engine/__init__.py` | Defines the independent model package. |
| `engine/demand.py` | Defines the Pydantic settings, readings and profile, validates time and computes energy, demand and normalised shares. |
| `services/__init__.py` | Defines the input and orchestration package. |
| `services/demand.py` | Limits file size, decodes uploads, parses CSV and reports invalid rows. |
| `engine/solar.py` | Validates site, weather and system settings. Calculates interval generation, energy and profiles. |
| `services/solar.py` | Reads weather providers and CSV files, applies time conventions and validates callback data. |
| `callbacks/solar.py` | Handles weather loading, PV recalculation, Plotly figures and CSV downloads. |
| `engine/balance.py` | Aligns two interval axes, dispatches optional storage and verifies energy closure. |
| `services/balance.py` | Converts profiles to transient interval inputs and validates each simulation request. |
| `callbacks/balance.py` | Handles battery controls, retained inputs, the comparison table, plots and CSV download. |
| `callbacks/charts.py` | Shares responsive Plotly chart formatting across modules. |
| `assets/balance.css` | Styles battery settings, input summaries, result tables and mobile layouts. |
| `assets/solar.css` | Styles the responsive weather and system form. |
| `assets/demand.css` | Styles the responsive import form, validation messages and plots. |
| `assets/style.css` | Styles the shell, responsive layouts, cards, dialog and focus indicators. |
| `assets/icons.css` | Supplies local line icons that inherit the surrounding text colour. |
| `assets/solar.svg` and `assets/house.svg` | Supply the brand mark and decorative Overview illustration, respectively. |
| `tests/test_pages.py` | Exercises the Dash server and routing callback with Pytest. |
| `tests/test_demand.py` | Checks numerical invariants, schemas, leap day and zero loads. |
| `tests/test_demand_csv.py` | Checks CSV structure, upload limits, units and time zone handling. |
| `tests/test_demand_web.py` | Exercises Dash upload responses, plot values, invalid replacement and clearing. |
| `tests/test_solar.py` | Checks independent numerical cases, clipping, geometry, temperature and input bounds. |
| `tests/test_solar_weather.py` | Checks file validation and offline ERA5 and PVGIS responses. |
| `tests/test_solar_web.py` | Checks callback validation, stale data clearing and export consistency. |
| `tests/test_balance.py` | Checks time alignment, reference flows, losses, state bounds, leap years and conservation. |
| `tests/test_balance_web.py` | Exercises cross-page inputs, invalidation, battery controls and interval downloads. |
| `requirements.txt` | Pins Python package versions. |
| `.gitignore` | Excludes local data, generated output, Python caches and local settings. |
| `data/.gitkeep` | Keeps the empty input directory in Git. Future raw data stays local. |
| `scenarios/.gitkeep` | Reserves space for future scenario definitions. |
| `results/.gitkeep` | Reserves space for future run outputs. |
| `cache/.gitkeep` | Reserves space for disposable intermediate files. |
| `README.md` | Provides launch, learning and verification instructions. |
| `AGENTS.md` | Sets development boundaries, modelling conventions, tests and the proposed roadmap. |

### Pages and routes

Each file below lives in `pages/`. Update `platform_guide.py` when changing
an input or a result. Keep the name `register_page` visible
in each page file because Dash uses it during discovery.

| File | URL path | Page purpose |
| --- | --- | --- |
| `overview.py` | `/` | Builds module links from the completed registry. |
| `household_demand.py` | `/household-demand` | Provides CSV upload, a template, time controls and the results container. |
| `solar_resource.py` | `/solar-resource` | Provides the weather source, site, PV controls and results area. |
| `battery_storage.py` | `/battery-storage` | Configures optional storage, operating limits and efficiencies. |
| `electricity_tariffs.py` | `/electricity-tariffs` | Edits standard prices, time bands, validity and standing charges. |
| `costs_and_finance.py` | `/costs-and-finance` | Edits expenditure, replacements and real financial assumptions. |
| `simulation_results.py` | `/simulation-results` | Runs energy, bill and investment analysis. |
| `sensitivity_analysis.py` | `/sensitivity-analysis` | Runs a parameter sweep and compares cases with the current system. |
| `optimisation.py` | `/optimisation` | Selects PV and battery sizes or quotes subject to budget and coverage. |
| `saved_scenarios.py` | `/saved-scenarios` | Saves, restores, compares and transfers named projects. |

Dash Bootstrap Components handles active navigation links. CSS is local, so the
layout needs no external theme or icon service. NumPy handles array arithmetic,
Pandas aligns timestamps and aggregates consumption, Pydantic enforces input
contracts and Plotly draws interactive charts.

## Verification

With the same Conda environment active, from the repository root run

```bash
python -m pytest -v
python -m pip check
```

The suite covers module calculations, uploads, validation, the registry and
sidebar, ten page responses, Overview links, the empty grid and local assets.
Tests use Flask's in-process client and need no running server. Dash can return
the shell for an unknown URL, so the tests also submit the page routing request
and check the actual layout and title. The request helper depends on the pinned
Dash version. Review it when upgrading Dash.

For browser verification, start the app, sign in, click every sidebar link and confirm
that the highlighted entry, URL and heading agree. Open and close the guide.
Check the empty library in a fresh browser, save a test scenario, reload it and verify the results. Narrow the window
to verify the menu button, then select a module and confirm the drawer closes.
These visual checks are separate from Pytest.
