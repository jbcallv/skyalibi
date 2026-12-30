from pathlib import Path
import json
import duckdb
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import BootstrapSpec, benjamini_hochberg_fdr, empirical_bayes_shrinkage
from skyalibi.matching import MatchSpec, estimate_matched_spec


def run_multi_year_replication(cfg: StudyConfig) -> Path:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 606, block_days=3)
    years = sorted({year for year, _ in cfg.window.study_months})
    frames: list[pl.DataFrame] = []
    for yr in years:
        spec = MatchSpec(
            f"year_{yr}_wx_any_cmh",
            "y_wx_any",
            f"{STRICT_CLEAR_SQL} AND year = {yr}",
            "dep_block_2h",
            1000.0,
            "cmh",
        )
        part = estimate_matched_spec(flights_path, spec, boot)
        if not part.is_empty():
            frames.append(part.with_columns(pl.lit(yr).alias("year")))
    combined = pl.concat(frames, how="vertical")
    out_path = cfg.paths.results_dir / "multi_year_carrier_cmh.csv"
    combined.write_csv(out_path)
    return out_path


def build_quiet_day_filter_sql(cfg: StudyConfig) -> str:
    asos_path = cfg.paths.processed_dir / "asos_hourly_flags.parquet"
    tmi_path = cfg.paths.processed_dir / "faa_tmi_hourly.parquet"
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    return f"""
        {STRICT_CLEAR_SQL}
        AND NOT EXISTS (
            SELECT 1 FROM read_parquet('{asos_path}') a
            WHERE a.airport IN (origin, dest)
              AND a.hour_severe_wx
              AND a.hour_bucket BETWEEN CAST((crs_dep_utc_sec - 86400) // 3600 AS BIGINT)
                                    AND CAST(crs_dep_utc_sec // 3600 AS BIGINT)
        )
        AND NOT EXISTS (
            SELECT 1 FROM read_parquet('{tmi_path}') t
            WHERE t.airport IN (origin, dest)
              AND t.has_wx_tmi
              AND t.hour_bucket BETWEEN CAST((crs_dep_utc_sec - 86400) // 3600 AS BIGINT)
                                    AND CAST(crs_dep_utc_sec // 3600 AS BIGINT)
        )
        AND flight_date NOT IN (
            SELECT flight_date
            FROM read_parquet('{flights_path}')
            GROUP BY flight_date
            HAVING AVG(CAST(y_wx_any AS DOUBLE)) >= 0.04
        )
    """


