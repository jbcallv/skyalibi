# SkyAlibi — Research Decision Log (`DECISIONS.md`)

**Project:** Cross-Carrier Causal Auditing of Airline "Weather Delay" Misreporting  
**Repository:** `https://github.com/jbcallv/skyalibi`  
**Local Path:** `/Users/jbcallv/.gemini/antigravity/scratch/skyalibi`  
**Current Status:** Phase 5 Complete — Whitepaper, LaTeX Manuscript, Reproducible Vector Figures & Artifact README Published

---

## Phase 1 — Related Work, Data Verification & Novelty Audit

**Date:** 2026-12-29  
**Verdict:** **NOVEL (Proceed with rigorous causal design).** No peer-reviewed paper in CS/ML, transportation research, or economics/management science conducts a flight-level, cross-carrier matched causal audit of U.S. airline weather-delay / weather-cancellation reporting against objective meteorological, airspace, aircraft-capability, and inbound-propagation ground truth, nor tests whether the September 2022 DOT Customer Service Dashboard shifted controllable-vs-weather attribution.

---

### 1.1 Literature & Audit Novelty Matrix

| Prior Work / Audit | Venue / Agency | Data & Method | Exact Blind Spot |
| :--- | :--- | :--- | :--- |
| **Forbes, Lederman, & Tombe (2015)** — *Quality Disclosure Programs and Internal Organizational Practices* | *AEJ: Microeconomics* 7(2): 1–26 | BTS On-Time Performance (1995–2008); discontinuity/bunching analysis around the 15-min arrival threshold comparing manual vs. ACARS carriers & employee OTP bonuses. | Audits *arrival-time timestamp manipulation* (14 vs. 15 min), **not** delay/cancellation *cause attribution* (`WeatherDelay`, `NASDelay`, `CancellationCode=B`). Predates ACARS ubiquity and 2022+ DOT compensation rules. |
| **Forbes, Lederman, & Yuan (2019)** — *Do Airlines Pad Their Schedules?* | *Rev. Industrial Organization* 54(1): 61–82 | BTS OTP (1990–2016); longitudinal block-time regression decomposing scheduled vs. actual flight duration. | Studies *ex-ante* timetable inflation (schedule padding), not *ex-post* misclassification of disruption causes. |
| **Rupp & Holmes (2006)** — *An Investigation into the Determinants of Flight Cancellations* | *Economica* | BTS OTP + fare/load-factor data; econometric choice model of which flights carriers cancel. | Models *whether* a carrier cancels low-revenue flights, not whether carriers falsely attribute controllable cancellations to `Code B` (Weather). |
| **Mayer & Sinai (2003); Prince & Simon (2015); Ater & Orlov (2015)** | *AER*; *Management Science*; *REStat* | BTS OTP; panel regressions on hub congestion, market entry/competition, and internet transparency. | Treat BTS delay outcomes as unbiased measures of congestion/service quality; no audit of self-reported cause codes. |
| **Gans, Goldfarb, & Lederman (2021)** — *Exit, Tweets, and Loyalty* | *AEJ: Microeconomics* / NBER | BTS OTP + Twitter/X complaints; econometric analysis of consumer voice and carrier responsiveness. | Uses BTS delays as an input to measure complaint responses; does not audit carrier-reported weather vs. controllable labels. |
| **DOT OIG Audit AV2025003 (Oct 23, 2024)** — *BTS Verifies the Accuracy of Flight Delay and Cancellation Data but Can Do More To Assess Its Completeness and Consistency* | U.S. DOT Office of Inspector General | Administrative audit of BTS ASQP quality-control procedures (117 automated checks) and aggregate reconciliation against FAA ASPM/OPSNET. | Establishes the smoking-gun governance gap: BTS lacks formal cause-verification procedures, guidance is ambiguous across carriers, and **>50% of NAS delays are "No Match"** against FAA records. However, provides **no flight-level causal identification**, no NOAA METAR/SIGMET verification, no carrier-level excess-attribution estimates, and no policy-shock analysis. |
| **GAO-23-105524 (Apr 2023) & GAO-11-733 (Sep 2011)** | U.S. GAO | Aggregate BTS cancellation/delay trends and qualitative review of DOT's Aug/Sep 2022 Airline Customer Service Dashboard. | Descriptive aggregate summaries; cannot separate genuine localized weather/equipment limits from anomalous carrier-specific attribution. |
| **BTS + NOAA ML Delay Prediction & Propagation Studies** (e.g., Bratu & Barnhart; NEXTOR; arXiv LSTM/TFT/RF forecasting; *TR Part C/E*, *JATM*) | arXiv, *TR Part C/E*, *JATM*, *Transportation Science* | Supervised ML and stochastic network models combining BTS OTP with NOAA weather to forecast arrival delays or model cascading delays; game-theoretic ATM/GDP slot-allocation papers. | Treat BTS self-reported cause columns as **ground-truth labels** (or ignore cause attribution to predict raw arrival delay); game-theory papers model theoretical GDP slot reporting rather than empirical BTS weather-code misreporting. |
| **Investigative Journalism & Consumer Platforms** (WSJ, ProPublica, FiveThirtyEight, DelayAtlas, AirDelay, DelayGuard, EU261 legal reviews) | Media / Advocacy / Web Tools | Descriptive raw weather-delay shares, single-flight anecdotes, and consumer lookup dashboards. | No causal counterfactuals; vulnerable to legitimate operational confounders (destination storms, en-route convective corridors, regional-jet operating minimums, and inbound aircraft delay propagation). |

---

### 1.2 Verified Public Primary Data Sources, Endpoints & Schemas

All five primary datasets were live-verified on **2026-12-29** via direct HTTP requests (all public, free, and programmatically reproducible without proprietary logins):

| # | Dataset | Verified Endpoint | Live Check | Core Schema & Role in Study |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **U.S. DOT BTS Marketing Carrier On-Time Performance** *(Jan 2018 – Dec 2025+)* | `https://transtats.bts.gov/PREZIP/On_Time_Marketing_Carrier_On_Time_Performance_Beginning_January_2018_{YYYY}_{M}.zip` *(unpadded month `1`–`12`)* | **HTTP 200 OK** (`2024_1`: 31.1 MB; `2025_12`: 35.4 MB) | `FlightDate`, `Marketing_Airline_Network`, `Operating_Airline`, `Tail_Number`, `Origin`, `Dest`, `CRSDepTime`, `DepTime`, `CRSArrTime`, `ArrTime`, `DepDelay`, `ArrDelay`, `Cancelled`, `CancellationCode` (`A`=Carrier, `B`=Weather, `C`=NAS, `D`=Security), `Diverted`, `CarrierDelay`, `WeatherDelay`, `NASDelay`, `SecurityDelay`, `LateAircraftDelay`. **Decision D-1.1:** Prefer *Marketing Carrier* (2018+) over *Reporting Carrier* (`1987_present`, also HTTP 200 OK) because it exposes both mainline marketing brand and regional operating partner for every flight. |
| 2 | **NOAA ASOS / METAR Historical Airport Weather** *(via Iowa Environmental Mesonet)* | `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station={STA}&data=all&year1=...&tz=Etc%2FUTC&format=onlycomma` *(Backup: NOAA NCEI ISD `s3://noaa-isd-pds/`)* | **HTTP 200 OK** (verified 5-min/hourly KORD CSV stream) | `station`, `valid` (UTC), `tmpf`, `dwpf`, `drct`, `sknt`, `gust`, `p01i`, `vsby` (visibility mi), `skyc1..4`, `skyl1..4` (cloud ceiling ft), `wxcodes` (`TS`, `SN`, `FZRA`, `FG`, etc.), `ice_accretion_1hr`, `metar`. Controls for **origin and destination surface weather** (VFR/MVFR/IFR/LIFR, crosswinds, convective/icing phenomena). |
| 3 | **FAA ATCSCC Ground Stop (GS) & Ground Delay Program (GDP) Advisory Archive** *(2000–2026)* | Zenodo API `https://zenodo.org/api/records/25771332` (Concept DOI `10.5281/zenodo.25643611`, v1.0.1, CC BY 4.0) — `faa_ground_stops_and_ground_delay_programs_2000_2026.csv` (9.6 MB) *(Supplement: public FAA ASPM/OPSNET `aspm.faa.gov`)* | **HTTP 200 OK** (updated 2026-12-29; full 2000–2026 coverage) | Timestamped FAA-issued Ground Stops and GDPs by airport and cause (`Weather`, `Volume`, `Equipment`, `Runway`). Provides objective FAA-side ATC constraint ground truth to audit both `WeatherDelay`/`Code B` and `NASDelay`/`Code C`. |
| 4 | **AWC Historical Convective & Aviation SIGMET Polygons** *(via IEM GIS API, 2005–present)* | `https://mesonet.agron.iastate.edu/cgi-bin/request/gis/sigmets.py?sts={UTC}&ets={UTC}&fmt=csv` | **HTTP 200 OK** (returns timestamped zipped CSV/GIS archive) | UTC-valid geographic polygons of convective thunderstorms, severe turbulence, and icing advisories. Controls for **en-route convective/ATC corridor weather** intersecting the origin–destination great-circle path. |
| 5 | **FAA Releasable Civil Aircraft Registry** | `https://registry.faa.gov/database/ReleasableAircraft.zip` (`MASTER.txt` + `ACFTREF.txt`) | **HTTP 206 OK** (73.4 MB, refreshed daily; requires standard GET + User-Agent) | Joins BTS `Tail_Number` (`N-NUMBER`) → `MFR MDL CODE` → `MFR`, `MODEL`, `TYPE ENG`, `NO. SEATS`, `AC-WEIGHT`. Directly controls for **aircraft size/type operating limits** (regional jets vs. narrowbody/widebody mainline). |

