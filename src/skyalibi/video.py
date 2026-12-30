import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess
import imageio_ffmpeg
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.config import StudyConfig, load_config


matplotlib.use("Agg")

BG_DARK = "#0F172A"
BG_CARD = "#1E293B"
TEXT_MAIN = "#F8FAFC"
TEXT_MUTED = "#94A3B8"
ACCENT_RED = "#EF4444"
ACCENT_AMBER = "#F59E0B"
ACCENT_TEAL = "#14B8A6"
ACCENT_SLATE = "#64748B"


@dataclass(frozen=True)
class VideoData:
    pct_rivals_clean: float
    lone_carriers: list[str]
    lone_rates: list[float]
    policy_carriers: list[str]
    policy_shifts: list[float]


def ease_out_cubic(t: float) -> float:
    clamped = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - clamped) ** 3


def load_video_data(results_dir: Path) -> VideoData:
    tiers = pl.read_csv(results_dir / "alibi_tier_summary.csv")
    pct_clean = float(
        tiers.filter(pl.col("weather_tier") == "tier_1a_marginal_warm")["pct_wx_while_all_rivals_clean"][0]
    )
    lone = pl.read_csv(results_dir / "alibi_competitor_flew_by_carrier.csv").sort(
        "lone_wx_rate_per_1k", descending=True
    )
    lone_carriers = [CARRIER_NAMES.get(c, c) for c in lone["carrier"].to_list()]
    lone_rates = [float(v) for v in lone["lone_wx_rate_per_1k"].to_list()]
    pol = pl.read_csv(results_dir / "alibi_policy_threshold_shift.csv")
    pre = pol.filter(pl.col("era") == "era2_pre_dash").select(["carrier", "wx_pct_3h_or_cancel"])
    post = pol.filter(pl.col("era").is_in(["era3_post_dash", "era4_post_refund"])).group_by("carrier").agg(
        (pl.col("wx_pct_3h_or_cancel") * pl.col("n_3h_or_cancel")).sum().alias("num"),
        pl.col("n_3h_or_cancel").sum().alias("den"),
    ).with_columns((pl.col("num") / pl.col("den")).alias("post_pct"))
    joined = pre.join(post, on="carrier").with_columns(
        (pl.col("post_pct") - pl.col("wx_pct_3h_or_cancel")).alias("shift_pp")
    ).sort("shift_pp", descending=True)
    pol_carriers = [CARRIER_NAMES.get(c, c) for c in joined["carrier"].to_list()]
    pol_shifts = [float(v) for v in joined["shift_pp"].to_list()]
    return VideoData(pct_clean, lone_carriers, lone_rates, pol_carriers, pol_shifts)


def create_canvas() -> tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(10.8, 10.8), dpi=100, facecolor=BG_DARK)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0], facecolor=BG_DARK)
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")
    return fig, ax


def draw_footer(ax: plt.Axes, step_label: str) -> None:
    ax.text(0.07, 0.045, "SKYALIBI · 26.35M U.S. FLIGHTS (2019–2025)", color=TEXT_MUTED, fontsize=13, fontweight="bold")
    ax.text(0.93, 0.045, step_label, color=TEXT_MUTED, fontsize=13, ha="right")


def render_scene_hook(ax: plt.Axes, progress: float) -> None:
    a1 = 1.0
    a2 = ease_out_cubic(0.25 + progress * 2.2)
    a3 = ease_out_cubic((progress - 0.35) * 2.5)
    ax.text(0.08, 0.80, "THE AIRLINE WEATHER ALIBI", color=ACCENT_AMBER, fontsize=17, fontweight="bold", alpha=a1)
    ax.text(
        0.08,
        0.58,
        "Ever get delayed for\n\"weather\"... while other\nplanes take off?",
        color=TEXT_MAIN,
        fontsize=44,
        fontweight="bold",
        linespacing=1.18,
        alpha=a1,
    )
    ax.text(
        0.08,
        0.31,
        "We audited 26.3 million U.S. flights\ncomparing airlines flying the exact same route,\nsame 2-hour window, and same plane type.",
        color=TEXT_MUTED,
        fontsize=22,
        linespacing=1.35,
        alpha=a2,
    )
    badge = patches.FancyBboxPatch(
        (0.08, 0.14),
        0.84,
        0.095,
        boxstyle="round,pad=0.01,rounding_size=0.02",
        facecolor=BG_CARD,
        edgecolor=ACCENT_AMBER,
        linewidth=1.6,
        alpha=a3,
    )
    ax.add_patch(badge)
    ax.text(
        0.50,
        0.188,
        "NOAA Weather · FAA Ground Stops · En-Route Radar · Aircraft Registry",
        color=TEXT_MAIN,
        fontsize=16,
        ha="center",
        va="center",
        alpha=a3,
    )
    draw_footer(ax, "1 / 5")


