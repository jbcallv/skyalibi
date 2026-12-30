import argparse
from pathlib import Path
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.config import StudyConfig, load_config


matplotlib.use("Agg")

PALETTE = {
    "ink": "#111827",
    "subink": "#374151",
    "muted": "#6B7280",
    "grid": "#E5E7EB",
    "rule": "#D1D5DB",
    "crimson": "#B91C1C",
    "crimson_soft": "#FEE2E2",
    "amber": "#B45309",
    "amber_soft": "#FEF3C7",
    "teal": "#0F766E",
    "teal_soft": "#CCFBF1",
    "navy": "#1E3A5F",
    "slate": "#64748B",
    "bg_band": "#F9FAFB",
}


def apply_editorial_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
            "font.size": 10.2,
            "axes.titlesize": 11.4,
            "axes.titleweight": "bold",
            "axes.titlecolor": PALETTE["ink"],
            "axes.labelsize": 10.2,
            "axes.labelcolor": PALETTE["subink"],
            "axes.edgecolor": PALETTE["rule"],
            "axes.linewidth": 0.8,
            "xtick.color": PALETTE["subink"],
            "ytick.color": PALETTE["ink"],
            "xtick.labelsize": 9.8,
            "ytick.labelsize": 10.2,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def add_source_footer(fig: plt.Figure, source: str) -> None:
    fig.text(0.015, 0.01, source, fontsize=8.4, color=PALETTE["muted"], ha="left", va="bottom")


