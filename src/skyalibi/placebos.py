from pathlib import Path
import duckdb
import numpy as np
import polars as pl
from scipy.stats import spearmanr

from skyalibi.airports import CARRIER_NAMES
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import BootstrapSpec
from skyalibi.matching import MatchSpec, estimate_matched_spec


def identify_severe_weather_airport_days(cfg: StudyConfig) -> pl.DataFrame:
    asos_path = cfg.paths.processed_dir / "asos_hourly_flags.parquet"
    tmi_path = cfg.paths.processed_dir / "faa_tmi_hourly.parquet"
    top_k = cfg.inference.severe_placebo_days
    con = duckdb.connect()
    query = f"""
        WITH combined AS (
            SELECT
                a.airport,
                strftime(to_timestamp(a.hour_bucket * 3600), '%Y-%m-%d') AS utc_date,
                SUM(CAST(a.hour_severe_wx AS INTEGER)) AS severe_metar_hours,
                SUM(CAST(COALESCE(t.has_wx_gs, FALSE) AS INTEGER)) AS wx_gs_hours,
                SUM(CAST(COALESCE(t.has_wx_tmi, FALSE) AS INTEGER)) AS wx_tmi_hours
            FROM read_parquet('{asos_path}') a
            LEFT JOIN read_parquet('{tmi_path}') t
              ON a.airport = t.airport AND a.hour_bucket = t.hour_bucket
            WHERE strftime(to_timestamp(a.hour_bucket * 3600), '%Y-%m-%d') >= '2019-01-01'
              AND NOT (
                  strftime(to_timestamp(a.hour_bucket * 3600), '%Y-%m-%d') >= '2020-03-01'
                  AND strftime(to_timestamp(a.hour_bucket * 3600), '%Y-%m-%d') <= '2021-04-30'
              )
            GROUP BY a.airport, utc_date
        )
        SELECT
            airport,
            utc_date AS flight_date,
            severe_metar_hours,
            wx_gs_hours,
            wx_tmi_hours,
            (wx_gs_hours * 3 + severe_metar_hours) AS severity_score
        FROM combined
        WHERE wx_gs_hours >= 3 AND severe_metar_hours >= 6
        ORDER BY severity_score DESC, wx_gs_hours DESC, airport
        LIMIT {top_k}
    """
    storm_days = con.execute(query).pl()
    con.close()
    return storm_days


def run_severe_weather_placebo(cfg: StudyConfig, core_cmh: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    storm_days = identify_severe_weather_airport_days(cfg)
    storm_days.write_csv(cfg.paths.results_dir / "placebo_severe_weather_days.csv")
    pairs = [
        f"((origin = '{r['airport']}' OR dest = '{r['airport']}') AND flight_date = '{r['flight_date']}')"
        for r in storm_days.iter_rows(named=True)
    ]
    where_sql = "(" + " OR ".join(pairs) + ") AND (origin_severe_wx OR dest_severe_wx OR faa_wx_gs)"
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 303, block_days=1)
    spec = MatchSpec("placebo_severe_wx_cmh", "y_wx_any", where_sql, "dep_block_2h", 1000.0, "cmh")
    raw_result = estimate_matched_spec(flights_path, spec, boot)
    result = raw_result.filter(pl.col("matched_flights") >= 100) if not raw_result.is_empty() else raw_result
    if not result.is_empty():
        result = result.with_columns(
            (100.0 * pl.col("excess_estimate") / pl.col("competitor_rate_scaled").clip(lower_bound=1.0)).alias("relative_excess_pct")
        )
    sig_count = int(result.filter(pl.col("fdr_q_value") < cfg.inference.alpha).height) if not result.is_empty() else 0
    total_carriers = max(1, result.height)
    core_sub = core_cmh.filter(pl.col("spec") == "core_wx_any_cmh").select(["carrier", "excess_estimate"])
    joined = result.join(core_sub, on="carrier", suffix="_core")
    if joined.height >= 3:
        rho, rho_p = spearmanr(joined["excess_estimate"].to_numpy(), joined["excess_estimate_core"].to_numpy())
    else:
        rho, rho_p = 0.0, 1.0
    summary = {
        "n_storm_airport_days": int(storm_days.height),
        "carriers_tested_min100": total_carriers,
        "fdr_significant_carriers": sig_count,
        "median_abs_relative_excess_pct": float(np.median(np.abs(result["relative_excess_pct"].to_numpy()))) if not result.is_empty() else 0.0,
        "spearman_vs_clear_sky_rho": float(rho) if np.isfinite(rho) else 0.0,
        "spearman_vs_clear_sky_p": float(rho_p) if np.isfinite(rho_p) else 1.0,
    }
    return result, summary


