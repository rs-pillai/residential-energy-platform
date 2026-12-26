# SolarLab development guide

## Current scope

Phase 7 covers PV and battery sizing and saved scenarios. Keep planned features
labelled **Not implemented** until they work end to end. Never use invented
financial metrics, time series or simulation results in the interface. Stop
at each requested milestone for review. The roadmap is planning guidance.

## Private access contract

- Keep Waitress exclusively on 127.0.0.1:8050, debug off. Accept only the
  fixed local host and, in private mode, this node’s exact Tailscale hostname.
  Reject non-loopback connections. Never trust forwarded headers or use
  Tailscale identity in place of login. Never enable Funnel or public access.
- Keep authentication in auth/, local administrator tools in scripts/ and
  account state outside the repository. Never request or log passwords,
  cookies, form tokens or datasets. Use getpass, Argon2id and revocable
  server-side login records. Require CSRF checks for all writes including
  Dash callbacks. Default-deny new routes, downloads, roles and owners.
- Before network changes obtain approval and inspect Serve and Funnel.
  Do not replace existing mappings. Keep policy changes separate for review.
  Disable the SolarLab mapping before releasing port 8050 for another service.
- Keep `./solarlab start|status|stop` aligned with scripts/control.py and
  scripts/tailnet.py. Verify process identity, remove only the exact private
  proxy and confirm removal before stopping the listener. Mock lifecycle
  changes in tests. Keep the README, docs/INSTALL.md and docs/METHODS.md in sync.
- Test authentication with disposable accounts in temporary directories.
  Never use the real account database in tests. Keep existing session and
  scenario boundaries. Document any access changes in docs/SECURITY.md,
  docs/AUTHENTICATION.md and docs/TAILSCALE_SETUP.md.

## Architecture

- Use the existing `residential_solar_platform` Conda environment. Activate it
  before running `python app.py`, `python -m pip` or `python -m pytest`.
  Keep tested direct versions in `requirements.txt`.
- Keep startup and persistent layout in `app.py`, web settings in `config.py`,
  shared components in `ui.py` and local visual assets in `assets/`.
- Give each Dash Page its own module with a unique route, order, title and
  group. Generate navigation from the registry. Keep layouts free of file
  access, long calculations and mutable session data. Mount input, study and library panels
  once in the browser shell. Test that navigation preserves both sets
  of data, charts and controls and that clearing one leaves the other intact.
- Put UI event handlers in `callbacks/`. Translate browser state into service
  requests and render responses. Avoid global mutable user data.
- Put file access, persistence, provenance and orchestration in `services/`.
  Services may call the engine. They must remain independent of Dash.
- Keep `engine/` importable without the web app. Use typed Python functions,
  Pydantic input schemas and explicit NumPy or Pandas data structures. Avoid
  web imports, plotting, file reads and implicit environment settings in models.
- Keep raw inputs in `data/`, versioned scenario definitions in `scenarios/`,
  run outputs in `results/` and recomputable intermediates in `cache/`.
  These directories are ignored except for their placeholders. Never commit
  household records or credentials. Use small synthetic fixtures under tests.

## Household demand contract

- Preserve the header, time and unit conventions in the README. Keep the CSV
  adapter in `services/demand.py`, the Pydantic schemas and calculations in
  `engine/demand.py`, and Plotly figures in `callbacks/demand.py`.
- Treat each reading as a half-open interval. Validate the complete UTC
  time axis before displaying output. Never silently sort, impute or drop data.
  For positive total energy, interval energy shares sum to one. Zero-load
  profiles are valid and have no defined shares.
- Keep uploads transient except for explicit scenario saves. Do not log raw records or add cloud sharing buttons.
  Regression tests must verify energy conservation across UTC hour and day
  boundaries, offset changes, time-step validation and invalid replacement files.

## Solar resource contract

- Keep provider requests and decoding in `services/solar.py`. Only contact
  the chosen provider after an explicit button press. Keep the ERA5 archive,
  PVGIS typical year and local CSV distinct. Never substitute another source.