def render_scene_donut(ax: plt.Axes, progress: float, pct: float) -> None:
    sweep = ease_out_cubic(progress * 1.65)
    shown_pct = pct * sweep
    ax.text(0.50, 0.90, "FINDING #1 · EVERYDAY FLYABLE WEATHER", color=ACCENT_AMBER, fontsize=16, fontweight="bold", ha="center")
    ax.text(
        0.50,
        0.81,
        "3 out of 4 \"weather\" delays happen\nwhile every rival takes off cleanly",
        color=TEXT_MAIN,
        fontsize=30,
        fontweight="bold",
        ha="center",
        linespacing=1.2,
    )
    bg_ring = patches.Wedge((0.50, 0.48), 0.23, 0, 360, width=0.065, facecolor=BG_CARD)
    ax.add_patch(bg_ring)
    angle_span = 360.0 * (shown_pct / 100.0)
    if angle_span > 0.5:
        fg_ring = patches.Wedge((0.50, 0.48), 0.23, 90 - angle_span, 90, width=0.065, facecolor=ACCENT_RED)
        ax.add_patch(fg_ring)
    ax.text(0.50, 0.50, f"{shown_pct:.0f}%", color=TEXT_MAIN, fontsize=62, fontweight="bold", ha="center", va="center")
    ax.text(0.50, 0.405, "ALL RIVALS FLEW CLEAN", color=ACCENT_AMBER, fontsize=13.5, fontweight="bold", ha="center")
    a_sub = ease_out_cubic((progress - 0.35) * 2.2)
    ax.text(
        0.50,
        0.155,
        "On normal cloudy or breezy days (no FAA ground stop, no storm),\n74.2% of weather delays/cancels occurred while competing airlines\nflying the exact same route & hour had ZERO weather delays.",
        color=TEXT_MUTED,
        fontsize=17,
        ha="center",
        linespacing=1.35,
        alpha=a_sub,
    )
    draw_footer(ax, "2 / 5")


def render_scene_bars(ax: plt.Axes, progress: float, data: VideoData) -> None:
    grow = ease_out_cubic(progress * 1.55)
    ax.text(0.07, 0.91, "FINDING #2 · WHO BLAMES WEATHER MOST?", color=ACCENT_AMBER, fontsize=16, fontweight="bold")
    ax.text(0.07, 0.835, "Lone \"weather\" delays while every rival flew cleanly", color=TEXT_MAIN, fontsize=22, fontweight="bold")
    ax.text(0.07, 0.785, "Per 1,000 flyable flights · matched same route, 2-hour window & plane class", color=TEXT_MUTED, fontsize=15)
    max_val = max(data.lone_rates) * 1.15
    top_y = 0.71
    step_y = 0.063
    for i, (name, rate) in enumerate(zip(data.lone_carriers, data.lone_rates)):
        y = top_y - i * step_y
        bar_w = 0.62 * (rate * grow / max_val)
        color = ACCENT_RED if i < 4 else ACCENT_TEAL if rate <= 2.15 else ACCENT_SLATE
        ax.text(0.245, y, name, color=TEXT_MAIN, fontsize=17, fontweight="bold" if i < 4 else "normal", ha="right", va="center")
        rect = patches.FancyBboxPatch(
            (0.265, y - 0.020),
            max(0.002, bar_w),
            0.040,
            boxstyle="round,pad=0.002,rounding_size=0.008",
            facecolor=color,
            edgecolor="none",
        )
        ax.add_patch(rect)
        if grow > 0.2:
            ax.text(0.28 + bar_w, y, f"{rate * grow:.1f}", color=TEXT_MAIN, fontsize=16, fontweight="bold", va="center")
    draw_footer(ax, "3 / 5")


