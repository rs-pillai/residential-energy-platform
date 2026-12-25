"""In-app reference. Keep the section keys aligned with Dash Pages routes."""

from dash import html


def topic(path, title, *entries):
    return html.Details([
        html.Summary(title),
        *[html.Div([html.H3(label), html.P(body)]) for label, body in entries],
    ], **{"data-page": path})


def guide_content():
    return [
        topic("/", "Overview",
              ("First run", "Load household demand and historical weather for the same dates. "
               "Choose a PV system, then optionally enable a battery, bills and investment analysis. "
               "Open Simulation Results and select Run analysis. For energy alone, leave bills and investment off."),
              ("Working in one tab", "Use the sidebar to change pages. Validated demand and PV intervals "
               "stay in this tab with the files, settings and charts. Clear file on Household Demand or "
               "Clear weather on Solar Resource removes that input. Reloading clears unsaved inputs. Saved Scenarios keeps explicit copies in this browser. "
               "Your phone and Mac have separate sessions."),
              ("Privacy and downloads", "Files are processed in memory by the Dash server on your Mac. "
               "Online weather requests share coordinates when you click Load weather or Retry PVGIS. "
               "Use a trusted network. Download results before leaving the tab and keep your input files and settings.")),
        topic("/household-demand", "Household Demand",
              ("What to upload", "Use total household consumption before solar or storage. Download the header "
               "template. Supply timestamp,demand_kwh for energy per interval or timestamp,demand_kw for mean "
               "power. Exclude cumulative registers and signed grid flows. Use UTF-8 CSV, 2–110,000 rows, up to 8 MiB."),
              ("Time and validation", "Timestamps mark interval starts. Use 2024-06-01 12:30 or ISO dates with "
               "an offset throughout. Choose UTC or Europe/London for offset-free times. Supply explicit offsets "
               "across clock changes. Use sorted, regular intervals of 1–60 minutes and non-negative readings. "
               "Set the expected step if known. Check the first and last dates after upload."),
              ("Reading the charts", "Interval kWh equals mean kW multiplied by hours. The average by hour uses "
               "observed hours only. Energy share divides each hour’s energy by total selected energy. Edit the "
               "summer and winter months to explore the profile. Seasonal filters never cut the simulation period.")),
        topic("/solar-resource", "Solar Resource",
              ("Choose weather", "Replace the Belfast example with signed decimal coordinates. West and south are "
               "negative. ERA5 retrieves a completed historical year via Open-Meteo. Check the returned grid location. "
               "PVGIS is a typical year assembled from different years. It can be retried during outages and used "
               "for standalone generation. Use historical ERA5 or matching CSV weather for measured demand."),
              ("Weather CSV", "Use the exact header timestamp,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_ms. "
               "Provide UTC interval starts, global horizontal, direct normal and diffuse horizontal irradiance "
               "in W/m², air temperature in °C and wind in m/s. Intervals must divide and align with each UTC hour. "
               "Use 2–110,000 rows and up to 8 MiB. Choose Validate weather."),
              ("Array and output", "Enter DC nameplate kWp, inverter AC kW and tilt from horizontal. Azimuth runs "
               "clockwise from north through east 90°, south 180° and west 270°. pvlib uses an isotropic sky, "
               "Faiman temperature and PVWatts DC. Other DC losses apply before efficiency and clipping. "
               "Output is AC energy for the loaded dates. Local shading is omitted. Download intervals before refreshing.")),
        topic("/battery-storage", "Battery Storage",
              ("Enable storage", "Leave the checkbox off for PV alone. Enter nominal kWh, charge and discharge "
               "limits in AC kW, one-way efficiencies and minimum, maximum and initial charge as percentages "
               "of nominal capacity. Initial charge must be within the limits. Usable capacity excludes reserve."),
              ("Site export limit", "Set this in Solar Resource. Blank allows unrestricted exports. Zero curtails "
               "all surplus after household use and charging. A limit in kW applies over each interval. "
               "The PV chart shows available AC energy before this limit."),
              ("Dispatch order", "PV serves the house first. Surplus charges the battery before export. During "
               "deficits the battery serves the house before grid import. Power limits scale with interval duration. "
               "Two 95% efficiencies give 90.25% round trip. There is no grid charging, battery export or price response."),
              ("Inventory", "Compare starting and ending energy when interpreting savings. Opening energy is "
               "drawn first and excluded from solar self-sufficiency. The model carries ending energy into "
               "the next projected year. It omits standby loss, battery ageing and forced end-of-year resets.")),
        topic("/electricity-tariffs", "Electricity Tariffs",
              ("Start with your bill", "Enable electricity bills. Enter tax-inclusive import and export prices "
               "per kWh and a daily standing charge. Use pence for GBP or cents for EUR and USD. Enter 24.5 for "
               "£0.245 per kWh. Zero export credit means unpaid export. A negative export rate charges for export."),
              ("Time bands", "Use Flat rate for one price or choose up to three overrides. Each band needs import "
               "and export prices and local HH:MM times. Start is inclusive and end exclusive. Set midnight to "
               "00:00. A Friday 23:00–06:00 weekday band ends Saturday morning. Overlapping bands are rejected. "
               "Standard rates fill the remaining time."),
              ("Coverage and clocks", "Optional dates are inclusive and must cover every local day of the run. "
               "Europe/London follows clock changes. UTC stays fixed. Both occurrences of a repeated local hour "
               "use its rate. Prices are weighted by elapsed minutes across boundaries. Partial days pay the "
               "fraction of the actual local day observed."),
              ("Comparison", "Grid-only, PV alone and the selected system use this same tariff. The net bill "
               "adds import and standing charges and subtracts export credits. No net metering, supplier rounding, "
               "tax calculation or automatic switching is applied.")),
        topic("/costs-and-finance", "Costs and Finance",
              ("Requirements", "Enable a tariff and investment analysis. Use exactly one local year from midnight "
               "to the next anniversary. For a shorter period you can still examine actual period bills. Enter "
               "total prices in pounds, euros or dollars, matching the tariff. There is no exchange-rate conversion."),
              ("Upfront and recurring costs", "Separate PV and inverter, installation and battery purchase costs. "
               "Enter only applicable grants. Enter annual maintenance and the cost and whole-year interval of "
               "each replacement. Zero cost skips a replacement. Battery costs are excluded with storage off. "
               "Replacement costs apply at cycle ends before the project ends."),
              ("Financial basis", "Choose a price year and 1–50 years of operation. Use a real discount rate and "
               "real import growth above inflation. Blank export growth follows imports. Zero keeps real export "
               "rates flat. The first year uses the loaded prices. Later years "
               "repeat that demand and tariff calendar, scale AC generation for annual decline and rerun storage. "
               "The analysis assumes cash purchase, no financing, residual value or tax relief."),
              ("Interpreting returns", "Year zero is negative net investment. Later cash flows equal bill savings "
               "less maintenance and replacements. NPV sums discounted cash flows including year zero. Payback "
               "reports the first whole year after which cumulative value stays non-negative through the horizon. "
               "Simple payback uses undiscounted flows. Discounted payback uses present values.")),
        topic("/simulation-results", "Simulation Results",
              ("Review and run", "Check the dates, battery and financial settings on the input cards. Select "
               "Run analysis after making changes. Choosing partial coverage clears the current output until you "
               "run again. If dates do not overlap, load matching weather and demand."),
              ("Time alignment", "The default period is the full demand profile. Partial coverage uses the UTC "
               "intersection only. Each change in either input starts a new interval. Energy splits in proportion "
               "to elapsed time assuming constant power. The displayed end time is exclusive."),
              ("Solar use", "Self-consumption divides direct PV plus energy sent to storage by PV generation. "
               "Self-sufficiency divides direct PV plus discharge from this period’s PV by household demand. "
               "Zero denominators are undefined. Losses and ending stock affect the two percentages differently."),
              ("Bills and investment", "Savings compare grid-only supply with the selected system on identical "
               "dates. They exclude ownership costs until the cash flow calculation. Bill savings can be negative. "
               "A short run is never extrapolated. Project returns use the enabled system and current quotes."),
              ("Simulation reports", "After Run analysis, Download simulation PDF gives the energy balance, figures, "
               "key assumptions and available financial results. Download simulation CSV includes interval energy "
               "and bills, summary values and annual cash flows when available. Filter record_type to separate "
               "assumption, summary, interval and cash_flow rows. Export before leaving the page."),
              ("Explore and export", "Hover or tap the plots, drag to zoom and select legend entries to toggle "
               "series. The balance CSV gives UTC starts, minutes and kWh. The bills CSV gives effective prices, "
               "charges and credits in major currency units. Scroll or sort the annual table and download the "
               "cash flow CSV for full precision.")),
        topic("/sensitivity-analysis", "Sensitivity Analysis",
              ("Set up a study", "Load demand and matching historical weather in this tab. Enable the battery, "
               "tariff or investment settings you want to include. Run sensitivity uses those inputs directly. "
               "Use the same coverage option as Run analysis to compare reference values."),
              ("Choose a range", "Change one assumption at a time. Use the displayed unit and 2–21 evenly spaced "
               "points including the endpoints. For example, 80 to 120 with five points scales every demand "
               "interval to 80%, 90%, 100%, 110% and 120%. The study adds your current value if needed."),
              ("What stays fixed", "PV changes recalculate generation from the loaded weather. Larger equipment "
               "keeps the existing quote and other power limits. Battery reserve and initial charge stay fixed "
               "as percentages. Standard tariff changes leave time bands untouched. These comparisons isolate "
               "one assumption and cannot identify an optimal equipment size."),
              ("Read the results", "The dotted line marks your current setting. Choose a metric to update the "
               "plot and table. Change means test minus current, in percentage points for ratios. Bills cover "
               "the displayed dates. NPV requires tariffs, costs and one full local year. Undefined values "
               "appear as gaps or dashes. Download study CSV includes all metrics. Editing inputs clears the "
               "comparison and leaves your original configuration available for another run.")),
        topic("/optimisation", "Optimisation",
              ("Before sizing", "Load one full local year of positive demand and matching historical weather. "
               "Enable a tariff and complete Costs and Finance, including the current PV price. Enable Battery "
               "Storage for storage options. Use a consistent currency and price year."),
              ("Capacity ranges", "Enter minimum and maximum installed capacity and a positive step for PV in kWp "
               "and storage in kWh. The maximum is included even on a shorter last step. The preview counts "
               "every pair, PV alone and grid-only supply. The limit is 10,000 installed designs. "
               "Storage without PV would never charge and is omitted."),
              ("Prices and power", "Enter the fixed equipment cost and cost per unit for each technology. "
               "Each purchase costs fixed plus unit cost times size. Include the inverter with PV. "
               "Prices replace purchase costs for sizing only. Enter zero explicitly for a fixed price. "
               "Check the current inverter and storage power limits. They stay fixed across sizes."),
              ("Equipment quotes", "Enter one size and total price per line, separated by commas. For example, "
               "4, 5000, 3.6 describes 4 kWp including a 3.6 kW inverter. For storage, 5, 2500, 2, 3 describes "
               "5 kWh with 2 kW charging and 3 kW discharging. Omit the power fields to use current limits. "
               "Omit currency signs and thousands separators. Blank lists use current equipment and prices. "
               "List any zero price explicitly. Nonempty lists replace the corresponding choices."),
              ("Choosing an objective", "Highest NPV values all exports at your tariff. Highest NPV without export "
               "income removes positive payments while keeping charges and flows. Lowest investment near best NPV "
               "selects the cheapest design within your chosen amount of the best tariff NPV. Zero allows only ties."),
              ("Budget and minimums", "Set maximum upfront cost after grant. Self-sufficiency measures demand "
               "served. Self-consumption measures available PV used directly or sent to storage. Curtailed energy "
               "does not count. A positive target excludes grid only and can force a negative NPV."),
              ("Why the largest size can win", "The last PV step may earn enough export revenue to pay for itself. "
               "Compare its NPV change with and without export income at the same battery size. The table also "
               "compares the best system for each assumption. Check connection limits and future export rates. "
               "When you apply a design, Run analysis uses your active tariff."),
              ("Assumptions", "Only generated sizes or submitted quotes are eligible. Check roof space and hardware compatibility "
               "before entering them. Generation includes inverter clipping. Storage starts at reserve and serves "
               "household deficits from prior PV surplus. Installation, grant, maintenance and replacement "
               "assumptions remain fixed across sizes. Storage costs are omitted for PV alone."),
              ("Search coverage", "Three PV offers and two battery offers give six paired systems, three PV-only "
               "systems and one grid-only option. In Equipment quotes, blank lists use current sizes only. The model computes "
               "energy flows and cash flows first. HiGHS selects among those designs. Timing depends on your data, "
               "catalogue and horizon. It does not search between size steps or optimise the operating schedule."),
              ("Capacity map", "Each cell shows NPV under the selected price assumption. Crosses mark designs that fail a limit. A star marks "
               "a selected installed system. Grid-only is in the table. Hover to see NPV and status. "
               "If the winner is near a boundary, try wider limits or smaller steps. The best size can change "
               "with the demand profile, power ratings or costs."),
              ("Download reports", "Use Download comparison CSV for all designs, limits, assumptions and results. "
               "Download optimisation PDF gives a chart, an option table, exclusions and the assumptions. "
               "Export before applying a design or changing inputs."),
              ("Using the result", "Inspect the options. Apply selected "
               "system updates the forms, including initial charge and quoted prices. In Equipment quotes, inherited power limits are "
               "written into the lists. Grid-only supply has no equipment to apply. Save the active configuration "
               "on Saved Scenarios. Re-enable storage to reuse battery quotes after applying PV alone.")),
        topic("/saved-scenarios", "Saved Scenarios",
              ("Create", "Load demand and matching weather, choose your system and enable the optional inputs "
               "you want to include. Give the project a unique name. Save scenario recalculates the active "
               "configuration over the full demand period. Use a new name to create a variant."),
              ("What is saved", "The snapshot includes the demand CSV, month filters, weather CSV or archived "
               "ERA5 data, site, PV settings, enabled battery, tariff and finance settings, sizing ranges or quote lists, budget "
               "and target. Saving keeps a calculated summary. Download detailed results separately."),
              ("Compare or restore", "Scroll across the table for coverage, currency, project life and price year. "
               "Missing returns need a full local year and enabled financial inputs. Load scenario replaces the "
               "active forms and recreates plots without contacting a weather service. Run analysis or optimisation "
               "again to see detailed results. Delete removes only the selected library entry after confirmation."),
              ("Storage and privacy", "Projects are stored in this browser for this exact site address. Other "
               "devices and browser profiles have separate libraries. Clearing site data can erase projects. "
               "Export JSON for a portable backup and import it on the other device. Keep backups private. "
               "They contain household data, location and prices. Imports are validated and recalculated.")),
    ]
