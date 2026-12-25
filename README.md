# SolarLab · Residential Solar PV and Battery Storage

A Python and Plotly Dash workspace for residential techno-economic modelling.

**Phase 3 adds Solar Resource and PV generation.** Household Demand and Solar
Resource operate independently. All ten pages open. Energy balance, storage,
tariffs, financial modelling,
simulation, sensitivity, optimisation and scenario storage remain unimplemented.

## Launch on macOS

Open Terminal and run these commands.

```bash
cd ~/Documents/residential-energy-platform
conda activate residential_solar_platform
python app.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050) in your browser. The Python
process serves the app locally. Leave Terminal running while you use it.
Press **Control-C** in that Terminal to stop the server. After editing Python
files, stop and restart the server, then refresh the page. Debug mode is off.

When you enable phone access with `host="0.0.0.0"` in `app.py`, Dash listens on all interfaces
on port 8050. On the same trusted Wi-Fi, open `http://<Mac-IP>:8050/solar-resource`
on the phone. Find the IP in System Settings under Wi-Fi → Details → TCP/IP.
This development server has no login. Avoid public networks and port forwarding.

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
The requirements file pins the ten direct dependencies tested on an Apple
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
   and reset when you leave or refresh the page.

The browser sends the file to the local Dash server for in-memory processing.
The app does not save uploads to disk or Git. **Clear file**, navigating away
or reloading removes the current page's data.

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
Navigating away or refreshing clears the page. **Download intervals** exports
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

## How a page opens

1. Running `app.py` creates a Dash application. Its underlying Flask server
   responds to browser requests. With `use_pages=True`, Dash discovers the
   modules under `pages/` and builds a page registry.
2. A **layout** is a tree of Python component objects. For example, `html.H1`
   becomes a heading. Dash sends the tree as JSON and the browser renders it.
   The sidebar sits outside `dash.page_container`, so it stays on screen as
   the content changes.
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
| `config.py` | Stores the app name and local defaults. The launch call in app.py can override these for phone access. |
| `ui.py` | Builds shared icons, sidebar, guide, Overview cards and read-only module layouts. Its `register_page` helper delegates to Dash Pages. |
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
| `requirements.txt` | Pins Python package versions. |
| `.gitignore` | Excludes local data, generated output, Python caches and local settings. |
| `data/.gitkeep` | Keeps the empty input directory in Git. Future raw data stays local. |
| `scenarios/.gitkeep` | Reserves space for future scenario definitions. |
| `results/.gitkeep` | Reserves space for future run outputs. |
| `cache/.gitkeep` | Reserves space for disposable intermediate files. |
| `README.md` | Provides launch, learning and verification instructions. |
| `AGENTS.md` | Sets development boundaries, modelling conventions, tests and the proposed roadmap. |

### Pages and routes

Each file below lives in `pages/`. To change a scope description, edit the
corresponding page's `scope` list. To change the layout shared by the six
planned modelling modules, edit `ui.py`. Keep the name `register_page` visible
in each page file because Dash uses it during discovery.

| File | URL path | Page purpose |
| --- | --- | --- |
| `overview.py` | `/` | Builds module links from the completed registry. |
| `household_demand.py` | `/household-demand` | Provides CSV upload, a template, time controls and the results container. |
| `solar_resource.py` | `/solar-resource` | Provides the weather source, site, PV controls and results area. |
| `battery_storage.py` | `/battery-storage` | Describes capacity, power limits and operation. |
| `electricity_tariffs.py` | `/electricity-tariffs` | Describes import, export and standing charges. |
| `costs_and_finance.py` | `/costs-and-finance` | Describes costs and the financial basis. |
| `simulation_results.py` | `/simulation-results` | Lists planned energy and economic outputs. |
| `sensitivity_analysis.py` | `/sensitivity-analysis` | Describes baseline comparisons and parameter variation. |
| `optimisation.py` | `/optimisation` | Describes decisions, objectives and constraints. |
| `saved_scenarios.py` | `/saved-scenarios` | Displays an empty Dash AG Grid with proposed columns. |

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

For browser verification, start the app, click every sidebar link and confirm
that the highlighted entry, URL and heading agree. Open and close the guide.
Check that Saved Scenarios has column headings and no rows. Narrow the window
to verify the menu button, then select a module and confirm the drawer closes.
These visual checks are separate from Pytest.
