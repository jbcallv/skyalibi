from dataclasses import dataclass
from pathlib import Path
import duckdb
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES, FORTRESS_HUBS
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import BootstrapSpec, benjamini_hochberg_fdr, bootstrap_ratio_matrix


@dataclass(frozen=True)
class MatchSpec:
    name: str
    outcome_sql: str
    where_sql: str
    time_col: str = "dep_block_2h"
    scale: float = 1000.0
    weight_mode: str = "cmh"


def query_daily_cell_contrasts(flights_path: Path, spec: MatchSpec) -> pl.DataFrame:
    con = duckdb.connect()
    weight_expr = (
        "(c.n_c * (t.n_tot - c.n_c)) / CAST(t.n_tot AS DOUBLE)"
        if spec.weight_mode == "cmh"
        else "CAST(c.n_c AS DOUBLE)"
    )
    query = f"""
        WITH filtered AS (
            SELECT
                flight_date,
                origin,
                dest,
                {spec.time_col} AS time_blk,
                equipment_class,
                marketing_carrier AS carrier,
                CAST({spec.outcome_sql} AS DOUBLE) AS y_val
            FROM read_parquet('{flights_path}')
            WHERE {spec.where_sql}
        ),
        carrier_cell AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                carrier,
                COUNT(*) AS n_c,
                SUM(y_val) AS sum_c
            FROM filtered
            GROUP BY flight_date, origin, dest, time_blk, equipment_class, carrier
        ),
        cell_tot AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                COUNT(*) AS n_carriers,
                SUM(n_c) AS n_tot,
                SUM(sum_c) AS sum_tot
            FROM carrier_cell
            GROUP BY flight_date, origin, dest, time_blk, equipment_class
            HAVING COUNT(*) >= 2
        ),
        contrasts AS (
            SELECT
                c.flight_date,
                c.carrier,
                c.n_c,
                c.sum_c,
                {weight_expr} AS w,
                (c.sum_c / c.n_c) - ((t.sum_tot - c.sum_c) / (t.n_tot - c.n_c)) AS delta,
                (t.sum_tot - c.sum_c) / (t.n_tot - c.n_c) AS comp_rate
            FROM carrier_cell c
            JOIN cell_tot t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.time_blk = t.time_blk
             AND c.equipment_class = t.equipment_class
        )
        SELECT
            flight_date,
            carrier,
            CAST(SUM(n_c) AS BIGINT) AS matched_flights,
            CAST(SUM(sum_c) AS DOUBLE) AS carrier_events,
            CAST(COUNT(*) AS BIGINT) AS matched_cells,
            CAST(SUM(w * delta) AS DOUBLE) AS sum_w_delta,
            CAST(SUM(w * comp_rate) AS DOUBLE) AS sum_w_comp,
            CAST(SUM(w) AS DOUBLE) AS sum_w
        FROM contrasts
        GROUP BY flight_date, carrier
        ORDER BY flight_date, carrier
    """
    daily = con.execute(query).pl()
    con.close()
    return daily


def build_daily_matrices(daily: pl.DataFrame, carriers: list[str]) -> tuple[np.ndarray, np.ndarray]:
    dates = sorted(daily["flight_date"].unique().to_list())
    date_idx = {d: i for i, d in enumerate(dates)}
    car_idx = {c: i for i, c in enumerate(carriers)}
    num_mat = np.zeros((len(dates), len(carriers)), dtype=np.float64)
    den_mat = np.zeros((len(dates), len(carriers)), dtype=np.float64)
    for row in daily.iter_rows(named=True):
        di = date_idx[row["flight_date"]]
        ci = car_idx[row["carrier"]]
        num_mat[di, ci] = float(row["sum_w_delta"])
        den_mat[di, ci] = float(row["sum_w"])
    return num_mat, den_mat