def save_dual_figure(fig: plt.Figure, out_dir: Path, stem: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{stem}.pdf"
    png_path = out_dir / f"{stem}.png"
    fig.savefig(pdf_path, format="pdf", bbox_inches="tight", pad_inches=0.10)
    fig.savefig(png_path, format="png", dpi=300, bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)
    return [pdf_path, png_path]


def draw_step_card(ax: plt.Axes, y_top: float, content: tuple[str, str, str]) -> None:
    num, heading, body = content
    h = 0.185
    bg = patches.Rectangle((0.01, y_top - h), 0.98, h, facecolor=PALETTE["bg_band"], edgecolor=PALETTE["grid"], linewidth=0.85)
    bar = patches.Rectangle((0.01, y_top - h), 0.018, h, facecolor=PALETTE["navy"], edgecolor="none")
    ax.add_patch(bg)
    ax.add_patch(bar)
    ax.text(0.052, y_top - 0.036, num, fontsize=11.0, fontweight="bold", color=PALETTE["crimson"], va="top", ha="left")
    ax.text(0.125, y_top - 0.034, heading, fontsize=10.5, fontweight="bold", color=PALETTE["ink"], va="top", ha="left")
    ax.text(0.125, y_top - 0.094, body, fontsize=9.1, color=PALETTE["subink"], va="top", ha="left", linespacing=1.28)


def draw_matching_pipeline(ax: plt.Axes) -> None:
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("A. Apples-to-Apples Matching Pipeline", loc="left", pad=10)
    steps = [
        (0.985, ("01", "Ingest & UTC-Align 5 Public Feeds", "26.35M U.S. flights (Top 60 airports, 2019 & May 2021–Dec 2025)\nUTC-joined: ASOS METAR, SIGMETs, FAA TMI & Tail Registry.")),
        (0.750, ("02", "Strip Cascades & Partition Weather", "Drop prior-leg delays (≥15m or prior wx): 21.04M flights split\ninto 4 exogenous tiers (Clear, Warm Mild, FAA GDP, Severe).")),
        (0.515, ("03", "Exact Head-to-Head Cell Matching", "Compare rivals inside identical (Date × Origin × Dest × 2h UTC\n× Aircraft Class) cells: 3.83M matched flights, 1.62M cells.")),
        (0.280, ("04", "Dual Estimators & 3 Falsifications", "Overlap CMH + Absorbed HDFE (3-day block bootstrap) +\nFirst-Wave Crew Control + Storm & 500-Rep RI Placebos.")),
    ]
    for y_top, content in steps:
        draw_step_card(ax, y_top, content)
    for y_arrow in (0.800, 0.565, 0.330):
        ax.annotate("", xy=(0.50, y_arrow - 0.048), xytext=(0.50, y_arrow), arrowprops={"arrowstyle": "-|>", "color": PALETTE["muted"], "lw": 1.2})
    ax.text(
        0.50,
        0.042,
        "Matched Cell: Same Date · Same Route · Same 2h UTC · Same Plane Class\nCarrier A claims \"Weather\"  vs.  Rivals B & C fly cleanly (0m weather delay)",
        ha="center",
        va="center",
        fontsize=8.9,
        color=PALETTE["navy"],
        bbox={"boxstyle": "square,pad=0.42", "facecolor": "#EFF6FF", "edgecolor": "#BFDBFE", "linewidth": 0.85},
    )


def plot_fig1_pipeline_and_matching(results_dir: Path, out_dir: Path) -> list[Path]:
    sens = pl.read_csv(results_dir / "alibi_rival_count_sensitivity.csv")
    fig = plt.figure(figsize=(13.2, 5.55))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.12, 1.08], left=0.015, right=0.985, top=0.91, bottom=0.13, wspace=0.31)
    ax_pipe = fig.add_subplot(gs[0, 0])
    ax_sens = fig.add_subplot(gs[0, 1])
    draw_matching_pipeline(ax_pipe)

    tier_order = [
        ("tier_0_spotless_clear", "Tier 0: Spotless Clear\n(5.4M flights)"),
        ("tier_1a_marginal_warm", "Tier 1a: Warm Mild\n(10.1M · Alibi Regime)"),
        ("tier_2_moderate_tmi", "Tier 2: FAA Flow Control\n(0.8M flights)"),
        ("tier_3_severe_gs", "Tier 3: Severe Storm / GS\n(3.2M · Benchmark)"),
    ]
    rule_styles = [
        ("min_1_rival_flight", "≥ 1 rival flight", PALETTE["navy"], "o", -0.23),
        ("min_2_rival_flights", "≥ 2 rival flights", PALETTE["crimson"], "s", 0.0),
        ("min_3_rival_flights", "≥ 3 rival flights", PALETTE["amber"], "D", 0.23),
    ]
    y_base = np.arange(len(tier_order))
    for i in range(len(tier_order)):
        if i % 2 == 1:
            ax_sens.axhspan(i - 0.46, i + 0.46, color=PALETTE["bg_band"], zorder=0)
    for rule, label, color, marker, dy in rule_styles:
        xs, lo_e, hi_e = [], [], []
        for t_key, _ in tier_order:
            row = sens.filter((pl.col("weather_tier") == t_key) & (pl.col("rule") == rule)).row(0, named=True)
            v = float(row["pct_all_rivals_clean"])
            xs.append(v)
            lo_e.append(v - float(row["ci_low_pct"]))
            hi_e.append(float(row["ci_high_pct"]) - v)
        ax_sens.errorbar(
            xs,
            y_base + dy,
            xerr=[lo_e, hi_e],
            fmt=marker,
            color=color,
            markersize=6.6,
            elinewidth=1.5,
            capsize=2.8,
            label=label,
            zorder=4,
        )
        for idx, v in enumerate(xs):
            ax_sens.text(v + hi_e[idx] + 1.5, y_base[idx] + dy, f"{v:.1f}%", va="center", ha="left", fontsize=9.0, color=color, fontweight="bold")

    ax_sens.set_yticks(y_base)
    ax_sens.set_yticklabels([lbl for _, lbl in tier_order], fontsize=9.8)
    ax_sens.invert_yaxis()
    ax_sens.set_xlim(20, 105)
    ax_sens.set_xlabel("% of Weather Claims While Every Matched Rival Flew Cleanly (95% CI)")
    ax_sens.set_title("B. Multi-Rival Consensus Sensitivity (≥1, ≥2, ≥3 Rivals)", loc="left", pad=10)
    ax_sens.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)
    ax_sens.legend(loc="upper left", frameon=True, facecolor="#FFFFFF", edgecolor=PALETTE["rule"], fontsize=9.2)
    add_source_footer(fig, "Source: DOT BTS (26.35M flights, 2019 & May 2021–Dec 2025) merged with NOAA ASOS, AWC SIGMETs, and FAA ATCSCC logs. Exact Wilson 95% CIs.")
    return save_dual_figure(fig, out_dir, "fig1_pipeline_and_matching")


