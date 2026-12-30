# The Weather Alibi (`skyalibi`)

**Cross-Carrier Causal Auditing of Airline "Weather Delay" Attribution in U.S. Federal Aviation Filings**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Reproducible Pipeline](https://img.shields.io/badge/reproducible-make%20reproduce-brightgreen.svg)](Makefile)

**SkyAlibi** is a fully reproducible causal audit of **26,354,274 U.S. domestic flights** across the 60 busiest airports (2019 and May 2021 – December 2025) investigating when airlines report statistically anomalous excess **"Weather"** or **"Unmatched NAS"** disruptions while competing carriers flying the **exact same route, 2-hour UTC window, and aircraft class** take off cleanly.

- **Compiled Research Paper (PDF):** [paper/skyalibi_paper.pdf](paper/skyalibi_paper.pdf) ([LaTeX source](paper/skyalibi_paper.tex))
- **Executive & Technical Whitepaper:** [paper/WHITEPAPER.md](paper/WHITEPAPER.md)
- **Full Research & Methodological Decision Log:** [DECISIONS.md](DECISIONS.md)
- **Deterministic Result Tables (27 CSVs):** [results/](results/)

![Clear-Sky vs Mild-Weather Alibi vs Severe-Storm Placebo](paper/figures/fig2_alibi_gradient_vs_placebo.png)

---

## Headline Empirical Results

1. **Multi-Rival Consensus ("~7 in 10" Holds Under Strict Rival Counts):** Across `2.18M` matched warm mild-weather flights (zero severe METAR, zero FAA ground stops/GDPs, above freezing), **74.2%** (`95% CI: [73.3%, 75.1%]`) of weather claims occurred while *every* rival on the identical route, 2-hour window, and aircraft class took off cleanly—holding at **67.6%** (`[65.1%, 70.0%]`) when requiring $\ge 2$ rival flights, **71.3%** (`[64.7%, 77.1%]`) with $\ge 3$ rival flights, and **66.9%** (`[64.0%, 69.6%]`) with $\ge 2$ *distinct* competing airlines (versus **35.1%** `[31.7%, 38.6%]` in genuine severe storms; `results/alibi_rival_count_sensitivity.csv`).
2. **The Mild-Weather Alibi Gradient (`results/alibi_weather_gradient_cmh.csv`):**
   - **Allegiant (`+7.83/1k [+2.80, +13.16]`)**, **Frontier (`+4.05/1k [+2.82, +5.35]`)**, **Spirit (`+3.08/1k [+1.60, +4.76]`)**, and—uniquely among the Big Four—**American (`+1.18/1k [+0.66, +1.77]`)** significantly exceed matched peers in warm mild weather, whereas **United (`-1.21/1k`)**, **Delta (`-1.15/1k`)**, **Alaska (`-0.84/1k`)**, **JetBlue (`-0.84/1k`)**, and **Southwest (`-0.65/1k`)** attribute less.
   - **American** is neutral on spotless clear days (`-0.05/1k [-0.33, +0.26]`), jumps to `+1.18/1k` under mild weather cover, persists at **`+1.63/1k [+0.98, +2.30]`** on overnight-rested first-wave morning flights, and reaches **`+6.35/1k [+3.98, +8.71]`** under FAA flow control.
   - **Spirit** pairs `+3.08/1k` mild-weather excess directly with **`-13.78/1k [-17.06, -10.13]`** *fewer* controllable Air Carrier disruptions.
   - **Severe-Storm Placebo (`results/placebo_severe_weather_cmh.csv`):** On the Top-100 severe-weather airport-days, mild-weather outliers **Frontier (`-8.6% [-29.4%, +9.8%]`, $q=0.47$)** and **Spirit (`+4.4% [-17.4%, +24.9%]`, $q=0.76$)** show zero excess.
3. **Conservative Lower-Bound Real-World Scale (`results/alibi_scale_lower_bound.csv`):** At a conservative 82% load factor, positive-excess carriers account for **2,109** strictly matched flyable extreme-weather flights (`[1,238, 3,090]`; `~304k` passengers), **6,930** Top-60 network-projected flights (`[3,961, 10,222]`; `~976k` passengers), and **19,275** strictly matched `Weather + Unmatched NAS` flights (`[17,650, 20,816]`; `~2.56M` passengers).
4. **SkyWest-at-LAX Within-Operator Natural Experiment (`results/skywest_lax_ci.csv`):** Flying identical jets out of LAX under clear skies, **SkyWest (`OO`)** coded **`45.55/1k [40.68, 50.97]`** weather delays for **Delta** across 2021–2022 (`56.6/1k` in 2021; `37.7/1k` in 2022) versus `0.00–1.64/1k` for United, American, and Alaska—before collapsing **95.5%** to **`2.07/1k [1.29, 3.31]`** after Delta opened LAX Terminal 3 in mid-2022.
5. **Two Orthogonal Non-Controllable Loopholes (`results/alibi_pure_unas_cmh.csv`):** Separating *Pure Unmatched NAS* (zero FAA hold, excluding Extreme Weather) highlights **Alaska's pure-NAS channel** (`+31.14/1k [+29.49, +32.81]` NAS vs. `-0.84/1k` Extreme Weather) versus **Dual-Channel ULCCs** (Allegiant `+38.87`, Frontier `+22.30`, Spirit `+20.42`) and **Low-Attribution Benchmarks** (Delta `-10.90`, United `-6.84`, Southwest `-5.52`).
6. **Post-September 2022 Payout-Threshold Shift (`results/alibi_policy_shift_ci.csv`):** After DOT's September 2, 2022 Customer Service Dashboard made meal vouchers (`3h+`) and hotels enforceable, **8 of 10 carriers** shifted payout-eligible 3h+ warm-flyable disruptions out of `Air Carrier` and into `Weather` (Spirit `+21.1 pp [+4.1, +34.6]` / `-26.4 pp`; Frontier `+9.1 pp [+2.3, +15.4]` / `-11.4 pp`, matched excess `-0.06 → +5.83/1k`; American `+4.8 pp` / carrier `-17.4 pp`), while short non-payout delays (`15–179 min`) fell (`1.08% → 0.89%`). Only **United (`-8.8 pp [-14.8, -3.3]`)** and **Southwest (`-6.0 pp`)** moved the opposite way.
7. **Falsification Passed (`results/alibi_permutation_check.csv`):** 500 date-block carrier permutations across `3.63M` matched warm-flyable flights yield `0.007/1k` null bias and **`4.80%`** empirical Type-I error at $\alpha=0.05$.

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
- `make reproduce`: Runs `uv run python run_all.py --config config.yaml` end-to-end to rebuild all 27 deterministic CSVs and `results/audit_digest.json`.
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
├── results/              # 27 deterministic output CSVs & audit_digest.json
└── paper/
    ├── WHITEPAPER.md     # Readable technical & executive whitepaper
    ├── skyalibi_paper.tex # Submission-ready LaTeX paper
    ├── skyalibi_paper.pdf # Compiled research manuscript
    └── figures/          # 5 publication-grade vector PDF + 300-DPI PNG figures
```
