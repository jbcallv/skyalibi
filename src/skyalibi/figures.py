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

COLORS = {
    "navy": "#1B365D",
    "red": "#C0392B",
    "orange": "#D97706",
    "teal": "#0F766E",
    "slate": "#475569",
    "light_gray": "#E2E8F0",
    "mid_gray": "#94A3B8",
    "blue": "#2563EB",
    "bg_tint": "#F8FAFC",
}


def apply_publication_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.12,
        }
    )


def save_dual_figure(fig: plt.Figure, out_dir: Path, stem: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{stem}.pdf"
    png_path = out_dir / f"{stem}.png"
    fig.savefig(pdf_path, format="pdf")
    fig.savefig(png_path, format="png", dpi=300)
    plt.close(fig)
    return [pdf_path, png_path]


def draw_pipeline_box(ax: plt.Axes, box: tuple[float, float, float, float], label: str) -> None:
    x, y, w, h = box
    rect = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.02,rounding_size=0.03",
        facecolor="#F1F5F9",
        edgecolor=COLORS["navy"],
        linewidth=1.1,
    )
    ax.add_patch(rect)
    ax.text(x + w / 2.0, y + h / 2.0, label, ha="center", va="center", fontsize=7.4, color="#0F172A")


def plot_fig1_pipeline_and_tiers(results_dir: Path, out_dir: Path) -> list[Path]:
    tiers = pl.read_csv(results_dir / "alibi_tier_summary.csv")
    fig, (ax_pipe, ax_bar) = plt.subplots(1, 2, figsize=(12.4, 4.6), gridspec_kw={"width_ratios": [1.08, 1.12]})
    ax_pipe.set_xlim(0, 1)
    ax_pipe.set_ylim(0, 1)
    ax_pipe.axis("off")
    ax_pipe.set_title("A. Cross-Carrier Matched Causal Audit Architecture", loc="left", pad=8)
    boxes = [
        ((0.02, 0.79, 0.96, 0.16), "26.35M U.S. Domestic Flights (Top 60 Airports, 2019 & May 2021–Dec 2025)\nUTC-Joined: NOAA ASOS, AWC SIGMETs, FAA GS/GDP & Aircraft Registry"),
        ((0.02, 0.54, 0.96, 0.16), "Drop Late-Inbound Cascades (Prev Leg ≥ 15m or Prior Weather)\n→ 21.04M Non-Propagated Flights in 4 Exogenous Weather Tiers"),
        ((0.02, 0.29, 0.96, 0.16), "Exact Cell Matching: (Date × Origin × Dest × 2h UTC × Aircraft Class)\nHead-to-Head Rivals Facing Identical Weather, Corridor & Runway"),
        ((0.02, 0.04, 0.96, 0.16), "Dual Estimators (CMH Overlap + Absorbed HDFE) & 3 Placebos\nFirst-Wave Crew Control · Disrupted Share · 500-Rep RI (4.8% Type-I)"),
    ]
    for box, text in boxes:
        draw_pipeline_box(ax_pipe, box, text)
    for y_top, y_bot in ((0.79, 0.70), (0.54, 0.45), (0.29, 0.20)):
        ax_pipe.annotate("", xy=(0.50, y_bot), xytext=(0.50, y_top), arrowprops={"arrowstyle": "->", "color": COLORS["navy"], "lw": 1.3})

    order = [
        ("tier_0_spotless_clear", "Tier 0: Spotless Clear\n(5.4M flights)"),
        ("tier_1a_marginal_warm", "Tier 1a: Warm Marginal\n(10.1M flights)"),
        ("tier_1b_marginal_freezing", "Tier 1b: Freezing Marginal\n(1.5M flights)"),
        ("tier_2_moderate_tmi", "Tier 2: FAA Flow Control\n(0.8M flights)"),
        ("tier_3_severe_gs", "Tier 3: Severe Storm / GS\n(3.2M flights)"),
    ]
    labels = [lbl for _, lbl in order]
    pcts = [float(tiers.filter(pl.col("weather_tier") == key)["pct_wx_while_all_rivals_clean"][0]) for key, _ in order]
    y_pos = np.arange(len(labels))
    bar_colors = [COLORS["teal"], COLORS["red"], COLORS["orange"], COLORS["navy"], COLORS["mid_gray"]]
    bars = ax_bar.barh(y_pos, pcts, color=bar_colors, height=0.58)
    ax_bar.invert_yaxis()
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(labels)
    ax_bar.set_xlim(0, 105)
    ax_bar.set_xlabel("% of Weather Claims While Every Matched Rival Took Off Cleanly")
    ax_bar.set_title("B. Share of Weather Claims With Zero Rival Weather Disruption", loc="left", pad=8)
    ax_bar.grid(axis="x", linestyle="--", alpha=0.35)
    for bar, val in zip(bars, pcts):
        ax_bar.text(val + 1.5, bar.get_y() + bar.get_height() / 2.0, f"{val:.1f}%", va="center", fontsize=8.8, fontweight="bold", color="#0F172A")
    fig.tight_layout()
    return save_dual_figure(fig, out_dir, "fig1_pipeline_and_tiers")


