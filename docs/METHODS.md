[SolarLab](../README.md) / Methods

# From a meter reading to an investment decision

[Demand](#1-demand-and-time) · [PV](#2-available-solar-power) · [Storage](#3-energy-balance) · [Ratios](#4-performance-metrics) · [Bills](#5-tariff-accounting) · [Finance](#6-project-cash-flows) · [Sensitivity](#7-sensitivity) · [Sizing](#8-sizing)

Read alongside the [input and output guide](USER_GUIDE.md). All displayed percentages below become fractions in the equations unless a factor of 100 is shown. A subscript $t$ denotes a time interval and $y$ an operating year. Values remain unrounded in the calculation.

## 1. Demand and time

[Demand engine](../engine/demand.py) · [CSV adapter](../services/demand.py)

For a meter interval of $m_t$ minutes, let $h_t=m_t/60$ hours. Demand $D_t$ is AC consumption in kWh. Input can be energy or mean power $P_t$ in kW.

```math
D_t=P_t h_t,\qquad D=\sum_t D_t,\qquad
\bar P=\frac{D}{\sum_t h_t},\qquad P_{\max}=\max_t\frac{D_t}{h_t}
```

```math
w_t=\frac{D_t}{D},\qquad \sum_t w_t=1,\qquad D_t=w_t D\quad(D>0)
```

Zero demand has no normalised shape. A peak is an interval mean, so short spikes can be hidden. A 0.4 kWh reading over 30 minutes represents 0.8 kW.

Every timestamp is the start of a half-open interval. Convert to UTC, validate continuity and preserve leap days. For a bucket $B$ and interval $I_t$, the time in common is $\ell_{tB}$ hours. Uniform power within the interval gives

```math
E_B=\sum_t D_t\frac{\ell_{tB}}{h_t},\qquad
\bar P_B=\frac{E_B}{\sum_t\ell_{tB}},\qquad
s_B=100\frac{E_B}{\sum_{b\in\mathcal B}E_b}.
```

Choose buckets by UTC day or hour of day within the selected months. The hourly mean uses observed hours. The hourly share uses energy across the entire selected period. A partial hour contributes its actual duration. The seasons only filter the demand chart.

## 2. Available solar power

[Weather adapters](../services/solar.py) · [PV engine](../engine/solar.py)

The archive adapter shifts ERA5 preceding-hour radiation to interval starts. CSV uses UTC starts. Solar position comes from pvlib at interval midpoint, except for the supplied PVGIS irradiance offset. A typical year can be viewed independently. It cannot be paired with measured demand.

Let $\beta$ be tilt from horizontal, $\alpha$ roof azimuth clockwise from north, $z$ apparent solar zenith and $\phi$ solar azimuth. The cosine of incidence is

```math
c=\cos z\cos\beta+\sin z\sin\beta\cos(\phi-\alpha).
```

With direct normal $I_n$, diffuse horizontal $I_d$, global horizontal $I_g$ in W/m² and albedo $\rho=0.20$, the isotropic plane-of-array irradiance is

```math
G=I_n\max(0,c)+I_d\frac{1+\cos\beta}{2}+\rho I_g\frac{1-\cos\beta}{2}.
```

The direct term is zero when $z\ge90^\circ$. Horizontal arrays use $G=I_g$. Zero global irradiance forces zero output. Faiman temperature and the PVWatts DC calculation use ambient temperature $T_a$ in °C, wind $v$ in m/s, nameplate $K$ in kWp, coefficient $\gamma$ per °C and other DC loss fraction $L$.

```math
T_c=T_a+\frac{G}{25+6.84v},\qquad
P_{dc}=(1-L)\max\left(0,K\frac{G}{1000}[1+\gamma(T_c-25)]\right).
```

A coefficient entered as −0.4%/°C becomes −0.004 per °C. With inverter efficiency $\eta_i$ and AC limit $P_i$ in kW,

```math
P_{ac}=\min(P_i,\eta_i P_{dc}),\quad
G_t=P_{ac}h_t,\quad
E_{\mathrm{clip},t}=(\eta_i P_{dc}-P_{ac})h_t.
```

Here $G_t$ is available AC **energy** in kWh. Clipping already happened. The site export limit acts later. Specific yield is $\sum_t G_t/K$ in kWh/kWp. Plane irradiation is $\sum_t G(t)h_t/1000$ in kWh/m². Monthly generation sums interval energy. The hourly PV curve averages the corresponding regular power samples.

## 3. Energy balance

[AC balance and dispatch](../engine/balance.py)

Split both traces at the union of their UTC interval boundaries using the overlap rule in section 1. Use the entire demand period unless partial coverage is explicitly selected. Over a common window the split preserves both energy totals.

Let $Q$ be nominal kWh and $s_{\min},s_{\max},s_0$ the chosen state fractions. The internal stored-energy bounds and starting stock are

```math
S_{\min}=Qs_{\min},\quad S_{\max}=Qs_{\max},\quad S_0=Qs_0,\quad
Q_{\mathrm{usable}}=S_{\max}-S_{\min}.
```

One-way efficiencies $\eta_c,\eta_d$ give round-trip efficiency $\eta_c\eta_d$. Sizing starts at reserve. Simulation uses the configured initial fraction. With interval indices suppressed, direct PV $A$, surplus $U$ and deficit $F$ are

```math
A=\min(D_t,G_t),\qquad U=G_t-A,\qquad F=D_t-A.
```

Charge $C$ and discharge $B$ are measured on the AC side. Apply kW power limits $P_c,P_d$ and internal energy bounds.

```math
C=\min\left(U,P_c h_t,\frac{S_{\max}-S_t}{\eta_c}\right),\qquad
B=\min\left(F,P_d h_t,(S_t-S_{\min})\eta_d\right).
```

```math
S_{t+1}=S_t+\eta_c C-\frac B{\eta_d},\qquad
L_t=C(1-\eta_c)+B(1/\eta_d-1).
```

Only one of $U,F$ can be positive. For site export power limit $P_x$, import $M$, export $X$ and curtailment $R$ are

```math
M=F-B,\qquad X=\min(U-C,P_xh_t),\qquad R=U-C-X.
```

A blank limit means unrestricted export. Zero curtails all residual surplus. PV alone uses $C=B=0$. Grid-only imports all demand. Each interval must satisfy

```math
G_t+M+S_t=D_t+X+R+L_t+S_{t+1}.
```

For example, a half-hour site limit of 1 kW permits at most 0.5 kWh export. If 2 kWh remain after direct use and storage takes 0.5 kWh, the other 1 kWh is curtailed.

## 4. Performance metrics

The share of available generation consumed directly or sent to storage includes later storage losses. The share of demand supplied from the current period's solar excludes delivered opening energy $B_t^0$.

```math
\mathrm{SelfConsumption}=100\frac{\sum_t(A_t+C_t)}{\sum_t G_t}
```

```math
\mathrm{SelfSufficiency}=100\frac{\sum_t(A_t+B_t-B_t^0)}{\sum_t D_t}
```

Opening stock is attributed first. Initialise $H_0=(S_0-S_{\min})\eta_d$, then $B_t^0=\min(H_t,B_t)$ and $H_{t+1}=H_t-B_t^0$. Neither ratio is defined with a zero denominator. Curtailed energy never counts as on-site use. There is no imposed year-end state or terminal energy credit.

## 5. Tariff accounting

[Tariff engine](../engine/tariffs.py)

Input uses pence or cents. All calculated prices use major currency units. For the $m_t$ elapsed minutes in interval $t$, look up the local import and export rates $p_m,q_m$ and the actual number of minutes $n_m$ in each minute's civil day. Let $f$ be the daily charge in minor units.

```math
p_t=\frac{\sum_m p_m}{100m_t},\qquad
q_t=\frac{\sum_m q_m}{100m_t},\qquad
f_t=\sum_m\frac{f}{100n_m}.
```

This treats power as uniform inside the interval, handles time bands and charges one full standing fee on 23-, 24- and 25-hour local days. Compare grid, PV and installed configurations on identical dates.

```math
\mathrm{Bill}=\sum_t(p_t M_t+f_t-q_t X_t),\qquad
\mathrm{Saving}=\mathrm{Bill}_{grid}-\mathrm{Bill}_{system}.
```

A negative export price incurs a charge. High export receipts can produce a negative bill. The physical controller does not react to prices.

## 6. Project cash flows

[Finance engine](../engine/finance.py)

Use one continuous local reference year. Repeat its dates and apply annual AC decline $d$, real import growth $g_p$ and real export growth $g_q$. Rates in year one are the loaded rates. Blank export growth follows import growth.

```math
G_{t,y}=G_t(1-d)^{y-1},\quad p_{t,y}=p_t(1+g_p)^{y-1},\quad q_{t,y}=q_t(1+g_q)^{y-1}.
```

Re-dispatch using available generation after decline and carry the ending stock into the next year. Apply the site limit anew. Reference and project standing charges cancel. Let $J$ be net upfront expenditure, $O_y$ maintenance, $R_y$ scheduled replacements and $r$ real discount rate.

```math
J=C_{PV}+C_{battery}+C_{installation}-\mathrm{grant},\qquad CF_0=-J
```

```math
CF_y=\sum_t[(D_t-M_{t,y})p_{t,y}+X_{t,y}q_{t,y}]-O_y-R_y
```

```math
V=\mathrm{NPV}=\sum_{y=0}^{N}\frac{CF_y}{(1+r)^y}.
```

Equipment $j$ with cycle $k_j$ incurs replacement cost in year $y$ only when $y$ is a positive multiple of $k_j$ and $y<N$. Battery costs apply only to installed storage. Grid-only has zero project cost and NPV. No financing, salvage, general inflation or battery fade is modelled.

For cumulative discounted cash $F_y(r)=\sum_{j=0}^{y}CF_j/(1+r)^j$, payback is the earliest year $y$ for which all remaining $F_k(r)$ are non-negative. Use $r=0$ for simple payback. If the condition never holds the result is unreached. A late replacement can delay payback.

**Arithmetic check.** With 110 paid initially, annual savings of 110, maintenance of 10 and 10% discount over two years, NPV is $-110+100/1.1+100/1.1^2=63.55$ rounded.

## 7. Sensitivity

[Sensitivity engine](../engine/sensitivity.py)

For $n$ evenly spaced cases from $a$ to $b$, evaluate $x_i=a+i(b-a)/(n-1)$ for $i=0,\ldots,n-1$. Include the exact reference once even when outside the range. The change is $Y(x_i)-Y(x_{ref})$, in percentage points for percentage metrics. Demand scaling multiplies each reading by the selected percent divided by 100. Capacity sweeps hold quoted costs fixed. Sweep one variable at a time. This does not capture interactions or probability distributions.

## 8. Sizing

[Range generation](../engine/sizing.py) · [Batched dispatch](../engine/range_dispatch.py) · [Optimisation](../engine/optimisation.py)

Generate each positive size on the requested axis, including the maximum even after a short last step. For technology $j$ and size $k$ the range price is $C_j(k)=C_{fixed,j}+c_j k$. Quote mode instead supplies each equipment price directly. With $n_P$ PV choices and $n_B$ storage choices,

```math
n_{\mathrm{options}}=1+n_P(1+n_B).
```

The leading one is grid-only. PV alone is a separate option at each array size. No standalone battery can charge under this controller. Batching accelerates chronological storage calculations without sampling capacities. A batched battery winner is checked against the single-system engine.

Each design $i$ has simulated tariff NPV $V_i$, investment $J_i$ and first-year energy metrics. The feasible set $\mathcal F$ applies the optional net budget and minimum self-sufficiency and self-consumption. Positive on-site targets exclude zero generation. Let $x_i$ indicate selection.

```math
x_i\in\{0,1\},\quad \sum_i x_i=1,\qquad x_i=0\ \text{for }i\notin\mathcal F.
```

**Tariff objective.** Maximise $\sum_i V_i x_i$. Let its best feasible value be $V^*$.

**No-income objective.** Split positive prices from negative prices before averaging each interval. Discount the positive payments already included in the tariff NPV.

```math
q_t^+=\frac{\sum_m\max(q_m,0)}{100m_t},\quad
P_i^+=\sum_{y=1}^{N}\frac{(1+g_q)^{y-1}\sum_t X_{i,t,y}q_t^+}{(1+r)^y}.
```

Maximise $\sum_i (V_i-P_i^+)x_i$. This leaves signed export charges and physical dispatch unchanged. Setting a zero *site limit* changes physical flows instead.

**Minimum investment objective.** With absolute allowance $\epsilon$ in major currency units, minimise $\sum_i J_i x_i$ subject to $\sum_i V_i x_i\ge V^*-\epsilon$. Compare the two benchmark winners before applying this floor.

HiGHS must return optimal termination. A direct ranking checks the selected objective independently. NPV ties within $10^{-7}$ currency units favour lower outlay. Capital ties favour higher tariff NPV. Remaining ties follow input order. An infeasible study has no recommendation. Compare the change in NPV at the previous PV step holding storage fixed to see the contribution of the last increment.

[Worked export scenarios and research sources](optimisation-research.md) · [Tests with hand-calculated optima](../tests/test_optimisation.py)