def plot_forest_panel(ax: plt.Axes, rows: list[dict], style: tuple[str, str, str]) -> None:
    title, xlabel, accent = style
    ax.axvline(0.0, color=PALETTE["ink"], linewidth=0.9, linestyle="--", zorder=2)
    for i, r in enumerate(rows):
        if i % 2 == 1:
            ax.axhspan(i - 0.48, i + 0.48, color=PALETTE["bg_band"], zorder=0)
        if r["val"] is None:
            ax.text(
                0.0,
                i,
                "n < 100",
                ha="center",
                va="center",
                fontsize=8.6,
                color=PALETTE["muted"],
                style="italic",
                bbox={"facecolor": "#FFFFFF", "edgecolor": "none", "pad": 1.8},
                zorder=3,
            )
            continue
        val, lo, hi, sig = r["val"], r["lo"], r["hi"], r["sig"]
        color = accent if (sig and val > 0) else PALETTE["teal"] if (sig and val < 0) else PALETTE["slate"]
        mfc = color if sig else "#FFFFFF"
        ax.errorbar(
            val,
            i,
            xerr=[[val - lo], [hi - val]],
            fmt="o",
            color=color,
            markerfacecolor=mfc,
            markeredgewidth=1.5,
            markersize=6.6,
            elinewidth=1.6,
            capsize=2.8,
            zorder=4,
        )
    ax.set_title(title, loc="left", pad=10)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)


def plot_fig2_alibi_gradient_vs_placebo(results_dir: Path, out_dir: Path) -> list[Path]:
    cmh = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv")
    sev = pl.read_csv(results_dir / "placebo_severe_weather_cmh.csv")
    t1a = cmh.filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any").sort("excess_estimate", descending=True)
    carriers = t1a["carrier"].to_list()
    names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in carriers]
    t0_map = {r["carrier"]: r for r in cmh.filter(pl.col("spec") == "tier_0_spotless_wx_any").iter_rows(named=True)}
    t1_map = {r["carrier"]: r for r in t1a.iter_rows(named=True)}
    sev_map = {r["carrier"]: r for r in sev.iter_rows(named=True)}

    fig = plt.figure(figsize=(13.4, 5.45))
    gs = fig.add_gridspec(1, 3, left=0.14, right=0.985, top=0.91, bottom=0.15, wspace=0.13)
    ax0 = fig.add_subplot(gs[0, 0])
    ax1 = fig.add_subplot(gs[0, 1], sharey=ax0)
    ax2 = fig.add_subplot(gs[0, 2], sharey=ax0)

    r0 = [
        {"val": float(t0_map[c]["excess_estimate"]), "lo": float(t0_map[c]["ci_low"]), "hi": float(t0_map[c]["ci_high"]), "sig": float(t0_map[c]["fdr_q_value"]) < 0.05}
        for c in carriers
    ]
    r1 = [
        {"val": float(t1_map[c]["excess_estimate"]), "lo": float(t1_map[c]["ci_low"]), "hi": float(t1_map[c]["ci_high"]), "sig": float(t1_map[c]["fdr_q_value"]) < 0.05}
        for c in carriers
    ]
    r2 = []
    for c in carriers:
        if c not in sev_map:
            r2.append({"val": None, "lo": 0.0, "hi": 0.0, "sig": False})
        else:
            row = sev_map[c]
            denom = max(1.0, float(row["competitor_rate_scaled"]))
            r2.append(
                {
                    "val": float(row["relative_excess_pct"]),
                    "lo": 100.0 * float(row["ci_low"]) / denom,
                    "hi": 100.0 * float(row["ci_high"]) / denom,
                    "sig": float(row["fdr_q_value"]) < 0.05,
                }
            )

    plot_forest_panel(ax0, r0, ("A. Tier 0: Spotless Clear Skies", "Excess per 1,000 Flights (95% CI)", PALETTE["crimson"]))
    plot_forest_panel(ax1, r1, ("B. Tier 1a: Warm Mild Weather (Alibi)", "Excess per 1,000 Flights (95% CI)", PALETTE["crimson"]))
    plot_forest_panel(ax2, r2, ("C. Severe-Storm Placebo (Top 100 Days)", "Relative Excess vs. Peers (%, 95% CI)", PALETTE["amber"]))

    ax0.set_yticks(np.arange(len(carriers)))
    ax0.set_yticklabels(names, fontweight="medium")
    ax0.invert_yaxis()
    ax0.set_xlim(-2.4, 5.6)
    ax1.set_xlim(-2.8, 15.0)
    ax2.set_xlim(-82, 134)
    plt.setp(ax1.get_yticklabels(), visible=False)
    plt.setp(ax2.get_yticklabels(), visible=False)

    aa_idx = carriers.index("AA")
    ax1.annotate(
        "AA jumps: −0.05 to +1.18\n(First-Wave: +1.63)",
        xy=(1.95, aa_idx),
        xytext=(4.6, aa_idx + 1.35),
        fontsize=8.7,
        color=PALETTE["crimson"],
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": PALETTE["crimson"], "lw": 1.1},
        bbox={"boxstyle": "square,pad=0.32", "facecolor": PALETTE["crimson_soft"], "edgecolor": "none"},
    )
    f9_idx = carriers.index("F9")
    ax2.annotate(
        "Mild-weather outliers\nF9 (−8.6%) & NK (+4.4%)\nare null in real storms",
        xy=(12.0, f9_idx + 0.08),
        xytext=(34.0, f9_idx + 0.55),
        fontsize=8.4,
        color=PALETTE["ink"],
        arrowprops={"arrowstyle": "->", "color": PALETTE["slate"], "lw": 1.1},
        bbox={"boxstyle": "square,pad=0.32", "facecolor": "#F1F5F9", "edgecolor": PALETTE["rule"], "lw": 0.75},
    )
    ax1.text(14.5, len(carriers) - 0.55, "Filled: FDR q < 0.05   Open: n.s.", ha="right", va="bottom", fontsize=8.6, color=PALETTE["muted"])
    add_source_footer(fig, "Source: SkyAlibi CMH estimates (alibi_weather_gradient_cmh.csv & placebo_severe_weather_cmh.csv; 3-day block bootstrap 95% CIs). G4/HA have n < 100 on Top-100 storm days.")
    return save_dual_figure(fig, out_dir, "fig2_alibi_gradient_vs_placebo")


