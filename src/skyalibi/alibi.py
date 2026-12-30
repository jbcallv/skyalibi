from pathlib import Path
import duckdb
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.hdfe import HdfeSpec, fit_hdfe_spec
from skyalibi.inference import BootstrapSpec
from skyalibi.matching import MatchSpec, estimate_matched_spec


TIER_3_SQL = "(faa_wx_gs OR origin_severe_wx OR dest_severe_wx)"
TIER_2_SQL = f"(NOT {TIER_3_SQL} AND faa_any_tmi)"
TIER_0_SQL = f"({STRICT_CLEAR_SQL})"
TIER_1_SQL = f"(no_inbound_prop AND NOT {TIER_3_SQL} AND NOT faa_any_tmi AND NOT {TIER_0_SQL})"
TIER_1A_SQL = f"({TIER_1_SQL} AND NOT origin_freezing_risk)"
TIER_1B_SQL = f"({TIER_1_SQL} AND origin_freezing_risk)"
ALL_FLYABLE_SQL = f"(no_inbound_prop AND NOT {TIER_3_SQL} AND NOT faa_any_tmi)"
ALL_FLYABLE_WARM_SQL = f"({ALL_FLYABLE_SQL} AND NOT origin_freezing_risk)"
SHARED_HUBS_SQL = "origin IN ('ORD', 'DEN', 'LAX', 'JFK', 'LGA', 'BOS', 'PHX', 'SFO', 'SEA')"


def weather_tier_case_sql() -> str:
    return f"""
        CASE
            WHEN {TIER_3_SQL} THEN 'tier_3_severe_gs'
            WHEN {TIER_2_SQL} THEN 'tier_2_moderate_tmi'
            WHEN {TIER_0_SQL} THEN 'tier_0_spotless_clear'
            WHEN NOT origin_freezing_risk THEN 'tier_1a_marginal_warm'
            ELSE 'tier_1b_marginal_freezing'
        END
    """