- Use UTC interval starts, preserve leap days and apply each provider's time
  convention exactly once. Record the irradiance offset for PVGIS. Never align
  a typical year with historical household readings without an explicit policy.
- Keep `engine/solar.py` independent of Dash and network access. Preserve kWp
  DC nameplate power, net DC kW, AC kW and interval AC kWh separately. Test
  temperature effects, orientation, losses, clipping, energy closure, changes
  of year, bad files and provider failures. Use offline provider fixtures.
- Archive weather only on explicit scenario saves. Clear previous results when the site or source
  changes. Publish only validated interval energy and metadata for simulation.

## Energy balance contract

- Keep the AC balance and battery controller in `engine/balance.py`. Convert
  validated demand and solar inputs in `services/balance.py`. Keep the web
  state transient in per-tab memory. Clear stale profiles on invalid replacement.
- Use the full demand period unless the user opts into partial coverage.
  Split intervals at both sets of UTC boundaries. Preserve energy over the
  selected period. Reject disjoint periods and synthetic PVGIS calendars.
- Compare against PV alone for identical dates. Count charge and discharge at
  the AC bus, inventory inside storage and conversion losses only once. Track
  opening stock separately from current-period PV. Report final inventory.
- Test interval energy closure, the baseline, efficiencies, power limits,
  reserve boundaries, leap years, invalid settings, cleared inputs and CSV
  exports. Keep pricing independent of the storage controller.

## Economics contract

- Keep tariff pricing and financial calculations independent of Dash in
  `engine/tariffs.py` and `engine/finance.py`. Validate browser input again
  in `services/economics.py`. Never infer market prices or equipment quotes.
- Keep minor unit tariff inputs separate from major unit costs. Test signed
  energy prices, overnight bands, date coverage, local clock transitions,
  partial standing days, and grid-only versus PV and battery bills.
- Require a full local reference year for investment returns. Use a real
  discount rate, year-zero net expenditure and subsequent year-end cash flows.
  Carry inventory forward, exclude terminal replacements and verify NPV
  independently. Keep tabular values, charts, CSV exports and the guide aligned.
- Run analysis evaluates one active configuration. Sizing must reproduce this
  analysis when the selected design, prices and reserve have been applied.

## Sensitivity contract

- Keep the study panel mounted across routes. Invalidate results on edits and
  ignore late responses from earlier input revisions. Keep studies transient.
- Validate each level using the same schemas and model functions as Run
  analysis. Include the current value once. Keep the reference immutable and
  compare identical dates. Reuse the loaded weather without network calls.
- Hold quotes fixed across size changes and keep time-of-use overrides fixed
  in standard-rate sweeps. Document assumptions, units and coverage in the UI.
- Test against single-run results, clipping, storage limits, costs, invalid
  ranges, incomplete years and exported rows. Never infer an optimum.

## Optimisation and scenario contracts

- Default to maximum real NPV over explicit equipment combinations under complete
  first-year coverage and the established dispatch policy. Include grid-only
  supply and PV alone. Begin storage at reserve. Require explicit free offers.
- For capacity ranges, test all positive sizes and the upper endpoint, with
  explicit fixed and per-unit prices. Never silently sample an oversized
  range. Verify the full product and baselines. Cross-check batched dispatch
  against the single-system engine, including time-varying prices and inventory.
  Keep version 1 quotes and version 2 ranges readable alongside version 3 preferences.
- Cap AC exports after load and charging, count curtailed energy in the balance
  and exclude it from on-site use. Apply the limit again after annual decline.
  Unset export growth inherits import growth. Test positive receipts separately
  from negative charges, including intervals spanning signed rates.
- Verify tariff and no-income optima under identical energy and budget limits.
  For minimum investment, derive the absolute NPV floor from the feasible best
  before comparing costs. Keep both benchmarks visible. Never penalise capacity
  or assume a tariff, site limit or household preference implicitly.