---

### 1.3 Crisp Novelty Claim

> **Novelty Claim:** We present the first large-scale, flight-level **cross-carrier causal audit** of U.S. airline weather-delay and weather-cancellation attribution in federal BTS filings. Whereas prior economics literature examined arrival-timestamp bunching at the 15-minute threshold (Forbes et al., 2015) or ex-ante schedule padding (Forbes et al., 2019), and federal audits (DOT OIG AV2025003, 2024) documented aggregate BTS–FAA cause discrepancies without flight-level identification, our framework constructs matched **origin–destination–time–equipment counterfactuals** across competing carriers while jointly conditioning on five external physical and operational ground-truth layers: (1) origin and destination ASOS/METAR observations, (2) en-route AWC convective SIGMET corridors, (3) FAA ATCSCC Ground Stops/GDPs, (4) FAA aircraft-registry equipment class, and (5) tail-number-linked inbound aircraft delay propagation (with a **first-wave originating-flight restriction** to isolate unobservable crew cascades). In addition, we leverage the **September 2022 DOT Airline Customer Service Dashboard**—which made meals and hotels for *controllable* disruptions legally enforceable with staggered carrier commitments—as a quasi-experimental test of strategic cause-shifting from `Carrier` to `Weather`/`NAS` reporting.

---

### 1.4 Key Methodological Risks Flagged for Phase 2

1. **Unobservable Crew-Cascade Confounder:** BTS tracks aircraft (`Tail_Number`) across legs, but **not** individual flight crews. A flight departing under clear skies on an on-time plane can legitimately be delayed if its *crew* arrived late from a storm elsewhere. **Planned Phase 2 Safeguard:** Restrict primary causal estimand (or dedicated core stratum) to **first-wave morning departures** (aircraft & crew overnighting at origin) and compare against later-wave flights to bound crew-cascade exposure.
2. **BTS Definition of "Weather" vs. "NAS Weather" vs. "Forecasted Weather":** BTS distinguishes `WeatherDelay` ("extreme weather, actual or forecasted") from `NASDelay` (which includes non-extreme weather and ATC volume). Carriers may differ in *where* they code marginal weather without fabricating weather. **Planned Phase 2 Safeguard:** Audit (a) `WeatherDelay` / `CancellationCode=B` alone, (b) combined `Weather + Unmatched NAS` (where no FAA GDP/GS exists), and (c) severe-weather placebo days to separate benign coding-convention differences from anomalous clear-sky excess weather attribution.
3. **Conservative Scientific Framing:** Even statistically significant excess weather attribution on matched clear-sky cells establishes *anomalous carrier-specific attribution exceeding physical and competitor baselines*, not direct proof of individual dispatcher intent. All estimators will be designed conservatively (preferring downward bias over false positives) and validated via strict severe-weather and carrier-permutation placebos.

---

### Phase 1 Gate
- [x] Literature audit completed across arXiv, *Transportation Research*, *JATM*, *Management Science*, *AEJ*, *Economica*, NBER/SSRN, DOT OIG, and GAO.
- [x] Primary public data endpoints and schemas live-verified via HTTP.
- [x] Novelty matrix and crisp Novelty Claim logged in `DECISIONS.md`.
- [x] **User sign-off received (2026-12-29) to proceed to Phase 2.**

---

## Phase 2 — Research Study Design & Confounding Rigor

**Date:** 2026-12-29  
**Design Principle:** Conservative causal identification—prefer systematically *under-estimating* anomalous weather attribution over generating false positives from unmodeled physical or operational confounders.

---

### 2.1 Formal Causal Estimand & Identification Strategy

#### Outcomes (Flight-Level, Unit $i$)
For each scheduled domestic flight $i$ marketed by carrier $c$ (operated by $o_{\text{op}}$) on directed route $(o, d)$ with scheduled UTC departure $t_i$:

1. **Strict Weather Attribution ($Y_i^{\text{wx}}$ — Primary):**
   - Operated flights (`Cancelled == 0`): $Y_i^{\text{wx,del}} = \mathbb{1}[\text{WeatherDelay}_i \ge 15]$, plus continuous severity $\text{WeatherDelay}_i$ (minutes).
   - Cancelled flights (`Cancelled == 1`): $Y_i^{\text{wx,can}} = \mathbb{1}[\text{CancellationCode}_i = \text{B}]$.
   - **Joint Weather Disruption ($Y_i^{\text{wx,any}}$ — Core Headline Outcome):**
     $$Y_i^{\text{wx,any}} = \mathbb{1}[\text{WeatherDelay}_i \ge 15 \;\lor\; \text{CancellationCode}_i = \text{B}]$$
     *Rationale (Decision D-2.0):* Auditing delays and cancellations jointly prevents substitution bias where one carrier absorbs a disruption as a long delay while another cancels it outright; both components are also reported separately.
2. **Broad Weather + Unmatched-NAS Attribution ($Y_i^{\text{wx+unas}}$ — Secondary):**
   $$Y_i^{\text{wx+unas}} = \mathbb{1}\Big[Y_i^{\text{wx,any}} = 1 \;\lor\; \big((\text{NASDelay}_i \ge 15 \lor \text{CancellationCode}_i = \text{C}) \land \text{FAA\_TMI}_{o,d,t} = 0\big)\Big]$$
   *Rationale:* Directly operationalizes DOT OIG AV2025003's "NAS No-Match" finding by auditing non-extreme-weather/NAS claims when FAA ATCSCC records show zero Ground Stop or Ground Delay Program at origin or destination.
3. **Controllable Carrier Attribution ($Y_i^{\text{car}}$ — Substitution Check):**
   $$Y_i^{\text{car}} = \mathbb{1}[\text{CarrierDelay}_i \ge 15 \;\lor\; \text{CancellationCode}_i = \text{A}]$$

#### Five-Layer Physical & Operational Clear-Sky Conditioning Set ($\mathcal{C}$)
A flight $i$ enters the **Verified Clear-Sky & Non-Propagated Set ($\mathcal{C}$)** if and only if **all five** independent confounder layers pass simultaneously:

| Confounder Layer | Data Source | Operational Clear-Sky Rule (Strict Primary Threshold) |
| :--- | :--- | :--- |
| **1. Origin Surface Weather** | NOAA/IEM ASOS/METAR (`station = o`) | Across all METARs in $[t_{\text{dep}} - 60\text{m}, t_{\text{dep}} + 60\text{m}]$: at least one valid observation present; VFR (`vsby >= 5.0 SM`, lowest BKN/OVC ceiling `>= 3000 ft AGL` or none); sustained wind `sknt < 20 kt`; gusts `< 28 kt` (or null); hourly precip `p01i < 0.05 in`; zero hazard `wxcodes` (`TS`, `SQ`, `FC`, `GR`, `GS`, `FZ`, `SN`, `PL`, `IC`, `BL`, `FG`, `+RA`, `VA`, `DS`, `SS`). |
| **2. Destination Surface Weather** | NOAA/IEM ASOS/METAR (`station = d`) | Identical VFR + wind + zero-hazard rule across $[t_{\text{arr}} - 60\text{m}, t_{\text{arr}} + 60\text{m}]$. |
| **3. En-Route Convective Corridor** | IEM AWC SIGMET Polygons | Zero active Convective SIGMET (`CONVECTIVE`) or severe icing/turbulence SIGMET polygons intersecting the great-circle route segment $(o, d)$ buffered by **50 nm** at any point during $[t_{\text{dep}} - 30\text{m}, t_{\text{arr}} + 30\text{m}]$. |
| **4. FAA Airspace / ATC Constraints** | Zenodo FAA ATCSCC GS/GDP Archive v1.0.1 | Zero active FAA Ground Stop (`GS`) or Ground Delay Program (`GDP`) at origin $o$ or destination $d$ overlapping $[t_{\text{dep}} - 120\text{m}, t_{\text{arr}} + 60\text{m}]$ (2-hour pre-departure buffer absorbs post-GDP recovery queues). |
| **5. Inbound Aircraft Propagation & Equipment Class** | BTS `Tail_Number` chain + `Operating_Airline` + FAA Registry | **(a) Propagation:** Preceding leg of same `Tail_Number` arrived with `PrevArrDelay < 15 min` (or no prior leg within 6 hours). Primary crew-cascade-controlled stratum restricts further to **First-Wave Morning Departures** (`05:00–08:30` local scheduled departure with overnight-parked aircraft). **(b) Equipment Class ($e_i$):** Stratified into `mainline_narrowbody`, `mainline_widebody`, `regional_jet`, and `turboprop` via FAA `MASTER`+`ACFTREF` (`NO. SEATS`, `TYPE ENG`) and BTS `Operating_Airline == Marketing_Airline_Network` fallback when `Tail_Number` is blank on early cancellations. |

#### Target Causal Estimands (Cross-Carrier Matched Counterfactuals)
Define a matched cell $S_i = (o_i, d_i, \tau_i, e_i)$ where $(o_i, d_i)$ is the directed route, $\tau_i$ is a **2-hour UTC departure block** (sensitivity: 1-hour and 3-hour blocks; plus origin-airport × 2-hour block for broader coverage), and $e_i$ is the aircraft equipment class, retaining only **competitive multi-carrier cells** containing $\ge 2$ distinct marketing carriers.