def compute_alibi_tier_summary(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    tier_expr = weather_tier_case_sql()
    query = f"""
        WITH base AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                marketing_carrier AS carrier,
                {tier_expr} AS weather_tier,
                cancelled,
                y_wx_any,
                y_wx_cancel,
                y_wx_delay,
                y_wx_plus_unas,
                y_carrier_any,
                is_disrupted
            FROM read_parquet('{flights_path}')
            WHERE no_inbound_prop
        ),
        cc AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                weather_tier,
                carrier,
                COUNT(*) AS n_c,
                SUM(CAST(y_wx_any AS BIGINT)) AS wx_c,
                SUM(CAST(NOT cancelled AND NOT y_wx_any AS BIGINT)) AS clean_ops_c
            FROM base
            GROUP BY 1, 2, 3, 4, 5, 6, 7
        ),
        ct AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                weather_tier,
                COUNT(*) AS n_carriers,
                SUM(n_c) AS n_tot,
                SUM(wx_c) AS wx_tot,
                SUM(clean_ops_c) AS clean_ops_tot
            FROM cc
            GROUP BY 1, 2, 3, 4, 5, 6
        ),
        tier_all AS (
            SELECT
                weather_tier,
                CAST(COUNT(*) AS BIGINT) AS all_nonprop_flights,
                CAST(SUM(CAST(y_wx_any AS BIGINT)) AS BIGINT) AS all_wx_any,
                CAST(SUM(CAST(y_wx_cancel AS BIGINT)) AS BIGINT) AS all_wx_cancel,
                CAST(SUM(CAST(y_wx_delay AS BIGINT)) AS BIGINT) AS all_wx_delay,
                CAST(SUM(CAST(y_wx_plus_unas AS BIGINT)) AS BIGINT) AS all_wx_unas,
                CAST(SUM(CAST(y_carrier_any AS BIGINT)) AS BIGINT) AS all_carrier_any
            FROM base
            GROUP BY weather_tier
        ),
        tier_matched AS (
            SELECT
                c.weather_tier,
                CAST(SUM(c.n_c) AS BIGINT) AS matched_flights,
                CAST(SUM(c.wx_c) AS BIGINT) AS matched_wx_any,
                CAST(SUM(CASE
                    WHEN (t.clean_ops_tot - c.clean_ops_c) >= 1
                     AND (t.wx_tot - c.wx_c) = 0
                    THEN c.wx_c ELSE 0 END) AS BIGINT) AS wx_while_all_rivals_clean,
                CAST(SUM(CASE
                    WHEN (t.clean_ops_tot - c.clean_ops_c) >= 1
                     AND CAST(t.clean_ops_tot - c.clean_ops_c AS DOUBLE) / GREATEST(1, t.n_tot - c.n_c) >= 0.90
                    THEN c.wx_c ELSE 0 END) AS BIGINT) AS wx_while_rivals_90pct_flew
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.dep_block_2h = t.dep_block_2h
             AND c.equipment_class = t.equipment_class
             AND c.weather_tier = t.weather_tier
            WHERE t.n_carriers >= 2
            GROUP BY c.weather_tier
        )
        SELECT
            a.weather_tier,
            a.all_nonprop_flights,
            a.all_wx_any,
            a.all_wx_cancel,
            a.all_wx_delay,
            a.all_wx_unas,
            a.all_carrier_any,
            1000.0 * a.all_wx_any / GREATEST(1, a.all_nonprop_flights) AS all_wx_per_1k,
            m.matched_flights,
            m.matched_wx_any,
            m.wx_while_all_rivals_clean,
            m.wx_while_rivals_90pct_flew,
            100.0 * m.wx_while_all_rivals_clean / GREATEST(1, m.matched_wx_any) AS pct_wx_while_all_rivals_clean,
            100.0 * m.wx_while_rivals_90pct_flew / GREATEST(1, m.matched_wx_any) AS pct_wx_while_rivals_90pct_flew
        FROM tier_all a
        LEFT JOIN tier_matched m ON a.weather_tier = m.weather_tier
        ORDER BY a.weather_tier
    """
    df = con.execute(query).pl()
    con.close()
    return df


def compute_competitor_flew_by_carrier(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    tier_expr = weather_tier_case_sql()
    query = f"""
        WITH base AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                marketing_carrier AS carrier,
                {tier_expr} AS weather_tier,
                cancelled,
                y_wx_any,
                y_wx_cancel,
                y_wx_delay
            FROM read_parquet('{flights_path}')
            WHERE {ALL_FLYABLE_SQL}
        ),
        cc AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                carrier,
                COUNT(*) AS n_c,
                SUM(CAST(y_wx_any AS BIGINT)) AS wx_c,
                SUM(CAST(y_wx_cancel AS BIGINT)) AS wx_can_c,
                SUM(CAST(y_wx_delay AS BIGINT)) AS wx_del_c,
                SUM(CAST(NOT cancelled AND NOT y_wx_any AS BIGINT)) AS clean_ops_c
            FROM base
            GROUP BY 1, 2, 3, 4, 5, 6
        ),
        ct AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                COUNT(*) AS n_carriers,
                SUM(n_c) AS n_tot,
                SUM(wx_c) AS wx_tot,
                SUM(clean_ops_c) AS clean_ops_tot
            FROM cc
            GROUP BY 1, 2, 3, 4, 5
            HAVING COUNT(*) >= 2
        ),
        joined AS (
            SELECT
                c.carrier,
                c.n_c,
                c.wx_c,
                c.wx_can_c,
                c.wx_del_c,
                ((t.clean_ops_tot - c.clean_ops_c) >= 1 AND (t.wx_tot - c.wx_c) = 0) AS all_rivals_clean,
                (
                    (t.clean_ops_tot - c.clean_ops_c) >= 1
                    AND CAST(t.clean_ops_tot - c.clean_ops_c AS DOUBLE) / GREATEST(1, t.n_tot - c.n_c) >= 0.90
                ) AS rivals_90pct_flew
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.dep_block_2h = t.dep_block_2h
             AND c.equipment_class = t.equipment_class
        )
        SELECT
            carrier,
            CAST(SUM(n_c) AS BIGINT) AS matched_flyable_flights,
            CAST(SUM(wx_c) AS BIGINT) AS total_wx_events,
            CAST(SUM(CASE WHEN all_rivals_clean THEN wx_c ELSE 0 END) AS BIGINT) AS wx_while_all_rivals_clean,
            CAST(SUM(CASE WHEN all_rivals_clean THEN wx_can_c ELSE 0 END) AS BIGINT) AS wx_cancel_while_all_rivals_clean,
            CAST(SUM(CASE WHEN all_rivals_clean THEN wx_del_c ELSE 0 END) AS BIGINT) AS wx_delay_while_all_rivals_clean,
            CAST(SUM(CASE WHEN rivals_90pct_flew THEN wx_c ELSE 0 END) AS BIGINT) AS wx_while_rivals_90pct_flew,
            1000.0 * SUM(CASE WHEN all_rivals_clean THEN wx_c ELSE 0 END) / GREATEST(1, SUM(n_c)) AS lone_wx_rate_per_1k,
            100.0 * SUM(CASE WHEN all_rivals_clean THEN wx_c ELSE 0 END) / GREATEST(1, SUM(wx_c)) AS pct_of_wx_while_rivals_clean
        FROM joined
        GROUP BY carrier
        ORDER BY lone_wx_rate_per_1k DESC
    """
    df = con.execute(query).pl()
    con.close()
    return df.with_columns(
        pl.Series("carrier_name", [CARRIER_NAMES.get(c, c) for c in df["carrier"].to_list()])
    )


def build_alibi_match_specs() -> list[MatchSpec]:
    return [
        MatchSpec("tier_0_spotless_wx_any", "y_wx_any", TIER_0_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_1_marginal_all_wx_any", "y_wx_any", TIER_1_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_1a_marginal_warm_wx_any", "y_wx_any", TIER_1A_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_1b_marginal_freeze_wx_any", "y_wx_any", TIER_1B_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_2_moderate_tmi_wx_any", "y_wx_any", f"no_inbound_prop AND {TIER_2_SQL}", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_3_severe_gs_wx_any", "y_wx_any", f"no_inbound_prop AND {TIER_3_SQL}", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_wx_any", "y_wx_any", ALL_FLYABLE_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_warm_wx_any", "y_wx_any", ALL_FLYABLE_WARM_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_wx_cancel", "y_wx_cancel", ALL_FLYABLE_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_wx_delay", "y_wx_delay", f"{ALL_FLYABLE_SQL} AND NOT cancelled", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_wx_plus_unas", "y_wx_plus_unas", ALL_FLYABLE_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_carrier_any", "y_carrier_any", ALL_FLYABLE_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_disrupted_wx_share", "y_wx_any", f"{ALL_FLYABLE_SQL} AND is_disrupted", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("flyable_warm_first_wave_wx_any", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND is_first_wave", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("flyable_all_first_wave_wx_any", "y_wx_any", f"{ALL_FLYABLE_SQL} AND is_first_wave", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_1a_warm_disrupted_wx_share", "y_wx_any", f"{TIER_1A_SQL} AND is_disrupted", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("tier_1a_warm_carrier_any", "y_carrier_any", TIER_1A_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_1a_warm_wx_plus_unas", "y_wx_plus_unas", TIER_1A_SQL, "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_2_shared_hubs_wx_any", "y_wx_any", f"no_inbound_prop AND {TIER_2_SQL} AND {SHARED_HUBS_SQL}", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("tier_2_moderate_disrupted_wx_share", "y_wx_any", f"no_inbound_prop AND {TIER_2_SQL} AND is_disrupted", "dep_block_2h", 100.0, "cmh"),
    ]


def run_alibi_permutation_check(flights_path: Path, cfg: StudyConfig) -> tuple[pl.DataFrame, dict]:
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
            WHERE {ALL_FLYABLE_WARM_SQL}
        ),
        cc AS (
            SELECT flight_date, origin, dest, time_blk, equipment_class, carrier,
                   COUNT(*) AS n_c, SUM(y_val) AS sum_c
            FROM base GROUP BY 1, 2, 3, 4, 5, 6
        ),
        ct AS (
            SELECT flight_date, origin, dest, time_blk, equipment_class,
                   SUM(n_c) AS n_tot, SUM(sum_c) AS sum_tot
            FROM cc GROUP BY 1, 2, 3, 4, 5 HAVING COUNT(*) >= 2
        ),
        contrasts AS (
            SELECT c.flight_date, c.carrier,
                   (c.n_c * (t.n_tot - c.n_c)) / CAST(t.n_tot AS DOUBLE) AS w,
                   (c.sum_c / c.n_c) - ((t.sum_tot - c.sum_c) / (t.n_tot - c.n_c)) AS delta
            FROM cc c JOIN ct t
              ON c.flight_date = t.flight_date AND c.origin = t.origin AND c.dest = t.dest
             AND c.time_blk = t.time_blk AND c.equipment_class = t.equipment_class
        )
        SELECT flight_date, carrier, SUM(w * delta) AS sum_w_delta, SUM(w) AS sum_w
        FROM contrasts GROUP BY flight_date, carrier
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
        num_mat[d_map[row["flight_date"]], c_map[row["carrier"]]] = float(row["sum_w_delta"])
        den_mat[d_map[row["flight_date"]], c_map[row["carrier"]]] = float(row["sum_w"])
    obs = 1000.0 * (num_mat.sum(axis=0) / np.maximum(1.0, den_mat.sum(axis=0)))
    reps = cfg.inference.permutation_reps
    rng = np.random.default_rng(cfg.seed + 808)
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
    type1 = float(np.mean((np.abs(perm_est) / np.maximum(1e-9, perm_sd[None, :])) > 1.96))
    rows = [
        {
            "carrier": carrier,
            "carrier_name": CARRIER_NAMES.get(carrier, carrier),
            "observed_flyable_warm_excess_per_1k": float(obs[i]),
            "perm_null_mean": float(perm_mean[i]),
            "perm_null_sd": float(perm_sd[i]),
            "ri_p_value": float((1 + np.sum(np.abs(perm_est[:, i]) >= abs(obs[i]))) / (reps + 1)),
        }
        for i, carrier in enumerate(carriers)
    ]
    summary = {
        "permutation_reps": reps,
        "mean_null_bias_per_1k": float(np.mean(np.abs(perm_mean))),
        "empirical_type1_at_0_05": type1,
    }
    return pl.DataFrame(rows).sort("observed_flyable_warm_excess_per_1k", descending=True), summary


def run_alibi_hdfe_tiers(flights_path: Path) -> pl.DataFrame:
    specs = [
        HdfeSpec("hdfe_tier_1a_marginal_warm", "y_wx_any", TIER_1A_SQL, "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_flyable_warm_all", "y_wx_any", ALL_FLYABLE_WARM_SQL, "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_flyable_warm_first_wave", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND is_first_wave", "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_flyable_all_disrupted_wx_share", "y_wx_any", f"{ALL_FLYABLE_SQL} AND is_disrupted", "dep_block_2h", 100.0),
        HdfeSpec("hdfe_tier_2_moderate_tmi", "y_wx_any", f"no_inbound_prop AND {TIER_2_SQL}", "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_tier_3_severe_gs", "y_wx_any", f"no_inbound_prop AND {TIER_3_SQL}", "dep_block_2h", 1000.0),
    ]
    frames = [fit_hdfe_spec(flights_path, s) for s in specs]
    return pl.concat([f for f in frames if not f.is_empty()], how="vertical")


def run_alibi_policy_threshold_shift(flights_path: Path, cfg: StudyConfig) -> tuple[pl.DataFrame, pl.DataFrame]:
    con = duckdb.connect()
    q_car = f"""
        WITH base AS (
            SELECT
                marketing_carrier AS carrier,
                CASE
                    WHEN flight_date < '2020-01-01' THEN 'era1_2019'
                    WHEN flight_date < '2022-09-02' THEN 'era2_pre_dash'
                    WHEN flight_date < '2024-10-28' THEN 'era3_post_dash'
                    ELSE 'era4_post_refund'
                END AS era,
                (flight_date >= '2022-09-02') AS is_post_dash,
                (cancelled OR COALESCE(arr_delay, 0) >= 180) AS is_3h_or_cancel,
                (NOT cancelled AND COALESCE(arr_delay, 0) >= 15 AND COALESCE(arr_delay, 0) < 180) AS is_short_delay,
                y_wx_any,
                y_carrier_any,
                y_wx_plus_unas
            FROM read_parquet('{flights_path}')
            WHERE {ALL_FLYABLE_WARM_SQL}
        )
        SELECT
            carrier,
            era,
            CAST(COUNT(*) AS BIGINT) AS flights,
            CAST(SUM(CAST(is_3h_or_cancel AS BIGINT)) AS BIGINT) AS n_3h_or_cancel,
            CAST(SUM(CAST(is_short_delay AS BIGINT)) AS BIGINT) AS n_short_delay,
            100.0 * SUM(CASE WHEN is_3h_or_cancel AND y_wx_any THEN 1 ELSE 0 END)
                / GREATEST(1, SUM(CAST(is_3h_or_cancel AS BIGINT))) AS wx_pct_3h_or_cancel,
            100.0 * SUM(CASE WHEN is_3h_or_cancel AND y_carrier_any THEN 1 ELSE 0 END)
                / GREATEST(1, SUM(CAST(is_3h_or_cancel AS BIGINT))) AS carrier_pct_3h_or_cancel,
            100.0 * SUM(CASE WHEN is_short_delay AND y_wx_any THEN 1 ELSE 0 END)
                / GREATEST(1, SUM(CAST(is_short_delay AS BIGINT))) AS wx_pct_short_delay,
            1000.0 * AVG(CAST(y_wx_plus_unas AS DOUBLE)) AS wx_unas_per_1k
        FROM base
        GROUP BY carrier, era
        ORDER BY carrier, era
    """
    threshold_df = con.execute(q_car).pl()
    con.close()
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 950, block_days=3)
    era_specs = [
        MatchSpec("era1_2019", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND flight_date < '2020-01-01'", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("era2_pre_dash", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND flight_date >= '2021-05-01' AND flight_date < '2022-09-02'", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("era3_post_dash", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND flight_date >= '2022-09-02' AND flight_date < '2024-10-28'", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("era4_post_refund", "y_wx_any", f"{ALL_FLYABLE_WARM_SQL} AND flight_date >= '2024-10-28'", "dep_block_2h", 1000.0, "cmh"),
    ]
    era_cmh = pl.concat([estimate_matched_spec(flights_path, s, boot) for s in era_specs], how="vertical")
    return threshold_df, era_cmh


def run_full_alibi_suite(cfg: StudyConfig) -> dict:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 909, block_days=3)
    tier_summary = compute_alibi_tier_summary(flights_path)
    comp_flew = compute_competitor_flew_by_carrier(flights_path)
    cmh_frames = [estimate_matched_spec(flights_path, spec, boot) for spec in build_alibi_match_specs()]
    cmh_df = pl.concat([f for f in cmh_frames if not f.is_empty()], how="vertical")
    hdfe_df = run_alibi_hdfe_tiers(flights_path)
    perm_df, perm_summary = run_alibi_permutation_check(flights_path, cfg)
    threshold_df, era_cmh = run_alibi_policy_threshold_shift(flights_path, cfg)
    tier_summary.write_csv(cfg.paths.results_dir / "alibi_tier_summary.csv")
    comp_flew.write_csv(cfg.paths.results_dir / "alibi_competitor_flew_by_carrier.csv")
    cmh_df.write_csv(cfg.paths.results_dir / "alibi_weather_gradient_cmh.csv")
    hdfe_df.write_csv(cfg.paths.results_dir / "alibi_hdfe_tiers.csv")
    perm_df.write_csv(cfg.paths.results_dir / "alibi_permutation_check.csv")
    threshold_df.write_csv(cfg.paths.results_dir / "alibi_policy_threshold_shift.csv")
    era_cmh.write_csv(cfg.paths.results_dir / "alibi_policy_era_cmh.csv")
    return perm_summary