def plot_fig3_skywest_lax_experiment(results_dir: Path, out_dir: Path) -> list[Path]:
    sky = pl.read_csv(results_dir / "skywest_lax_ci.csv")
    ann = sky.filter(pl.col("granularity") == "annual")
    per = sky.filter(pl.col("granularity") == "period")

    fig = plt.figure(figsize=(12.8, 5.0))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.82, 1.0], left=0.06, right=0.985, top=0.90, bottom=0.15, wspace=0.24)
    ax_ts = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1])

    styles = [
        ("DL", "Delta Connection (OO / DL)", PALETTE["crimson"], "o", 2.7, 5),
        ("AA", "American Eagle (OO / AA)", PALETTE["amber"], "^", 1.7, 3),
        ("UA", "United Express (OO / UA)", PALETTE["navy"], "s", 1.7, 3),
        ("AS", "Alaska SkyWest (OO / AS)", PALETTE["teal"], "D", 1.7, 3),
    ]
    for code, label, color, marker, lw, z in styles:
        sub = ann.filter(pl.col("marketing_carrier") == code).sort("period_label")
        years = np.array([int(y) for y in sub["period_label"].to_list()])
        vals = sub["wx_rate_per_1k"].to_numpy()
        lo = sub["ci_low"].to_numpy()
        hi = sub["ci_high"].to_numpy()
        ax_ts.plot(years, vals, color=color, marker=marker, linewidth=lw, markersize=6.4 if code == "DL" else 5.2, label=label, zorder=z)
        if code == "DL":
            ax_ts.fill_between(years, lo, hi, color=PALETTE["crimson"], alpha=0.13, zorder=2)

    ax_ts.axvspan(2020.2, 2020.8, color="#F3F4F6", zorder=0)
    ax_ts.text(2020.5, 65.0, "COVID\nexcl.", ha="center", va="top", fontsize=8.2, color=PALETTE["muted"])
    ax_ts.axvline(2022.42, color=PALETTE["ink"], linestyle="--", linewidth=1.15, zorder=3)
    ax_ts.annotate(
        "Delta opens LAX Terminal 3\nheadhouse (June 2022):\nOO / DL drops −95.5%",
        xy=(2022.44, 30.0),
        xytext=(2023.05, 29.0),
        fontsize=9.1,
        fontweight="bold",
        color=PALETTE["ink"],
        arrowprops={"arrowstyle": "->", "color": PALETTE["ink"], "lw": 1.1},
        bbox={"boxstyle": "square,pad=0.38", "facecolor": "#FFFFFF", "edgecolor": PALETTE["rule"], "lw": 0.85},
    )
    ax_ts.text(2021.0, 59.6, "56.6", ha="center", va="bottom", fontsize=9.4, fontweight="bold", color=PALETTE["crimson"])
    ax_ts.text(2022.0, 41.2, "37.7", ha="center", va="bottom", fontsize=9.4, fontweight="bold", color=PALETTE["crimson"])
    ax_ts.set_xticks([2019, 2021, 2022, 2023, 2024, 2025])
    ax_ts.set_ylim(-2, 70)
    ax_ts.set_xlabel("Calendar Year")
    ax_ts.set_ylabel("Clear-Sky Weather Delays / 1,000 Flights")
    ax_ts.set_title("A. Annual Clear-Sky Attribution at LAX (95% Wilson CI)", loc="left", pad=10)
    ax_ts.grid(True, color=PALETTE["grid"], linewidth=0.75)
    ax_ts.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor=PALETTE["rule"], fontsize=9.0)

    brands = ["DL", "UA", "AA", "AS"]
    b_labels = ["Delta\n(OO / DL)", "United\n(OO / UA)", "American\n(OO / AA)", "Alaska\n(OO / AS)"]
    y = np.arange(len(brands))
    h = 0.35
    pre_vals, pre_lo, pre_hi = [], [], []
    post_vals, post_lo, post_hi = [], [], []
    for code in brands:
        r_pre = per.filter((pl.col("period_label") == "2021_2022_pre_t3") & (pl.col("marketing_carrier") == code)).row(0, named=True)
        r_post = per.filter((pl.col("period_label") == "2023_2025_post_t3") & (pl.col("marketing_carrier") == code)).row(0, named=True)
        pre_vals.append(float(r_pre["wx_rate_per_1k"]))
        pre_lo.append(float(r_pre["wx_rate_per_1k"]) - float(r_pre["ci_low"]))
        pre_hi.append(float(r_pre["ci_high"]) - float(r_pre["wx_rate_per_1k"]))
        post_vals.append(float(r_post["wx_rate_per_1k"]))
        post_lo.append(float(r_post["wx_rate_per_1k"]) - float(r_post["ci_low"]))
        post_hi.append(float(r_post["ci_high"]) - float(r_post["wx_rate_per_1k"]))

    ax_bar.barh(y - h / 2, pre_vals, height=h, xerr=[pre_lo, pre_hi], color=PALETTE["crimson"], alpha=0.88, capsize=2.6, label="Before T3 (2021–2022)")
    ax_bar.barh(y + h / 2, post_vals, height=h, xerr=[post_lo, post_hi], color=PALETTE["navy"], alpha=0.85, capsize=2.6, label="After T3 (2023–2025)")
    ax_bar.set_yticks(y)
    ax_bar.set_yticklabels(b_labels, fontsize=9.8)
    ax_bar.invert_yaxis()
    ax_bar.set_xlim(0, 63)
    ax_bar.set_xlabel("Clear-Sky Weather Rate / 1,000 Flights")
    ax_bar.set_title("B. Pooled Pre- vs. Post-T3 (95% CI)", loc="left", pad=10)
    ax_bar.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)
    ax_bar.text(pre_vals[0] + pre_hi[0] + 1.5, y[0] - h / 2, "45.5", va="center", fontsize=9.4, fontweight="bold", color=PALETTE["crimson"])
    ax_bar.text(post_vals[0] + post_hi[0] + 1.5, y[0] + h / 2, "2.1", va="center", fontsize=9.4, fontweight="bold", color=PALETTE["navy"])
    ax_bar.legend(loc="lower right", frameon=True, facecolor="#FFFFFF", edgecolor=PALETTE["rule"], fontsize=9.0)

    add_source_footer(fig, "Source: SkyAlibi audit (skywest_lax_ci.csv), strict Tier 0 clear-sky departures from LAX operated by SkyWest (OO), n = 34,129 flights. Exact 95% Wilson CIs.")
    return save_dual_figure(fig, out_dir, "fig3_skywest_lax_experiment")


