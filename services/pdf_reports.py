"""Self-contained A4 reports drawn as vector text, charts and tables in memory."""

from datetime import UTC, datetime
from io import BytesIO
from math import ceil

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from engine.context import RunContext
from engine.optimisation import GOALS, Solution
from services.economics import Analysis
from services.reports import rows, summary

NAVY, TEXT, MUTED = "#112846", "#1b3755", "#48627c"
BLUE, TEAL, GREY = "#215cbc", "#057560", "#8b9eb3"
TINT, RULE, WHITE = "#f0f5fb", "#d8e3ee", "#ffffff"
W, H = A4
LEFT, RIGHT = 36, W-36
WIDTH = RIGHT-LEFT


def num(x):
    if x is None:
        return "N/A"
    if abs(x) < .005:
        return "0.00"
    return f"{x:,.2f}" if abs(x) < 1e9 else f"{x:.4g}"


def pct(x):
    return num(x)+"%" if x is not None else "Undefined"


class Report:
    """Layout coordinates count down from the top of the page, in points."""

    def __init__(self, kind):
        self.stream = BytesIO()
        self.c = Canvas(self.stream, pagesize=A4)
        self.started = False
        self.kind = kind
        self.c.setTitle("SolarLab | " + kind)
        self.c.setAuthor("SolarLab")
        self.stamp = datetime.now(UTC).strftime("%d %b %Y   /   %H:%M UTC")

    def text(self, x, y, content, size=10, color=TEXT, bold=False, right=False, width=None):
        value = str(content)
        font = "Helvetica-Bold" if bold else "Helvetica"
        if width:
            size = min(size, size * width / max(1, self.c.stringWidth(value, font, size)))
        self.c.setFont(font, size)
        self.c.setFillColor(HexColor(color))
        draw = self.c.drawRightString if right else self.c.drawString
        draw(x, H-y, value)

    def box(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, H-y-h, w, h, stroke=0, fill=1)

    def page(self, title, subtitle):
        if self.started:
            self.c.showPage()
        self.started = True
        self.box(0, 0, W, 5, TEAL)
        self.text(LEFT, 36, "SolarLab", 15, NAVY, True)
        self.text(112, 35, self.kind.upper(), 9, TEAL, True)
        self.text(RIGHT, 35, self.stamp, 9, MUTED, right=True)
        self.text(LEFT, 81, title, 25, NAVY, True, width=WIDTH)
        self.text(LEFT, 102, subtitle, 10, MUTED, width=WIDTH)
        self.box(LEFT, 795, WIDTH, 1, RULE)
        self.text(LEFT, 814, "SolarLab   /   Residential PV and storage      •      Modelled results", 9, MUTED)
        self.text(RIGHT, 814, f"Page {self.c.getPageNumber():02}", 9, MUTED, True, True)

    def finish(self):
        self.c.save()
        return self.stream.getvalue()

    def tiles(self, items):
        width = (WIDTH+8)/len(items)
        for i, (label, value) in enumerate(items):
            x = LEFT+i*width
            self.box(x, 124, width-8, 64, TINT)
            self.text(x+10, 145, label, 9, MUTED, True, width=width-28)
            self.text(x+10, 171, value, 15, NAVY, True, width=width-28)

    def section(self, y, title):
        self.text(LEFT, y, title, 14, NAVY, True)

    def table(self, y, headings, body, weights, height=22, left=(0,), highlight=None):
        widths = [WIDTH*w/sum(weights) for w in weights]
        for i, row in enumerate([headings, *body]):
            emphasis = i > 0 and highlight == i-1
            bg = NAVY if i == 0 else "#dbf4eb" if emphasis else TINT if i % 2 else WHITE
            self.box(LEFT, y, WIDTH, height, bg)
            x = LEFT
            for j, (value, w) in enumerate(zip(row, widths, strict=True)):
                self.text(x+7 if j in left else x+w-7, y+height/2+3, value, 9,
                          WHITE if i == 0 else TEAL if emphasis else TEXT,
                          i == 0 or emphasis, j not in left, w-14)
                x += w
            y += height
        self.box(LEFT, y, WIDTH, .6, RULE)
        return y

    def axes(self, top, bottom, values, legends):
        x = LEFT
        for label, color in legends:
            self.box(x, top-27, 9, 9, color)
            self.text(x+14, top-19, label, 9)
            x += 32 + self.c.stringWidth(label, "Helvetica", 9)
        lo, hi = min(0, min(values)), max(0, max(values))
        if hi == lo:
            hi = 1

        def y(v):
            return bottom - (bottom-top)*(v-lo)/(hi-lo)

        for i in range(5):
            v = lo+(hi-lo)*i/4
            self.box(LEFT+58, y(v), WIDTH-66, .6, RULE)
            self.text(LEFT+51, y(v)+3, f"{v:,.0f}" if hi-lo >= 10 else f"{v:.3g}", 8, MUTED, right=True, width=49)
        self.box(LEFT+58, y(0), WIDTH-66, .9, GREY)
        return y

    def energy(self, frame):
        # Weather boundaries include every UTC hour, so aligned readings
        # never straddle a UTC calendar month.
        months = frame[["demand_kwh", "pv_kwh"]].resample("MS").sum()
        if 2 <= len(months) <= 13:
            pairs = months.to_numpy().tolist()
            labels = months.index.strftime("%b %y")
            note = "UTC calendar months. Partial months include only the readings in the modelled period."
        else:
            n = min(10, len(frame))
            edges = [len(frame)*i//n for i in range(n+1)]
            pairs = [frame.iloc[a:b][["demand_kwh", "pv_kwh"]].sum().tolist()
                     for a, b in zip(edges, edges[1:])]
            labels = [f"{i+1:02}" for i in range(n)]
            note = f"{n} consecutive blocks of aligned readings in UTC order. Each bar shows energy in that block."
        n = len(pairs)
        y = self.axes(268, 416, [v for pair in pairs for v in pair],
                      [("Demand (kWh)", BLUE), ("PV generation (kWh)", TEAL)])
        spacing = (WIDTH-66)/n
        for i, pair in enumerate(pairs):
            x = LEFT+58+(i+.5)*spacing
            width = min(17, spacing*.31)
            for j, value in enumerate(pair):
                self.box(x+(j-1)*width, y(value), width-1, y(0)-y(value), [BLUE, TEAL][j])
            self.text(x-11, 432, labels[i], 8, MUTED, width=spacing-3)
        self.text(LEFT, 453, note, 9, MUTED)

    def returns(self, annual):
        y = self.axes(268, 420, [*annual.cumulative_cash, *annual.cumulative_pv],
                      [("Cumulative cash", BLUE), ("Discounted cumulative cash", TEAL)])
        last = int(annual.year.iloc[-1])
        for col, color in (("cumulative_cash", BLUE), ("cumulative_pv", TEAL)):
            path = self.c.beginPath()
            for i, value in enumerate(annual[col]):
                x = LEFT+58+(WIDTH-66)*i/last
                (path.lineTo if i else path.moveTo)(x, H-y(value))
                if col == "cumulative_cash" and (i % ceil(last/8) == 0 or i == last):
                    self.text(x+4, 437, str(i), 8, MUTED, right=True)
            self.c.setStrokeColor(HexColor(color))
            self.c.setLineWidth(2)
            self.c.drawPath(path)
        self.text(LEFT, 455, "Project year. Year 0 includes the net upfront purchase.", 9, MUTED)

    def scatter(self, data):
        y = self.axes(285, 458, [r["npv"] for r in data],
                      [("Selected", TEAL), ("Other feasible", BLUE), ("Excluded", GREY)])
        limit = max(r["investment"] for r in data) or 1
        for i in range(5):
            value = limit*i/4
            x = LEFT+58+(WIDTH-66)*i/4
            self.text(x+7, 475, f"{value:,.0f}" if limit >= 10 else f"{value:.3g}", 8, MUTED, right=True)
        for row in sorted(data, key=lambda r: r["status"] == "Selected"):
            x = LEFT+58+(WIDTH-66)*row["investment"]/limit
            chosen = row["status"] == "Selected"
            color = TEAL if chosen else BLUE if row["status"] == "Eligible" else GREY
            self.c.setFillColor(HexColor(color))
            self.c.setStrokeColor(HexColor(WHITE))
            self.c.setLineWidth(.7)
            self.c.circle(x, H-y(row["npv"]), 6 if chosen else 4, fill=1, stroke=1)


def period(c):
    return f"{c.start:%d %b %Y %H:%M} to {c.end:%d %b %Y %H:%M} UTC   /   {c.intervals:,} aligned intervals"


def assumptions_page(r: Report, c: RunContext, sizing=False):
    r.page("Model assumptions", period(c))
    b, pv, t, k = c.battery, c.system, c.tariff, c.costs
    site = f" at {c.site.latitude:g}°, {c.site.longitude:g}°" if c.site else ""
    data = [
        ("Demand profile", f"Household CSV • {num(c.demand_kwh)} kWh • {c.demand_minutes} min readings"),
        ("Weather", f"{c.source}{site} • {c.weather_minutes} min intervals"),
        ("Coverage", ("Shared dates only" if c.partial else "Full demand period") + " • End time exclusive"),
    ]
    if pv:
        limit = "unlimited" if pv.export_limit_kw is None else f"{pv.export_limit_kw:g} kW"
        data += [("PV and inverter", "Per equipment offer" if sizing else
                  f"{pv.capacity_kwp:g} kWp DC • {pv.inverter_kw:g} kW AC"),
                 ("Orientation", f"Tilt {pv.tilt_deg:g}° • Azimuth {pv.azimuth_deg:g}° from north • Export {limit}"),
                 ("Conversion", f"DC losses {pv.losses_pct:g}% • Inverter {pv.efficiency_pct:g}% • "
                  f"Temperature coefficient {pv.gamma_pct_c:g}%/°C")]
    if b:
        data += [("Battery", "Capacity and power per offer, including PV alone" if sizing else
                  f"{b.capacity_kwh:g} kWh • Charge {b.charge_kw:g} kW • Discharge {b.discharge_kw:g} kW"),
                 ("Stored energy", f"Minimum {b.min_pct:g}% • Initial {b.min_pct if sizing else b.initial_pct:g}% "
                  f"• Maximum {b.max_pct:g}%"),
                 ("Efficiency", f"Charge {b.charge_pct:g}% • Discharge {b.discharge_pct:g}%"),
                 ("Dispatch", "PV surplus charges storage. Discharge serves household deficits only.")]
    else:
        data.append(("Storage", "Disabled"))
    r.table(128, ("Physical inputs", "Applied setting"), data, [29, 71], left=(0, 1))
    y = 403
    if t:
        data = [("Standard rates", f"Import {t.import_rate:g} • Export {t.export_rate:g} per kWh • "
                 f"Standing charge {t.daily:g} per day"),
                ("Validity", f"{t.valid_from or 'Open start'} to {t.valid_to or 'open end'} • {t.zone}")]
        for i, band in enumerate(t.bands, 1):
            data.append((f"Override {i}", f"{band.days} {band.start} to {band.end} • "
                         f"Import {band.import_rate:g} • Export {band.export_rate:g} per kWh"))
        unit = "pence" if t.currency == "GBP" else "cents"
        y = r.table(y, ("Electricity tariff", f"Rates in {unit} ({t.currency})"), data, [29, 71], left=(0, 1))
    else:
        r.section(y+12, "Electricity bills disabled")
    if k and t:
        data = [
            ("Financial basis", f"{k.price_year} prices • {k.years} years • Real discount {k.discount_pct:g}%"),
            ("Capital costs", "Quoted separately for each offer" if sizing else
             f"PV and inverter {num(k.pv_cost)} • Battery {num(k.battery_cost if b else 0)}"),
            ("Installation and grant", f"Installation {num(k.installation)} • Grant {num(k.grant)}"),
            ("Annual maintenance", f"PV {num(k.annual_pv)} • Battery {num(k.annual_battery if b else 0)}"),
            ("Annual changes", f"PV decline {k.degradation_pct:g}% • Real import {k.escalation_pct:g}% • Export {k.export_growth:g}%"),
            ("Inverter replacement", f"{num(k.inverter_cost)} every {k.inverter_every} years"),
        ]
        if b:
            data.append(("Battery replacement", f"{num(k.replacement_cost)} every {k.battery_every} years"))
        r.table(y+18, ("Investment", f"Real {t.currency} • Installed systems only"), data, [29, 71], left=(0, 1))
        r.text(LEFT, 754, "Battery costs apply only with storage. Replacements at the project end are excluded.", 9, MUTED)
        r.text(LEFT, 769, "Annual projections repeat the reference chronology and carry stored energy forward.", 9, MUTED)
    else:
        r.text(LEFT, y+53, "Investment analysis disabled. No project cash flows have been assumed.", 10, MUTED)


def simulation_pdf(run: Analysis, context: RunContext) -> bytes:
    r = Report("Simulation")
    d = summary(run)
    r.page("Household energy balance", period(context))
    r.tiles([(name, num(d[field])) for name, field in (
        ("Demand / kWh", "demand_kwh"), ("PV / kWh", "pv_kwh"),
        ("Grid import / kWh", "import_kwh"), ("Grid export / kWh", "export_kwh"))])
    r.section(222, "Demand and solar generation")
    r.energy(run.balance.intervals)
    grid = [("Direct PV to home", num(d["direct_kwh"])), ("Grid import", num(d["import_kwh"])),
            ("Grid export / curtailed PV", f"{num(d['export_kwh'])} / {num(d['curtailed_kwh'])}")]
    if run.balance.battery:
        grid += [("Charge from PV", num(d["charge_kwh"])), ("Discharge to home", num(d["discharge_kwh"])),
                 ("Conversion losses", num(d["loss_kwh"])), ("Initial / final stored energy",
                  f"{num(d['soc_start_kwh'])} / {num(d['soc_end_kwh'])}")]
    y = r.table(476, ("Energy flows", "kWh"), grid, [65, 35])
    r.text(LEFT, y+21, f"Self-consumption {pct(d['self_consumption_pct'])}     /     "
           f"Self-sufficiency {pct(d['self_sufficiency_pct'])}", 11, TEAL, True)
    if run.tariff:
        r.table(y+34, (run.tariff.currency, "Grid only", "PV only", "System", "Savings"),
                [("Period bill", *(num(d[k]) for k in ("grid_bill", "pv_bill", "system_bill", "bill_saving")))],
                [24, 19, 19, 19, 19])
    if run.costs and not run.projection:
        r.text(LEFT, y+101, "NPV unavailable. Investment analysis needs one complete local year from midnight.", 9, MUTED)
    if run.projection:
        a = run.projection.annual
        r.page("Investment returns", f"{run.costs.years} years   /   {run.costs.price_year} {run.tariff.currency}   /   Grid-only baseline")
        r.tiles([("Net investment", num(d["investment"])), ("Net present value", num(d["npv"])),
                 ("Payback / years", d["simple_payback_year"] if d["simple_payback_year"] is not None else "Not reached"),
                 ("Discounted / years", d["discounted_payback_year"] if d["discounted_payback_year"] is not None else "Not reached")])
        r.section(222, f"Cash flows ({run.tariff.currency})")
        r.text(RIGHT, 222, f"NPV without positive export payments   {num(d['npv_without_income'])}",
               9, TEAL, True, True)
        r.returns(a)
        for start, stop in ((0, 12), (12, 40), (40, 51)):
            if start >= len(a):
                break
            if start:
                r.page("Annual cash flows", f"{run.costs.price_year} {run.tariff.currency}   /   Grid-only baseline")
            body = [(int(v.year), *(num(x) for x in (v.bill_saving, v.maintenance, v.replacements,
                                                     v.net_cash, v.present_value, v.cumulative_pv)))
                    for v in a.iloc[start:stop].itertuples()]
            r.table(130 if start else 479, ("Year", "Savings", "Upkeep", "Replacements", "Net cash", "Present value", "Cum. NPV"),
                    body, [8, 14, 13, 18, 15, 15, 17], highlight=len(body)-1 if stop >= len(a) else None)
    assumptions_page(r, context)
    return r.finish()


def optimisation_pdf(solution: Solution) -> bytes:
    c, s = solution.context, solution.search
    if not c:
        raise ValueError("Run optimisation again to include the assumptions.")
    r = Report("Optimisation")
    data = list(rows(solution))
    win = data[solution.winner]
    title = (f"{win['pv_kwp']:g} kWp PV with {win['battery_kwh']:g} kWh storage" if win["battery_kwh"]
             else f"{win['pv_kwp']:g} kWp PV alone" if win["pv_kwp"] else "Grid only")
    decision = s.decision
    r.page(title, f"{GOALS[decision.goal]}   /   {solution.years} years   /   {solution.price_year} {solution.currency}")
    r.tiles([("Tariff NPV", num(win["npv"])), ("Investment", num(win["investment"])),
             ("Year 1 savings", num(win["savings"])), ("Self-sufficiency", pct(win["sufficiency_pct"]))])
    r.section(233, f"Net investment (horizontal) and tariff NPV (vertical) in {solution.currency}")
    r.scatter(data)
    pick, best = solution.designs[solution.winner], solution.best("npv")
    stress = solution.best("npv_without_income")
    score = "npv_without_income" if decision.goal == "no_income" else "npv"
    eligible = [row[score] for row in data if row["status"] == "Eligible"]
    lead = ("Objective lead", num(max(0., win[score]-max(eligible))) if eligible else "Only feasible option")
    if decision.goal == "capital":
        lead = ("NPV given up", f"{num(best.npv-pick.npv)} of {num(decision.npv_allowance)} allowed")
    body = [
        ("Catalogue", f"{len(s.arrays)} PV offers x ({len(s.batteries)} battery offers + PV alone) + grid only"),
        ("Search coverage", f"{len(data)} evaluated • {solution.feasible_count} feasible • "
         f"{len(data)-solution.feasible_count} excluded"),
        ("Demand period", period(c)),
        ("Constraints", f"Budget {num(s.budget) if s.budget is not None else 'unlimited'} • "
         f"Minimum self-sufficiency {s.minimum_pct:g}%"),
        lead,
        ("Year 1 energy", f"Generated {num(win['generation_kwh'])} • Imported {num(win['import_kwh'])} "
         f"• Exported {num(win['export_kwh'])} kWh"),
        ("Selected hardware", f"Inverter {win['inverter_kw']:g} kW • Charge {win['charge_kw']:g} kW • "
         f"Discharge {win['discharge_kw']:g} kW"),
        ("Solver", "Pyomo + HiGHS • Optimum cross-checked against all feasible options"),
    ]
    if s.grid:
        body[0] = ("Capacity search", f"{len(s.arrays)} PV sizes x ({len(s.batteries)} battery sizes + PV alone) + grid only")
        for label, axis, unit in (("PV", s.grid.pv, "kWp"), ("Battery", s.grid.battery, "kWh")):
            if axis:
                body.append((label + " range", f"{axis.minimum:g} to {axis.maximum:g} {unit} • Step {axis.step:g} • "
                             f"{solution.currency} {axis.fixed:g} fixed + {axis.rate:g} per {unit}"))
        scope = "All capacity pairs were tested at the specified steps, including upper limits. Power limits stay fixed."
    else:
        scope = "Only listed equipment combinations were tested. Other capacities and dispatch policies are outside this search."
    r.table(504, ("Selection", "Evidence"), body, [26, 74], 19 if s.grid else 23, left=(0, 1))
    r.text(LEFT, 733, scope, 9, MUTED)
    r.text(LEFT, 752, "Minimum targets can require a negative NPV. See Export sensitivity for the comparison without income.", 9, MUTED)
    ordered = sorted(data, key=lambda d: (d["status"] != "Selected", -d["npv"]))
    for start in range(0, len(data), 26):
        block = ordered[start:start+26]
        r.page("Equipment comparison", f"Options {start+1} to {start+len(block)} of {len(data)}   /   "
               f"Financial results in {solution.currency}   /   Zero PV indicates grid only")
        body = [(d["status"], *(f"{d[k]:g}" for k in ("pv_kwp", "inverter_kw", "battery_kwh")),
                 *(num(d[k]) for k in ("investment", "bill", "sufficiency_pct", "npv"))) for d in block]
        r.table(132, ("Status", "PV kWp", "AC kW", "Bat. kWh", "Investment", "Yr 1 bill", "Self-suff. %", "NPV"),
                body, [23, 9, 9, 10, 13, 11, 12, 13], highlight=0 if start == 0 else None)
        r.text(LEFT, 756, "Selected first, then ordered by tariff NPV. The comparison CSV includes the full quote and power fields.", 9, MUTED)
    r.page("Export sensitivity", f"{GOALS[decision.goal]}   /   {solution.price_year} {solution.currency}")
    r.section(142, "How does the preferred size change?")
    choices = [("Selected", pick), ("Best tariff NPV", best), ("Best without income", stress)]
    r.table(161, ("Design", "PV kWp", "Bat. kWh", "Investment", "Tariff NPV", "No income NPV"),
            [(name, f"{d.array.kwp:g}" if d.array else "0", f"{d.storage.kwh:g}" if d.storage else "0",
              num(d.investment), num(d.npv), num(d.npv_without_income)) for name, d in choices],
            [24, 11, 12, 16, 16, 21], highlight=0)
    r.text(LEFT, 276, "Both benchmarks apply your budget and minimum targets. Zero PV means grid only.", 10)
    r.text(LEFT, 296, "The stress test removes positive export payments, retaining export charges and physical flows.", 10)
    r.text(LEFT, 316, "Discounted income is already in tariff NPV. A zero export limit instead curtails all residual surplus.", 10)
    r.section(363, "Selected system")
    r.table(382, ("Measure", "Value"), [
        ("Discounted export income over the project", num(pick.export_income_pv)),
        ("Year 1 electricity exported (kWh)", num(pick.export_kwh)),
        ("Year 1 curtailed PV (kWh)", num(pick.curtailed_kwh)),
        ("Year 1 on-site use / available PV", pct(pick.consumption_pct)),
        ("Minimum on-site use required", pct(decision.min_consumption_pct)),
    ], [70, 30])
    r.text(LEFT, 542, "On-site use includes charging energy. Neither exports nor curtailment count towards it.", 10)
    previous = solution.smaller_pv()
    if previous:
        r.section(591, f"Last PV step from {previous.array.kwp:g} to {pick.array.kwp:g} kWp")
        r.table(609, ("Change at fixed storage and inverter", solution.currency), [
            ("Additional investment", num(pick.investment-previous.investment)),
            ("Change in tariff NPV", num(pick.npv-previous.npv)),
            ("Change in NPV without income", num(pick.npv_without_income-previous.npv_without_income))
        ], [70, 30])
        if previous.violations(s):
            r.text(LEFT, 723, "The smaller design violates a search limit and is included for comparison only.", 10)
    assumptions_page(r, c, sizing=True)
    return r.finish()