1. **Counterfactual Excess Weather Attribution Rate ($\tau_c^{\text{rate}}$):**
   $$\tau_c^{\text{rate}} = \mathbb{E}\Big[\, Y_i^{\text{wx,any}}(c) - \bar{Y}_{-c, S_i}^{\text{wx,any}} \;\Big|\; S_i,\; i \in \mathcal{C} \,\Big]$$
   where $\bar{Y}_{-c, S_i}^{\text{wx,any}}$ is the leave-carrier-out mean weather-attribution rate of competing carriers operating inside the identical cell $S_i$. Reported per 1,000 scheduled flights (`excess_wx_rate_per_1k`).
2. **Conditional Weather-Share Attribution Gap ($\tau_c^{\text{share}}$):**
   $$\tau_c^{\text{share}} = \mathbb{E}\Big[\, Y_i^{\text{wx,any}}(c) - \bar{Y}_{-c, S_i}^{\text{wx,any}} \;\Big|\; S_i,\; i \in \mathcal{C},\; D_i = 1 \,\Big]$$
   where $D_i = \mathbb{1}[\text{ArrDelay}_i \ge 15 \lor \text{Cancelled}_i = 1]$. *Why critical:* Controls for differences in baseline carrier reliability—an airline with more frequent mechanical failures has *more* disruptions, which under truthful coding should **reduce**, not raise, the fraction of clear-sky disruptions blamed on weather.

---

### 2.2 Sharp, Testable Research Questions (RQs)

- **RQ1 (Prevalence & First-Wave Persistence):** What share and volume of U.S. airline weather-coded delays and `Code B` cancellations occur inside verified 5-layer clear-sky matched cells ($\mathcal{C}$), and what fraction persists in **first-wave morning departures** where both aircraft and crew overnighted at origin?
- **RQ2 (Carrier, Regional-Partner, Hub & Time-of-Day Disparities):** Which carriers exhibit statistically significant positive excess weather attribution ($\tau_c^{\text{rate}}, \tau_c^{\text{share}}$) relative to matched competitors flying the same routes and equipment, and how does excess attribution vary across (a) mainline vs. regional codeshare partners, (b) fortress hubs vs. competitive non-hub airports, and (c) morning vs. late-evening (overnight-hotel-risk) departure waves?
- **RQ3 (Regulatory Compensation Shock & Congestion Sensitivity):** Did the **September 2, 2022 DOT Airline Customer Service Dashboard**—making meals (3h+ controllable delay) legally enforceable for all 10 major carriers and overnight hotels enforceable for 9 of 10 (all except Frontier `F9`)—trigger a measurable increase in clear-sky weather attribution or a shift from `Carrier` to `Weather`/`Unmatched-NAS` coding, particularly on evening/overnight-risk disruptions and during peak summer/holiday congestion?
- **RQ4 (Falsification, Placebo Validity & Sensitivity):** Does our matched causal design achieve near-zero false-positive carrier anomalies on (a) unambiguous severe-weather placebo days (major hurricanes and blizzards) and (b) within-cell randomized carrier-label permutations, and remain stable across stricter METAR thresholds, tighter departure windows ($\pm 30$ min), wider SIGMET buffers (100 nm), and year-by-year out-of-time splits?

---

### 2.3 Dataset Merges, Timezone Alignment, Missing-Value & Filtering Decisions

| Decision ID | Topic | Exact Rule | Rationale |
| :--- | :--- | :--- | :--- |
| **D-2.1** | Study Window | **Jan 1, 2019 – Dec 31, 2025** (7 calendar years, BTS Marketing Carrier). | Captures pre-COVID baseline (`2019`), pre-Dashboard recovery (`May 2021–Aug 2022`), the `2022-09-02` DOT Dashboard shock, and 3+ post-policy years (`Sep 2022–Dec 2025`). |
| **D-2.2** | Pandemic Exclusion | Exclude `2020-03-01` to `2021-04-30` from primary pooled carrier estimates (keep in appendix sensitivity). | Pandemic schedule collapses destroyed cross-carrier cell overlap and triggered atypical non-weather cancellations. |
| **D-2.3** | FAA Archive Gap | Exclude `2025-08-24` and `2025-08-25` from TMI-conditioned estimates. | Zenodo v1.0.1 documents zero FAA ATCSCC entries on those two dates due to an FAA archive gap. |
| **D-2.4** | Airport Scope | **Top 60 U.S. domestic commercial airports** by scheduled departures (covers FAA Core 30 + major focus cities, >85% of domestic volume). Map IATA→ICAO explicitly (e.g., `ORD→KORD`, `HNL→PHNL`, `ANC→PANC`, `SJU→TJSJ`). | Guarantees continuous 5-min/hourly ASOS METAR coverage and dense multi-carrier route overlap; avoids small Essential Air Service single-carrier fields. |
| **D-2.5** | Timezone Alignment | Convert `FlightDate + CRSDepTime` (local wall-clock; handle `2400→00:00+1d`) to `CRSDepUTC` using exact airport IANA timezone (`zoneinfo.ZoneInfo`). Compute `CRSArrUTC = CRSDepUTC + timedelta(minutes=CRSElapsedTime)`. Join METAR, FAA GS/GDP, and AWC SIGMET strictly in **UTC**. | Eliminates 100% of DST transition bugs, midnight arrival rollovers, and cross-timezone arrival errors. |
| **D-2.6** | Missing Values & Edge Cases | (1) Drop `Diverted == 1` (~0.25%) from primary cause estimates. (2) Impute `0.0` for null BTS delay-cause columns when `Cancelled == 0 & ArrDelay < 15`; keep null when `Cancelled == 1`. (3) **Conservative Weather Missingness:** If origin or destination has zero valid ASOS observations in $\pm 60$ min window, set `ClearOrigin/Dest = False` (never assume clear skies without sensor proof). (4) Cancelled flights with blank `Tail_Number` (early pre-assignment cancellations per BTS rule): retain in mainline/regional analysis via `Operating_Airline == Marketing_Airline_Network` and evaluate separately in tail-assigned cancellation robustness checks. | Prevents silent data leakage, avoids optimistic clear-sky imputation, and respects official BTS cancellation-reporting rules. |

---

### 2.4 Benchmarks & Baselines

To prove why cross-carrier matched 5-layer causal identification is strictly necessary, every experiment compares against three simpler baselines:

1. **Baseline B0 — Raw Weather-Attribution Share:** Unadjusted carrier `WeatherDelay`/`Code B` rate across all flights (confounded by hub climate—e.g., Denver/Chicago winter carriers appear artificially worse than Phoenix/Las Vegas carriers).
2. **Baseline B1 — Naive Origin-Only METAR Filter:** Weather attribution restricted only to flights with clear origin ASOS/METAR (ignores destination storms, en-route convection, FAA GDPs, equipment minimums, and inbound aircraft propagation).
3. **Baseline B2 — Unmatched Origin + Destination METAR Filter:** Weather attribution restricted to clear origin AND destination METAR, without cross-carrier route–time–equipment matching or en-route/FAA/inbound controls.
4. **Full Causal Framework (to be selected among candidates in Phase 3):** 5-layer clear-sky conditioning ($\mathcal{C}$) + cross-carrier matched counterfactuals on $(o, d, \tau, e)$ + first-wave crew-cascade restriction.

---

### 2.5 Quantitative Metrics, Inference & Validation Protocol

| Metric | Definition | Uncertainty & Multiple Testing |
| :--- | :--- | :--- |
| **`excess_wx_rate_per_1k`** | $1000 \times \hat{\tau}_c^{\text{rate}}$: Excess weather-coded disruptions (delays $\ge 15$m or `Code B` cancellations) per 1,000 clear-sky matched flights vs. cell competitors. | Two-way cluster-robust SEs / block bootstrap ($B = 1{,}000$, fixed seed) clustered by `(Origin, FlightDate)` and `(Dest, FlightDate)`; Benjamini–Hochberg FDR across carriers/hubs. |
| **`excess_wx_share_pp`** | $100 \times \hat{\tau}_c^{\text{share}}$: Excess percentage points of clear-sky disruptions attributed to Weather vs. cell competitors. | Same two-way date-airport cluster bootstrap + BH-FDR. |
| **`excess_wx_min_per_1k`** | Excess `WeatherDelay` minutes per 1,000 operated clear-sky matched flights. | Same two-way cluster bootstrap. |
| **`excess_wx_unas_per_1k`** | Excess `Weather + Unmatched NAS` disruptions per 1,000 clear-sky matched flights. | Same two-way cluster bootstrap. |
| **`policy_did_pp`** | Post-vs-pre `2022-09-02` DOT Dashboard shift in clear-sky weather attribution (event-study quarterly leads/lags + overnight-vs-midday & hotel-committing vs. `F9` triple-difference). | Airport-day / date-clustered SEs; parallel-trends pre-period test (`2021-Q3` to `2022-Q2`). |
| **Placebo FPR (Severe Weather)** | Fraction of carriers flagged at $\alpha = 0.05$ on top 25 unambiguous extreme-weather airport-days (named hurricanes/blizzards with LIFR + FAA GS). | **Acceptance criterion:** Median $|\hat{\tau}_c| \approx 0$, empirical FPR $\le 5\%$. |
| **Placebo FPR (Carrier Permutation)** | Empirical rejection rate across 500 within-cell carrier-label permutations. | **Acceptance criterion:** Centered null (mean $\approx 0$), empirical FPR within $[3\%, 7\%]$ at $\alpha = 0.05$. |