def run_sensitivity_sweeps(cfg: StudyConfig) -> Path:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 707, block_days=3)
    strict = STRICT_CLEAR_SQL
    quiet_no_24h = build_quiet_day_filter_sql(cfg)
    no_freeze_filter = """
        clear_origin_vfr AND clear_dest_vfr
        AND NOT origin_forecast_severe AND NOT dest_forecast_severe
        AND NOT sigmet_50nm_hit AND NOT faa_any_tmi AND no_inbound_prop
    """
    no_forecast_filter = """
        clear_origin_vfr AND clear_dest_vfr AND NOT origin_freezing_risk
        AND NOT sigmet_50nm_hit AND NOT faa_any_tmi AND no_inbound_prop
    """
    wide_sigmet_filter = """
        clear_origin_vfr AND clear_dest_vfr AND NOT origin_freezing_risk
        AND NOT origin_forecast_severe AND NOT dest_forecast_severe
        AND NOT sigmet_100nm_hit AND NOT faa_any_tmi AND no_inbound_prop
    """
    specs = [
        MatchSpec("sens_quiet_no_24h_storm_recovery", "y_wx_any", quiet_no_24h, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("sens_time_1h_block", "y_wx_any", strict, "dep_block_1h", 1000.0, "cmh"),
        MatchSpec("sens_time_3h_block", "y_wx_any", strict, "dep_block_3h", 1000.0, "cmh"),
        MatchSpec("sens_wide_sigmet_100nm", "y_wx_any", wide_sigmet_filter, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("sens_include_freezing_temps", "y_wx_any", no_freeze_filter, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("sens_no_6h_forecast_buffer", "y_wx_any", no_forecast_filter, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("sens_tail_assigned_cancels_only", "y_wx_cancel", f"{strict} AND NOT tail_missing", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("sens_any_wx_delay_nonzero", "(NOT cancelled AND weather_delay >= 15.0) OR (cancelled AND cancellation_code = 'B')", strict, "dep_block_2h", 1000.0, "cmh"),
    ]
    frames = [estimate_matched_spec(flights_path, spec, boot) for spec in specs]
    combined = pl.concat([f for f in frames if not f.is_empty()], how="vertical")
    out_path = cfg.paths.results_dir / "sensitivity_sweeps_cmh.csv"
    combined.write_csv(out_path)
    return out_path


def run_within_operator_regional_audit(cfg: StudyConfig) -> Path:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    con = duckdb.connect()
    query = f"""
        SELECT
            operating_carrier,
            marketing_carrier,
            CAST(COUNT(*) AS BIGINT) AS clear_flights,
            CAST(SUM(CAST(y_wx_any AS BIGINT)) AS BIGINT) AS wx_any,
            CAST(SUM(CAST(y_wx_delay AS BIGINT)) AS BIGINT) AS wx_delay,
            CAST(SUM(CAST(y_wx_cancel AS BIGINT)) AS BIGINT) AS wx_cancel,
            CAST(1000.0 * AVG(CAST(y_wx_any AS DOUBLE)) AS DOUBLE) AS wx_any_per_1k,
            CAST(1000.0 * AVG(CAST(y_wx_delay AS DOUBLE)) AS DOUBLE) AS wx_delay_per_1k,
            CAST(1000.0 * AVG(CAST(y_wx_cancel AS DOUBLE)) AS DOUBLE) AS wx_cancel_per_1k
        FROM read_parquet('{flights_path}')
        WHERE {STRICT_CLEAR_SQL} AND is_regional_partner
        GROUP BY operating_carrier, marketing_carrier
        HAVING COUNT(*) >= 5000
        ORDER BY operating_carrier, wx_any_per_1k DESC
    """
    df = con.execute(query).pl()
    con.close()
    out_path = cfg.paths.results_dir / "within_operator_regional_audit.csv"
    df.write_csv(out_path)
    return out_path


def run_skywest_lax_timeline(cfg: StudyConfig) -> Path:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    con = duckdb.connect()
    query = f"""
        SELECT
            year,
            marketing_carrier,
            CAST(COUNT(*) AS BIGINT) AS clear_flights,
            CAST(SUM(CAST(y_wx_any AS BIGINT)) AS BIGINT) AS wx_any,
            CAST(1000.0 * AVG(CAST(y_wx_any AS DOUBLE)) AS DOUBLE) AS wx_any_per_1k
        FROM read_parquet('{flights_path}')
        WHERE {STRICT_CLEAR_SQL}
          AND operating_carrier = 'OO'
          AND origin = 'LAX'
          AND marketing_carrier IN ('DL', 'UA', 'AA', 'AS')
        GROUP BY year, marketing_carrier
        ORDER BY year, marketing_carrier
    """
    df = con.execute(query).pl()
    con.close()
    out_path = cfg.paths.results_dir / "skywest_lax_annual.csv"
    df.write_csv(out_path)
    return out_path


def run_carrier_hub_audit(cfg: StudyConfig) -> Path:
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
                c.origin,
                c.carrier,
                c.n_c,
                c.sum_c,
                (c.n_c * (t.n_tot - c.n_c)) / CAST(t.n_tot AS DOUBLE) AS w,
                (c.sum_c / c.n_c) - ((t.sum_tot - c.sum_c) / (t.n_tot - c.n_c)) AS delta
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.time_blk = t.time_blk
             AND c.equipment_class = t.equipment_class
        ),
        daily_hub AS (
            SELECT
                origin,
                carrier,
                flight_date,
                SUM(n_c) AS d_flights,
                SUM(sum_c) AS d_events,
                SUM(w * delta) AS d_num,
                SUM(w) AS d_den
            FROM contrasts
            GROUP BY origin, carrier, flight_date
        ),
        hub_totals AS (
            SELECT
                origin,
                carrier,
                CAST(COUNT(*) AS BIGINT) AS active_days,
                CAST(SUM(d_flights) AS BIGINT) AS matched_flights,
                CAST(SUM(d_events) AS DOUBLE) AS carrier_events,
                CAST(SUM(d_num) AS DOUBLE) AS tot_num,
                CAST(SUM(d_den) AS DOUBLE) AS tot_den,
                CAST(SUM(d_num) / SUM(d_den) AS DOUBLE) AS ratio
            FROM daily_hub
            GROUP BY origin, carrier
            HAVING SUM(d_flights) >= 1000
        )
        SELECT
            t.origin,
            t.carrier,
            t.active_days,
            t.matched_flights,
            t.carrier_events,
            CAST(1000.0 * t.ratio AS DOUBLE) AS excess_per_1k,
            CAST(1000.0 * SQRT(
                SUM(POWER(d.d_num - t.ratio * d.d_den, 2))
            ) / t.tot_den AS DOUBLE) AS se_day_cluster
        FROM hub_totals t
        JOIN daily_hub d
          ON t.origin = d.origin AND t.carrier = d.carrier
        GROUP BY t.origin, t.carrier, t.active_days, t.matched_flights, t.carrier_events, t.ratio, t.tot_den
        ORDER BY excess_per_1k DESC
    """
    hub_df = con.execute(query).pl()
    con.close()
    if hub_df.is_empty():
        out_path = cfg.paths.results_dir / "carrier_hub_audit.csv"
        hub_df.write_csv(out_path)
        return out_path
    est = hub_df["excess_per_1k"].to_numpy()
    se = np.maximum(1e-6, hub_df["se_day_cluster"].to_numpy())
    eb_est = empirical_bayes_shrinkage(est, se ** 2)
    from scipy.stats import norm
    pvals = [float(2.0 * (1.0 - norm.cdf(abs(e) / s))) for e, s in zip(est, se)]
    qvals = benjamini_hochberg_fdr(pvals)
    enriched = hub_df.with_columns(
        pl.Series("carrier_name", [CARRIER_NAMES.get(c, c) for c in hub_df["carrier"].to_list()]),
        pl.Series("eb_shrunk_excess_per_1k", eb_est),
        pl.Series("p_value", pvals),
        pl.Series("fdr_q_value", qvals),
    ).sort("eb_shrunk_excess_per_1k", descending=True)
    out_path = cfg.paths.results_dir / "carrier_hub_audit.csv"
    enriched.write_csv(out_path)
    return out_path


def write_master_digest(cfg: StudyConfig, placebo_summary: dict) -> Path:
    cmh_df = pl.read_csv(cfg.paths.results_dir / "matched_cmh_estimates.csv")
    hdfe_df = pl.read_csv(cfg.paths.results_dir / "hdfe_carrier_estimates.csv")
    waterfall_df = pl.read_csv(cfg.paths.results_dir / "attrition_waterfall.csv")
    did_df = pl.read_csv(cfg.paths.results_dir / "policy_did_estimates.csv")
    digest = {
        "seed": cfg.seed,
        "study_months_count": len(cfg.window.study_months),
        "waterfall": waterfall_df.to_dicts(),
        "headline_cmh_core": cmh_df.filter(pl.col("spec") == "core_wx_any_cmh").to_dicts(),
        "headline_cmh_first_wave": cmh_df.filter(pl.col("spec") == "first_wave_wx_any_cmh").to_dicts(),
        "headline_cmh_disrupted_share": cmh_df.filter(pl.col("spec") == "disrupted_wx_share_cmh").to_dicts(),
        "headline_hdfe_core": hdfe_df.filter(pl.col("spec") == "hdfe_core_wx_any").to_dicts(),
        "policy_did": did_df.to_dicts(),
        "placebos": placebo_summary,
    }
    out_path = cfg.paths.results_dir / "audit_digest.json"
    out_path.write_text(json.dumps(digest, indent=2), encoding="utf-8")
    return out_path