def plot_fig2_weather_alibi_gradient(results_dir: Path, out_dir: Path) -> list[Path]:
    cmh = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv")
    lone = pl.read_csv(results_dir / "alibi_competitor_flew_by_carrier.csv")
    t1a = cmh.filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any").sort("excess_estimate", descending=True)
    carriers = t1a["carrier"].to_list()
    names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in carriers]
    t0_map = {r["carrier"]: r for r in cmh.filter(pl.col("spec") == "tier_0_spotless_wx_any").iter_rows(named=True)}
    t1a_map = {r["carrier"]: r for r in t1a.iter_rows(named=True)}
    lone_map = {r["carrier"]: float(r["lone_wx_rate_per_1k"]) for r in lone.iter_rows(named=True)}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), sharey=True)
    y = np.arange(len(carriers))
    offset = 0.18
    t0_vals = np.array([t0_map[c]["excess_estimate"] for c in carriers])
    t0_err = np.array([1.96 * t0_map[c]["se"] for c in carriers])
    t1_vals = np.array([t1a_map[c]["excess_estimate"] for c in carriers])
    t1_err = np.array([1.96 * t1a_map[c]["se"] for c in carriers])

    ax1.axvline(0.0, color="#334155", linewidth=0.9, linestyle="--")
    ax1.errorbar(t0_vals, y - offset, xerr=t0_err, fmt="o", color=COLORS["slate"], capsize=2.5, markersize=5, label="Tier 0: Spotless Clear")
    ax1.errorbar(t1_vals, y + offset, xerr=t1_err, fmt="s", color=COLORS["red"], capsize=2.5, markersize=5.5, label="Tier 1a: Warm Marginal (Alibi Regime)")
    ax1.set_yticks(y)
    ax1.set_yticklabels(names)
    ax1.invert_yaxis()
    ax1.set_xlabel("Matched Excess Weather Disruptions per 1,000 Flights (95% CI)")
    ax1.set_title("A. Excess Attribution Jumps Under Marginal Weather Cover", loc="left", pad=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.3)
    ax1.legend(loc="lower right", frameon=True, fontsize=8.3)

    lone_vals = [lone_map[c] for c in carriers]
    bar_colors = [COLORS["red"] if c in ("G4", "F9", "NK", "AA") else COLORS["teal"] if c in ("UA", "DL", "AS", "WN") else COLORS["mid_gray"] for c in carriers]
    bars = ax2.barh(y, lone_vals, color=bar_colors, height=0.58)
    ax2.set_xlabel("Weather Disruptions per 1,000 Flyable Flights Where All Rivals Flew Clean")
    ax2.set_title("B. Direct 'Lone Weather Blamer' Rate (All Flyable Flights)", loc="left", pad=8)
    ax2.set_xlim(0, max(lone_vals) * 1.18)
    ax2.grid(axis="x", linestyle="--", alpha=0.3)
    for bar, val in zip(bars, lone_vals):
        ax2.text(val + 0.15, bar.get_y() + bar.get_height() / 2.0, f"{val:.2f}", va="center", fontsize=8.6, fontweight="bold")
    fig.tight_layout()
    return save_dual_figure(fig, out_dir, "fig2_weather_alibi_gradient")