- Keep Pyomo and HiGHS in the engine. Require optimal termination and a direct
  independent feasibility and objective check. Test hand-calculated optima,
  ties, infeasibility, budget, negative NPV, clipping and replacement costs.
  Never present the result as a continuous optimum or a price forecast.
- Store projects only on explicit save or import, in browser IndexedDB.
  Keep the summary and full project in one transaction. Reject duplicates.
  Do not write user files to the server. Protect JSON exports like raw data.
- Version the project schema. Validate and replay imports before changing any
  active form. Never fetch new weather during restore. Test CSV and archive
  round trips, malformed records, browser refresh, export and import.

## Report contract

- Attach assumptions to the evaluated inputs. Export only a completed run.
  Keep assumptions, summary values, intervals and annual cash flows distinct.
  Never infer financial results for missing or incomplete inputs.
- Check the full ordered catalogue, including PV alone and grid-only supply.
  Match CSVs and PDFs to the displayed values. Exercise long and short reports,
  render sample pages and inspect tables, plots and page breaks.
- Keep PDF generation and CSV formatting in services, independent of Dash.
  Never persist a household report on the server.

## Modelling conventions

- Specify units in field names, data dictionaries and UI labels. Use kW for
  power, kWp for PV nameplate capacity, kWh for energy and W/m² for irradiance.
  Convert mean power using each interval's duration in hours.
- Define timestamp semantics, time zone and interval boundaries. Use timezone-aware
  timestamps and align in UTC. Apply tariffs in the stated local zone. Validate
  gaps, duplicates, daylight saving transitions and leap years explicitly.
- Record the measurement boundary and sign convention. Keep import and export,
  charge and discharge as distinct non-negative flows. Account for losses once.
  Document initial and terminal state of charge and enforce power and energy bounds.
- Identify currency, price year, billing rules, analysis horizon, baseline and
  discount basis. Keep real and nominal quantities consistent. State how
  undefined ratios and incomplete data are handled. Keep rounding in the UI.
- Record input sources and versions, units, assumptions, scenario schema version,
  code revision, dependency versions and any random seeds with each future run.
  Prefer deterministic models and explicit, reproducible solver settings.

## Testing requirements

- Run `python -m pytest -v` and `python -m pip check` before handoff. Report
  commands, results and any skipped checks. Update the route tests with UI changes.
- Check every edited page in a browser at desktop and narrow widths. Verify
  direct navigation, active links, keyboard access, empty states and errors.
- For new engine behaviour, add independent tests using hand-calculated cases,
  conservation of energy, explicit numerical tolerances and boundary conditions.
  Include zero loads, zero generation, full and empty storage, and variable
  interval lengths when applicable. Check financial logic against a documented
  reference calculation. Keep model tests runnable without a web server.
- Use temporary directories for service tests. Test schema validation, failure
  messages, save/load round trips and repeatability before enabling persistence.
  Document any dependency, public interface or convention change in the README.

## Proposed incremental roadmap

1. **Foundation** — Dash shell, navigation, module scope, environment and tests.
2. **Household Demand** — CSV import, Pydantic validation, energy conservation,
   normalisation and interactive charts. Stop for review before adding generation.
3. **Solar Resource and PV generation** — weather inputs, fixed-tilt PV,
   inverter limits, interval exports and interactive plots. Stop for review.
4. **Energy balance** — validate demand alignment and grid exchange against small
   reference cases, then introduce battery dispatch and losses. Stop for review.
5. **Economics** — introduce tariffs and baseline bills, then costs and discounted
   cash flows. Expose verified results with Plotly and Dash AG Grid. Stop for review.
6. **Sensitivity analysis** — controlled one-at-a-time studies and comparisons.
7. **Optimisation and scenarios** — benchmark catalogue sizing with Pyomo and
   HiGHS. Save, restore and compare versioned browser projects. Stop for review.