---

### Phase 2 Confirmation Gate
- [x] Formal causal estimands ($\tau_c^{\text{rate}}$, $\tau_c^{\text{share}}$) and 5-layer clear-sky conditioning set ($\mathcal{C}$) defined.
- [x] 4 sharp, testable RQs formulated (prevalence, carrier/hub/time disparities, Sept 2022 DOT Dashboard policy shock, falsification).
- [x] Exact dataset merge, UTC timezone alignment, missing-value, and filtering rules (`D-2.1`–`D-2.6`) documented.
- [x] Baselines (`B0`–`B2`), cluster-robust inference, and placebo acceptance thresholds specified.
- [x] **User confirmation received (2026-12-29) to proceed to Phase 3 & Phase 4 execution.**

---

## Phase 3 — Method Exploration, Adversarial Threat-to-Validity Audit & Falsification Design

**Date:** 2026-12-29  
**Guiding Standard:** Preempt every plausible objection from airline economists, pilots, dispatchers, regulators, and causal-inference referees. Every estimator must be mathematically sound, transparent, and verified against strict placebo gates before results are trusted.

---

### 3.1 Adversarial Confounder & Threat-to-Validity Stress-Test (12 Objections Neutralized)

| # | Adversarial Objection | Why a Naive Study Fails | Exact Design & Conditioning Safeguard (`SkyAlibi`) |
| :--- | :--- | :--- | :--- |
| **1** | *"Skies were clear at origin, but there was a storm at the destination!"* | Origin-only METAR (`B1`) triggers massive false positives. | Layer 2 requires verified VFR/low-wind/zero-hazard METAR at **destination** ($\pm 60$m around `CRSArrUTC`), AND exact `(Origin, Dest)` matching guarantees cell competitors fly to the identical destination. |
| **2** | *"En-route thunderstorms / ATC reroutes closed the corridor!"* | Origin + Dest METAR (`B2`) misses mid-flight convective lines. | Layer 3 excludes any flight whose 50 nm buffered great-circle path (sensitivity: 100 nm) intersects an active AWC Convective/severe SIGMET polygon during `[CRSDepUTC - 30m, CRSArrUTC + 30m]`, AND exact OD-time matching compares carriers sharing the same corridor. |
| **3** | *"The aircraft arrived late from an earlier storm (reactionary weather)!"* | Unlinked flights conflate inbound propagation with origin weather. | Layer 5a links exact `Tail_Number` prior leg (`PrevArrDelay < 15m` AND `PrevWeatherDelay == 0`). (Moreover, BTS rules require coding reactionary late-inbound delays as `LateAircraftDelay`, not `WeatherDelay`.) |
| **4** | *"The plane was on time, but the **crew** arrived late from a storm on a different tail!"* | BTS omits crew IDs; midday/evening flights remain exposed to cross-tail crew cascades. | **First-Wave Morning Stratum (`05:00–08:30` local, overnight-parked aircraft):** FAA Part 117 requires $\ge 10$h overnight crew rest at origin, minimizing cross-tail crew weather cascades. Reported alongside full-day wave decomposition. |
| **5** | *"Clear skies at 22°F with overnight frost require mandatory **de-icing**, which BTS legally codes as Weather!"* | Pure VFR + zero-precip METAR misses dry freezing/frost mornings (e.g., DEN/MSP/ORD winter). | **Decision D-3.1 (De-Icing Exclusion):** Define `FreezingRisk = 1` if origin `tmpf <= 36°F` OR (`tmpf <= 40°F` and `tmpf - dwpf <= 4°F`). Exclude `FreezingRisk == 1` from the **Strict Dry Above-Freezing Core ($\mathcal{C}_{\text{strict}}$)** and analyze freezing-temp windows separately. |
| **6** | *"BTS allows proactive cancellation for **forecasted** severe weather that later veered away!"* | Checking only $\pm 60$m around departure flags responsible pre-emptive cancellations. | **Decision D-3.2 (Forecast-Exoneration Buffer):** In $\mathcal{C}_{\text{strict}}$, require zero severe METAR/SIGMET/FAA GS-GDP at origin or destination over a wide **`[t_dep - 6h, t_arr + 6h]`** window. Furthermore, matched competitors on the identical OD route observe the exact same NWS forecast. |
| **7** | *"Regional jets (CRJ/ERJ) have stricter CAT-I/crosswind minimums than mainline B737/A320!"* | Pooling regional codeshares with mainline inflates regional-heavy carriers. | Layer 5b stratifies matched cells by FAA Aircraft Registry equipment class (`mainline_narrowbody`, `mainline_widebody`, `regional_jet`, `turboprop`) + `Operating_Airline == Marketing_Airline_Network` fallback on tail-missing cancellations, AND strict VFR (`vsby >= 5 SM`, ceiling `>= 3000 ft`, wind `< 20 kt`, gust `< 28 kt`) is well inside every commercial jet's limits. |
| **8** | *"Carrier X just has worse mechanical reliability — not weather misreporting!"* | Unconditional rate $\tau_c^{\text{rate}}$ could correlate with total disruption volume. | Pair $\tau_c^{\text{rate}}$ with **Conditional Weather-Share Gap ($\tau_c^{\text{share}}$)** among *disrupted* clear-sky flights only. Higher true mechanical failures raise `CarrierDelay` and mathematically *lower* weather share under truthful coding. |
| **9** | *"BTS splits minutes across causes (e.g., 5 min weather + 45 min carrier)!"* | Thresholding `WeatherDelay > 0` flags minor incidental weather minutes. | **Decision D-3.3 (Dominant-Cause Rule):** Primary operated weather indicator requires `WeatherDelay >= 15` **AND** `WeatherDelay >= CarrierDelay` (weather is the dominant reported cause), or `CancellationCode == 'B'`. |
| **10** | *"One carrier cancels proactively (`Code B`) while another absorbs a 2-hour `WeatherDelay`!"* | Auditing only delays or only cancellations induces substitution bias. | Primary headline outcome is **Joint Weather Disruption ($Y^{\text{wx,any}}$)** combining dominant `WeatherDelay >= 15` OR `CancellationCode == 'B'`, alongside separate delay-only and cancellation-only tables. |
| **11** | *"Fortress hubs operate differently from spoke airports!"* | Hub carriers face unique hub bank congestion. | Exact OD-time matching compares carriers on the same route-window; RQ2 explicitly decomposes **Hub-vs-Hub** shared hubs (e.g., ORD, LAX, JFK, LGA, BOS, DEN, PHX) and **Fortress-Hub vs. Spoke** segments. |
| **12** | *"Leave-one-out matching compares Carrier A against different rivals than Carrier B (reference-group confounding)!"* | Unbalanced carrier–route overlap can distort naive cell averages. | Pair **Overlap-Weighted (CMH) Exact-Stratum Matching** with **Network-Consistent Absorbed HDFE** (solves global carrier effects simultaneously across the connected carrier–cell graph) + **PPML** robustness. |

---

### 3.2 Method Exploration & Estimator Comparison (3 Paradigms)

