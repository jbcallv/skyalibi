from dataclasses import dataclass
from pathlib import Path
import duckdb
import numpy as np
import polars as pl

from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import BootstrapSpec, normal_two_sided_pvalue
from skyalibi.matching import MatchSpec, estimate_matched_spec


@dataclass(frozen=True)
class DidEstimate:
    contrast_name: str
    outcome: str
    estimate_scaled: float
    se_scaled: float
    ci_low: float
    ci_high: float
    p_value: float
    n_obs: int


def run_quarterly_event_study(flights_path: Path, shock_date: str) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        WITH base AS (
            SELECT
                flight_date,
                CAST(year AS VARCHAR) || '-Q' || CAST(((month - 1) // 3) + 1 AS VARCHAR) AS quarter,
                month,
                origin,
                dest,
                equipment_class,
                marketing_carrier,
                (flight_date >= '{shock_date}') AS is_post,
                (local_dep_hour >= 18.0) AS is_overnight_risk,
                (marketing_carrier != 'F9') AS committed_hotel,
                CAST(y_wx_any AS DOUBLE) AS y_wx_any,
                CAST(y_wx_cancel AS DOUBLE) AS y_wx_cancel,
                CAST(y_carrier_any AS DOUBLE) AS y_carrier_any,
                CAST(y_wx_plus_unas AS DOUBLE) AS y_wx_plus_unas,
                is_disrupted
            FROM read_parquet('{flights_path}')
            WHERE {STRICT_CLEAR_SQL}
              AND flight_date >= '2021-07-01'
        )
        SELECT
            quarter,
            COUNT(*) AS flights,
            SUM(CAST(is_disrupted AS BIGINT)) AS disrupted_flights,
            1000.0 * AVG(y_wx_any) AS wx_rate_per_1k,
            1000.0 * AVG(y_wx_cancel) AS wx_cancel_per_1k,
            1000.0 * AVG(y_carrier_any) AS carrier_rate_per_1k,
            1000.0 * AVG(y_wx_plus_unas) AS wx_unas_per_1k,
            100.0 * SUM(CASE WHEN is_disrupted THEN y_wx_any ELSE 0.0 END)
                / GREATEST(1, SUM(CAST(is_disrupted AS BIGINT))) AS wx_share_of_disrupted_pct
        FROM base
        GROUP BY quarter
        ORDER BY quarter
    """
    quarterly = con.execute(query).pl()
    con.close()
    return quarterly


def compute_overnight_did_table(flights_path: Path, cfg: StudyConfig) -> pl.DataFrame:
    shock = cfg.window.policy_shock_date
    con = duckdb.connect()
    query = f"""
        SELECT
            flight_date,
            (flight_date >= '{shock}') AS is_post,
            (local_dep_hour >= 18.0) AS is_evening,
            (marketing_carrier != 'F9') AS hotel_carrier,
            COUNT(*) AS n_all,
            SUM(CAST(is_disrupted AS BIGINT)) AS n_disr,
            SUM(CAST(y_wx_any AS DOUBLE)) AS sum_wx,
            SUM(CAST(y_wx_cancel AS DOUBLE)) AS sum_wx_can,
            SUM(CAST(y_carrier_any AS DOUBLE)) AS sum_car,
            SUM(CASE WHEN is_disrupted THEN CAST(y_wx_any AS DOUBLE) ELSE 0.0 END) AS sum_wx_disr
        FROM read_parquet('{flights_path}')
        WHERE {STRICT_CLEAR_SQL}
          AND flight_date >= '2021-05-01'
          AND (local_dep_hour >= 18.0 OR local_dep_hour < 15.0)
        GROUP BY flight_date, is_post, is_evening, hotel_carrier
    """
    daily = con.execute(query).pl()
    con.close()
    dates = sorted(daily["flight_date"].unique().to_list())
    rng = np.random.default_rng(cfg.seed + 101)
    n_days = len(dates)
    date_map = {d: i for i, d in enumerate(dates)}
    reps = cfg.inference.bootstrap_reps
    block = 3
    n_blocks = int(np.ceil(n_days / block))
    starts = rng.integers(0, n_days, size=(reps, n_blocks))
    offsets = np.arange(block)
    weights = np.zeros((reps, n_days), dtype=np.float64)
    for r in range(reps):
        idx = (starts[r][:, None] + offsets[None, :]).ravel()[:n_days] % n_days
        weights[r] = np.bincount(idx, minlength=n_days)

    def eval_did(outcome_col: str, denom_col: str, scale: float) -> list[DidEstimate]:
        num_g = np.zeros((n_days, 8), dtype=np.float64)
        den_g = np.zeros((n_days, 8), dtype=np.float64)
        for row in daily.iter_rows(named=True):
            di = date_map[row["flight_date"]]
            code = (int(row["is_post"]) << 2) | (int(row["is_evening"]) << 1) | int(row["hotel_carrier"])
            num_g[di, code] += float(row[outcome_col])
            den_g[di, code] += float(row[denom_col])
        tot_n = num_g.sum(axis=0)
        tot_d = den_g.sum(axis=0)
        boot_n = np.einsum("rd,dg->rg", weights, num_g)
        boot_d = np.einsum("rd,dg->rg", weights, den_g)

        def group_rate(codes: list[int]) -> tuple[float, np.ndarray]:
            pt = float(tot_n[codes].sum() / max(1.0, tot_d[codes].sum()))
            bn = boot_n[:, codes].sum(axis=1)
            bd = np.maximum(1.0, boot_d[:, codes].sum(axis=1))
            return pt, bn / bd

        post_ev, b_post_ev = group_rate([6, 7])
        pre_ev, b_pre_ev = group_rate([2, 3])
        post_day, b_post_day = group_rate([4, 5])
        pre_day, b_pre_day = group_rate([0, 1])
        did_ev_pt = scale * ((post_ev - pre_ev) - (post_day - pre_day))
        did_ev_boot = scale * ((b_post_ev - b_pre_ev) - (b_post_day - b_pre_day))
        se_ev = float(np.std(did_ev_boot, ddof=1))

        h_post_ev, bh_pe = group_rate([7])
        h_pre_ev, bh_re = group_rate([3])
        h_post_day, bh_pd = group_rate([5])
        h_pre_day, bh_rd = group_rate([1])
        f_post_ev, bf_pe = group_rate([6])
        f_pre_ev, bf_re = group_rate([2])
        f_post_day, bf_pd = group_rate([4])
        f_pre_day, bf_rd = group_rate([0])
        ddd_pt = scale * (((h_post_ev - h_pre_ev) - (h_post_day - h_pre_day)) - ((f_post_ev - f_pre_ev) - (f_post_day - f_pre_day)))
        ddd_boot = scale * (((bh_pe - bh_re) - (bh_pd - bh_rd)) - ((bf_pe - bf_re) - (bf_pd - bf_rd)))
        se_ddd = float(np.std(ddd_boot, ddof=1))

        return [
            DidEstimate(
                "did_evening_vs_daytime_post_sep2022",
                outcome_col,
                did_ev_pt,
                se_ev,
                float(np.percentile(did_ev_boot, 2.5)),
                float(np.percentile(did_ev_boot, 97.5)),
                normal_two_sided_pvalue(did_ev_pt, se_ev),
                int(tot_d.sum()),
            ),
            DidEstimate(
                "triple_diff_hotel_carriers_vs_F9_evening",
                outcome_col,
                ddd_pt,
                se_ddd,
                float(np.percentile(ddd_boot, 2.5)),
                float(np.percentile(ddd_boot, 97.5)),
                normal_two_sided_pvalue(ddd_pt, se_ddd),
                int(tot_d.sum()),
            ),
        ]

    estimates: list[DidEstimate] = []
    estimates.extend(eval_did("sum_wx", "n_all", 1000.0))
    estimates.extend(eval_did("sum_wx_can", "n_all", 1000.0))
    estimates.extend(eval_did("sum_car", "n_all", 1000.0))
    estimates.extend(eval_did("sum_wx_disr", "n_disr", 100.0))
    return pl.DataFrame([e.__dict__ for e in estimates])


def run_policy_and_congestion_analysis(cfg: StudyConfig) -> dict[str, Path]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    shock = cfg.window.policy_shock_date
    boot = BootstrapSpec(reps=cfg.inference.bootstrap_reps, seed=cfg.seed + 202, block_days=3)
    quarterly = run_quarterly_event_study(flights_path, shock)
    did_df = compute_overnight_did_table(flights_path, cfg)
    strict = STRICT_CLEAR_SQL
    regime_specs = [
        MatchSpec("pre_dashboard_2021_2022", "y_wx_any", f"{strict} AND flight_date >= '2021-05-01' AND flight_date < '{shock}'", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("post_dashboard_2022_2025", "y_wx_any", f"{strict} AND flight_date >= '{shock}'", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("pre_dashboard_wx_share", "y_wx_any", f"{strict} AND is_disrupted AND flight_date >= '2021-05-01' AND flight_date < '{shock}'", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("post_dashboard_wx_share", "y_wx_any", f"{strict} AND is_disrupted AND flight_date >= '{shock}'", "dep_block_2h", 100.0, "cmh"),
        MatchSpec("peak_summer_holiday", "y_wx_any", f"{strict} AND month IN (6, 7, 8, 11, 12)", "dep_block_2h", 1000.0, "cmh"),
        MatchSpec("offpeak_months", "y_wx_any", f"{strict} AND month IN (1, 2, 3, 4, 5, 9, 10)", "dep_block_2h", 1000.0, "cmh"),
    ]
    regime_frames = [estimate_matched_spec(flights_path, spec, boot) for spec in regime_specs]
    regime_df = pl.concat([f for f in regime_frames if not f.is_empty()], how="vertical")
    q_path = cfg.paths.results_dir / "policy_quarterly_event_study.csv"
    d_path = cfg.paths.results_dir / "policy_did_estimates.csv"
    r_path = cfg.paths.results_dir / "policy_regime_carrier_cmh.csv"
    quarterly.write_csv(q_path)
    did_df.write_csv(d_path)
    regime_df.write_csv(r_path)
    return {"quarterly": q_path, "did": d_path, "regime": r_path}
