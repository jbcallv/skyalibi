# The Weather Alibi (`skyalibi`)

**Cross-Carrier Causal Auditing of Airline "Weather" & Unmatched "ATC/NAS" Attribution in U.S. Federal Aviation Filings**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Reproducible Pipeline](https://img.shields.io/badge/reproducible-make%20reproduce-brightgreen.svg)](Makefile)

**SkyAlibi** is a fully reproducible causal audit of **26,354,274 U.S. domestic flights** across the 60 busiest airports (2019 and May 2021 – December 2025) investigating when airlines report statistically anomalous excess **"Weather"** or **"Unmatched NAS"** disruptions while competing carriers flying the **exact same route, 2-hour UTC window, and aircraft class** take off cleanly.

- **Compiled Research Paper (PDF):** [paper/skyalibi_paper.pdf](paper/skyalibi_paper.pdf) ([LaTeX source](paper/skyalibi_paper.tex))
- **Executive & Technical Whitepaper:** [paper/WHITEPAPER.md](paper/WHITEPAPER.md)
- **Full Research & Methodological Decision Log:** [DECISIONS.md](DECISIONS.md)
- **Deterministic Result Tables (28 CSVs):** [results/](results/)

![The 110k/yr Unmatched ATC/NAS Loophole & Gate-Delay Decomposition](paper/figures/fig4_weather_vs_nas_quadrant.png)

---

## Headline Empirical Results

1. **Multi-Rival Consensus ("~7 in 10" Holds Under Strict Rival Counts):** Across `2.18M` matched warm mild-weather flights (zero severe METAR, zero FAA ground stops/GDPs, above freezing), **74.2%** (`95% CI: [73.3%, 75.1%]`) of weather claims occurred while *every* rival on the identical route, 2-hour window, and aircraft class took off cleanly—holding at **67.6%** (`[65.1%, 70.0%]`) when requiring $\ge 2$ rival flights, **71.3%** (`[64.7%, 77.1%]`) with $\ge 3$ rival flights, and **66.9%** (`[64.0%, 69.6%]`) with $\ge 2$ *distinct* competing airlines (versus **35.1%** `[31.7%, 38.6%]` in genuine severe storms; `results/alibi_rival_count_sensitivity.csv`).
2. **The Mild-Weather Alibi Gradient (`results/alibi_weather_gradient_cmh.csv`):**
   - **Allegiant (`+7.83/1k [+2.80, +13.16]`)**, **Frontier (`+4.05/1k [+2.82, +5.35]`)**, **Spirit (`+3.08/1k [+1.60, +4.76]`)**, and—uniquely among the Big Four—**American (`+1.18/1k [+0.66, +1.77]`)** significantly exceed matched peers in warm mild weather, whereas **United (`-1.21/1k`)**, **Delta (`-1.15/1k`)**, **Alaska (`-0.84/1k`)**, **JetBlue (`-0.84/1k`)**, and **Southwest (`-0.65/1k`)** attribute less.
   - **American** is neutral on spotless clear days (`-0.05/1k [-0.33, +0.26]`), jumps to `+1.18/1k` under mild weather cover, persists at **`+1.63/1k [+0.98, +2.30]`** on overnight-rested first-wave morning flights, and reaches **`+6.35/1k [+3.98, +8.71]`** under FAA flow control.
   - **Spirit** pairs `+3.08/1k` mild-weather excess directly with **`-13.78/1k [-17.06, -10.13]`** *fewer* controllable Air Carrier disruptions.
   - **Severe-Storm Placebo (`results/placebo_severe_weather_cmh.csv`):** On the Top-100 severe-weather airport-days, mild-weather outliers **Frontier (`-8.6% [-29.4%, +9.8%]`, $q=0.47$)** and **Spirit (`+4.4% [-17.4%, +24.9%]`, $q=0.76$)** show zero excess.
3. **The 110k/yr Unmatched ATC/NAS Loophole & Gate-Delay Mechanism (`results/alibi_pure_unas_cmh.csv`, `results/alibi_nas_mechanism_decomp.csv`, `results/alibi_scale_lower_bound.csv`):**
   - Raw **Pure Unmatched NAS** on flyable Top-60 flights (zero FAA GS/GDP) averages **`100,976` flights/yr** (**`109,630` in 2025**; `142,098` across all non-propagated flights)—**8–10× larger** than Extreme Weather (`1,223` Top-60 excess flights/yr, `~172k` pax/yr). Top-60 projected causal excess hits **`9,738` flights/yr (`~1.24M` pax/yr)**, led by **Alaska (`4,579/yr`, `+31.14/1k` warm mild, persisting at `+26.22/1k` off SEA/PDX routes with zero schedule-padding gap)**, **Spirit (`2,472/yr`)**, **Frontier (`1,768/yr`)**, and **JetBlue (`800/yr`)**.
   - **Isolating Indisputable Gate-Delayed Unmatched NAS (`DepDelay ≥ 15m`, Zero FAA Hold):** Even stripping all on-time-departure block overruns (`74%` of Alaska's headline total), flights delayed `49–86 min` at the gate with zero FAA hold still show massive causal excess led by **Allegiant (`+13.49/1k [+8.05, +18.38]`)**, **Spirit (`+12.86/1k [+12.08, +13.68]`; `29.0%` of gate-delayed flights, `82.2 min` avg gate delay vs. `+4.1 min` en-route overrun)**, **Alaska (`+7.22/1k [+6.70, +7.82]`, `2.37×` matched rivals)**, **Frontier (`+4.78/1k`)**, and **JetBlue (`+4.13/1k`)**—totaling **`21,013` Top-60 excess flights (`3,708/yr`, `~501k` pax/yr)**, 3× larger than Extreme Weather.
   - In 2025 warm mild weather, Alaska held **8 of the top 10** airport unmatched-NAS hotspots nationwide (`FLL 152.3/1k`, `3.04×` rivals; `TPA 140.3/1k`, `2.96×`; `DCA 136.6/1k`, `2.52×`; `SMF 131.2/1k`, `5.31×`), while American (`AA` + PSA `OH`) held **7 of the top 10** mild-weather Extreme Weather hotspots (`IAH 22.2/1k`, `5.2×`; `BNA 21.0/1k`, `5.0×`).
4. **SkyWest-at-LAX Within-Operator Natural Experiment (`results/skywest_lax_ci.csv`):** Flying identical jets out of LAX under clear skies, **SkyWest (`OO`)** coded **`45.55/1k [40.68, 50.97]`** weather delays for **Delta** across 2021–2022 (`56.6/1k` in 2021; `37.7/1k` in 2022) versus `0.00–1.64/1k` for United, American, and Alaska—before collapsing **95.5%** to **`2.07/1k [1.29, 3.31]`** after Delta opened LAX Terminal 3 in mid-2022.
5. **Post-September 2022 Payout-Threshold Shift (`results/alibi_policy_shift_ci.csv`):** After DOT's September 2, 2022 Customer Service Dashboard made meal vouchers (`3h+`) and hotels enforceable, **8 of 10 carriers** shifted payout-eligible 3h+ warm-flyable disruptions out of `Air Carrier` and into `Weather` (Spirit `+21.1 pp [+4.1, +34.6]` / `-26.4 pp`; Frontier `+9.1 pp [+2.3, +15.4]` / `-11.4 pp`, matched excess `-0.06 → +5.83/1k`; American `+4.8 pp` / carrier `-17.4 pp`), while short non-payout delays (`15–179 min`) fell (`1.08% → 0.89%`). Only **United (`-8.8 pp [-14.8, -3.3]`)** and **Southwest (`-6.0 pp`)** moved the opposite way.
6. **Falsification Passed (`results/alibi_permutation_check.csv`):** 500 date-block carrier permutations across `3.63M` matched warm-flyable flights yield `0.007/1k` null bias and **`4.80%`** empirical Type-I error at $\alpha=0.05$.

---

## Reproducing Everything From Raw Public Downloads

All five public data feeds (DOT BTS Marketing Carrier, NOAA/IEM ASOS/METAR, AWC Convective SIGMETs, FAA ATCSCC GS/GDP Archive v1.0.1, FAA Civil Aircraft Registry, and OurAirports coordinates) download automatically and cache under `data/` (gitignored).

```bash
make setup
make reproduce
make figures
make paper
make test
```

- `make setup`: Installs pinned Python dependencies via `uv` (`pyproject.toml` + `uv.lock`).
- `make reproduce`: Runs `uv run python run_all.py --config config.yaml` end-to-end to rebuild all 28 deterministic CSVs and `results/audit_digest.json`.
- `make figures`: Generates all 5 publication-grade vector PDF + 300-DPI PNG figures in `paper/figures/` directly from `results/*.csv`.
- `make paper`: Compiles `paper/skyalibi_paper.tex` into `paper/skyalibi_paper.pdf` via `tectonic`.
- `make test`: Runs `pytest`, verifying UTC/DST conversion, synthetic CMH/HDFE causal recovery, deterministic block bootstrap, zero code comments, and $\le 3$ parameters per function across all source files.

---

## Repository Structure

```text
skyalibi/
├── DECISIONS.md          # Complete Phase 1–5 research, filter, bulletproofing & threat-to-validity log
├── README.md             # Artifact overview & single-command reproduction guide
├── Makefile              # setup, reproduce, figures, paper & test targets
├── config.yaml           # Central pinned date window, URLs, thresholds & RNG seed
├── pyproject.toml        # Pinned dependencies (uv.lock)
├── run_all.py            # End-to-end pipeline entry point
├── src/skyalibi/         # Modular ingestion, 5-layer enrichment, CMH, HDFE, alibi, bulletproof, policy, placebos & figures
├── tests/                # Unit tests & AST craftsmanship checks
├── results/              # 28 deterministic output CSVs & audit_digest.json
└── paper/
    ├── WHITEPAPER.md     # Readable technical & executive whitepaper
    ├── skyalibi_paper.tex # Submission-ready LaTeX paper
    ├── skyalibi_paper.pdf # Compiled research manuscript
    └── figures/          # 5 publication-grade vector PDF + 300-DPI PNG figures
```