def plot_fig3_safeguards_and_unmatched_nas(results_dir: Path, out_dir: Path) -> list[Path]:
    cmh = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv")
    fw = cmh.filter(pl.col("spec") == "flyable_warm_first_wave_wx_any").filter(pl.col("matched_flights") >= 1000).sort("excess_estimate", descending=True)
    unas = cmh.filter(pl.col("spec") == "flyable_all_wx_plus_unas").sort("excess_estimate", descending=True)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.6))
    y1 = np.arange(fw.height)
    fw_names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in fw["carrier"].to_list()]
    fw_vals = fw["excess_estimate"].to_numpy()
    fw_err = 1.96 * fw["se"].to_numpy()
    fw_colors = [COLORS["red"] if v > 0 else COLORS["teal"] for v in fw_vals]
    ax1.axvline(0.0, color="#334155", linewidth=0.9, linestyle="--")
    ax1.barh(y1, fw_vals, xerr=fw_err, color=fw_colors, alpha=0.88, capsize=2.5, height=0.58)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(fw_names)
    ax1.invert_yaxis()
    ax1.set_xlabel("Matched Excess Weather Rate per 1,000 Flights (95% CI)")
    ax1.set_title("A. First-Wave Morning Flights (Overnight-Rested Crew)", loc="left", pad=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.3)

    y2 = np.arange(unas.height)
    u_names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in unas["carrier"].to_list()]
    u_vals = unas["excess_estimate"].to_numpy()
    u_err = 1.96 * unas["se"].to_numpy()
    u_colors = [COLORS["orange"] if v > 0 else COLORS["navy"] for v in u_vals]
    ax2.axvline(0.0, color="#334155", linewidth=0.9, linestyle="--")
    ax2.barh(y2, u_vals, xerr=u_err, color=u_colors, alpha=0.88, capsize=2.5, height=0.58)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(u_names)
    ax2.invert_yaxis()
    ax2.set_xlabel("Excess Weather + Unmatched NAS per 1,000 Flights (95% CI)")
    ax2.set_title("B. The 10× Larger Unmatched-NAS Loophole (Zero FAA Hold)", loc="left", pad=8)
    ax2.grid(axis="x", linestyle="--", alpha=0.3)
    fig.tight_layout()
    return save_dual_figure(fig, out_dir, "fig3_safeguards_and_unmatched_nas")


def plot_fig4_policy_shift_and_skywest(results_dir: Path, out_dir: Path) -> list[Path]:
    pol = pl.read_csv(results_dir / "alibi_policy_threshold_shift.csv")
    sky = pl.read_csv(results_dir / "skywest_lax_annual.csv")
    pre = pol.filter(pl.col("era") == "era2_pre_dash").select(["carrier", "wx_pct_3h_or_cancel", "carrier_pct_3h_or_cancel"])
    post = pol.filter(pl.col("era").is_in(["era3_post_dash", "era4_post_refund"])).group_by("carrier").agg(
        (pl.col("wx_pct_3h_or_cancel") * pl.col("n_3h_or_cancel")).sum().alias("wx_num"),
        (pl.col("carrier_pct_3h_or_cancel") * pl.col("n_3h_or_cancel")).sum().alias("car_num"),
        pl.col("n_3h_or_cancel").sum().alias("n_tot"),
    ).with_columns(
        (pl.col("wx_num") / pl.col("n_tot")).alias("wx_pct_post"),
        (pl.col("car_num") / pl.col("n_tot")).alias("car_pct_post"),
    )
    joined = pre.join(post, on="carrier").with_columns(
        (pl.col("wx_pct_post") - pl.col("wx_pct_3h_or_cancel")).alias("wx_shift_pp"),
        (pl.col("car_pct_post") - pl.col("carrier_pct_3h_or_cancel")).alias("car_shift_pp"),
    ).sort("wx_shift_pp", descending=True)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.6))
    y = np.arange(joined.height)
    c_names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in joined["carrier"].to_list()]
    wx_s = joined["wx_shift_pp"].to_numpy()
    car_s = joined["car_shift_pp"].to_numpy()
    h = 0.36
    ax1.axvline(0.0, color="#334155", linewidth=0.9, linestyle="--")
    ax1.barh(y - h / 2, wx_s, height=h, color=COLORS["red"], label="Weather Share Shift (pp)")
    ax1.barh(y + h / 2, car_s, height=h, color=COLORS["navy"], alpha=0.75, label="Carrier-Fault Share Shift (pp)")
    ax1.set_yticks(y)
    ax1.set_yticklabels(c_names)
    ax1.invert_yaxis()
    ax1.set_xlabel("Post-Sep 2022 vs. Pre-Sep 2022 Share Shift on 3h+ Delays & Cancels (pp)")
    ax1.set_title("A. Post-DOT Payout Rule Shift (3h+ Delays & Cancellations)", loc="left", pad=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.3)
    ax1.legend(loc="lower right", fontsize=8.0, frameon=True)

    brand_styles = [
        ("DL", "Delta Connection (OO→DL)", COLORS["red"], "o", 2.4),
        ("UA", "United Express (OO→UA)", COLORS["navy"], "s", 1.7),
        ("AA", "American Eagle (OO→AA)", COLORS["orange"], "^", 1.7),
        ("AS", "Alaska SkyWest (OO→AS)", COLORS["teal"], "D", 1.7),
    ]
    for code, label, color, marker, lw in brand_styles:
        sub = sky.filter(pl.col("marketing_carrier") == code).sort("year")
        ax2.plot(sub["year"].to_numpy(), sub["wx_any_per_1k"].to_numpy(), label=label, color=color, marker=marker, linewidth=lw)
    ax2.axvline(2022.4, color="#64748B", linestyle=":", linewidth=1.2)
    ax2.text(2022.48, 28.0, "Delta LAX T3\nOpens (Mid-2022)", fontsize=8.0, color="#334155")
    ax2.set_xticks([2019, 2021, 2022, 2023, 2024, 2025])
    ax2.set_xlabel("Calendar Year")
    ax2.set_ylabel("Clear-Sky Weather Attribution per 1,000 Flights")
    ax2.set_title("B. Same Operator (SkyWest OO) at LAX by Mainline Brand", loc="left", pad=8)
    ax2.grid(True, linestyle="--", alpha=0.3)
    ax2.legend(loc="upper right", fontsize=8.0, frameon=True)
    fig.tight_layout()
    return save_dual_figure(fig, out_dir, "fig4_policy_shift_and_skywest")