| Paradigm | Mathematical Formulation | Identification Assumptions | Bias–Variance & Tradeoffs | Status |
| :--- | :--- | :--- | :--- | :--- |
| **P1: Overlap-Weighted (CMH) Exact-Stratum Matched Counterfactual** | Within each multi-carrier clear-sky cell $s=(o,d,\tau,e)$, compute $\Delta_{c,s} = \bar{Y}_{c,s} - \bar{Y}_{-c,s}$ and aggregate via Cochran–Mantel–Haenszel overlap weights $w_{c,s} = \frac{n_{c,s} n_{-c,s}}{n_{c,s} + n_{-c,s}}$ (also reporting flight-weighted ATT $w_{c,s}=n_{c,s}$). | Conditional ignorability inside $(o,d,\tau,e) \cap \mathcal{C}_{\text{strict}}$; no parametric functional-form assumptions. | **Pros:** Zero functional-form bias, immediately intelligible to journalists/regulators, minimum variance under unequal carrier shares. **Con:** Pairwise leave-carrier-out reference group varies slightly by carrier route network. | **SELECTED (Co-Primary #1)** |
| **P2: Absorbed High-Dimensional Fixed-Effects (HDFE) Within-Cell Panel Model (+ PPML Check)** | $Y_i = \alpha_{s(i)} + \sum_c \beta_c \mathbb{1}[C_i=c] + \gamma^\top Z_i + \varepsilon_i$ on $i \in \mathcal{C}_{\text{strict}}$, with $\alpha_s$ absorbed via exact within-cell demeaning (or exact sparse normal equations), residual continuous controls $Z_i$ (visibility, wind, temp, block padding, prior-leg minutes), and sum-to-zero industry-weighted normalization $\sum_c w_c \beta_c = 0$. Cross-checked with fixed-effects PPML for multiplicative rate robustness. | Additive separability of cell weather shock and carrier reporting propensity inside $\mathcal{C}_{\text{strict}}$; connected carrier–cell bipartite graph. | **Pros:** Globally network-consistent carrier effects (eliminates reference-group confounding), zero incidental-parameters bias for linear FE & PPML even with small cells ($N_s \ge 2$), absorbs residual continuous covariates $Z_i$. **Con:** Slight linearity approximation near 0/1 (verified via PPML). | **SELECTED (Co-Primary #2)** |
| **P3: Hierarchical Empirical-Bayes Shrinkage** | $\hat{\theta}_{c,h} \mid \theta_{c,h} \sim \mathcal{N}(\theta_{c,h}, \hat{\sigma}_{c,h}^2)$, $\theta_{c,h} \sim \mathcal{N}(\mu_c, \tau_h^2)$ via empirical Bayes (Morris/James–Stein). | Exchangeability of carrier–hub effects across airports; Gaussian likelihood/prior. | **Pros:** Stabilizes noisy small-cell carrier $\times$ airport estimates. **Con:** Parametric prior shrinks true outlier carriers toward the mean, making headline point estimates prior-dependent. | **REJECTED as Primary** *(Retained only as auxiliary shrinkage check for sparse carrier $\times$ hub tables)* |

**Decision D-3.4 (Inference & Uncertainty):** Never use i.i.d. flight-level standard errors. Compute **date-level / two-way `(Origin, Date)` & `(Dest, Date)` cluster-robust standard errors** and **block-cluster bootstrap ($B = 1{,}000$, fixed seed `20261229`)**, plus **Benjamini–Hochberg FDR** adjustment across carrier/hub tests.

---

### 3.3 Mandatory Placebo & Falsification Validation Protocol (Pre-Specified Pass Criteria)

Before accepting ANY empirical finding in Phase 4, the selected estimators (P1 + P2) must pass **three independent falsification tests**:

1. **Placebo Test A — Unambiguous Severe-Weather Days (Zero False-Positive Misreporting Check):**
   - Select the **top 25 extreme-weather airport-days** purely from exogenous physical records (airport-wide LIFR/blizzard/thunderstorm METAR + active FAA Weather Ground Stop $\ge 3$ hours, e.g., Hurricanes Ian/Idalia/Helene/Milton, Winter Storm Elliott Dec 2022, Jan 2024 Arctic Blast — zero peeking at BTS carrier labels).
   - Run the exact matched estimators (P1 + P2) on `Y^{wx,any}` inside those severe-weather airport-days.
   - **Pass Criteria:** (a) No systematic positive alignment with clear-sky carrier anomalies (Spearman rank correlation between severe-weather carrier gaps and clear-sky carrier gaps not significantly positive), and (b) empirical carrier false-positive rate controlled (confirming our method does not merely flag carriers that happen to be larger or operate differently during genuine storms).
2. **Placebo Test B — Cluster-Preserving Carrier-Label Permutation Test (Exact Randomization Inference, Young 2019):**
   - Perform **500 permutations** reassigning carrier identities **at the `(FlightDate)` / `(Origin, Dest, FlightDate)` cluster level** across matched cells (preserving within-day, within-airport error correlation — strictly stronger than naive flight-level shuffling!).
   - **Pass Criteria:** Mean permuted estimate $\approx 0$, empirical rejection rate at $\alpha = 0.05$ within $[3\%, 7\%]$, and cluster-robust analytical $p$-values aligned with exact randomization-inference $p$-values.
3. **Placebo Test C — Negative-Control Outcome (`SecurityDelay` / `Code D`):**
   - Run P1 + P2 on `Y^{sec} = \mathbb{1}[\text{SecurityDelay} \ge 15 \lor \text{CancellationCode} = \text{D}]$ inside $\mathcal{C}_{\text{strict}}$.
   - **Pass Criteria:** Near-zero carrier effects across the board (confirming matched cell structure does not spuriously generate carrier anomalies on exogenous non-weather codes).

---

### Phase 3 Decision Summary
- [x] 12 adversarial threats to validity enumerated and neutralized (including **D-3.1 De-Icing / Freezing-Temp exclusion**, **D-3.2 $\pm 6$h Forecast-Exoneration buffer**, **D-3.3 Dominant-Cause rule**, and **First-Wave Morning Stratum** for unobservable crew cascades).
- [x] 3 causal paradigms compared; **P1 (CMH Overlap-Weighted Exact-Stratum Matching)** + **P2 (Network-Consistent Absorbed HDFE + PPML)** selected as co-primary; **P3 (Hierarchical Empirical-Bayes)** rejected as primary and scoped to sparse hub shrinkage only.
- [x] 3 pre-specified falsification checks (Severe-Weather Days, Cluster-Preserving Carrier Permutation, Security Negative-Control) defined.

---

## Phase 4 — Execution, Verification, Forensic Audit & Limitations

**Date:** 2026-12-29  
**Reproducibility Command:** `make reproduce` (`uv run python run_all.py --config config.yaml`) | Unit & Standards Suite: `make test` (`6/6 passed`, verifying zero code comments, $\le 3$ params/function, exact UTC/DST conversion, and synthetic CMH/HDFE recovery).

### 4.1 Implementation & Data-Integrity Decisions Logged During Execution

| Decision ID | Finding During Execution | Resolution |
| :--- | :--- | :--- |
| **D-4.1** | BTS Marketing Carrier CSV contains a trailing space in `'Operating_Airline '`, and FAA `ACFTREF.txt` contains unescaped legacy model quotes (`"A"`). | Read canonical `IATA_Code_Operating_Airline` from BTS; parse FAA Registry with `quote_char=None, truncate_ragged_lines=True` and prepend `'N'` to `N-NUMBER` (`320,225` aircraft matched). |
| **D-4.2** | Live OurAirports CSV renamed `KPBI`'s `iata_code` to `DJT`, dropping Palm Beach (`PBI`) under naive IATA joins. | Join OurAirports strictly on canonical ICAO `ident` (`K`+IATA for CONUS; `PHNL`/`PHOG`/`PANC`/`TJSJ` for non-CONUS), recovering **60/60** exact airport coordinates. |
| **D-4.3** | Forensic date audit of clear-sky weather spikes revealed post-hurricane recovery carryover (`2024-10-10/11` Hurricane Milton, `2022-09-30/10-01` Hurricane Ian, `2022-12-25/26` Winter Storm Elliott) inside $\mathcal{C}_{\text{strict}}$. | Added **Layer 6 (`sens_quiet_no_24h_storm_recovery`)**: excludes flights whose origin or destination had severe METAR or FAA WX TMI in the prior 24 hours OR occurred on any nationwide mega-storm day ($\ge 4\%$ national weather disruption). All headline ULCC anomalies survive strongly (`F9`: `+2.14/1k`, 4.8× peers; `NK`: `+1.48/1k`, 2.8× peers; `HA`: `+1.45/1k`). |
| **D-4.4** | Top-25 severe-weather placebo initially included tiny-sample mainland cells (`HA: n=3`, `G4: n=1`) causing degenerate `SE = 0` artifacts. | Expanded severe-weather placebo to **Top 100** exogenously selected storm airport-days (`FAA WX GS >= 3h` and `Severe METAR >= 6h`) with minimum support `matched_flights >= 100`. |
| **D-4.5** | Within-operator regional partner audit (`within_operator_regional_audit.csv`) uncovered an unexpected natural experiment: identical regional operator **SkyWest (`OO`)** exhibits a `6.57/1k` clear-sky weather rate (`20.66/1k` at LAX, peaking at `56.6/1k` in 2021 and `37.7/1k` in 2022 before dropping 93% after Delta's LAX Terminal 3 Sky Way opening in mid-2022) when operating for **Delta (`DL`)**, vs. `1.60–2.11/1k` when operating for **Alaska (`AS`), American (`AA`), and United (`UA`)** on the exact same West Coast routes. | Formally exported in `results/within_operator_regional_audit.csv` and separated from mainline findings so Delta's opposing cancellation (`-0.77/1k`, lowest in U.S.) vs. regional-delay (`+2.57/1k`) patterns are transparently reported. |
| **D-4.6** | **4-Tier Physical Weather-Severity Gradient & "Other Airlines Took Off" Alibi Design (User-Requested Extension):** Restricting only to spotless clear days (`Tier 0`) discards ~80% of all flights and ~98% of weather disruptions, missing the primary real-world *plausible-deniability* ("weather alibi") mechanism where mild/marginal flyable weather provides cover for blaming controllable disruptions on weather while competing airlines on the identical route, 2-hour window, and aircraft class take off normally. | Partition 100% of non-propagated flights (`no_inbound_prop`) strictly by exogenous physical weather into 4 mutually exclusive regimes: **Tier 0** (Spotless Clear), **Tier 1** (Marginal Flyable Weather — no severe METAR, no FAA TMI; split into **Tier 1a Above-Freezing** and **Tier 1b Freezing/De-Icing**), **Tier 2** (Moderate Weather / Active FAA GDP, no Ground Stop), and **Tier 3** (Severe Storm / FAA Weather Ground Stop). Run exact matched `(Date, Origin, Dest, 2h-UTC, Equipment)` CMH + network-consistent HDFE + First-Wave + Disrupted Weather-Share + Carrier-Substitution + Hub-vs-Hub checks across all tiers, plus the direct **"Other Airlines Took Off Cleanly"** alibi metric validated by 500 date-block carrier permutations (`src/skyalibi/alibi.py`). |

---

### 4.2 Verified Headline Empirical Summary (26,354,274 Flights; 1,348,847 Matched Clear-Sky Flights across 596,326 Multi-Carrier Cells)

1. **Confounder Attrition Waterfall (`results/attrition_waterfall.csv`):** Applying the 5-layer clear-sky + de-icing + 6h forecast-buffer filters reduces raw weather-attributed disruptions from `15.94/1k` (`420,129` events across `26.35M` flights) to `1.59/1k` (`8,612` events across `5.41M` verified clear-sky flights; `1,099` events in `710,891` first-wave morning departures at `1.55/1k`).
2. **Naive Baseline Reversal (`results/baselines_carrier.csv` vs. `results/matched_cmh_estimates.csv` & `results/hdfe_carrier_estimates.csv`):**
   - Naive raw weather share (`B0`) ranks **American (`AA`: `23.51/1k`)** #1 worst and **United (`UA`: `17.00/1k`)** #4 worst due to hub geography.
   - Under matched strict clear-sky identification (**CMH** & **HDFE**, virtually identical point estimates and PPML rank order):
     - **Frontier (`F9`)**: **`+2.37/1k`** CMH (`3.60` vs. `1.21/1k`, 3.0× peers, $q = 0.0008$) | **`+2.34/1k`** HDFE ($q = 0.00004$) | Disrupted Weather Share **`+2.55 pp`** ($q = 0.008$) | Quiet No-24h-Storm **`+2.14/1k`** (4.8× peers, $q = 0.0028$). Driven overwhelmingly by pre-assigned (`Tail_Number = NULL`) `Code B` cancellations (`+1.83/1k`) and surging sharply post-Sept 2022 (`-0.67/1k` pre-dashboard → `+3.54/1k` post-dashboard; `2024: +5.25/1k`, `2025: +3.41/1k`).
     - **Spirit (`NK`)**: **`+2.15/1k`** CMH (`3.49` vs. `1.36/1k`, 2.6× peers, $q = 0.004$) | **`+2.10/1k`** HDFE ($q = 0.00004$) | **First-Wave Morning Departures `+2.16/1k`** CMH ($q = 0.038$) / **`+2.05/1k`** HDFE ($q = 0.028$) | Disrupted Weather Share **`+2.91 pp`** ($q = 0.033$, while `Carrier` rate is **`-8.12/1k`** below peers—direct substitution signature!) | Quiet No-24h-Storm **`+1.48/1k`** (2.8× peers, $q = 0.0044$).
     - **Hawaiian (`HA`)**: **`+1.43/1k`** CMH (`1.42` vs. `0.14/1k`, $q = 0.00001$) | **`+0.91/1k`** HDFE ($q = 0.0036$) | Quiet No-24h-Storm **`+1.45/1k`** ($q = 0.00003$), concentrated on inter-island `OGG↔HNL` delays vs. Southwest (`WN`).
     - **American (`AA`)** collapses to zero (`-0.05/1k`, $q = 0.74$; `-0.37/1k` on quiet days). **Delta (`DL`)** is neutral overall (`+0.13/1k`, $q = 0.49$) due to lowest clear-sky weather cancellations (`-0.77/1k`, $q = 10^{-6}$) offset by regional-partner weather delays (`+0.90/1k` overall; SkyWest `OO/DL` at LAX `20.66/1k` in 2021–2022).
     - **United (`UA`: `-1.04/1k`, $q = 2 \times 10^{-9}$)**, **Alaska (`AS`: `-1.02/1k`, $q = 7 \times 10^{-7}$)**, and **Southwest (`WN`: `-0.46/1k`, $q = 0.004$)** consistently report the lowest clear-sky weather rates.
   - **Broad Weather + Unmatched NAS (`y_wx_plus_unas`):** Massive, uniform divergence: **Spirit (`+21.5/1k`)**, **Alaska (`+21.4/1k`)**, **Frontier (`+21.3/1k`)**, and **Allegiant (`+17.0/1k`)** exceed competitors by ~2× on clear-sky flights with zero FAA GS/GDP, whereas **Hawaiian (`-15.4/1k`)**, **Delta (`-8.7/1k`)**, **Southwest (`-6.3/1k`)**, and **United (`-5.0/1k`)** sit far below peers.
3. **Regulatory Shock (`results/policy_did_estimates.csv` & `results/policy_regime_carrier_cmh.csv`):**
   - **Honest Null on Industry-Wide Overnight-Hotel DiD/Triple-Diff:** Industry-wide evening-vs-daytime DiD (`-0.36/1k`, $p = 0.21$) and Hotel-Carriers vs. Frontier triple-diff (`+0.004/1k`, $p = 0.996$) are **statistically null**—in fact, industry-wide clear-sky `Carrier` disruptions fell on evening flights (`-4.68/1k`, $p = 0.0065$), and **Frontier (`F9`)**—the lone non-hotel carrier—paradoxically showed the **largest post-Sept 2022 surge** (`-0.67/1k` pre → `+3.54/1k` post, leaping from 1 clear-sky weather delay in 3 years to 117 across 2023–2025), likely reflecting the new 3h+ controllable meal-voucher commitment and/or internal 2023–2025 coding-policy changes rather than overnight hotel avoidance alone.
4. **Falsification & Placebo Audit (`results/audit_digest.json`):**
   - **Placebo B (500 Cluster-Preserving Carrier Permutations):** **CLEAN PASS** — null mean bias `0.011/1k`, empirical Type-I error at $\alpha = 0.05$ = **`4.96%`**, exact randomization-inference $p$-values (`F9: 0.002`, `NK: 0.002`, `HA: 0.002`, `UA: 0.002`, `AS: 0.002`) match block-bootstrap inference.
   - **Placebo A (Top-100 Severe-Weather Airport-Days, $n \ge 100$):** **NUANCED PASS** — Clear-sky top outliers `F9` (`-19.3/1k`, `-8.6%`, $q = 0.47$) and `NK` (`+9.7/1k`, `+4.4%`, $q = 0.76$) show **zero excess** during real storms, and rank correlation with clear-sky gaps is completely null (Spearman $\rho = 0.31$, $p = 0.46$). Genuine storm-day differences do exist across legacy hubs (e.g., `AA` `+39%` vs. `DL` `-26%`), reflecting real differences in storm cancellation vs. delay-recovery protocols during severe events—an important caveat documented transparently rather than glossed over.
   - **Placebo C (Security Negative Control):** Magnitudes are sub-1 per 1k (`max |excess| = 0.95/1k`), revealing minor baseline BTS reporting-convention differences (`NK` logs `1.49/1k` security delays while `F9` logs literally `0.000/1k` across 66,593 flights)—confirming why our findings must be framed as *statistically anomalous excess weather attribution* and checked against `Carrier` substitution rather than relying on any single code column in isolation.
5. **4-Tier Weather-Alibi Gradient & "Other Airlines Took Off" Audit (`D-4.6`; `results/alibi_*.csv`, 21.04M non-propagated flights; 3.63M matched warm-flyable flights across 1.62M cells):**
   - **Direct "Other Airlines Took Off Cleanly" Rate (`alibi_tier_summary.csv`):** In matched `(Date, Origin, Dest, 2h-UTC, Equipment)` cells, **`88.9%`** of clear-sky (`Tier 0`) weather claims, **`74.2%`** of warm marginal-weather (`Tier 1a`, 10.1M flights) weather claims, and **`76.7%`** of active-GDP (`Tier 2`) weather claims occurred while **every competing airline on the exact same route, 2-hour window, and aircraft class took off with zero weather delay or cancellation**.
   - **The Plausible-Deniability Gradient (`alibi_weather_gradient_cmh.csv`, `alibi_hdfe_tiers.csv`):** Expanding beyond spotless sunny skies (`Tier 0`) into everyday flyable marginal weather (`Tier 1a`, zero FAA TMI, zero severe METAR, above freezing) dramatically amplifies excess weather attribution—and reveals a sharp split inside the Big Four legacy airlines:
     - **Allegiant (`G4`)**: `+1.87/1k` (`Tier 0`) → **`+7.83/1k`** (`Tier 1a`, $q=0.0049$; HDFE `+7.80/1k`, $q=0.0049$); lone-weather rate **`9.35/1k`** (`97.5%` while all rivals flew cleanly); `+36.7/1k` on Weather + Unmatched NAS.
     - **Frontier (`F9`)**: `+2.37/1k` (`Tier 0`) → **`+4.05/1k`** (`Tier 1a`, $q=5.6\times 10^{-9}$; HDFE `+4.06/1k`, $q=3\times 10^{-12}$); disrupted weather share **`+3.06 pp`** ($q=3.7\times 10^{-7}$); lone-weather rate **`5.59/1k`** (`1,079` flights).
     - **Spirit (`NK`)**: `+2.15/1k` (`Tier 0`) → **`+3.08/1k`** (`Tier 1a`, $q=0.0003$) → **`+12.98/1k`** (`Tier 2` FAA GDP, $q=4.5\times 10^{-5}$; `+17.35/1k` at shared hubs); persists strongly on **first-wave morning flights (`+4.00/1k`, $q=1.1\times 10^{-5}$)** while logging **`-11.76/1k` fewer controllable `Carrier` disruptions ($q<10^{-15}$)**; lone-weather rate **`5.49/1k`** (`1,521` flights).
     - **American (`AA`) — Textbook Marginal-Weather Alibi Pattern:** Neutral on spotless sunny skies (`-0.05/1k`, `Tier 0`), yet jumps sharply the moment marginal flyable weather provides cover: **`+1.18/1k`** in warm marginal weather (`Tier 1a`, $q=6.8\times 10^{-5}$; HDFE `+0.88/1k`, $q=9\times 10^{-6}$), **`+1.63/1k`** on **first-wave morning flights** ($q=1.1\times 10^{-5}$; HDFE `+1.11/1k`, $q=3\times 10^{-5}$), **`+1.36 pp`** disrupted weather share ($q=4\times 10^{-6}$), **`+6.35/1k`** under active FAA GDPs (`+3.40/1k` at shared hubs, $q=0.018$), and **`3.30/1k` lone-weather rate** (`2,294` flights—58% higher than Delta, United, and Southwest!).
     - **Delta (`DL`: `-1.15/1k` in `Tier 1a`, `-1.60/1k` weather cancels, `-6.94/1k` in `Tier 2`)**, **United (`UA`: `-1.21/1k` in `Tier 1a`, `-1.81/1k` first-wave)**, **JetBlue (`B6`: `-0.84/1k` in `Tier 1a`, `-7.05/1k` in `Tier 2`)**, and **Southwest (`WN`: `-0.65/1k` in `Tier 1a`, `-0.85/1k` first-wave)** consistently attribute *less* to weather than matched peers across marginal and moderate weather.
     - **Alaska (`AS`)** exhibits a clean dual-channel split: lowest lone-weather rate in the industry (`1.38/1k`, `-0.84/1k` in `Tier 1a`), yet **`+27.14/1k` (#2 highest)** on `Weather + Unmatched NAS`.
   - **Alibi Permutation Check (`alibi_permutation_check.csv`, 500 date-block permutations on all 3.63M matched warm-flyable flights):** **CLEAN PASS** — null mean bias `0.007/1k`, empirical Type-I error at $\alpha=0.05$ = **`4.80%`**, exact randomization-inference $p$-values confirm `G4` ($p=0.002$), `F9` ($p=0.002$), `NK` ($p=0.002$), `HA` ($p=0.002$), `AA` ($p=0.006$), `UA` ($p=0.002$), `AS` ($p=0.002$), and `DL` ($p=0.012$).

---

### 4.3 Threats to Validity & Honest Limitations (Mandatory Disclosure)
1. **Unobservable Crew Cascades Outside First Wave:** BTS tracks aircraft (`Tail_Number`) but not flight crews. While our **First-Wave Morning Stratum** isolates overnight-rested crews (`NK` remains significant at `+2.16/1k`, $q = 0.038$; `F9` drops to `-0.27/1k` in first wave because Frontier's clear-sky `Code B` spikes are overwhelmingly mid/late-day advance unassigned-tail cancellations!), part of midday/evening clear-sky weather attribution can still reflect legitimate upstream crew-weather cascades on non-overnight rotations.
2. **Pre-Assigned `Code B` Cancellations (`Tail_Number = NULL`):** Frontier's clear-sky excess (`+2.37/1k`) concentrates in advance cancellations lacking an assigned tail number (`sens_tail_assigned_cancels_only`: `F9 = -0.58/1k` vs. `NK = +2.50/1k`), meaning BTS cannot prove whether a pre-assigned cancellation stemmed from an unfulfilled regional weather forecast outside our $\pm 6$h / 24h airport window vs. strategic scheduling cuts—though matched competitors on the identical OD route faced the exact same NWS forecasts and operated normally.
3. **Micro-Scale / Inter-Island Weather:** Hawaiian (`HA` vs. `WN` on `OGG↔HNL`, `1.42/1k` vs. `0.14/1k`) could partially reflect inter-island micro-climate wind-shear/trade-wind operating thresholds not captured in hourly airport ASOS summaries, though both carriers operate narrowbody jets (B717/A321 vs. B737) on identical runways.
4. **No Direct Proof of Dispatcher Intent:** Econometric audit of federal filings identifies *statistically anomalous excess weather attribution* and *substitution patterns* (`Weather` up while `Carrier` down on `NK`, and brand-specific divergence inside identical operator `SkyWest OO`), not legal proof of individual malicious intent.

---

### 4.4 Pre-Publication Bulletproofing Checks (`D-4.7`; `src/skyalibi/bulletproof.py`)
Before finalizing Phase 5 manuscript claims and figures, three targeted bulletproofing checks were coded into `src/skyalibi/bulletproof.py` (wired into `run_all.py`) and verified deterministically:

1. **Rival-Count Sensitivity on the "3 Out of 4" Statistic (`results/alibi_rival_count_sensitivity.csv`, `results/alibi_rival_count_by_carrier.csv`):**
   - Requiring only $\ge 1$ matched rival flight might raise concerns about idiosyncratic single-rival comparisons. We re-estimated the share of weather-coded disruptions where *every* matched rival operated cleanly under four escalating cell thresholds (with exact Wilson 95% CIs):
     - **Tier 1a Warm Marginal Weather (`10.11M` flights):** $\ge 1$ rival flight: **`74.2%`** `[73.3%, 75.1%]` ($n=9{,}140$ events); $\ge 2$ rival flights: **`67.6%`** `[65.1%, 70.0%]` ($n=1{,}405$); $\ge 3$ rival flights: **`71.3%`** `[64.7%, 77.1%]` ($n=202$); $\ge 2$ *distinct rival airlines* ($\ge 3$ carriers in the exact cell): **`66.9%`** `[64.0%, 69.6%]` ($n=1{,}087$).
     - **Tier 0 Spotless Clear (`5.41M` flights):** $\ge 1$ rival: **`88.9%`** `[87.5%, 90.3%]`; $\ge 2$ rivals: **`86.8%`** `[83.1%, 89.7%]`; $\ge 3$ rivals: **`72.7%`** `[59.8%, 82.7%]`; $\ge 2$ distinct rival airlines: **`86.8%`** `[82.3%, 90.2%]`.
     - **All Flyable Pooled (Tiers 0 + 1a + 1b):** $\ge 1$ rival: **`73.7%`** `[73.0%, 74.4%]`; $\ge 2$ rivals: **`69.3%`** `[67.4%, 71.2%]`; $\ge 3$ rivals: **`67.7%`** `[62.5%, 72.5%]`; $\ge 2$ rival airlines: **`68.8%`** `[66.5%, 71.0%]`.
     - **Severe Storm Contrast (`Tier 3`, $\ge 3$ rival flights):** Drops to **`35.1%`** `[31.7%, 38.6%]` — less than half the warm-marginal rate, confirming multi-rival consensus cleanly separates genuine severe storms from anomalous lone-carrier weather claims.
2. **Exact 95% CIs Across Every Headline Comparison & Orthogonal Unmatched-NAS Channel (`results/alibi_pure_unas_cmh.csv`, `results/skywest_lax_ci.csv`, `results/alibi_policy_shift_ci.csv`):**
   - **American (`AA`):** Neutral on Spotless Clear (`-0.05/1k [-0.33, +0.26]`, $q=0.74$) $\rightarrow$ jumps to **`+1.18/1k [+0.66, +1.77]`** ($q=6.8\times 10^{-5}$) in Warm Marginal Weather, **`+1.63/1k [+0.98, +2.30]`** ($q=1.1\times 10^{-5}$) on overnight-rested First-Wave departures, and **`+6.35/1k [+3.98, +8.71]`** ($q=4.5\times 10^{-7}$) under FAA GDPs (`+3.40/1k [+0.78, +6.08]` inside shared competitive hubs).
   - **Spirit (`NK`) Weather-vs.-Carrier Substitution:** Warm Marginal Weather excess **`+3.08/1k [+1.60, +4.76]`** ($q=3.1\times 10^{-4}$) paired directly with **`-13.78/1k [-17.06, -10.13]`** ($q=8.4\times 10^{-14}$) *fewer* controllable Air Carrier disruptions; post-Sept 2022 3h+ Weather share surged **`+21.1 pp [+4.1, +34.6]`** (`22.1%` $\rightarrow$ `43.2%`) while Air Carrier share dropped **`-26.4 pp [-40.4, -9.3]`** (`67.8%` $\rightarrow$ `41.5%`).
   - **Frontier (`F9`) Post-2022 Surge:** Warm-flyable matched excess leaped from **`-0.06/1k [-1.05, +1.02]`** pre-Sept 2022 ($q=0.91$) to **`+5.83/1k [+3.83, +8.35]`** in 2022--2024 ($q=3.0\times 10^{-6}$) and **`+3.37/1k [+2.01, +5.08]`** in 2024--2025 ($q=6.4\times 10^{-5}$); 3h+ Weather share shifted **`+9.1 pp [+2.3, +15.4]`** vs. Air Carrier **`-11.4 pp [-17.4, -5.2]`**.
   - **SkyWest-at-LAX (`OO`) Before vs. After Delta Terminal 3 (Wilson 95% CIs):** Delta Connection (`OO->DL`) averaged **`45.55/1k [40.68, 50.97]`** across 2021--2022 (`288/6,323` clear-sky flights; `2021: 56.64 [48.41, 66.17]`, `2022: 37.74 [32.07, 44.36]`) vs. United `1.64 [0.56, 4.82]`, American `1.60 [0.69, 3.75]`, Alaska `0.00 [0.00, 1.32]`; immediately after Delta's Terminal 3 opening (mid-2022), `OO->DL` collapsed **95.5%** across 2023--2025 to **`2.07/1k [1.29, 3.31]`** (`17/8,212`), indistinguishable from peers.
   - **Pure Orthogonal Unmatched NAS (`y_wx_plus_unas AND NOT y_wx_any`, zero FAA GS/GDP):** Separating pure Unmatched NAS from Extreme Weather prevents double-counting in our 2D quadrant analysis. In warm marginal weather: **Allegiant (`+38.87/1k [+26.63, +50.66]`)**, **Alaska (`+31.14/1k [+29.49, +32.81]`)**, **Frontier (`+22.30/1k [+20.37, +24.31]`)**, **Spirit (`+20.42/1k [+18.75, +22.14]`)**, and **JetBlue (`+7.14/1k [+5.34, +9.06]`)** exceed peers, whereas **American (`-2.08/1k [-3.18, -1.11]`)**, **Southwest (`-5.52/1k [-6.37, -4.69]`)**, **United (`-6.84/1k [-7.85, -5.71]`)**, **Delta (`-10.90/1k [-11.69, -10.01]`)**, and **Hawaiian (`-30.71/1k [-34.16, -27.39]`)** sit below peers—cleanly isolating Alaska's pure-NAS pattern versus American's pure Extreme-Weather pattern and ULCCs' dual-channel pattern.
   - **Severe-Storm Placebo (`placebo_severe_weather_cmh.csv`, Top-100 severe airport-days):** Clear-sky/mild-weather top outliers Frontier (`-19.3/1k [-66.0, +21.9]`, `-8.6%`, $q=0.47$) and Spirit (`+9.7/1k [-38.8, +55.6]`, `+4.4%`, $q=0.76$) show zero statistically significant excess during real storms (and Allegiant is likewise null in Tier 3 severe storms: `+18.4/1k [-7.3, +42.5]`, $q=0.15$).
3. **Conservative Lower-Bound Scale of Excess Flights & Passengers Affected (`results/alibi_scale_lower_bound.csv`):**
   - Using equipment-class average seat capacities multiplied by a strictly conservative **82% domestic load factor** (below DOT's 2022--2025 ~84--85% average: `mainline_narrowbody = 135 pax`, `mainline_widebody = 213`, `regional_jet = 57`, `turboprop = 41`, `unknown = 98`):
     - **Strictest Matched Head-to-Head Cells Only (Extreme Weather, Positive-Excess Carriers `NK, F9, AA, HA, G4`):** **`2,109` excess flights** `[1,238, 3,090]` affecting **`~303,600` passengers** `[178,800, 444,700]`.
     - **Conservative Top-60 Network Projection (Applying Matched CMH Excess Rates to Non-Propagated Flyable Flights on Top-60 Airports; excludes smaller airports and propagated legs):** **`6,930` excess flights** `[3,961, 10,222]` affecting **`~975,600` passengers** `[559,900, 1,438,100]` (`AA: 3,057 flights / ~400k pax`, `NK: 2,007 / ~301k pax`, `F9: 1,543 / ~226k pax`, `HA: 209 / ~33k pax`, `G4: 114 / ~15k pax`).
     - **Direct Matched "Lone Weather Blamer" Events (All 10 Carriers, Every Rival Flew Clean):** **`10,517` flights** affecting **`~1.39 million` passengers**.
     - **Broad Weather + Unmatched NAS (Strictest Matched Head-to-Head Only, Positive-Excess Carriers `AS, NK, F9, B6, G4`):** **`19,275` excess flights** `[17,650, 20,816]` affecting **`~2.56 million` passengers** `[2.34M, 2.78M]`.

4. **Unmatched ATC/NAS Gate-Delay vs. Block-Overrun Mechanism Decomposition & 2025 Audit (`D-4.8`; `results/alibi_nas_mechanism_decomp.csv`, `results/alibi_pure_unas_cmh.csv`, `results/alibi_scale_lower_bound.csv`):**
   - **Why This Decomposition Is Essential:** Across Top-60 airports in flyable weather (zero severe storm, zero FAA GS/GDP), raw Pure Unmatched NAS hits **`100,976` flights/yr** (**`109,630` flights in 2025**; `142,098` across all non-propagated flights with `NAS >= 15m` and zero FAA TMI)—8–10× larger than Extreme Weather (`13,790` raw flights/yr; `1,223` Top-60 projected excess flights/yr). Top-60 projected causal excess on Pure Unmatched NAS totals **`55,179` flights** (`9,738/yr`, `~1.24M` passengers/yr), led by **Alaska (`AS`: `4,579/yr`, `~479k` pax/yr)**, **Spirit (`2,472/yr`)**, **Frontier (`1,768/yr`)**, and **JetBlue (`800/yr`)**.
   - **Preempting Two Aviation-Economist Counterarguments (Schedule Padding & SEA/PDX Local Metering):**
     - *Schedule padding ruled out:* Matched block-time differentials (`crs_elapsed_min`) show Alaska schedules virtually identical block times to rivals (`-0.44 min` overall; `+0.76 min` *longer* away from SEA/PDX; `+1.93 min` *longer* East→West), and Frontier schedules `+5.78 min` *longer* than rivals.
     - *Seattle/Portland local TRACON ruled out:* Restricting strictly to non-SEA and non-PDX routes (`67,516` matched Alaska flights), Alaska's matched Pure Unmatched-NAS excess remains **`+26.22/1k [+23.81, +28.75]`** (`54.0/1k` vs. `28.2/1k`).
   - **Exact Mechanism Split (Gate-Delayed `dep_delay >= 15m` vs. On-Time Gate Departure `dep_delay < 15m`):**
     - *Mechanism 1 — Gate-Delayed Unmatched NAS (`dep_delay >= 15m`, zero FAA GS/GDP):* Flights sit delayed at the departure gate (`mean dep_delay = 49–86 min`) with zero FAA hold while matched rivals depart cleanly, yet are attributed to `NAS`. Leaders: **Allegiant (`+13.49/1k [+8.05, +18.38]`, `25.3%` of gate-delayed flights)**, **Spirit (`+12.86/1k [+12.08, +13.68]`, `29.0%`; `82.2 min` avg gate delay vs. only `+4.1 min` en-route overrun)**, **Alaska (`+7.22/1k [+6.70, +7.82]`, `16.9%` — `2.37×` matched rivals!)**, **Frontier (`+4.78/1k [+4.10, +5.51]`)**, and **JetBlue (`+4.13/1k [+3.42, +4.86]`)**, versus **United (`-3.68/1k`)**, **Delta (`-3.41/1k`)**, **Southwest (`-1.72/1k`)**, **American (`-0.89/1k`)**, and **Hawaiian (`-3.89/1k`, `1.7%`)**. Even this indisputable gate-delayed channel alone totals **`21,013` Top-60 excess flights (`3,708/yr`; `~500,600` pax/yr)**—3× larger than Extreme Weather! On severe **`60m+`** unmatched NAS, the exact same five carriers lead (`G4 +6.51`, `NK +5.87`, `F9 +3.80`, `B6 +2.58`, `AS +2.13` vs. `DL -1.60`, `UA -1.61`, `WN -1.67`).
     - *Mechanism 2 — On-Time-Departure Block Overrun Default (`dep_delay < 15m, arr_delay >= 15m`):* Accounts for `74%` of Alaska's headline `+28.07/1k` excess (`+20.85/1k [+19.70, +21.97]`) and `77%` of Frontier's (`+16.08/1k`), because Alaska overruns scheduled block time twice as often as Delta (`54.9/1k` vs. `26.1/1k`, avg `-3.84m` vs. `-8.30m`) and defaults `77.4%` of block overruns into `NAS` (whereas Hawaiian defaults only `4.3%`). Transparently separating both mechanisms prevents any critic from dismissing the gate-delayed NAS channel as benign airborne overruns while keeping Alaska's framing 100% scientifically exact.
   - **2025 Hotspot Verification:** In 2025 warm mild weather (`n >= 400`), Alaska holds 8 of the top 10 airport unmatched-NAS excess spots nationwide (`FLL 152.3/1k` [`3.04×` rivals], `TPA 140.3/1k` [`2.96×`], `DCA 136.6/1k` [`2.52×`], `SMF 131.2/1k` [`5.31×`], `JFK 130.6/1k` [`1.88×`], `OAK 80.0/1k` [`3.89×`]), and American (`AA` + PSA `OH`) holds 7 of the top 10 warm mild-weather Extreme Weather spots (`CVG 28.7/1k`, `IAH 22.2/1k` [`5.2×`], `BNA 21.0/1k` [`5.0×`], `CMH 21.2–22.1/1k`).

---

### Phase 5 Completion
- [x] Full automated pipeline implemented (`src/skyalibi/`, `run_all.py`, `Makefile`, `config.yaml`, `tests/test_pipeline.py`) adhering strictly to Section 5 craftsmanship & reproducibility standards.
- [x] All multi-year, 4-tier Weather-Alibi, payout-threshold policy shift, within-operator regional, sensitivity, placebo, and pre-publication bulletproofing CSVs (`src/skyalibi/bulletproof.py`) generated deterministically in `results/`.
- [x] Explicit user approval received (2026-12-29) for Phase 5.
- [x] Reproducible publication-grade vector PDF + 300-DPI PNG figures generated directly from `results/*.csv` via `src/skyalibi/figures.py` (`make figures`).
- [x] Whitepaper (`paper/WHITEPAPER.md`), LaTeX paper (`paper/skyalibi_paper.tex` + compiled `paper/skyalibi_paper.pdf`), and artifact `README.md` updated under "The Weather Alibi" framing and verified against exact CSV numbers.

