# Why residential PV sizing can hit the roof limit

## Finding

An upper-bound solution alone gives insufficient evidence of a solver error. SolarLab used the full export price for every surplus kWh, with no site limit and the same real growth as import prices. Combined with a low incremental cost per kWp, these assumptions can make the last panel profitable even if it does little for household demand. A budget restricts investment but leaves that incentive intact.

For a fixed household and the same baseline, maximising project net present value (NPV) is equivalent to minimising discounted lifetime cost of supply. The grid-only bill is a common constant. A more informative test is to hold storage and the inverter fixed, then compare the selected PV size with the previous step. How much extra investment, avoided imports and export income explain the change in NPV? Would removing positive export payments reverse the sign? SolarLab now reports this comparison in capacity mode. It also ranks all feasible sizes under the alternative valuation. A household may prefer a different battery as well as a smaller array.

## Evidence and design choices

This is a targeted review of sizing and tariff methods. The tools differ in scope and operating assumptions. The benchmark below tests SolarLab directly and makes no claim of agreement with other software.

| Evidence | Implication for SolarLab |
| --- | --- |
| [REopt user manual, lifecycle objective](https://reopt.nrel.gov/tool/reopt-user-manual.pdf#page=15) and [export compensation, §6.1.2](https://reopt.nrel.gov/tool/reopt-user-manual.pdf#page=35) cover lifecycle cost and several payment regimes including no compensation and net billing. | Keep lifetime value as the default. Model the applicable contract explicitly. REopt can curtail uncompensated surplus. Here unpaid physical exports, a ban on exports and an income stress test are three distinct cases. |
| [SAM grid limits](https://samrepo.nlr.gov/help/grid_limits.html) distinguish AC interconnection limits from generating capacity and calculate lost output. | Enforce a site limit on residual exports in each interval, after load and storage. Keep inverter clipping upstream. Include any limiting equipment cost in the quote. A connection limit in kW is different from an annual allowance in kWh. |
| [How feed-in remuneration design shapes residential PV prosumer paradigms](https://www.sciencedirect.com/science/article/pii/S0301421517303142) studies residential PV choices across compensation designs and feed-in constraints. | Test both price and quantity. A large installation at a high export rate can be the rational outcome under that policy. A blanket export penalty or a universal zero bill floor would change the assumed contract. |
| [Household load profile study, Applied Energy](https://cocoa.ethz.ch/downloads/2018/05/2426_2018_APEN_EconomicAssessmentPVBsystems.pdf#page=6) evaluates PV and storage economics with household profiles and changing remuneration. [JRC research on self-consumption](https://publications.jrc.ec.europa.eu/repository/handle/JRC101060) examines the importance of load patterns and the equipment needed for high autonomy. | Keep interval simulation. Let the export price follow its own real trajectory. Separate the share of PV retained from the share of load supplied. Either minimum can exclude grid-only and force a loss. Maximising either percentage alone can reward very small arrays or expensive oversizing. |
| [PyPSA modelling to generate alternatives](https://docs.pypsa.org/latest/examples/mga/) explores distinct designs inside an allowed departure from the optimum. | Apply that idea to upfront cost. Use an absolute allowance in household currency. A percentage of maximum NPV is awkward when that maximum is zero or negative. |
| [REopt storage modelling](https://reopt.nrel.gov/tool/reopt-user-manual.pdf#page=64) supports choices about storage power, energy and operating strategy. | SolarLab answers a narrower question about equipment under a fixed controller. Test alternative power ratings with quotes. Scheduling arbitrage would require a different model, with charging sources, efficiency, future information and terminal stock specified. |

For a Northern Ireland study, check the household's actual terms. [Power NI's microgeneration tariff information](https://powerni.co.uk/renewables/microgeneration/tariff-rates/) describes an annual tariff period. Today's rate alone does not establish a 20-year revenue stream. [NIE Networks policy 21/007](https://www.nienetworks.co.uk/documents/useful-resources/21_007v1.aspx#page=3) gives historical context on export limitation. Obtain the applicable net export limit from the connection agreement. No local tariff, permission or universal limit is inferred from location.

## Calculation and audit

1. Simulate every entered design under the existing PV-first controller. Use AC generation after inverter clipping and annual decline. For an interval of duration h hours, let R be surplus kWh after direct use and charging. With an AC site limit L, export E = min(R, L × h) and curtailed PV = R − E. Blank allows E = R. Import is unaffected. The limit applies to the interval average. Sub-interval peaks require finer data.
2. Value avoided imports and signed exports at their respective rates, each scaled by its own real annual multiplier raised to year minus one. Calculate the net project cash flows against grid supply, including initial outlay, maintenance and replacements. Discount annual flows at the real discount rate.
3. Separately sum discounted *positive* export payments P already included in tariff NPV V. Split positive and negative tariff minutes before averaging over each interval. A half-hour at +10p followed by half an hour at −10p nets to zero for 1 kWh uniformly delivered. The stress case still incurs the 5p charge. With fixed dispatch, the stressed value is exactly V − P. No income gets added twice.
4. Filter by budget, minimum self-sufficiency and minimum self-consumption. The latter is (direct PV + AC charging) / available AC PV before site curtailment. Charging includes subsequent battery losses. Self-sufficiency uses demand served, after losses. Zero generation has undefined self-consumption and fails a positive minimum.
5. Select the greatest V, the greatest V − P, or the lowest investment among designs with V ≥ best feasible V − allowance. For the last rule, compare the two benchmark optima before applying the NPV floor. Grid-only has zero outlay and value. It may win when the allowance is large. NPV ties favour lower outlay. Capital ties favour higher V. Remaining ties follow input order.
6. Require optimal termination from HiGHS and compare with exhaustive ranking of the same simulated designs. Replay a winning batched battery design through the single-system path. This checks the selector and dispatch implementations. It cannot establish future prices or the validity of a quote.

## Controlled comparison

Use the worked Belfast example on page 28 of the [handbook](../output/pdf/SolarLab_User_and_Methods_Guide.pdf). Flat synthetic demand is 0.4 kWh each hour of 2024 (3,513.6 kWh). Weather comes from [Open-Meteo ERA5](https://open-meteo.com/en/docs/historical-weather-api) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to interval starts. Site 54.60, −5.93, archive grid 54.5, −6.0. Set tilt 35°, azimuth 180°, losses 10%, gamma −0.4%/°C and a 5 kW, 96% inverter. Storage starts at 10% reserve with a 100% ceiling, 2.5 kW each way and 95% one-way efficiencies.

Use 30p/kWh imports, zero standing charge, 2026 GBP, 20 years, 4% real discount, no growth or decline unless specified. Set grant, installation, upkeep and replacements to zero. PV costs £100 + £930/kWp from 0.5 to 10 in 0.5 steps. Storage costs £100 + £345/kWh from 1 to 15 in single steps. Count 20 × (15 + 1) + 1 = 321 options including PV alone and grid only. No budget or minimum targets unless stated. Rates and costs are illustrative. This is a software experiment, not a household forecast.

| Case | PV kWp | Battery kWh | Investment £ | Tariff NPV £ | NPV without income £ | Year 1 export kWh | Curtailed kWh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5p export, highest NPV | 6.5 | 6 | 8,315 | 5,354.30 | 3,268.14 | 3,070 | 0 |
| 15p export, highest NPV | 10 | 5 | 11,225 | 12,492.85 | 614.37 | 5,827 | 0 |
| 15p, 1 kW limit | 5.5 | 5 | 7,040 | 6,239.09 | 3,669.48 | 1,261 | 1,112 |
| 15p, real export rate falling 10% annually | 8.5 | 6 | 10,175 | 6,664.18 | 1,954.24 | 4,654 | 0 |
| 15p, at least 65% self-consumption | 4.5 | 6 | 6,455 | 7,137.80 | 4,161.08 | 1,460 | 0 |
| 15p, maximise NPV without income | 3.5 | 6 | 5,525 | 5,784.00 | 4,268.07 | 744 | 0 |
| 15p, lowest investment within £500 | 9.5 | 3 | 10,070 | 12,062.37 | −209.56 | 6,020 | 0 |
| 15p, zero export limit | 3.5 | 6 | 5,525 | 4,268.07 | 4,268.07 | 0 | 744 |

At 15p the last 0.5 kWp at 5 kWh costs £465. It adds £270.59 in tariff NPV but loses £391.72 without receipts. The difference is about £662.31 in extra discounted payments. With flat prices and unchanged dispatch, those two sizes break even against each other at roughly 8.9p/kWh (15 × 391.72 / 662.31). This pairwise threshold says nothing about which other size may win there.

The £500 allowance saves £1,155 upfront and sacrifices £430.48 of tariff NPV. Its negative stress value illustrates why minimising outlay alone gives no protection against lost export income. In contrast, the zero-limit and zero-income winners coincide here but have different physical flows. Export charges can also separate their economics.

## How to use the evidence

Start with feasible roof, inverter, battery power and connection constraints. Compare the tariff winner and the no-income winner. Test a plausible lower export price path in a separate saved scenario. If investment cost is the decision, specify the maximum discounted value you would trade for a smaller outlay. Refine steps and replace linear equipment costs with installer quotes near promising sizes. Re-run with different aligned demand and weather years before relying on a small advantage.

The model repeats one year. It assumes interval net billing, deterministic growth, fixed power in range mode and self-consumption dispatch even during negative export rates. It cannot represent a compensated energy quota, a contract expiry cliff, a tiered bill floor, automatic economic curtailment, battery fade or optimal tariff scheduling. Where those apply, use appropriate contract and dispatch models before treating the ranking as a recommendation. A multi-year scenario ensemble would be the next step for measuring downside risk. No probabilities were assigned here.
