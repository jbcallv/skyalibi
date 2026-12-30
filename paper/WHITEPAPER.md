# SkyAlibi: Cross-Carrier Causal Auditing of Airline "Weather Delay" Attribution in U.S. Federal Filings

**Whitepaper — Empirical & Computational Audit (2019 & May 2021 – December 2025)**  
**Repository & Reproducible Artifacts:** `https://github.com/jbcallv/skyalibi`  
**Audit Log:** [DECISIONS.md](../DECISIONS.md) | **Data Scope:** 26,354,274 U.S. domestic flights across the 60 busiest airports

---

## Executive Summary

When a U.S. flight is delayed three hours or canceled, a single self-reported label decides whether passengers receive meal vouchers, overnight hotel rooms, and rebooking assistance—or nothing. Under U.S. Department of Transportation (DOT) rules, airlines are financially accountable for **Air Carrier** disruptions (crew shortages, maintenance, scheduling) but shielded when they attribute disruptions to **Extreme Weather** or the **National Aviation System (NAS)**. In October 2024, the DOT Office of Inspector General (Report `AV2025003`) warned that the Bureau of Transportation Statistics (BTS) lacks formal procedures to verify carrier-reported delay causes and that more than half of carrier NAS claims fail to match FAA air-traffic records. Yet no flight-level causal audit has measured how individual U.S. airlines attribute delays and cancellations when competing carriers on the exact same route take off cleanly.

**SkyAlibi** audits **26.35 million U.S. domestic flights** by joining BTS Marketing Carrier records in exact UTC against four independent physical and operational ground-truth feeds: **NOAA/IEM ASOS/METAR** airport weather observations, **Aviation Weather Center (AWC) Convective SIGMET** en-route storm polygons, the **FAA ATCSCC Ground Stop & Ground Delay Program (GDP)** archive, and the **FAA Civil Aircraft Registry** (`Tail_Number` equipment class and prior-leg propagation). Rather than discarding everyday flying weather—or relying on raw rankings skewed by hub geography—we partition all **21.04 million non-propagated flights** into four exogenous physical weather tiers and compare competing carriers **head-to-head inside identical `(Date × Origin × Destination × 2-Hour UTC × Aircraft Class)` cells**.

**Five core findings emerge:**

1. **Three out of four "weather" excuses in everyday flying weather occur while every rival on the same route takes off cleanly.** In warm marginal flyable weather (`10.1M` flights—overcast, light rain, breezy winds, or distant convection with zero FAA ground stops or delay programs), **`74.2%`** of matched weather-coded disruptions (`88.9%` on spotless blue-sky days) occurred while *every* competing carrier flying the identical route, 2-hour window, and aircraft class operated with zero weather delay or cancellation.
2. **Airlines rarely fabricate weather under cloudless skies—they use *mild, flyable weather* as an alibi.** Once everyday marginal weather provides plausible cover, excess weather attribution jumps sharply and splits the Big Four legacy carriers wide open:
   - **Allegiant (`+7.83/1k`, $q=0.005$)**, **Frontier (`+4.05/1k`, $q=5.6\times 10^{-9}$)**, and **Spirit (`+3.08/1k`, $q=0.0003$)** blame weather at **1.6× to 2.4×** the rate of matched rivals on identical warm marginal-weather flights (`9.35`, `5.59`, and `5.49` "lone weather blamer" events per 1,000 flyable flights).
   - Among the Big Four, **American Airlines** is the textbook marginal-weather alibi carrier: clean under cloudless skies (`-0.05/1k`), yet jumping to **`+1.18/1k`** in warm marginal weather ($q=6.8\times 10^{-5}$), **`+1.63/1k`** on **first-wave morning flights** with overnight-rested crews ($q=1.1\times 10^{-5}$), **`+1.36 pp`** higher weather share of disrupted flights ($q=4\times 10^{-6}$), **`+6.35/1k`** under active FAA flow control (`+3.40/1k` inside shared hubs), and **`3.30/1k`** lone weather blamer rate (`2,294` flights—58% above Delta, United, and Southwest).
   - Conversely, **United (`-1.21/1k`)**, **Delta (`-1.15/1k`)**, **Alaska (`-0.84/1k`)**, **JetBlue (`-0.84/1k`)**, and **Southwest (`-0.65/1k`)** consistently attribute *less* to weather than rivals in flyable marginal weather.
