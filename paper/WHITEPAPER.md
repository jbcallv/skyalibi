# The Weather Alibi: Cross-Carrier Causal Auditing of Airline "Weather" & Unmatched "ATC/NAS" Attribution in U.S. Federal Aviation Filings

**SkyAlibi Research Whitepaper · December 2026**
**Author:** [jbcallv.com](https://jbcallv.com) · **Data & Full Reproducible Code:** [github.com/jbcallv/skyalibi](https://github.com/jbcallv/skyalibi) · **Compiled PDF:** [paper/skyalibi_paper.pdf](skyalibi_paper.pdf)

---

## Executive Summary

When a U.S. domestic flight is delayed three hours or canceled, a single airline-reported cause code filed with the U.S. Department of Transportation (DOT) determines whether stranded passengers receive meal vouchers, overnight hotels, and rebooking assistance—or nothing. Under federal rules, controllable **Air Carrier** disruptions (maintenance, crew, scheduling) trigger enforceable consumer-care obligations under the September 2, 2022 DOT Airline Customer Service Dashboard, whereas **Extreme Weather** and **National Aviation System (NAS)** disruptions shield carriers from compensation liabilities.

In October 2024, DOT Office of Inspector General Audit **AV2025003** warned that the Bureau of Transportation Statistics (BTS) lacks formal procedures to verify carrier-reported delay causes and found that over 50% of carrier NAS claims fail to match FAA records. **The Weather Alibi** provides the first flight-level cross-carrier causal audit across **26,354,274 U.S. domestic flights** at the 60 busiest airports (2019 and May 2021 – December 2025), joined in exact UTC with NOAA/IEM airport weather sensors, 343,164 AWC Convective SIGMET storm polygons, 68,808 FAA Ground Stop/GDP advisories, and 320,225 FAA aircraft registrations.

To ensure strict apples-to-apples comparisons, we strip all late-inbound aircraft cascades (yielding **21.04 million non-propagated flights**) and compare airlines **only inside identical `(Date × Origin × Destination × 2-Hour UTC × Aircraft Class)` cells**.

### Six Core Findings

1. **Nearly 3 Out of 4 "Weather" Claims in Mild Flyable Weather Happen While Every Rival Takes Off Cleanly—Even With $\ge 2$ or $\ge 3$ Competing Flights (`alibi_rival_count_sensitivity.csv`):**
   - Across `2.18M` matched warm mild-weather flights (overcast, light rain, breeze, or distant convection; zero FAA ground stops/GDPs; above freezing), **74.2%** (`95% CI: [73.3%, 75.1%]`; `6,782 / 9,140`) of weather disruptions occurred while *every* competing airline flying the exact same route, 2-hour window, and aircraft class departed cleanly.
   - Requiring stricter multi-rival consensus inside the exact cell confirms this is not a single-rival artifact: **67.6%** (`[65.1%, 70.0%]`, $n=1{,}405$) with $\ge 2$ rival flights, **71.3%** (`[64.7%, 77.1%]`, $n=202$) with $\ge 3$ rival flights, and **66.9%** (`[64.0%, 69.6%]`, $n=1{,}087$) with $\ge 2$ *distinct* competing airlines—compared with **35.1%** (`[31.7%, 38.6%]`) during genuine severe storms.

2. **Statistically Anomalous Excess Weather Attribution Spikes Under Mild-Weather Cover, Not Severe Storms (`alibi_weather_gradient_cmh.csv`, `placebo_severe_weather_cmh.csv`):**
   - **Allegiant (`+7.83/1k [+2.80, +13.16]`)**, **Frontier (`+4.05/1k [+2.82, +5.35]`)**, **Spirit (`+3.08/1k [+1.60, +4.76]`)**, and—uniquely among the Big Four—**American (`+1.18/1k [+0.66, +1.77]`)** exceed matched competitors sharply in warm mild weather, while **United (`-1.21/1k [-1.80, -0.68]`)**, **Delta (`-1.15/1k [-1.55, -0.77]`)**, **Alaska (`-0.84/1k`)**, **JetBlue (`-0.84/1k`)**, and **Southwest (`-0.65/1k`)** attribute significantly less.
   - **American Airlines** is neutral on spotless clear days (`-0.05/1k [-0.33, +0.26]`, $q=0.74$), jumps to `+1.18/1k` in warm mild weather, persists at **`+1.63/1k [+0.98, +2.30]`** on overnight-rested first-wave morning departures (ruling out cross-tail crew cascades), and surges to **`+6.35/1k [+3.98, +8.71]`** under FAA flow control (`+3.40/1k [+0.78, +6.08]` inside shared hubs).
   - **Spirit** shows direct weather-versus-carrier substitution: `+3.08/1k` excess mild-weather attribution paired with **`-13.78/1k [-17.06, -10.13]`** *fewer* controllable Air Carrier disruptions.
   - **Severe-Storm Placebo:** On the Top-100 severe-weather airport-days, mild-weather leaders **Frontier (`-8.6% [-29.4%, +9.8%]`, $q=0.47$)** and **Spirit (`+4.4% [-17.4%, +24.9%]`, $q=0.76$)** show zero excess, proving their divergence occurs when skies are flyable, not during genuine blizzards or hurricanes.

3. **Concrete Annual Scale — The 110k/yr Unmatched ATC/NAS Loophole Is 8–10× Larger Than Extreme Weather (`alibi_scale_lower_bound.csv`, `alibi_nas_mechanism_decomp.csv`):**
   - Across Top-60 airports in flyable weather with **zero FAA ground stops or delay programs**, raw **Pure Unmatched NAS** totals **`100,976` flights/yr** (**`109,630` in 2025**; `142,098` across all non-propagated flights with `NAS ≥ 15m` and zero FAA TMI)—compared with `13,790` raw Extreme Weather flights/yr.
   - At a conservative **82% load factor** (below DOT's 84–85% average):
     - **Extreme Weather Only (Positive-Excess Carriers):** `2,109` strictly matched flights (`372/yr`; `~54k` pax/yr) / **`6,930` Top-60 projected flights (`1,223/yr`; `~172k` pax/yr)**.
     - **Gate-Delayed Pure Unmatched NAS (`DepDelay ≥ 15m`, Zero FAA Hold):** **`7,234` strictly matched flights (`1,277/yr`)** / **`21,013` Top-60 projected flights (`3,708/yr`; `~501k` pax/yr)**—3× larger than Extreme Weather!
     - **All Pure Unmatched NAS (Zero FAA Hold, Positive-Excess Carriers):** **`55,179` Top-60 projected flights (`9,738/yr`; `~1.24M` pax/yr)**—led by Alaska (`4,579/yr`; `~479k` pax/yr), Spirit (`2,472/yr`), Frontier (`1,768/yr`), and JetBlue (`800/yr`).

4. **Within-Operator Regional Natural Experiment: SkyWest (`OO`) at LAX (`skywest_lax_ci.csv`):**
   - Flying identical regional jets out of Los Angeles under verified clear skies, **SkyWest (`OO`)** coded **`45.55/1k [40.68, 50.97]`** (`288 / 6,323` flights; `56.64/1k` in 2021, `37.74/1k` in 2022) as weather delays under **Delta's brand**, versus `1.64/1k [0.56, 4.82]` for United, `1.60/1k [0.69, 3.75]` for American, and `0.00/1k [0.00, 1.32]` for Alaska—before collapsing **95.5%** to **`2.07/1k [1.29, 3.31]`** across 2023–2025 immediately after Delta opened LAX Terminal 3 in mid-2022.

5. **Preempting Counterarguments on Unmatched NAS: Gate Delays vs. Block Overruns (`alibi_pure_unas_cmh.csv`, `alibi_nas_mechanism_decomp.csv`):**
   - **Schedule padding & Seattle/Portland metering ruled out:** Alaska schedules virtually identical block times (`-0.44 min` overall; `+0.76 min` *longer* off SEA/PDX), and its matched Unmatched-NAS excess holds at **`+26.22/1k [+23.81, +28.75]`** strictly on non-SEA/non-PDX routes (`n=67,516`). In 2025 warm mild weather, Alaska held 8 of the top 10 airport unmatched-NAS hotspots nationwide (`FLL 152.3/1k`, `3.04×` rivals; `TPA 140.3/1k`, `2.96×`; `DCA 136.6/1k`, `2.52×`; `SMF 131.2/1k`, `5.31×`).
   - **Indisputable Gate-Delayed Channel (`DepDelay ≥ 15m`, Zero FAA Hold):** Planes sat delayed at the gate (`49–86 min` mean gate delay) with zero FAA hold yet were coded `NAS`: **Allegiant (`+13.49/1k [+8.05, +18.38]`, `25.3%`)**, **Spirit (`+12.86/1k [+12.08, +13.68]`, `29.0%`; `82.2 min` avg gate delay with only `+4.1 min` en-route overrun)**, **Alaska (`+7.22/1k [+6.70, +7.82]`, `16.9%` — `2.37×` matched rivals)**, **Frontier (`+4.78/1k`)**, and **JetBlue (`+4.13/1k`)**, versus negative excess at United (`-3.68/1k`), Delta (`-3.41/1k`), Southwest (`-1.72/1k`), American (`-0.89/1k`), and Hawaiian (`-3.89/1k`, `1.7%`). Severe `60m+` unmatched NAS shows the exact same five leaders (`G4 +6.51`, `NK +5.87`, `F9 +3.80`, `B6 +2.58`, `AS +2.13`).
   - **On-Time-Departure Block Overrun Default (`DepDelay < 15m`):** Explains `74%` of Alaska's headline `+28.07/1k` total (`+20.85/1k`) because Alaska overruns scheduled block time twice as often as Delta (`54.9/1k` vs. `26.1/1k`) and defaults `77.4%` of block overruns into `NAS` (vs. Hawaiian's `4.3%`). Separating the two channels cleanly prevents conflating mechanical NAS-default overruns with gate-delayed NAS attribution.

6. **Post-September 2022 Payout-Threshold Substitution (`alibi_policy_shift_ci.csv`, `alibi_policy_era_cmh.csv`):**
   - Right after DOT's September 2, 2022 dashboard made meal vouchers (`3h+`) and hotels enforceable, **8 of 10 carriers** shifted payout-eligible 3h+ warm-flyable disruptions from `Air Carrier` into `Weather`—led by **Spirit (`+21.1 pp [+4.1, +34.6]` weather / `-26.4 pp [-40.4, -9.3]` carrier)**, **Frontier (`+9.1 pp [+2.3, +15.4]` / `-11.4 pp [-17.4, -5.2]`; matched excess leaping `-0.06/1k → +5.83/1k`)**, **Allegiant (`+8.2 pp`)**, **Alaska (`+6.2 pp`)**, **Delta (`+5.9 pp`)**, and **American (`+4.8 pp`; carrier share `-17.4 pp [-23.5, -11.7]`; matched excess tripling post-Oct 2024 to `+1.47/1k [+0.77, +2.20]`)**—while short non-payout delays (`15–179 min`) fell (`1.08% → 0.89%`). Only **United (`-8.8 pp [-14.8, -3.3]`)** and **Southwest (`-6.0 pp`)** moved the other way.

---

## Visual Evidence

![Figure 1: Matching Pipeline & Multi-Rival Sensitivity](figures/fig1_pipeline_and_matching.png)

![Figure 2: Clear-Sky vs Mild-Weather Alibi vs Severe-Storm Placebo](figures/fig2_alibi_gradient_vs_placebo.png)

![Figure 3: SkyWest at LAX Within-Operator Natural Experiment](figures/fig3_skywest_lax_experiment.png)

![Figure 4: Orthogonal 2D Quadrant — Extreme Weather vs Pure Unmatched NAS](figures/fig4_weather_vs_nas_quadrant.png)

![Figure 5: Post-Sept 2022 Payout Shift & 500-Rep Permutation Falsification](figures/fig5_policy_shift_and_falsification.png)

---

## Methodological Integrity & Limitations

- **Falsification Passed:** A 500-replicate cluster-preserving date-block permutation test across `3.63M` matched warm-flyable flights produces `0.007/1k` null bias and **`4.80%`** empirical Type-I error at $\alpha=0.05$ (`4.96%` on spotless clear skies).
- **Scientific Framing:** Public BTS filings do not expose internal dispatcher logs or crew IDs; accordingly, our receipts establish *statistically anomalous excess weather attribution* and *payout-threshold shifting* rather than legal proof of individual malicious intent.
- **Full Transparency:** Every dataset URL, confounder rule, rejected alternative, and threat to validity is documented in [DECISIONS.md](../DECISIONS.md). All 28 CSVs and 5 vector PDF/PNG figures reproduce via `make setup && make reproduce && make figures`.