def estimate_matched_spec(flights_path: Path, spec: MatchSpec, boot_spec: BootstrapSpec) -> pl.DataFrame:
    daily = query_daily_cell_contrasts(flights_path, spec)
    if daily.is_empty():
        return pl.DataFrame()
    carriers = sorted(daily["carrier"].unique().to_list())
    num_mat, den_mat = build_daily_matrices(daily, carriers)
    boot_results = bootstrap_ratio_matrix(num_mat, den_mat, boot_spec)
    totals = daily.group_by("carrier").agg(
        pl.col("matched_flights").sum().alias("matched_flights"),
        pl.col("carrier_events").sum().alias("carrier_events"),
        pl.col("matched_cells").sum().alias("matched_cells"),
        pl.col("sum_w_comp").sum().alias("sum_w_comp"),
        pl.col("sum_w").sum().alias("sum_w"),
    )
    tot_map = {r["carrier"]: r for r in totals.iter_rows(named=True)}
    pvals = [res.p_value for res in boot_results]
    fdrs = benjamini_hochberg_fdr(pvals)
    rows: list[dict] = []
    for idx, carrier in enumerate(carriers):
        res = boot_results[idx]
        info = tot_map[carrier]
        comp_rate = float(info["sum_w_comp"]) / float(info["sum_w"]) if float(info["sum_w"]) > 0 else 0.0
        n_matched = int(info["matched_flights"])
        events_val = float(info["carrier_events"])
        rows.append(
            {
                "spec": spec.name,
                "weight_mode": spec.weight_mode,
                "carrier": carrier,
                "carrier_name": CARRIER_NAMES.get(carrier, carrier),
                "matched_flights": n_matched,
                "matched_cells": int(info["matched_cells"]),
                "carrier_events": events_val,
                "carrier_rate_scaled": spec.scale * (events_val / max(1, n_matched)),
                "competitor_rate_scaled": spec.scale * comp_rate,
                "excess_estimate": spec.scale * res.estimate,
                "se": spec.scale * res.se,
                "ci_low": spec.scale * res.ci_low,
                "ci_high": spec.scale * res.ci_high,
                "p_value": res.p_value,
                "fdr_q_value": fdrs[idx],
            }
        )
    return pl.DataFrame(rows).sort("excess_estimate", descending=True)


def hub_filter_sql(is_hub: bool) -> str:
    pairs = []
    for carrier, hubs in FORTRESS_HUBS.items():
        hub_list = ", ".join(f"'{h}'" for h in sorted(hubs))
        pairs.append(f"(marketing_carrier = '{carrier}' AND origin IN ({hub_list}))")
    joined = " OR ".join(pairs)
    return f"({joined})" if is_hub else f"NOT ({joined})"


def build_core_match_specs() -> list[MatchSpec]:
    strict = STRICT_CLEAR_SQL
    return [
        MatchSpec("core_wx_any_cmh", "y_wx_any", strict, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("core_wx_any_att", "y_wx_any", strict, "dep_block_2h", 1000.0, "att"),
        MatchSpec("first_wave_wx_any_cmh", "y_wx_any", f"{strict} AND is_first_wave", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("disrupted_wx_share_cmh", "y_wx_any", f"{strict} AND is_disrupted", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("first_wave_wx_share_cmh", "y_wx_any", f"{strict} AND is_first_wave AND is_disrupted", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("core_wx_delay_cmh", "y_wx_delay", f"{strict} AND NOT cancelled", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("core_wx_cancel_cmh", "y_wx_cancel", strict, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("core_wx_min_cmh", "CASE WHEN NOT cancelled THEN weather_delay ELSE 0.0 END", f"{strict} AND NOT cancelled", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("core_wx_plus_unas_cmh", "y_wx_plus_unas", strict, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("core_carrier_any_cmh", "y_carrier_any", strict, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("subgroup_mainline_only", "y_wx_any", f"{strict} AND NOT is_regional_partner", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("subgroup_regional_only", "y_wx_any", f"{strict} AND is_regional_partner", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("subgroup_fortress_hub", "y_wx_any", f"{strict} AND {hub_filter_sql(True)}", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("subgroup_spoke_origin", "y_wx_any", f"{strict} AND {hub_filter_sql(False)}", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("wave_morning_05_10", "y_wx_any", f"{strict} AND local_dep_hour >= 5 AND local_dep_hour < 10", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("wave_midday_10_15", "y_wx_any", f"{strict} AND local_dep_hour >= 10 AND local_dep_hour < 15", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("wave_afternoon_15_19", "y_wx_any", f"{strict} AND local_dep_hour >= 15 AND local_dep_hour < 19", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("wave_evening_19_24", "y_wx_any", f"{strict} AND local_dep_hour >= 19", "dep_block_2h", 1000.0, "cmh"),
    ]


def run_all_matching(cfg: StudyConfig) -> Path:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    boot_spec = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed, block_days=3)
    frames = [estimate_matched_spec(flights_path, spec, boot_spec) for spec in build_core_match_specs()]
    combined = pl.concat([f for f in frames if not f.is_empty()], how="vertical")
    out_path = cfg.paths.results_dir / "matched_cmh_estimates.csv"
    combined.write_csv(out_path)
    return out_path