3. **Eight of ten U.S. airlines shifted 3-hour+ delays and cancellations *out of* "Airline Fault" and *into* "Weather" right after the September 2, 2022 DOT payout rule took effect.** On 3-hour+ delays and cancellations in flyable warm weather—the exact threshold where DOT's September 2022 Customer Service Dashboard made meal vouchers and overnight hotels legally enforceable—industry-wide Airline-Fault attribution dropped from `69.0%` (`67.4%` in pre-COVID 2019) to `62.6%` (`2022–2024`) and `58.0%` (`2024–2025`), while short `15–179 min` delays (which trigger zero payouts) showed *no* upward weather shift (`1.08% → 0.89%`). **Spirit** (`+21.1 pp` weather share, `-26.4 pp` carrier share), **Frontier** (`+9.1 pp` weather, `-11.4 pp` carrier; jumping from `-0.06/1k` pre-rule to `+5.83/1k` post-rule in matched excess), **Allegiant** (`+8.2 pp`), **Alaska** (`+6.2 pp`), **Delta** (`+6.0 pp`), and **American** (`+4.8 pp`) all shifted toward weather; only **United (`-8.8 pp`)** and **Southwest (`-6.0 pp`)** moved in the opposite direction.
4. **A 10× larger "Unmatched NAS" loophole.** On flyable flights with **zero FAA ground stops or delay programs**, **Allegiant (`+36.7/1k`)**, **Alaska (`+27.1/1k`)**, **Frontier (`+24.1/1k`)**, and **Spirit (`+22.9/1k`)** log roughly double the rate of `Weather + Unmatched NAS` disruptions as matched competitors—providing carrier-level receipts for OIG `AV2025003`.
5. **Within-operator regional smoking gun (SkyWest at LAX).** The exact same regional carrier (**SkyWest `OO`**), flying identical regional jets out of LAX under clear skies, coded **`20.66/1k`** flights as weather delays when operating under **Delta's brand** (`56.6/1k` in 2021; `37.7/1k` in 2022)—versus **`0.0–2.9/1k`** flying the exact same West Coast routes for United, American, and Alaska—before collapsing **93%** immediately after Delta opened its new LAX Terminal 3 in mid-2022.

All headline findings replicate across both nonparametric **Cochran–Mantel–Haenszel (CMH) overlap-weighted matching** and **network-consistent Absorbed High-Dimensional Fixed-Effects (HDFE)** models (plus fixed-effects PPML), survive strict **first-wave morning** (overnight crew), **above-freezing** (no de-icing), and **no-24h-prior-storm** (no hurricane cleanup) filters, and pass a **500-replicate cluster-preserving carrier permutation test** with `0.007/1k` null bias and `4.80%` empirical Type-I error at $\alpha = 0.05$.

---

## 1. The Problem: Self-Reported Excuses Without Ground-Truth Verification

Under 14 CFR Part 234, major U.S. carriers self-report flight disruption causes to BTS across five buckets: **Air Carrier** (controllable maintenance, crew, fueling, scheduling), **Extreme Weather** (actual or forecasted severe weather preventing operation), **National Aviation System / NAS** (non-extreme weather, airport ops, volume, ATC), **Late-Arriving Aircraft**, and **Security**. Cancellations carry single-letter codes (`A` Carrier, `B` Weather, `C` NAS, `D` Security).

This framework creates an asymmetric financial incentive: controllable (`Air Carrier`) disruptions trigger legally enforceable DOT Customer Service Dashboard commitments (meal vouchers at 3+ hours for all 10 major carriers; overnight hotels and ground transport for 9 of 10 since September 2, 2022) and tarnish public rankings. Attributing the same disruption to `Weather` or `NAS` shields the carrier from both.

Prior economics literature documented *timestamp* gaming around the 15-minute arrival cutoff (Forbes, Lederman, & Tombe, *AEJ: Micro* 2015) and *ex-ante* schedule padding (Forbes, Lederman, & Yuan, *RIO* 2019), while DOT OIG Audit `AV2025003` (October 2024) exposed BTS's lack of formal cause verification and >50% BTS-vs-FAA NAS "no-match" rates. Yet nobody has conducted a flight-level causal audit measuring excess carrier weather attribution against objective meteorological, airspace, aircraft-capability, and competitor counterfactuals.

