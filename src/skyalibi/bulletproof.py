from dataclasses import dataclass
import math
from pathlib import Path
import duckdb
import numpy as np
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.alibi import ALL_FLYABLE_SQL, ALL_FLYABLE_WARM_SQL, TIER_1A_SQL, weather_tier_case_sql
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import BootstrapSpec
from skyalibi.matching import MatchSpec, estimate_matched_spec


PAX_PER_CLASS = {
    "mainline_narrowbody": 135.0,
    "mainline_widebody": 213.0,
    "regional_jet": 57.0,
    "turboprop": 41.0,
    "unknown": 98.0,
}


def wilson_ci(events: float, trials: float, scale: float) -> tuple[float, float]:
    if trials <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = max(0.0, min(1.0, events / trials))
    denom = 1.0 + (z * z) / trials
    center = (p + (z * z) / (2.0 * trials)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) / trials) + (z * z) / (4.0 * trials * trials))
    return (scale * max(0.0, center - half), scale * min(1.0, center + half))


def compute_rival_count_sensitivity(flights_path: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    con = duckdb.connect()
    tier_expr = weather_tier_case_sql()
    tier_query = f"""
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
                y_wx_any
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
            HAVING COUNT(*) >= 2
        ),
        cell_rows AS (
            SELECT
                c.weather_tier,
                c.carrier,
                c.n_c,
                c.wx_c,
                (t.n_tot - c.n_c) AS rival_flights,
                (t.n_carriers - 1) AS rival_carriers,
                (t.clean_ops_tot - c.clean_ops_c) AS rival_clean_ops,
                (t.wx_tot - c.wx_c) AS rival_wx_events
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.dep_block_2h = t.dep_block_2h
             AND c.equipment_class = t.equipment_class
             AND c.weather_tier = t.weather_tier
        ),
        thresholds AS (
            SELECT 'min_1_rival_flight' AS rule, 1 AS min_rf, 1 AS min_rc
            UNION ALL SELECT 'min_2_rival_flights', 2, 1
            UNION ALL SELECT 'min_3_rival_flights', 3, 1
            UNION ALL SELECT 'min_2_rival_carriers', 2, 2
        ),
        by_tier AS (
            SELECT
                th.rule,
                r.weather_tier,
                CAST(SUM(r.n_c) AS BIGINT) AS matched_flights,
                CAST(SUM(r.wx_c) AS BIGINT) AS matched_wx_events,
                CAST(SUM(CASE WHEN r.rival_clean_ops >= th.min_rf AND r.rival_wx_events = 0 THEN r.wx_c ELSE 0 END) AS BIGINT) AS wx_all_rivals_clean,
                CAST(SUM(CASE WHEN r.rival_clean_ops >= 1 AND CAST(r.rival_clean_ops AS DOUBLE) / GREATEST(1, r.rival_flights) >= 0.90 THEN r.wx_c ELSE 0 END) AS BIGINT) AS wx_rivals_90pct_flew
            FROM cell_rows r
            JOIN thresholds th
              ON r.rival_flights >= th.min_rf
             AND r.rival_carriers >= th.min_rc
            GROUP BY th.rule, r.weather_tier
        ),
        flyable_pool AS (
            SELECT
                th.rule,
                'all_flyable_tiers_0_1' AS weather_tier,
                CAST(SUM(r.n_c) AS BIGINT) AS matched_flights,
                CAST(SUM(r.wx_c) AS BIGINT) AS matched_wx_events,
                CAST(SUM(CASE WHEN r.rival_clean_ops >= th.min_rf AND r.rival_wx_events = 0 THEN r.wx_c ELSE 0 END) AS BIGINT) AS wx_all_rivals_clean,
                CAST(SUM(CASE WHEN r.rival_clean_ops >= 1 AND CAST(r.rival_clean_ops AS DOUBLE) / GREATEST(1, r.rival_flights) >= 0.90 THEN r.wx_c ELSE 0 END) AS BIGINT) AS wx_rivals_90pct_flew
            FROM cell_rows r
            JOIN thresholds th
              ON r.rival_flights >= th.min_rf
             AND r.rival_carriers >= th.min_rc
            WHERE r.weather_tier IN ('tier_0_spotless_clear', 'tier_1a_marginal_warm', 'tier_1b_marginal_freezing')
            GROUP BY th.rule
        )
        SELECT * FROM by_tier
        UNION ALL
        SELECT * FROM flyable_pool
        ORDER BY weather_tier, rule
    """
    tier_raw = con.execute(tier_query).pl()
    carrier_query = f"""
        WITH base AS (
            SELECT
                flight_date,
                origin,
                dest,
                dep_block_2h,
                equipment_class,
                marketing_carrier AS carrier,
                cancelled,
                y_wx_any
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
        cell_rows AS (
            SELECT
                c.carrier,
                c.n_c,
                c.wx_c,
                (t.n_tot - c.n_c) AS rival_flights,
                (t.n_carriers - 1) AS rival_carriers,
                (t.clean_ops_tot - c.clean_ops_c) AS rival_clean_ops,
                (t.wx_tot - c.wx_c) AS rival_wx_events
            FROM cc c
            JOIN ct t
              ON c.flight_date = t.flight_date
             AND c.origin = t.origin
             AND c.dest = t.dest
             AND c.dep_block_2h = t.dep_block_2h
             AND c.equipment_class = t.equipment_class
        ),
        thresholds AS (
            SELECT 'min_1_rival_flight' AS rule, 1 AS min_rf, 1 AS min_rc
            UNION ALL SELECT 'min_2_rival_flights', 2, 1
            UNION ALL SELECT 'min_3_rival_flights', 3, 1
            UNION ALL SELECT 'min_2_rival_carriers', 2, 2
        )
        SELECT
            th.rule,
            r.carrier,
            CAST(SUM(r.n_c) AS BIGINT) AS matched_flights,
            CAST(SUM(r.wx_c) AS BIGINT) AS matched_wx_events,
            CAST(SUM(CASE WHEN r.rival_clean_ops >= th.min_rf AND r.rival_wx_events = 0 THEN r.wx_c ELSE 0 END) AS BIGINT) AS wx_all_rivals_clean
        FROM cell_rows r
        JOIN thresholds th
          ON r.rival_flights >= th.min_rf
         AND r.rival_carriers >= th.min_rc
        GROUP BY th.rule, r.carrier
        ORDER BY th.rule, r.carrier
    """
    car_raw = con.execute(carrier_query).pl()
    con.close()
    tier_rows = []
    for row in tier_raw.iter_rows(named=True):
        ev = float(row["wx_all_rivals_clean"])
        tot = float(row["matched_wx_events"])
        lo, hi = wilson_ci(ev, tot, 100.0)
        lo90, hi90 = wilson_ci(float(row["wx_rivals_90pct_flew"]), tot, 100.0)
        tier_rows.append(
            {
                **row,
                "pct_all_rivals_clean": 100.0 * ev / max(1.0, tot),
                "ci_low_pct": lo,
                "ci_high_pct": hi,
                "pct_rivals_90pct_flew": 100.0 * float(row["wx_rivals_90pct_flew"]) / max(1.0, tot),
                "ci_low_90pct": lo90,
                "ci_high_90pct": hi90,
            }
        )
    car_rows = []
    for row in car_raw.iter_rows(named=True):
        ev = float(row["wx_all_rivals_clean"])
        tot = float(row["matched_wx_events"])
        fl = float(row["matched_flights"])
        lo_p, hi_p = wilson_ci(ev, tot, 100.0)
        lo_r, hi_r = wilson_ci(ev, fl, 1000.0)
        car_rows.append(
            {
                **row,
                "carrier_name": CARRIER_NAMES.get(row["carrier"], row["carrier"]),
                "pct_all_rivals_clean": 100.0 * ev / max(1.0, tot),
                "pct_ci_low": lo_p,
                "pct_ci_high": hi_p,
                "lone_wx_rate_per_1k": 1000.0 * ev / max(1.0, fl),
                "rate_ci_low": lo_r,
                "rate_ci_high": hi_r,
            }
        )
    return pl.DataFrame(tier_rows), pl.DataFrame(car_rows)


def compute_pure_unmatched_nas_cmh(flights_path: Path, cfg: StudyConfig) -> pl.DataFrame:
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 980, block_days=3)
    specs = [
        MatchSpec(
            "flyable_all_unas_only",
            "(y_wx_plus_unas AND NOT y_wx_any)",
            ALL_FLYABLE_SQL,
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
        MatchSpec(
            "tier_1a_warm_unas_only",
            "(y_wx_plus_unas AND NOT y_wx_any)",
            TIER_1A_SQL,
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
        MatchSpec(
            "flyable_all_unas_gatedel15",
            "((y_wx_plus_unas AND NOT y_wx_any) AND COALESCE(dep_delay, 0) >= 15)",
            ALL_FLYABLE_SQL,
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
        MatchSpec(
            "flyable_all_unas_ontimedep",
            "((y_wx_plus_unas AND NOT y_wx_any) AND COALESCE(dep_delay, 0) < 15)",
            ALL_FLYABLE_SQL,
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
        MatchSpec(
            "flyable_all_unas_60m",
            "((y_wx_plus_unas AND NOT y_wx_any) AND COALESCE(arr_delay, 0) >= 60)",
            ALL_FLYABLE_SQL,
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
        MatchSpec(
            "flyable_unas_non_sea_pdx",
            "(y_wx_plus_unas AND NOT y_wx_any)",
            f"{ALL_FLYABLE_SQL} AND origin NOT IN ('SEA', 'PDX') AND dest NOT IN ('SEA', 'PDX')",
            "dep_block_2h",
            1000.0,
            "cmh",
        ),
    ]
    return pl.concat([estimate_matched_spec(flights_path, s, boot) for s in specs], how="vertical")


def compute_nas_mechanism_summary(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        WITH b AS (
            SELECT
                marketing_carrier AS carrier,
                year,
                dep_delay,
                arr_delay,
                (arr_delay - dep_delay) AS block_overrun,
                CAST((NOT cancelled AND COALESCE(dep_delay, 0) < 15 AND COALESCE(arr_delay, 0) >= 15) AS BIGINT) AS is_od_late,
                CAST(((y_wx_plus_unas AND NOT y_wx_any) AND COALESCE(dep_delay, 0) < 15) AS BIGINT) AS is_od_unas,
                CAST((NOT cancelled AND COALESCE(dep_delay, 0) >= 15 AND COALESCE(arr_delay, 0) >= 15) AS BIGINT) AS is_gd_late,
                CAST(((y_wx_plus_unas AND NOT y_wx_any) AND COALESCE(dep_delay, 0) >= 15) AS BIGINT) AS is_gd_unas,
                CAST((y_wx_plus_unas AND NOT y_wx_any) AS BIGINT) AS is_pure_unas
            FROM read_parquet('{flights_path}')
            WHERE {ALL_FLYABLE_SQL}
        )
        SELECT
            carrier,
            CAST(COUNT(*) AS BIGINT) AS flyable_flights,
            CAST(SUM(is_pure_unas) AS BIGINT) AS pure_unas_68m,
            CAST(SUM(CASE WHEN year = 2025 THEN is_pure_unas ELSE 0 END) AS BIGINT) AS pure_unas_2025,
            CAST(SUM(is_gd_unas) AS BIGINT) AS gatedel_unas_68m,
            CAST(SUM(CASE WHEN year = 2025 THEN is_gd_unas ELSE 0 END) AS BIGINT) AS gatedel_unas_2025,
            1000.0 * SUM(is_od_unas) / GREATEST(1, COUNT(*)) AS ontimedep_unas_1k,
            100.0 * SUM(is_od_unas) / GREATEST(1, SUM(is_od_late)) AS pct_ontimedep_coded_nas,
            1000.0 * SUM(is_gd_unas) / GREATEST(1, COUNT(*)) AS gatedel_unas_1k,
            100.0 * SUM(is_gd_unas) / GREATEST(1, SUM(is_gd_late)) AS pct_gatedel_coded_nas,
            AVG(CASE WHEN is_gd_unas = 1 THEN dep_delay END) AS mean_dep_delay_on_gd_unas,
            AVG(CASE WHEN is_gd_unas = 1 THEN block_overrun END) AS mean_overrun_on_gd_unas,
            AVG(block_overrun) AS all_flights_mean_overrun_min
        FROM b
        GROUP BY carrier
        ORDER BY pct_gatedel_coded_nas DESC
    """
    df = con.execute(query).pl()
    con.close()
    return df.with_columns(
        pl.Series("carrier_name", [CARRIER_NAMES.get(c, c) for c in df["carrier"].to_list()])
    )


def compute_skywest_lax_cis(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        WITH base AS (
            SELECT
                year,
                CASE
                    WHEN year = 2019 THEN '2019_baseline'
                    WHEN year IN (2021, 2022) THEN '2021_2022_pre_t3'
                    ELSE '2023_2025_post_t3'
                END AS period,
                marketing_carrier,
                y_wx_any
            FROM read_parquet('{flights_path}')
            WHERE {STRICT_CLEAR_SQL}
              AND operating_carrier = 'OO'
              AND origin = 'LAX'
              AND marketing_carrier IN ('DL', 'UA', 'AA', 'AS')
        ),
        annual AS (
            SELECT
                'annual' AS granularity,
                CAST(year AS VARCHAR) AS period_label,
                marketing_carrier,
                CAST(COUNT(*) AS BIGINT) AS clear_flights,
                CAST(SUM(CAST(y_wx_any AS BIGINT)) AS BIGINT) AS wx_events
            FROM base
            GROUP BY year, marketing_carrier
        ),
        pooled AS (
            SELECT
                'period' AS granularity,
                period AS period_label,
                marketing_carrier,
                CAST(COUNT(*) AS BIGINT) AS clear_flights,
                CAST(SUM(CAST(y_wx_any AS BIGINT)) AS BIGINT) AS wx_events
            FROM base
            GROUP BY period, marketing_carrier
        )
        SELECT * FROM annual
        UNION ALL
        SELECT * FROM pooled
        ORDER BY granularity, period_label, marketing_carrier
    """
    raw = con.execute(query).pl()
    con.close()
    rows = []
    for row in raw.iter_rows(named=True):
        ev = float(row["wx_events"])
        n = float(row["clear_flights"])
        lo, hi = wilson_ci(ev, n, 1000.0)
        rows.append(
            {
                **row,
                "carrier_name": CARRIER_NAMES.get(row["marketing_carrier"], row["marketing_carrier"]),
                "wx_rate_per_1k": 1000.0 * ev / max(1.0, n),
                "ci_low": lo,
                "ci_high": hi,
            }
        )
    return pl.DataFrame(rows)


@dataclass(frozen=True)
class PolicyBootInput:
    carrier: str
    pre: pl.DataFrame
    post: pl.DataFrame


def compute_policy_shift_cis(flights_path: Path, cfg: StudyConfig) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        SELECT
            flight_date,
            marketing_carrier AS carrier,
            CASE
                WHEN flight_date >= '2021-05-01' AND flight_date < '2022-09-02' THEN 'pre'
                WHEN flight_date >= '2022-09-02' THEN 'post'
                ELSE 'other'
            END AS period,
            CAST(SUM(CASE WHEN cancelled OR COALESCE(arr_delay, 0) >= 180 THEN 1 ELSE 0 END) AS BIGINT) AS n_3h,
            CAST(SUM(CASE WHEN (cancelled OR COALESCE(arr_delay, 0) >= 180) AND y_wx_any THEN 1 ELSE 0 END) AS BIGINT) AS wx_3h,
            CAST(SUM(CASE WHEN (cancelled OR COALESCE(arr_delay, 0) >= 180) AND y_carrier_any THEN 1 ELSE 0 END) AS BIGINT) AS car_3h,
            CAST(SUM(CASE WHEN NOT cancelled AND COALESCE(arr_delay, 0) >= 15 AND COALESCE(arr_delay, 0) < 180 THEN 1 ELSE 0 END) AS BIGINT) AS n_short,
            CAST(SUM(CASE WHEN NOT cancelled AND COALESCE(arr_delay, 0) >= 15 AND COALESCE(arr_delay, 0) < 180 AND y_wx_any THEN 1 ELSE 0 END) AS BIGINT) AS wx_short
        FROM read_parquet('{flights_path}')
        WHERE {ALL_FLYABLE_WARM_SQL}
          AND flight_date >= '2021-05-01'
        GROUP BY 1, 2, 3
        ORDER BY 1, 2
    """
    daily = con.execute(query).pl()
    con.close()
    rng = np.random.default_rng(cfg.seed + 991)
    reps = cfg.inference.bootstrap_reps
    rows = []
    for carrier in sorted(daily["carrier"].unique().to_list()):
        sub = daily.filter(pl.col("carrier") == carrier)
        inp = PolicyBootInput(
            carrier=carrier,
            pre=sub.filter(pl.col("period") == "pre"),
            post=sub.filter(pl.col("period") == "post"),
        )
        rows.append(bootstrap_carrier_policy_shift(inp, rng, reps))
    return pl.DataFrame(rows).sort("wx_shift_pp", descending=True)


def resample_block_totals(df: pl.DataFrame, rng: np.random.Generator, reps: int) -> dict[str, np.ndarray]:
    cols = ["n_3h", "wx_3h", "car_3h", "n_short", "wx_short"]
    mat = np.column_stack([df[c].to_numpy().astype(np.float64) for c in cols])
    n_days = mat.shape[0]
    block_len = 3
    n_blocks = max(1, math.ceil(n_days / block_len))
    starts = rng.integers(0, max(1, n_days - block_len + 1), size=(reps, n_blocks))
    out = np.zeros((reps, len(cols)), dtype=np.float64)
    for b in range(block_len):
        idx = np.minimum(n_days - 1, starts + b)
        out += mat[idx].sum(axis=1)
    return {col: out[:, i] for i, col in enumerate(cols)}


def bootstrap_carrier_policy_shift(inp: PolicyBootInput, rng: np.random.Generator, reps: int) -> dict:
    pre_n = float(inp.pre["n_3h"].sum())
    post_n = float(inp.post["n_3h"].sum())
    pre_wx_pct = 100.0 * float(inp.pre["wx_3h"].sum()) / max(1.0, pre_n)
    post_wx_pct = 100.0 * float(inp.post["wx_3h"].sum()) / max(1.0, post_n)
    pre_car_pct = 100.0 * float(inp.pre["car_3h"].sum()) / max(1.0, pre_n)
    post_car_pct = 100.0 * float(inp.post["car_3h"].sum()) / max(1.0, post_n)
    pre_s_pct = 100.0 * float(inp.pre["wx_short"].sum()) / max(1.0, float(inp.pre["n_short"].sum()))
    post_s_pct = 100.0 * float(inp.post["wx_short"].sum()) / max(1.0, float(inp.post["n_short"].sum()))
    b_pre = resample_block_totals(inp.pre, rng, reps)
    b_post = resample_block_totals(inp.post, rng, reps)
    wx_diff = (100.0 * b_post["wx_3h"] / np.maximum(1.0, b_post["n_3h"])) - (
        100.0 * b_pre["wx_3h"] / np.maximum(1.0, b_pre["n_3h"])
    )
    car_diff = (100.0 * b_post["car_3h"] / np.maximum(1.0, b_post["n_3h"])) - (
        100.0 * b_pre["car_3h"] / np.maximum(1.0, b_pre["n_3h"])
    )
    short_diff = (100.0 * b_post["wx_short"] / np.maximum(1.0, b_post["n_short"])) - (
        100.0 * b_pre["wx_short"] / np.maximum(1.0, b_pre["n_short"])
    )
    return {
        "carrier": inp.carrier,
        "carrier_name": CARRIER_NAMES.get(inp.carrier, inp.carrier),
        "pre_n_3h": int(pre_n),
        "post_n_3h": int(post_n),
        "pre_wx_pct_3h": pre_wx_pct,
        "post_wx_pct_3h": post_wx_pct,
        "wx_shift_pp": post_wx_pct - pre_wx_pct,
        "wx_shift_ci_low": float(np.quantile(wx_diff, 0.025)),
        "wx_shift_ci_high": float(np.quantile(wx_diff, 0.975)),
        "pre_car_pct_3h": pre_car_pct,
        "post_car_pct_3h": post_car_pct,
        "carrier_shift_pp": post_car_pct - pre_car_pct,
        "carrier_shift_ci_low": float(np.quantile(car_diff, 0.025)),
        "carrier_shift_ci_high": float(np.quantile(car_diff, 0.975)),
        "short_wx_shift_pp": post_s_pct - pre_s_pct,
        "short_wx_shift_ci_low": float(np.quantile(short_diff, 0.025)),
        "short_wx_shift_ci_high": float(np.quantile(short_diff, 0.975)),
    }


def compute_scale_lower_bounds(flights_path: Path, results_dir: Path) -> pl.DataFrame:
    con = duckdb.connect()
    pax_case = " ".join(f"WHEN '{k}' THEN {v}" for k, v in PAX_PER_CLASS.items())
    car_stats = con.execute(
        f"""
        SELECT
            marketing_carrier AS carrier,
            CAST(COUNT(*) AS BIGINT) AS total_flyable_top60_flights,
            AVG(CASE equipment_class {pax_case} ELSE 98.0 END) AS avg_pax_per_flight
        FROM read_parquet('{flights_path}')
        WHERE {ALL_FLYABLE_SQL}
        GROUP BY marketing_carrier
        """
    ).pl()
    con.close()
    cmh = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv")
    unas = pl.read_csv(results_dir / "alibi_pure_unas_cmh.csv")
    comp = pl.read_csv(results_dir / "alibi_competitor_flew_by_carrier.csv")
    fly_wx = cmh.filter(pl.col("spec") == "flyable_all_wx_any").join(car_stats, on="carrier")
    fly_unas = cmh.filter(pl.col("spec") == "flyable_all_wx_plus_unas").join(car_stats, on="carrier")
    pure_unas = unas.filter(pl.col("spec") == "flyable_all_unas_only").join(car_stats, on="carrier")
    gd_unas = unas.filter(pl.col("spec") == "flyable_all_unas_gatedel15").join(car_stats, on="carrier")
    comp_j = comp.join(car_stats, on="carrier")
    rows = []
    for scope, df, use_total in [
        ("matched_positive_excess_wx_only", fly_wx, False),
        ("top60_network_projected_wx_only", fly_wx, True),
        ("matched_positive_excess_wx_plus_unas", fly_unas, False),
        ("top60_network_projected_pure_unas", pure_unas, True),
        ("matched_positive_excess_unas_gatedel15", gd_unas, False),
        ("top60_network_projected_unas_gatedel15", gd_unas, True),
    ]:
        for row in df.filter(pl.col("excess_estimate") > 0).iter_rows(named=True):
            base_n = float(row["total_flyable_top60_flights"] if use_total else row["matched_flights"])
            pax = float(row["avg_pax_per_flight"])
            est = max(0.0, float(row["excess_estimate"]))
            lo = max(0.0, float(row["ci_low"]))
            hi = max(0.0, float(row["ci_high"]))
            rows.append(
                {
                    "scope": scope,
                    "carrier": row["carrier"],
                    "carrier_name": row["carrier_name"],
                    "base_flights": int(base_n),
                    "avg_pax_per_flight": pax,
                    "excess_flights": est * base_n / 1000.0,
                    "excess_flights_ci_low": lo * base_n / 1000.0,
                    "excess_flights_ci_high": hi * base_n / 1000.0,
                    "est_passengers": (est * base_n / 1000.0) * pax,
                    "est_passengers_ci_low": (lo * base_n / 1000.0) * pax,
                    "est_passengers_ci_high": (hi * base_n / 1000.0) * pax,
                }
            )
    for row in comp_j.iter_rows(named=True):
        ev = float(row["wx_while_all_rivals_clean"])
        pax = float(row["avg_pax_per_flight"])
        rows.append(
            {
                "scope": "matched_lone_wx_while_all_rivals_clean",
                "carrier": row["carrier"],
                "carrier_name": row["carrier_name"],
                "base_flights": int(row["matched_flyable_flights"]),
                "avg_pax_per_flight": pax,
                "excess_flights": ev,
                "excess_flights_ci_low": ev,
                "excess_flights_ci_high": ev,
                "est_passengers": ev * pax,
                "est_passengers_ci_low": ev * pax,
                "est_passengers_ci_high": ev * pax,
            }
        )
    detail = pl.DataFrame(rows)
    totals = detail.group_by("scope").agg(
        pl.lit("ALL").alias("carrier"),
        pl.lit("Total (Positive Carriers)").alias("carrier_name"),
        pl.col("base_flights").sum().alias("base_flights"),
        pl.col("avg_pax_per_flight").mean().alias("avg_pax_per_flight"),
        pl.col("excess_flights").sum().alias("excess_flights"),
        pl.col("excess_flights_ci_low").sum().alias("excess_flights_ci_low"),
        pl.col("excess_flights_ci_high").sum().alias("excess_flights_ci_high"),
        pl.col("est_passengers").sum().alias("est_passengers"),
        pl.col("est_passengers_ci_low").sum().alias("est_passengers_ci_low"),
        pl.col("est_passengers_ci_high").sum().alias("est_passengers_ci_high"),
    )
    yrs = 68.0 / 12.0
    combined = pl.concat([detail, totals], how="vertical").with_columns(
        (pl.col("excess_flights") / yrs).alias("annual_excess_flights"),
        (pl.col("est_passengers") / yrs).alias("annual_est_passengers"),
    )
    return combined.sort(["scope", "excess_flights"], descending=[False, True])


def run_bulletproofing_suite(cfg: StudyConfig) -> dict:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    res_dir = cfg.paths.results_dir
    rival_tier, rival_car = compute_rival_count_sensitivity(flights_path)
    unas_cmh = compute_pure_unmatched_nas_cmh(flights_path, cfg)
    unas_cmh.write_csv(res_dir / "alibi_pure_unas_cmh.csv")
    nas_mech = compute_nas_mechanism_summary(flights_path)
    sky_ci = compute_skywest_lax_cis(flights_path)
    pol_ci = compute_policy_shift_cis(flights_path, cfg)
    scale_df = compute_scale_lower_bounds(flights_path, res_dir)
    rival_tier.write_csv(res_dir / "alibi_rival_count_sensitivity.csv")
    rival_car.write_csv(res_dir / "alibi_rival_count_by_carrier.csv")
    nas_mech.write_csv(res_dir / "alibi_nas_mechanism_decomp.csv")
    sky_ci.write_csv(res_dir / "skywest_lax_ci.csv")
    pol_ci.write_csv(res_dir / "alibi_policy_shift_ci.csv")
    scale_df.write_csv(res_dir / "alibi_scale_lower_bound.csv")
    return {
        "rival_count_rows": rival_tier.height,
        "unas_only_rows": unas_cmh.height,
        "nas_mech_rows": nas_mech.height,
        "skywest_ci_rows": sky_ci.height,
        "policy_shift_ci_rows": pol_ci.height,
        "scale_rows": scale_df.height,
    }