def render_scene_policy(ax: plt.Axes, progress: float, data: VideoData) -> None:
    grow = ease_out_cubic(progress * 1.55)
    ax.text(0.07, 0.91, "FINDING #3 · AFTER THE 2022 PAYOUT RULE", color=ACCENT_AMBER, fontsize=16, fontweight="bold")
    ax.text(0.07, 0.835, "8 of 10 airlines shifted 3h+ delays into \"Weather\"", color=TEXT_MAIN, fontsize=23, fontweight="bold")
    ax.text(0.07, 0.785, "Change in % of 3h+ delays & cancels blamed on Weather after Sept 2022 DOT rule", color=TEXT_MUTED, fontsize=14)
    zero_x = 0.52
    ax.plot([zero_x, zero_x], [0.11, 0.74], color=TEXT_MUTED, linewidth=1.4, linestyle="--")
    max_abs = 23.0
    top_y = 0.70
    step_y = 0.062
    for i, (name, shift) in enumerate(zip(data.policy_carriers, data.policy_shifts)):
        y = top_y - i * step_y
        val = shift * grow
        w = 0.34 * (abs(val) / max_abs)
        x0 = zero_x if val >= 0 else zero_x - w
        color = ACCENT_RED if val >= 0 else ACCENT_TEAL
        ax.text(0.22, y, name, color=TEXT_MAIN, fontsize=16.5, fontweight="bold" if val >= 4 else "normal", ha="right", va="center")
        rect = patches.FancyBboxPatch(
            (x0, y - 0.019),
            max(0.002, w),
            0.038,
            boxstyle="round,pad=0.002,rounding_size=0.008",
            facecolor=color,
            edgecolor="none",
        )
        ax.add_patch(rect)
        if grow > 0.25:
            sign = "+" if val >= 0 else ""
            tx = zero_x + w + 0.015 if val >= 0 else zero_x - w - 0.015
            align = "left" if val >= 0 else "right"
            ax.text(tx, y, f"{sign}{val:.1f}%", color=TEXT_MAIN, fontsize=15.5, fontweight="bold", ha=align, va="center")
    draw_footer(ax, "4 / 5")


def render_scene_cta(ax: plt.Axes, progress: float) -> None:
    a1 = ease_out_cubic(progress * 2.2)
    a2 = ease_out_cubic((progress - 0.28) * 2.2)
    ax.text(0.50, 0.78, "TEST IT YOURSELF · 100% OPEN DATA", color=ACCENT_AMBER, fontsize=18, fontweight="bold", ha="center", alpha=a1)
    ax.text(
        0.50,
        0.61,
        "Check your airline &\nyour home airport",
        color=TEXT_MAIN,
        fontsize=46,
        fontweight="bold",
        ha="center",
        linespacing=1.18,
        alpha=a1,
    )
    box = patches.FancyBboxPatch(
        (0.12, 0.36),
        0.76,
        0.13,
        boxstyle="round,pad=0.01,rounding_size=0.025",
        facecolor=BG_CARD,
        edgecolor=ACCENT_TEAL,
        linewidth=2.2,
        alpha=a2,
    )
    ax.add_patch(box)
    ax.text(0.50, 0.425, "github.com/jbcallv/skyalibi", color=ACCENT_TEAL, fontsize=28, fontweight="bold", ha="center", va="center", alpha=a2)
    ax.text(
        0.50,
        0.23,
        "Interactive web explorer · 7-page research paper\nPassed 500-run randomization check (4.8% false-alarm rate)",
        color=TEXT_MUTED,
        fontsize=18,
        ha="center",
        linespacing=1.4,
        alpha=a2,
    )
    draw_footer(ax, "5 / 5")


def figure_to_rgb_bytes(fig: plt.Figure) -> bytes:
    fig.canvas.draw()
    rgba = np.asarray(fig.canvas.buffer_rgba())
    return rgba[:, :, :3].tobytes()


def render_linkedin_video(cfg: StudyConfig) -> Path:
    data = load_video_data(cfg.paths.results_dir)
    out_path = cfg.paths.root_dir / "media" / "skyalibi_linkedin.mp4"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fps = 30
    scenes = (
        ("hook", 5.5),
        ("donut", 7.5),
        ("bars", 9.0),
        ("policy", 8.5),
        ("cta", 5.5),
    )
    ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        "1080x1080",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "-",
        "-an",
        "-vcodec",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "20",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    fig, ax = create_canvas()
    for name, sec in scenes:
        n_frames = int(round(sec * fps))
        for f_idx in range(n_frames):
            ax.clear()
            ax.set_xlim(0.0, 1.0)
            ax.set_ylim(0.0, 1.0)
            ax.axis("off")
            prog = f_idx / max(1, n_frames - 1)
            if name == "hook":
                render_scene_hook(ax, prog)
            elif name == "donut":
                render_scene_donut(ax, prog, data.pct_rivals_clean)
            elif name == "bars":
                render_scene_bars(ax, prog, data)
            elif name == "policy":
                render_scene_policy(ax, prog, data)
            else:
                render_scene_cta(ax, prog)
            assert proc.stdin is not None
            proc.stdin.write(figure_to_rgb_bytes(fig))
    plt.close(fig)
    assert proc.stdin is not None
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg exited with code {proc.returncode}")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    print(render_linkedin_video(cfg))


if __name__ == "__main__":
    main()