---

## 2. Data & Causal Design: Preempting Every Airline Counterargument

Simple weather audits fail immediately because hub geography and legitimate operational limits create massive confounding. In raw unadjusted BTS data (`B0`), **American** (`23.5/1k`) looks worst and **United** (`17.0/1k`) looks fourth worst simply because Dallas, Charlotte, Miami, Chicago, and Newark sit in storm corridors.

To eliminate every legitimate excuse an airline dispatcher, pilot, or economist can raise, we integrate five live-verified public datasets across **January–December 2019** and **May 2021–December 2025** (excluding COVID-19 schedule collapses `2020-03`–`2021-04` and two documented FAA blank-archive dates `2025-08-24/25`; full schema decisions `D-1.1`–`D-4.6` in [DECISIONS.md](../DECISIONS.md)):

- **BTS Marketing Carrier On-Time Performance** (`26,354,274` flights among Top-60 U.S. airports, converted to exact UTC via airport IANA timezones and `CRSElapsedTime`; exposes both `Marketing_Airline_Network` and regional `Operating_Airline`).
- **NOAA / IEM ASOS & METAR** (`360` airport-year feeds of visibility, cloud ceiling, wind/gust, precipitation, freezing/frost temperature, and hazard weather codes).
- **AWC Convective SIGMET Polygons** (`343,164` polygons intersected against 50 nm and 100 nm buffered great-circle routes across every flight's spanned hours).
- **FAA ATCSCC Ground Stop & GDP Archive** (`68,808` programs at Top-60 airports, Zenodo `10.5281/zenodo.25771332`, buffered `-120m/+60m` to absorb post-GDP recovery queues).
- **FAA Releasable Civil Aircraft Registry** (`320,225` tail numbers mapped to exact seat count and equipment class: `mainline_narrowbody`, `mainline_widebody`, `regional_jet`, `turboprop`).

![Pipeline architecture and share of weather claims while rivals flew cleanly](figures/fig1_pipeline_and_tiers.png)
*Figure 1: (A) End-to-end cross-carrier matched causal audit pipeline covering 26.35M U.S. domestic flights. (B) Percentage of matched weather-coded disruptions occurring while every competing airline on the identical route, 2-hour window, and aircraft class took off with zero weather delay or cancellation (`results/alibi_tier_summary.csv`).*

### Neutralizing the Twelve Key Threats to Validity
1. **Late-inbound aircraft cascades:** Chain every `Tail_Number` chronologically across *all* U.S. airports before filtering to Top 60; exclude any flight whose prior leg arrived $\ge 15$ minutes late or had prior weather delay (`21.04M` non-propagated flights retained).
2. **Destination storms & en-route thunderstorms:** Match competing carriers inside the **exact same `(Date × Origin × Dest × 2-Hour UTC × Aircraft Class)` cell**, so rivals face the identical origin, destination, and en-route airspace.
3. **Regional-jet operating minimums:** Exact-match on aircraft class so CRJs/ERJs are compared only to regional jets, and narrowbodies only to narrowbodies.
4. **Clear-sky winter wing de-icing:** Separate **above-freezing (`tmpf > 36°F`, non-frost)** weather (`Tier 0`, `Tier 1a`) from freezing-temp regimes (`Tier 1b`) so legitimate frost de-icing never contaminates warm-weather estimates.
5. **Unobservable crew cascades (different tail number):** BTS omits crew IDs. We isolate **First-Wave Morning Departures (`05:00–08:30` local, overnight-parked aircraft)** where FAA Part 117 requires $\ge 10$ hours overnight crew rest at origin.
6. **Baseline mechanical-reliability differences:** Pair unconditional weather rates per 1,000 flights with the **Conditional Weather-Share Gap** among *disrupted* flights only (`ArrDelay >= 15` or `Cancelled`): worse mechanical reliability raises `CarrierDelay` and *lowers* weather share under honest reporting.
7. **Delay vs. cancellation substitution & multi-cause splitting:** Audit joint **dominant-cause** weather disruptions (`WeatherDelay >= 15` and `WeatherDelay >= CarrierDelay`, or `CancellationCode = B`) alongside separate delay and cancellation breakdowns.
8. **Post-hurricane cleanup carryover:** Layer-6 sensitivity strips all flights with severe METAR or FAA weather TMIs in the prior 24 hours plus nationwide mega-storm dates (Hurricanes Ian/Milton, Winter Storm Elliott).
9. **Network reference-group bias & storm-day clustering:** Pair nonparametric **CMH overlap-weighted matching** (3-day block cluster bootstrap, $B=1{,}000$, Benjamini–Hochberg FDR) with globally network-consistent **Absorbed HDFE** (`max` of Date-clustered and two-way `(Origin, Date)/(Dest, Date)` SEs) and fixed-effects **PPML**.

---

## 3. Core Empirical Findings

### 3.1 The "Weather Alibi" Gradient: Mild Weather Unlocks Massive Carrier Divergence

Partitioning all `21.04M` non-propagated flights purely by exogenous physical weather exposes why focusing only on blue-sky days misses most of the story (`results/alibi_weather_gradient_cmh.csv`, `results/alibi_hdfe_tiers.csv`, `results/alibi_competitor_flew_by_carrier.csv`):

| Carrier | Tier 0: Spotless Clear (/1k) | **Tier 1a: Warm Marginal "Alibi" (/1k)** | Tier 2: FAA Flow Control (/1k) | First-Wave Warm Flyable (/1k) | Disrupted Wx Share Gap (pp) | **Lone Weather Rate (All Rivals Flew Clean, /1k)** |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Allegiant (`G4`)** | +1.87 *(NS)* | **+7.83** *(q=0.005)* | +9.94 *(NS)* | -2.08 *(n=468)* | +1.70 *(NS)* | **9.35** *(97.5% lone)* |
| **Frontier (`F9`)** | **+2.37** | **+4.05** *(q<10⁻⁸)* | +3.28 *(NS)* | +0.03 *(NS)* | **+3.06 pp** | **5.59** *(1,079 flights)* |
| **Spirit (`NK`)** | **+2.15** | **+3.08** *(q=0.0003)* | **+12.98** *(q<10⁻⁴)* | **+4.00** *(q=10⁻⁵)* | **+2.73 pp** | **5.49** *(1,521 flights)* |
| **American (`AA`)** | -0.05 *(NS)* | **+1.18** *(q<10⁻⁴)* | **+6.35** *(q<10⁻⁶)* | **+1.63** *(q=10⁻⁵)* | **+1.36 pp** | **3.30** *(2,294 flights)* |
| **Hawaiian (`HA`)** | **+1.43** | **+1.17** *(q=0.007)* | +2.65 *(NS)* | **+2.39** *(q=0.026)* | **+1.25 pp** | 1.54 *(93.0% lone)* |
| **Southwest (`WN`)** | **-0.46** | **-0.65** *(q=0.020)* | +2.46 *(NS)* | **-0.85** *(q=0.002)* | **-0.89 pp** | 2.01 |
| **JetBlue (`B6`)** | -0.30 *(NS)* | **-0.84** *(q=0.019)* | **-7.05** *(q<10⁻¹⁰)* | -0.12 *(NS)* | **-1.28 pp** | 2.25 |
| **Alaska (`AS`)** | **-1.02** | **-0.84** *(q=10⁻⁵)* | **+4.32** *(q=0.001)* | **-0.67** *(q=0.037)* | **-0.91 pp** | **1.38** *(lowest)* |
| **Delta (`DL`)** | +0.13 *(NS)* | **-1.15** *(q<10⁻⁷)* | **-6.94** *(q<10⁻¹²)* | -0.49 *(NS)* | **-1.31 pp** | 2.08 |
| **United (`UA`)** | **-1.04** | **-1.21** *(q<10⁻⁴)* | **-2.06** *(q=0.049)* | **-1.81** *(q<10⁻⁹)* | **-0.97 pp** | 2.09 |

![Weather alibi gradient and direct lone weather blamer rate](figures/fig2_weather_alibi_gradient.png)
*Figure 2: (A) Matched excess weather attribution per 1,000 flights in Spotless Clear (Tier 0) vs. Warm Marginal Flyable Weather (Tier 1a, 2.18M matched flights; 95% 3-day block-cluster CIs). (B) Direct rate of weather-coded disruptions where every matched competitor on the identical route, 2-hour window, and aircraft class took off cleanly (`results/alibi_weather_gradient_cmh.csv`, `results/alibi_competitor_flew_by_carrier.csv`).*

**What stands out immediately:**
- **American Airlines (`AA`)** is the clear legacy outlier. Clean under cloudless blue skies (`-0.05/1k`), American jumps sharply the instant mild flyable weather offers cover (`+1.18/1k` in Tier 1a; `+0.88/1k` HDFE), persists strongly on **first-wave morning departures** (`+1.63/1k`, `3.71` vs. competitors' `2.00/1k`), blames **`+1.36 pp` more of its disrupted flights** on weather, and jumps to **`+6.35/1k`** under active FAA flow control (`+3.40/1k`, $q=0.018$, even when restricted strictly to shared competitive hubs `ORD/DEN/LAX/JFK/LGA/BOS/PHX/SFO/SEA`).
- **All three ultra-low-cost carriers (Allegiant, Frontier, Spirit)** sit at the top of warm marginal-weather excess (`+7.83`, `+4.05`, and `+3.08/1k`, all replicated identically in network-consistent HDFE at `+7.80`, `+4.06`, and `+2.99/1k`). **Spirit** exhibits the cleanest direct substitution signature: while blaming weather **`+2.87/1k` more** overall (`+4.00/1k` first-wave; `+12.98/1k` under FAA GDPs), it simultaneously reports **`-11.76/1k` fewer controllable `Carrier` disruptions** than competitors ($q<10^{-15}$). **Frontier's** excess is driven overwhelmingly by **advance unassigned-tail (`Tail_Number = NULL`) `Code B` cancellations** (`+2.77/1k` overall flyable cancels vs. `-0.58/1k` on tail-assigned clear-sky cancels).
- **Delta, United, JetBlue, and Southwest** consistently attribute *less* to weather than matched peers across marginal and moderate weather.

### 3.2 Crew-Cascade Control & The 10× Larger Unmatched-NAS Loophole

![First-wave morning flights and the 10x larger unmatched-NAS loophole](figures/fig3_safeguards_and_unmatched_nas.png)
*Figure 3: (A) Matched excess weather attribution restricted to first-wave morning departures (`05:00–08:30` local, overnight-parked aircraft & rested crew; `results/alibi_weather_gradient_cmh.csv`). (B) Matched excess `Weather + Unmatched NAS` disruptions on flyable flights with zero FAA Ground Stop or GDP—an order of magnitude larger than extreme-weather codes alone.*

Even when restricted to overnight-rested **first-wave morning flights** (`379,660` matched warm-flyable departures), **Spirit (`+4.00/1k`)** and **American (`+1.63/1k`)** remain strongly positive while **United (`-1.81/1k`)**, **Southwest (`-0.85/1k`)**, and **Alaska (`-0.67/1k`)** remain negative. (Frontier's first-wave gap drops to `0.03/1k`, confirming its anomaly concentrates in mid/late-day advance cancellations.)

Meanwhile, broadening the lens to **Unmatched NAS** (non-controllable `NAS` claims with zero FAA Ground Stop or GDP) reveals an order-of-magnitude larger divergence: **Allegiant (`+36.7/1k`)**, **Alaska (`+27.1/1k`)**, **Frontier (`+24.1/1k`)**, and **Spirit (`+22.9/1k`)** report nearly double the rate of competitors on identical flyable flights. **Alaska's** split is striking: the *lowest* lone extreme-weather rate in America (`1.38/1k`), paired with the *second-highest* unmatched-NAS rate (`+27.1/1k`).

### 3.3 Before vs. After the September 2, 2022 DOT Compensation Rule—and the SkyWest-LAX Natural Experiment

Did making meal vouchers (`3+ hour` controllable delays) and overnight hotels legally DOT-enforceable on **September 2, 2022** shift how airlines code disruptions? Testing the exact **3-hour+ delay / cancellation payout threshold** in flyable warm weather (`results/alibi_policy_threshold_shift.csv`, `results/alibi_policy_era_cmh.csv`) uncovers a sharp threshold-specific shift:

- **Internal Placebo (Short 15–179 min Delays, Zero Payouts):** Industry-wide weather share *declined* after September 2, 2022 (`1.08% → 0.89%`).
- **Payout-Eligible Disruptions (3-Hour+ Delays & Cancellations):** Industry-wide Airline-Fault (`Carrier`) share fell from **`69.0%`** pre-rule (`67.4%` in pre-COVID 2019) to **`62.6%`** (`Sep 2022–Oct 2024`) and **`58.0%`** (`Nov 2024–Dec 2025`, after DOT's automatic cash-refund rule), while `Weather` share jumped (`20.3% → 22.6%`) and `Unmatched NAS` climbed (`31.9/1k` in 2019 → `36.4/1k` pre-rule → `39.4/1k` post-rule).
- **8 of 10 Carriers Shifted Out of `Carrier` and Into `Weather`:** **Spirit (`+21.1 pp` weather / `-26.4 pp` carrier)**, **Frontier (`+9.1 pp` / `-11.4 pp`)**, **Allegiant (`+8.2 pp` / `-20.3 pp`)**, **Alaska (`+6.2 pp` / `-12.1 pp`)**, **Delta (`+6.0 pp` / `-6.7 pp`)**, **American (`+4.8 pp` / `-17.4 pp`)**, **Hawaiian (`+3.0 pp`)**, and **JetBlue (`+2.8 pp` / `-15.2 pp`)**. Only **United (`-8.8 pp` weather / `+3.7 pp` carrier)** and **Southwest (`-6.0 pp` / `+1.0 pp`)** moved in the opposite direction.
- **Head-to-Head Matched Shifts Across Regulatory Eras:** Subtracting out industry-wide post-COVID staffing recovery via exact matched CMH cells confirms sharp carrier-specific structural jumps: **Frontier** surged from **`-0.06/1k`** pre-dashboard to **`+5.83/1k`** post-dashboard (`+3.37/1k` in 2024–2025); **Spirit** doubled from **`+2.23/1k`** to **`+4.32/1k`** post-dashboard (before dropping to `0.0` during late-2024–2025 restructuring); **American** tripled from **`+0.46/1k`** to **`+1.47/1k`** after October 2024; and **Southwest** flipped from **`+1.24/1k`** pre-dashboard to **`-1.77/1k`** post-dashboard following its December 2022 meltdown and \$140M DOT penalty.

![Post-DOT payout rule shift and SkyWest-LAX natural experiment](figures/fig4_policy_shift_and_skywest.png)
*Figure 4: (A) Post-September 2022 vs. pre-September 2022 shift in Weather vs. Carrier-Fault attribution shares on payout-eligible 3h+ delays and cancellations in flyable warm weather (`results/alibi_policy_threshold_shift.csv`). (B) Within-operator natural experiment: identical regional airline SkyWest (`OO`) flying out of LAX under clear skies coded up to `56.6/1k` weather delays under Delta's brand in 2021–2022 vs. `0–2.9/1k` for United, American, and Alaska, collapsing 93% immediately after Delta opened its new LAX Terminal 3 in mid-2022 (`results/skywest_lax_annual.csv`).*

**The Within-Operator Regional Smoking Gun:** Even though Delta is one of the most conservative mainline carriers on weather cancellations (`-1.60/1k` in flyable weather), auditing regional codeshares (`results/within_operator_regional_audit.csv`, `results/skywest_lax_annual.csv`) exposes an extraordinary natural experiment. **SkyWest (`OO`)** operates identical regional jets for four major brands. Under strict clear skies, SkyWest coded **`6.57/1k`** weather disruptions (`6.28/1k` delays) when operating for **Delta**, versus **`2.11/1k`** for United, **`1.98/1k`** for American, and **`1.60/1k`** for Alaska. At **LAX**, SkyWest-for-Delta hit **`20.66/1k`** (`56.6/1k` in 2021, `37.7/1k` in 2022) on clear West Coast routes (`LAX→PDX 83.7/1k`, `LAX→SFO 43.7/1k`, `LAX→LAS 37.0/1k`) while SkyWest flying the exact same routes for United, American, and Alaska coded `0–3/1k`. Immediately after Delta opened its new LAX Terminal 3 headhouse in mid-2022 (ending remote bus-gate construction congestion), SkyWest-for-Delta's clear-sky weather delays dropped **93%** to `1.4–2.9/1k` across 2023–2025—directly illustrating how localized terminal/ramp congestion can be misrouted into federal weather codes under specific brand contracts.

---

## 4. Falsification Receipts, Sensitivity & Honest Limitations

![Randomization inference placebo and naive vs causal rank reversal](figures/fig5_falsification_and_reversal.png)
*Figure 5: (A) 500-replicate date-block carrier permutation test across 3.63M matched warm-flyable flights (`results/alibi_permutation_check.csv`): null mean bias is `0.007/1k` and empirical Type-I error at $\alpha=0.05$ is `4.80%`. (B) Why naive raw BTS rankings (`B0`) mislead: United sits near the middle-high of raw weather rates due to hub climate (`17.0/1k`) yet is the most conservative carrier in matched warm-marginal weather (`-1.21/1k`).*

- **Cluster-Preserving Permutation Placebo (500 date-block reps):** Passes cleanly on both spotless clear skies (`4.96%` empirical Type-I error, `0.011/1k` bias) and all 3.63M matched warm-flyable flights (`4.80%` empirical Type-I error, `0.007/1k` bias).
- **Top-100 Severe-Weather Storm Days:** During genuine hurricanes and blizzards (`FAA WX GS >= 3h` + `Severe METAR >= 6h`), clear-sky/marginal outliers Frontier (`-8.6%`, $q=0.47$) and Spirit (`+4.4%`, $q=0.76$) show **zero excess** vs. peers, and rank correlation with clear-sky gaps is null ($\rho=0.31$, $p=0.46$).
- **Layer-6 Quiet-Day & Specification Robustness:** Removing all prior-24h severe-weather airport-days and nationwide mega-storm recovery days (Hurricanes Ian/Milton, Winter Storm Elliott), changing matching windows (`1h`/`2h`/`3h`), widening SIGMET buffers (`100 nm`), and switching between CMH, ATT, HDFE, and fixed-effects PPML leave the carrier hierarchy unchanged (`results/sensitivity_sweeps_cmh.csv`, `results/ppml_fe_crosscheck.csv`).

### Honest Scientific Limitations (What This Audit Does *Not* Prove)
1. **Attribution Anomaly vs. Legal Proof of Intent:** Federal BTS filings do not reveal internal dispatcher notes or corporate directives. Our causal receipts establish *statistically anomalous excess weather attribution* and *economic-threshold substitution* that cannot be explained by origin/destination weather, en-route convection, FAA holds, equipment limits, de-icing, or inbound aircraft propagation—not direct legal proof of individual malicious intent.
2. **Unobservable Midday Crew Cascades:** BTS tracks aircraft (`Tail_Number`) but not flight crews. While our **First-Wave Morning** stratum cleanly bounds crew cascades (confirming Spirit `+4.00/1k` and American `+1.63/1k`), midday/evening differences can still contain some legitimate cross-tail crew-weather exposure.
3. **Post-COVID Staffing Confounder in Raw Pre/Post Shares:** Part of the industry-wide decline in `Carrier` share after 2022 reflects post-pandemic staffing normalization; however, `Carrier` share on 3h+ disruptions fell **9.4 percentage points below normal pre-COVID 2019**, while short non-payout delays showed zero upward weather shift, and head-to-head matched excess (which differences out industry-wide trends) still shows sharp post-2022 surges for Frontier and Spirit and a post-2024 jump for American.
4. **Hawaiian Inter-Island Micro-Climate:** Hawaiian's elevated delay gap vs. Southwest on `OGG↔HNL` (`1.42` vs. `0.14/1k`) is a small two-carrier island market where localized trade-wind shear below hourly ASOS resolution could play a partial role.

---

## 5. Policy Recommendations & Reproducibility

1. **Automated Cross-Carrier & Meteorological Auditing at BTS:** Directly operationalizing DOT OIG `AV2025003`, BTS should automatically flag any carrier filing `Code B` (Weather) or `NAS` cancellations/3h+ delays inside airport-route-hour cells where competitors flying the same equipment class operated cleanly with zero FAA Ground Stop/GDP, shifting the evidentiary burden onto the filing carrier.
2. **Audit Pre-Assigned (`Tail_Number = NULL`) Advance Weather Cancellations:** Requiring carriers to archive the specific NWS advisory or FAA Traffic Management Initiative justifying advance `Code B` cancellations would close the largest channel observed in Frontier's 2023–2025 surge.
3. **End-to-End Reproducibility:** Every dataset, intermediate table, statistical estimate, placebo test, and vector figure in this whitepaper reproduces deterministically from raw public federal downloads via:
   ```bash
   make setup && make reproduce && make figures && make test
   ```
