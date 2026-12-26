[SolarLab](../README.md) / Developer guide

# Architecture and testing

The modelling engine runs in Python independently of Dash. A browser action passes through the Flask login and CSRF checks before Dash invokes a callback. Services turn browser state into validated model inputs. Callbacks turn the results into graphs, tables or downloads.

```mermaid
flowchart LR
    Browser --> Auth["Flask security"]
    Auth --> UI["Dash Pages"]
    UI --> Callbacks
    Callbacks --> Services
    Services --> Engine["Python engine"]
    Services --> Reports["In-memory CSV and PDF"]
    Browser --> Library["IndexedDB"]
    Auth --> Accounts["Local SQLite"]
```

[Operations](INSTALL.md) · [Security review](SECURITY.md) · [Development conventions](../AGENTS.md)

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
| `Start-SolarLab.cmd`, `Start-SolarLab.command` | Find a local Conda installation on Windows or macOS/Linux and open the desktop entry point. |
| `start_local.py` | Reuse the named environment, check package versions, prompt for first login creation and launch on loopback. The desktop entry point never starts a private proxy. |
| `auth/windows.py` | Check Windows owner and access rules for local account storage using pywin32. The POSIX checks stay in `auth/models.py`. |
| `tests/test_desktop.py` | Exercise setup decisions, the first account, local browser launch and Windows access rules. |
| `solarlab` and `scripts/control.py` | Select the project Conda environment and orchestrate guarded start, status and stop. |
| `tests/test_control.py` | Check repeat starts, port ownership, failed commands and shutdown order with mocks. |
| `config.py` | Stores the app name and fixed loopback address and port. |
| `ui.py` | Builds shared icons, sidebar, guide, Overview cards and read-only module layouts. Individual pages register through Dash Pages. |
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
| `services/scenarios.py` | Validates scenario schemas v1–v3, archives source data and replays imported configurations. |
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