def plot_fig4_weather_vs_nas_quadrant(results_dir: Path, out_dir: Path) -> list[Path]:
    wx = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv").filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any")
    unas_all = pl.read_csv(results_dir / "alibi_pure_unas_cmh.csv")
    unas = unas_all.filter(pl.col("spec") == "tier_1a_warm_unas_only")
    gd = unas_all.filter(pl.col("spec") == "flyable_all_unas_gatedel15").sort("excess_estimate", descending=True)
    od = {
        r["carrier"]: float(r["excess_estimate"])
        for r in unas_all.filter(pl.col("spec") == "flyable_all_unas_ontimedep").iter_rows(named=True)
    }
    df = wx.select(["carrier", "carrier_name", "excess_estimate", "ci_low", "ci_high"]).rename(
        {"excess_estimate": "wx_est", "ci_low": "wx_lo", "ci_high": "wx_hi"}
    ).join(
        unas.select(["carrier", "excess_estimate", "ci_low", "ci_high"]).rename(
            {"excess_estimate": "nas_est", "ci_low": "nas_lo", "ci_high": "nas_hi"}
        ),
        on="carrier",
    )

    fig = plt.figure(figsize=(13.6, 5.75))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.34, 1.0], left=0.075, right=0.985, top=0.86, bottom=0.14, wspace=0.31)
    ax = fig.add_subplot(gs[0, 0])
    ax_dec = fig.add_subplot(gs[0, 1])

    ax.set_xlim(-5.8, 14.2)
    ax.set_ylim(-41.0, 62.0)
    ax.add_patch(patches.Rectangle((0.0, 0.0), 14.2, 62.0, facecolor=PALETTE["crimson_soft"], alpha=0.26, zorder=0))
    ax.add_patch(patches.Rectangle((-5.8, 0.0), 5.8, 62.0, facecolor=PALETTE["amber_soft"], alpha=0.28, zorder=0))
    ax.add_patch(patches.Rectangle((-5.8, -41.0), 5.8, 41.0, facecolor=PALETTE["teal_soft"], alpha=0.20, zorder=0))
    ax.axvline(0.0, color=PALETTE["ink"], linewidth=0.95, linestyle="--", zorder=2)
    ax.axhline(0.0, color=PALETTE["ink"], linewidth=0.95, linestyle="--", zorder=2)
    ax.grid(True, color=PALETTE["grid"], linewidth=0.7, zorder=1)

    q_style = {"fontsize": 8.6, "fontweight": "bold", "alpha": 0.94}
    ax.text(13.85, 59.5, "DUAL-CHANNEL HIGH\nExtreme Weather + Unmatched NAS", ha="right", va="top", color=PALETTE["crimson"], **q_style)
    ax.text(-5.55, 59.5, "UNMATCHED-NAS ONLY\nLow Weather · High NAS", ha="left", va="top", color=PALETTE["amber"], **q_style)
    ax.text(13.85, -38.5, "EXTREME-WEATHER ONLY\nHigh Mild-Wx · Low NAS", ha="right", va="bottom", color=PALETTE["navy"], **q_style)
    ax.text(-5.55, -38.5, "LOW-ATTRIBUTION PEERS\nBelow Rivals on Both", ha="left", va="bottom", color=PALETTE["teal"], **q_style)

    label_pos = {
        "G4": (7.25, 43.8, "right", False),
        "F9": (4.65, 26.2, "left", False),
        "NK": (3.25, 14.2, "left", False),
        "AS": (-1.55, 31.5, "right", False),
        "B6": (-1.75, 7.6, "right", False),
        "AA": (2.25, -6.8, "left", True),
        "HA": (2.45, -30.7, "left", False),
        "WN": (-2.55, -2.6, "right", True),
        "UA": (-2.55, -10.8, "right", True),
        "DL": (-2.55, -19.2, "right", True),
    }
    for row in df.iter_rows(named=True):
        c = row["carrier"]
        x, y = float(row["wx_est"]), float(row["nas_est"])
        xerr = [[x - float(row["wx_lo"])], [float(row["wx_hi"]) - x]]
        yerr = [[y - float(row["nas_lo"])], [float(row["nas_hi"]) - y]]
        col = PALETTE["crimson"] if (x > 0 and y > 0) else PALETTE["amber"] if (x <= 0 and y > 0) else PALETTE["navy"] if (x > 0 and y <= 0) else PALETTE["teal"]
        ax.errorbar(x, y, xerr=xerr, yerr=yerr, fmt="o", color=col, markersize=7.2, elinewidth=1.4, capsize=2.4, zorder=5)
        lx, ly, ha, use_arrow = label_pos[c]
        arrow = {"arrowstyle": "-", "color": PALETTE["muted"], "lw": 0.85} if use_arrow else None
        ax.annotate(f"{row['carrier_name']} ({c})", (x, y), xytext=(lx, ly), ha=ha, va="center", fontsize=9.2, fontweight="bold", color=PALETTE["ink"], arrowprops=arrow, zorder=6)

    ax.set_xlabel("Warm Mild-Weather Extreme Weather Excess / 1k (95% CI)")
    ax.set_ylabel("Pure Unmatched-NAS Excess / 1k\n(Zero FAA Hold · Excludes Weather, 95% CI)")
    ax.set_title("A. Orthogonal 2D Quadrant: Extreme Weather vs. Pure Unmatched NAS", loc="left", pad=24)

    y_pos = np.arange(gd.height)
    gd_carriers = gd["carrier"].to_list()
    gd_names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in gd_carriers]
    gd_vals = gd["excess_estimate"].to_numpy()
    gd_lo = gd_vals - gd["ci_low"].to_numpy()
    gd_hi = gd["ci_high"].to_numpy() - gd_vals
    od_vals = np.array([od[c] for c in gd_carriers])
    h = 0.36
    ax_dec.axvline(0.0, color=PALETTE["ink"], linewidth=0.9, linestyle="--", zorder=2)
    for i in range(gd.height):
        if i % 2 == 1:
            ax_dec.axhspan(i - 0.48, i + 0.48, color=PALETTE["bg_band"], zorder=0)
    ax_dec.barh(y_pos - h / 2, gd_vals, height=h, xerr=[gd_lo, gd_hi], color=PALETTE["crimson"], alpha=0.90, capsize=2.4, label="Gate-Delayed ≥15m (0 FAA Hold)", zorder=4)
    ax_dec.barh(y_pos + h / 2, od_vals, height=h, color=PALETTE["slate"], alpha=0.55, label="On-Time Dep (Block Overrun)", zorder=3)
    ax_dec.set_yticks(y_pos)
    ax_dec.set_yticklabels(gd_names, fontsize=9.8)
    ax_dec.invert_yaxis()
    ax_dec.set_xlim(-24, 26)
    ax_dec.set_xlabel("Matched Excess Unmatched-NAS / 1,000 Flyable Flights")
    ax_dec.set_title("B. Mechanism Split: Gate-Delayed vs. Block Overrun", loc="left", pad=24)
    ax_dec.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)
    ax_dec.legend(loc="lower left", bbox_to_anchor=(-0.03, 1.005), ncol=2, frameon=False, fontsize=8.6, handletextpad=0.35, columnspacing=0.8)

    add_source_footer(fig, "Source: SkyAlibi orthogonal CMH audit (alibi_weather_gradient_cmh.csv & alibi_pure_unas_cmh.csv; 3-day block bootstrap 95% CIs). Alaska non-SEA/PDX routes: +26.2/1k.")
    return save_dual_figure(fig, out_dir, "fig4_weather_vs_nas_quadrant")