def plot_fig5_falsification_and_reversal(results_dir: Path, out_dir: Path) -> list[Path]:
    perm = pl.read_csv(results_dir / "alibi_permutation_check.csv").sort("observed_flyable_warm_excess_per_1k", descending=True)
    base = pl.read_csv(results_dir / "baselines_carrier.csv").filter(pl.col("baseline") == "B0_raw_all_flights")
    t1a = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv").filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any")
    comp = base.select(["carrier", "wx_rate_per_1k"]).join(
        t1a.select(["carrier", "excess_estimate"]), on="carrier"
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.5))
    y = np.arange(perm.height)
    p_names = [f"{CARRIER_NAMES.get(c, c)} ({c})" for c in perm["carrier"].to_list()]
    obs = perm["observed_flyable_warm_excess_per_1k"].to_numpy()
    null_sd = perm["perm_null_sd"].to_numpy()
    ax1.axvline(0.0, color="#334155", linewidth=0.9)
    ax1.fill_betweenx(y, -1.96 * null_sd, 1.96 * null_sd, color=COLORS["light_gray"], alpha=0.85, label="500-Rep Permutation 95% Null Band")
    ax1.scatter(obs, y, color=[COLORS["red"] if v > 0 else COLORS["teal"] for v in obs], s=48, zorder=4, label="Observed Warm-Flyable Excess")
    ax1.set_yticks(y)
    ax1.set_yticklabels(p_names)
    ax1.invert_yaxis()
    ax1.set_xlabel("Excess Weather Rate per 1,000 Flights")
    ax1.set_title("A. Randomization Inference (4.80% Empirical Type-I Error)", loc="left", pad=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.3)
    ax1.legend(loc="lower right", fontsize=8.0, frameon=True)

    raw_x = comp["wx_rate_per_1k"].to_numpy()
    causal_y = comp["excess_estimate"].to_numpy()
    ax2.axhline(0.0, color="#334155", linestyle="--", linewidth=0.9)
    ax2.scatter(raw_x, causal_y, color=COLORS["navy"], s=52)
    offsets = {"DL": (-20, -10), "WN": (5, 4), "B6": (6, -7), "UA": (5, -2)}
    for row in comp.iter_rows(named=True):
        dx, dy = offsets.get(row["carrier"], (5, 3))
        ax2.annotate(
            row["carrier"],
            (row["wx_rate_per_1k"], row["excess_estimate"]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8.8,
            fontweight="bold",
            color="#0F172A",
        )
    ax2.set_xlabel("Naive Unadjusted Weather Rate per 1,000 All Flights (B0)")
    ax2.set_ylabel("Matched Warm-Marginal Causal Excess (/1k)")
    ax2.set_title("B. Why Raw Weather Rankings Mislead (Hub Climate vs. Causal)", loc="left", pad=8)
    ax2.grid(True, linestyle="--", alpha=0.3)
    fig.tight_layout()
    return save_dual_figure(fig, out_dir, "fig5_falsification_and_reversal")


def generate_all_figures(cfg: StudyConfig) -> list[Path]:
    apply_publication_style()
    res_dir = cfg.paths.results_dir
    fig_dir = cfg.paths.root_dir / "paper" / "figures"
    outputs: list[Path] = []
    outputs.extend(plot_fig1_pipeline_and_tiers(res_dir, fig_dir))
    outputs.extend(plot_fig2_weather_alibi_gradient(res_dir, fig_dir))
    outputs.extend(plot_fig3_safeguards_and_unmatched_nas(res_dir, fig_dir))
    outputs.extend(plot_fig4_policy_shift_and_skywest(res_dir, fig_dir))
    outputs.extend(plot_fig5_falsification_and_reversal(res_dir, fig_dir))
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
