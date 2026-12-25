# SolarLab · Residential Solar PV and Battery Storage

A Python and Plotly Dash workspace for residential techno-economic modelling.

**Phase 1 provides the web application shell.** All ten pages open. The platform
guide and navigation work. Each planned module describes its scope. There is no
data import, PV model, battery dispatch, tariff calculation, financial calculation,
optimisation or scenario persistence. No result shown here should be used for
research decisions. The house illustration is decorative.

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

If the server is already running, use the existing browser URL. To run a second
copy, change `PORT` in `config.py` and open the corresponding local address.
This is a local development server.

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
The requirements file pins the eight direct dependencies tested on an Apple
silicon Mac. It does not lock every transitive package.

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
5. The current workflow ends at the planned scope. Later, a callback will pass
   user inputs to a service. The service will call an independent Python model.
   This separation will allow the same model to run from a notebook or test.

## File guide

| Path | Responsibility |
| --- | --- |
| `app.py` | Creates Dash, assembles the persistent shell, registers callbacks and starts the local server. |
| `config.py` | Sets the working name, loopback address and port. |
| `ui.py` | Builds shared icons, sidebar, guide, Overview cards and read-only module layouts. Its `register_page` helper delegates to Dash Pages. |
| `callbacks/__init__.py` | Identifies the Python package for UI event handlers. |
| `callbacks/navigation.py` | Updates the breadcrumb, toggles the narrow-screen drawer and opens the guide. |
| `engine/__init__.py` | Reserves an independent Python package for future validated inputs and mathematical models. |
| `services/__init__.py` | Reserves a package for input files, scenario storage and orchestration. |
| `assets/style.css` | Styles the shell, responsive layouts, cards, dialog and focus indicators. |
| `assets/icons.css` | Supplies local line icons that inherit the surrounding text colour. |
| `assets/solar.svg` and `assets/house.svg` | Supply the brand mark and decorative Overview illustration, respectively. |
| `tests/test_pages.py` | Exercises the Dash server and routing callback with Pytest. |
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
corresponding page's `scope` list. To change the layout shared by the eight
planned modelling modules, edit `ui.py`. Keep the name `register_page` visible
in each page file because Dash uses it during discovery.

| File | URL path | Page purpose |
| --- | --- | --- |
| `overview.py` | `/` | Builds module links from the completed registry. |
| `household_demand.py` | `/household-demand` | Describes consumption profiles, timestamps and quality checks. |
| `solar_resource.py` | `/solar-resource` | Describes irradiance, orientation and installed PV capacity. |
| `battery_storage.py` | `/battery-storage` | Describes capacity, power limits and operation. |
| `electricity_tariffs.py` | `/electricity-tariffs` | Describes import, export and standing charges. |
| `costs_and_finance.py` | `/costs-and-finance` | Describes costs and the financial basis. |
| `simulation_results.py` | `/simulation-results` | Lists planned energy and economic outputs. |
| `sensitivity_analysis.py` | `/sensitivity-analysis` | Describes baseline comparisons and parameter variation. |
| `optimisation.py` | `/optimisation` | Describes decisions, objectives and constraints. |
| `saved_scenarios.py` | `/saved-scenarios` | Displays an empty Dash AG Grid with proposed columns. |

Dash Bootstrap Components handles active navigation links. CSS is local, so the
layout needs no external theme or icon service. Plotly is available for future
charts. NumPy, Pandas and Pydantic are installed for later numerical calculations,
time series and input validation. No model runs at startup.

## Verification

With the same Conda environment active, from the repository root run

```bash
python -m pytest -v
```

The Phase 1 suite has 17 checks. It verifies the registry and sidebar, ten page
responses and headings, Overview links, the empty grid and four local assets.
Tests use Flask's in-process client and need no running server. Dash can return
the shell for an unknown URL, so the tests also submit the page routing request
and check the actual layout and title. The request helper depends on the pinned
Dash version. Review it when upgrading Dash.

For browser verification, start the app, click every sidebar link and confirm
that the highlighted entry, URL and heading agree. Open and close the guide.
Check that Saved Scenarios has column headings and no rows. Narrow the window
to verify the menu button, then select a module and confirm the drawer closes.
These visual checks are separate from Pytest.
