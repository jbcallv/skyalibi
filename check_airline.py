import argparse
from pathlib import Path
import polars as pl

from skyalibi.airports import CARRIER_NAMES


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--airline", type=str, default="AA")
    parser.add_argument("--airport", type=str, default="")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    return parser.parse_args()


def print_airline_report(code: str, results_dir: Path) -> None:
    code = code.upper()
    lone = pl.read_csv(results_dir / "alibi_competitor_flew_by_carrier.csv").filter(pl.col("carrier") == code)
    grad = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv").filter(pl.col("carrier") == code)
    pol = pl.read_csv(results_dir / "alibi_policy_threshold_shift.csv").filter(pl.col("carrier") == code)
    if lone.is_empty():
        print(f"Unknown carrier '{code}'. Available: {', '.join(sorted(CARRIER_NAMES))}")
        return
    row = lone.to_dicts()[0]
    t1a = grad.filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any").to_dicts()[0]
    fw = grad.filter(pl.col("spec") == "flyable_warm_first_wave_wx_any").to_dicts()[0]
    unas = grad.filter(pl.col("spec") == "flyable_all_wx_plus_unas").to_dicts()[0]
    pre = pol.filter(pl.col("era") == "era2_pre_dash").to_dicts()[0]
    post_rows = pol.filter(pl.col("era").is_in(["era3_post_dash", "era4_post_refund"]))
    post_wx = float((post_rows["wx_pct_3h_or_cancel"] * post_rows["n_3h_or_cancel"]).sum() / post_rows["n_3h_or_cancel"].sum())
    wx_shift = post_wx - float(pre["wx_pct_3h_or_cancel"])
    print(f"\n=== SkyAlibi Scorecard: {CARRIER_NAMES.get(code, code)} ({code}) ===")
    print(f"Matched flyable flights checked:       {int(row['matched_flyable_flights']):,}")
    print(f"Lone 'weather' rate (all rivals flew): {float(row['lone_wx_rate_per_1k']):.2f} per 1,000 ({int(row['wx_while_all_rivals_clean']):,} flights)")
    print(f"Warm marginal weather vs. rivals:      {float(t1a['excess_estimate']):+.2f} per 1,000 ({float(t1a['carrier_rate_scaled']):.2f} vs {float(t1a['competitor_rate_scaled']):.2f})")
    print(f"First-wave morning vs. rivals:         {float(fw['excess_estimate']):+.2f} per 1,000")
    print(f"Unmatched ATC/NAS vs. rivals:          {float(unas['excess_estimate']):+.1f} per 1,000")
    print(f"Post-Sept 2022 3h+ Weather share:      {float(pre['wx_pct_3h_or_cancel']):.1f}% -> {post_wx:.1f}% ({wx_shift:+.1f} pts)")


def print_airport_report(airport: str, results_dir: Path) -> None:
    apt = airport.upper()
    hubs = pl.read_csv(results_dir / "carrier_hub_audit.csv").filter(pl.col("origin") == apt)
    if hubs.is_empty():
        print(f"\nNo matched airport summary for '{apt}'.")
        return
    print(f"\n=== Clear-Sky Airport Leaderboard: {apt} ===")
    for row in hubs.sort("eb_shrunk_excess_per_1k", descending=True).iter_rows(named=True):
        print(
            f"  {row['carrier_name']:10s} ({row['carrier']}): "
            f"{float(row['eb_shrunk_excess_per_1k']):+.2f} per 1,000 vs. rivals "
            f"({int(row['matched_flights']):,} matched flights)"
        )


def main() -> None:
    args = parse_args()
    print_airline_report(args.airline, args.results_dir)
    if args.airport:
        print_airport_report(args.airport, args.results_dir)


if __name__ == "__main__":
    main()