def run_carrier_permutation_placebo(cfg: StudyConfig, core_cmh: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    con = duckdb.connect()
    query = f"""
        WITH base AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h AS time_blk,
                equipment_class,
                marketing_carrier AS carrier,
                CAST(y_wx_any AS DOUBLE) AS y_val
            FROM read_parquet('{flights_path}')
            WHERE {STRICT_CLEAR_SQL}
        ),
        cc AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                carrier,
                COUNT(*) AS n_c,
                SUM(y_val) AS sum_c
            FROM base
            GROUP BY flight_date, origin, dest, time_blk, equipment_class, carrier
        ),
        ct AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                SUM(n_c) AS n_tot,
                SUM(sum_c) AS sum_tot
            FROM cc
            GROUP BY flight_date, origin, dest, time_blk, equipment_class
            HAVING COUNT(*) >= 2
        ),
        contrasts AS (
            SELECT
                c.flight_date,
                c.carrier,
                (c.n_c * (t.n_tot - c.n_c)) / CAST(t.n_tot AS DOUBLE) AS w,
                (c.sum_c / c.n_c) - ((t.sum_tot - c.sum_c) / (t.n_tot - c.n_c)) AS delta
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.time_blk = t.time_blk
             AND c.equipment_class = t.equipment_class
        )
        SELECT
            flight_date,
            carrier,
            SUM(w * delta) AS sum_w_delta,
            SUM(w) AS sum_w
        FROM contrasts
        GROUP BY flight_date, carrier
    """
    daily = con.execute(query).pl()
    con.close()
    carriers = sorted(daily["carrier"].unique().to_list())
    dates = sorted(daily["flight_date"].unique().to_list())
    k = len(carriers)
    d_n = len(dates)
    c_map = {c: i for i, c in enumerate(carriers)}
    d_map = {d: i for i, d in enumerate(dates)}
    num_mat = np.zeros((d_n, k), dtype=np.float64)
    den_mat = np.zeros((d_n, k), dtype=np.float64)
    for row in daily.iter_rows(named=True):
        di = d_map[row["flight_date"]]
        ci = c_map[row["carrier"]]
        num_mat[di, ci] = float(row["sum_w_delta"])
        den_mat[di, ci] = float(row["sum_w"])
    obs = 1000.0 * (num_mat.sum(axis=0) / np.maximum(1.0, den_mat.sum(axis=0)))
    reps = cfg.inference.permutation_reps
    rng = np.random.default_rng(cfg.seed + 404)
    perm_est = np.zeros((reps, k), dtype=np.float64)
    for r in range(reps):
        perm_num = np.zeros(k, dtype=np.float64)
        perm_den = np.zeros(k, dtype=np.float64)
        for di in range(d_n):
            active = np.flatnonzero(den_mat[di] > 0.0)
            if len(active) < 2:
                continue
            shuffled = rng.permutation(active)
            perm_num[active] += num_mat[di, shuffled]
            perm_den[active] += den_mat[di, shuffled]
        perm_est[r] = 1000.0 * (perm_num / np.maximum(1.0, perm_den))
    perm_mean = perm_est.mean(axis=0)
    perm_sd = perm_est.std(axis=0, ddof=1)
    z_matrix = np.abs(perm_est) / np.maximum(1e-9, perm_sd[None, :])
    empirical_type1 = float(np.mean(z_matrix > 1.96))
    core_map = {
        r["carrier"]: float(r["p_value"])
        for r in core_cmh.filter(pl.col("spec") == "core_wx_any_cmh").iter_rows(named=True)
    }
    rows: list[dict] = []
    for i, carrier in enumerate(carriers):
        ri_p = float((1 + np.sum(np.abs(perm_est[:, i]) >= abs(obs[i]))) / (reps + 1))
        rows.append(
            {
                "carrier": carrier,
                "carrier_name": CARRIER_NAMES.get(carrier, carrier),
                "observed_excess_per_1k": float(obs[i]),
                "perm_null_mean": float(perm_mean[i]),
                "perm_null_sd": float(perm_sd[i]),
                "ri_p_value": ri_p,
                "bootstrap_p_value": core_map.get(carrier, 1.0),
            }
        )
    summary = {
        "permutation_reps": reps,
        "mean_null_bias_per_1k": float(np.mean(np.abs(perm_mean))),
        "empirical_type1_at_0_05": empirical_type1,
    }
    return pl.DataFrame(rows).sort("observed_excess_per_1k", descending=True), summary


def run_security_negative_control(cfg: StudyConfig) -> tuple[pl.DataFrame, dict]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 505, block_days=3)
    spec = MatchSpec("placebo_security_nc_cmh", "y_security_any", STRICT_CLEAR_SQL, "dep_block_2h", 1000.0, "cmh")
    result = estimate_matched_spec(flights_path, spec, boot)
    sig_count = int(result.filter(pl.col("fdr_q_value") < cfg.inference.alpha).height) if not result.is_empty() else 0
    summary = {
        "carriers_tested": int(result.height),
        "fdr_significant_carriers": sig_count,
        "max_abs_excess_per_1k": float(np.max(np.abs(result["excess_estimate"].to_numpy()))) if not result.is_empty() else 0.0,
    }
    return result, summary


def run_all_placebos(cfg: StudyConfig, core_cmh: pl.DataFrame) -> dict:
    sev_df, sev_sum = run_severe_weather_placebo(cfg, core_cmh)
    perm_df, perm_sum = run_carrier_permutation_placebo(cfg, core_cmh)
    sec_df, sec_sum = run_security_negative_control(cfg)
    sev_df.write_csv(cfg.paths.results_dir / "placebo_severe_weather_cmh.csv")
    perm_df.write_csv(cfg.paths.results_dir / "placebo_carrier_permutation.csv")
    sec_df.write_csv(cfg.paths.results_dir / "placebo_security_negative_control.csv")
    return {
        "severe_weather_placebo": sev_sum,
        "carrier_permutation_placebo": perm_sum,
        "security_negative_control": sec_sum,
    }