def plot_fig5_policy_shift_and_falsification(results_dir: Path, out_dir: Path) -> list[Path]:
    pol = pl.read_csv(results_dir / "alibi_policy_shift_ci.csv").sort("wx_shift_pp", descending=True)
    perm = pl.read_csv(results_dir / "alibi_permutation_check.csv").sort("observed_flyable_warm_excess_per_1k", descending=True)

    fig = plt.figure(figsize=(13.2, 5.45))
    gs = fig.add_gridspec(1, 2, left=0.13, right=0.985, top=0.85, bottom=0.14, wspace=0.31)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    y1 = np.arange(pol.height)
    names1 = [f"{r['carrier_name']} ({r['carrier']})" for r in pol.iter_rows(named=True)]
    wx_s = pol["wx_shift_pp"].to_numpy()
    wx_lo = wx_s - pol["wx_shift_ci_low"].to_numpy()
    wx_hi = pol["wx_shift_ci_high"].to_numpy() - wx_s
    car_s = pol["carrier_shift_pp"].to_numpy()
    car_lo = car_s - pol["carrier_shift_ci_low"].to_numpy()
    car_hi = pol["carrier_shift_ci_high"].to_numpy() - car_s
    ax1.axvline(0.0, color=PALETTE["ink"], linewidth=0.9, linestyle="--")
    for i in range(pol.height):
        if i % 2 == 1:
            ax1.axhspan(i - 0.48, i + 0.48, color=PALETTE["bg_band"], zorder=0)
    ax1.errorbar(wx_s, y1 - 0.16, xerr=[wx_lo, wx_hi], fmt="o", color=PALETTE["crimson"], markersize=6.4, elinewidth=1.55, capsize=2.6, label="Weather Share Shift (pp)", zorder=4)
    ax1.errorbar(car_s, y1 + 0.16, xerr=[car_lo, car_hi], fmt="s", color=PALETTE["navy"], markersize=5.8, elinewidth=1.55, capsize=2.6, label="Air-Carrier Share Shift (pp)", zorder=4)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(names1, fontsize=10.2)
    ax1.invert_yaxis()
    ax1.set_xlabel("Post- vs. Pre-Sept 2, 2022 Share Shift on 3h+ Disruptions (pp, 95% CI)")
    ax1.set_title("A. Post-DOT Payout Rule Substitution (3h+ Disruptions)", loc="left", pad=28)
    ax1.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)
    ax1.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.005), ncol=2, frameon=False, fontsize=9.1, handletextpad=0.4, columnspacing=1.1)

    y2 = np.arange(perm.height)
    names2 = [f"{r['carrier_name']} ({r['carrier']})" for r in perm.iter_rows(named=True)]
    obs = perm["observed_flyable_warm_excess_per_1k"].to_numpy()
    nsd = perm["perm_null_sd"].to_numpy()
    pos_m = obs > 0
    neg_m = ~pos_m
    ax2.axvline(0.0, color=PALETTE["ink"], linewidth=0.9)
    ax2.fill_betweenx(y2, -1.96 * nsd, 1.96 * nsd, color="#E2E8F0", alpha=0.9, label="500-Rep 95% Null Band")
    ax2.scatter(obs[pos_m], y2[pos_m], color=PALETTE["crimson"], s=58, zorder=4, label="Excess (+)")
    ax2.scatter(obs[neg_m], y2[neg_m], color=PALETTE["teal"], s=58, zorder=4, label="Deficit (−)")
    ax2.set_yticks(y2)
    ax2.set_yticklabels(names2, fontsize=10.2)
    ax2.invert_yaxis()
    ax2.set_xlabel("Matched Warm-Flyable Excess per 1,000 Flights")
    ax2.set_title("B. Randomization Inference (4.80% Type-I Error)", loc="left", pad=28)
    ax2.grid(axis="x", color=PALETTE["grid"], linewidth=0.75)
    ax2.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.005), ncol=3, frameon=False, fontsize=9.0, handletextpad=0.35, columnspacing=0.9)

    add_source_footer(fig, "Source: SkyAlibi audit (alibi_policy_shift_ci.csv & alibi_permutation_check.csv, 3.63M matched warm-flyable flights). 3-day block bootstrap 95% CIs.")
    return save_dual_figure(fig, out_dir, "fig5_policy_shift_and_falsification")


def generate_all_figures(cfg: StudyConfig) -> list[Path]:
    apply_editorial_style()
    res_dir = cfg.paths.results_dir
    fig_dir = cfg.paths.root_dir / "paper" / "figures"
    outputs: list[Path] = []
    outputs.extend(plot_fig1_pipeline_and_matching(res_dir, fig_dir))
    outputs.extend(plot_fig2_alibi_gradient_vs_placebo(res_dir, fig_dir))
    outputs.extend(plot_fig3_skywest_lax_experiment(res_dir, fig_dir))
    outputs.extend(plot_fig4_weather_vs_nas_quadrant(res_dir, fig_dir))
    outputs.extend(plot_fig5_policy_shift_and_falsification(res_dir, fig_dir))
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    files = generate_all_figures(cfg)
    for path in files:
        print(path)


if __name__ == "__main__":
    main()
