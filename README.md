# SkyAlibi: Cross-Carrier Causal Auditing of Airline "Weather Delay" Attribution

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Reproducible Pipeline](https://img.shields.io/badge/reproducible-make%20reproduce-brightgreen.svg)](Makefile)

**SkyAlibi** is a fully reproducible causal audit of **26,354,274 U.S. domestic flights** (2019 and May 2021 – December 2025) investigating when U.S. airlines attribute flight delays and cancellations to **"Weather"** or **"NAS"** while competing carriers flying the **exact same route, 2-hour UTC window, and aircraft class** take off cleanly.

- **Interactive Airline & Airport Explorer (Zero Setup):** Open [docs/index.html](docs/index.html) (or enable GitHub Pages on `/docs` for `https://jbcallv.github.io/skyalibi/`)
- **36-Second LinkedIn Explainer Video (1080×1080 MP4):** [media/skyalibi_linkedin.mp4](media/skyalibi_linkedin.mp4)
- **Compiled Research Paper (PDF):** [paper/skyalibi_paper.pdf](paper/skyalibi_paper.pdf)
- **Readable Whitepaper (Markdown):** [paper/WHITEPAPER.md](paper/WHITEPAPER.md)
- **Full Research & Methodological Decision Log:** [DECISIONS.md](DECISIONS.md)

### Test Your Airline or Home Airport in 5 Seconds (No 2.5 GB Download Needed)

```bash
git clone https://github.com/jbcallv/skyalibi.git && cd skyalibi
uv run python check_airline.py --airline AA --airport ORD
```

![Matched Weather-Alibi Gradient and Direct Lone Weather Blamer Rate](paper/figures/fig2_weather_alibi_gradient.png)

---

## Headline Findings

1. **74.2% of "weather" disruptions in everyday flyable weather happen while every rival on the same route takes off cleanly** (`88.9%` on spotless blue-sky days; `results/alibi_tier_summary.csv`).
2. **Airlines use *mild, flyable weather* as an alibi:** Across `2.18M` head-to-head matched flights in warm marginal weather (overcast, light rain, breeze, or distant convection—zero FAA ground stops or delay programs, above freezing):
   - **Allegiant (`+7.83/1k`)**, **Frontier (`+4.05/1k`)**, **Spirit (`+3.08/1k`)**, and—uniquely among the Big Four—**American (`+1.18/1k`; `+1.63/1k` on overnight-rested first-wave morning flights; `+6.35/1k` under FAA flow control)** significantly exceed matched competitors.
   - **United (`-1.21/1k`)**, **Delta (`-1.15/1k`)**, **Alaska (`-0.84/1k`)**, **JetBlue (`-0.84/1k`)**, and **Southwest (`-0.65/1k`)** consistently blame weather *less* than rivals.
3. **Post-September 2022 DOT Payout Rule Shift:** After DOT's September 2, 2022 Customer Service Dashboard made meal vouchers (`3h+`) and overnight hotels legally enforceable for controllable disruptions, **8 of 10 major carriers** shifted payout-eligible `3h+` delays and cancellations *out of* `Air Carrier` and *into* `Weather` (led by Spirit `+21.1 pp`, Frontier `+9.1 pp`, Allegiant `+8.2 pp`, Alaska `+6.2 pp`, Delta `+6.0 pp`, American `+4.8 pp`), while short `15–179 min` non-payout delays showed *no* upward weather shift (`1.08% → 0.89%`). Only **United (`-8.8 pp`)** and **Southwest (`-6.0 pp`)** moved in the opposite direction.
4. **The 10× Larger Unmatched-NAS Loophole:** On flyable flights with **zero FAA Ground Stops or GDPs**, **Allegiant (`+36.7/1k`)**, **Alaska (`+27.1/1k`)**, **Frontier (`+24.1/1k`)**, and **Spirit (`+22.9/1k`)** log roughly double the unmatched `Weather + NAS` rate of matched peers.
5. **Within-Operator Regional Natural Experiment (SkyWest at LAX):** Identical regional operator **SkyWest (`OO`)** flying identical regional jets out of LAX under clear skies coded **`20.66/1k`** weather delays under **Delta's brand** (`56.6/1k` in 2021; `37.7/1k` in 2022) versus `0.0–2.9/1k` for United, American, and Alaska—before dropping **93%** immediately after Delta opened LAX Terminal 3 in mid-2022.
6. **Falsification Passed:** A 500-replicate date-block carrier permutation test across `3.63M` matched warm-flyable flights yields `0.007/1k` null bias and `4.80%` empirical Type-I error at $\alpha = 0.05$.

---

## Reproducing Everything From Raw Public Downloads

All five public data feeds (DOT BTS Marketing Carrier, NOAA/IEM ASOS/METAR, AWC Convective SIGMETs, FAA ATCSCC GS/GDP Archive v1.0.1, FAA Civil Aircraft Registry, and OurAirports coordinates) are downloaded automatically and cached under `data/` (gitignored).

```bash
make setup
make reproduce
make figures
make test
```

- `make setup`: Installs pinned Python dependencies via `uv` (`pyproject.toml` + `uv.lock`).
- `make reproduce`: Runs `uv run python run_all.py --config config.yaml` end-to-end to rebuild all 21 deterministic result CSVs and `results/audit_digest.json`.
- `make figures`: Generates all 5 publication-grade vector PDF + 300-DPI PNG figures in `paper/figures/` directly from `results/*.csv`.
- `make test`: Runs `pytest`, verifying UTC/DST conversion, synthetic CMH/HDFE causal recovery, deterministic block bootstrap, zero code comments, and $\le 3$ parameters per function across all source files.

---

## Repository Structure

```text
skyalibi/
├── DECISIONS.md          # Complete Phase 1–5 research, filter, and threat-to-validity log
├── README.md             # Artifact overview & reproduction guide
├── Makefile              # Single-command setup, reproduction, figures & test targets
├── config.yaml           # Central pinned date window, URLs, thresholds & RNG seed
├── pyproject.toml        # Pinned dependencies (uv.lock)
├── run_all.py            # End-to-end pipeline entry point
├── src/skyalibi/         # Modular ingestion, 5-layer enrichment, CMH, HDFE, alibi, policy, placebos & figures
├── tests/                # Unit tests & AST craftsmanship checks
├── results/              # Deterministic output CSVs & audit_digest.json
└── paper/
    ├── WHITEPAPER.md     # Readable technical & executive whitepaper
    ├── skyalibi_paper.tex # Submission-ready LaTeX paper
    └── figures/          # Vector PDF + 300-DPI PNG figures generated directly from results/
```
