from dataclasses import dataclass
from pathlib import Path
import duckdb
import numpy as np
import polars as pl
from scipy.optimize import minimize

from skyalibi.airports import CARRIER_NAMES
from skyalibi.baselines import STRICT_CLEAR_SQL
from skyalibi.config import StudyConfig
from skyalibi.inference import benjamini_hochberg_fdr, normal_two_sided_pvalue


@dataclass(frozen=True)
class HdfeSpec:
    name: str
    outcome_sql: str
    where_sql: str
    time_col: str = "dep_block_2h"
    scale: float = 1000.0


@dataclass(frozen=True)
class DemeanedPanel:
    carriers: list[str]
    x_tilde: np.ndarray
    y_tilde: np.ndarray
    dates: np.ndarray
    orig_dates: np.ndarray
    dest_dates: np.ndarray
    od_dates: np.ndarray
    carrier_shares: np.ndarray
    n_obs: int
    n_cells: int


def load_multi_carrier_panel(flights_path: Path, spec: HdfeSpec) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        WITH base AS (
            SELECT
                flight_date,
                origin,
                dest,
                {spec.time_col} AS time_blk,
                equipment_class,
                marketing_carrier AS carrier,
                CAST({spec.outcome_sql} AS DOUBLE) AS y_val,
                COALESCE(origin_min_vsby, 10.0) AS origin_min_vsby,
                COALESCE(origin_max_wind, 0.0) AS origin_max_wind,
                COALESCE(origin_min_tmpf, 65.0) AS origin_min_tmpf,
                COALESCE(dest_min_vsby, 10.0) AS dest_min_vsby,
                COALESCE(dest_max_wind, 0.0) AS dest_max_wind,
                COALESCE(crs_elapsed_min, 120.0) AS crs_elapsed_min,
                COALESCE(prev_leg_arr_delay, 0.0) AS prev_leg_arr_delay
            FROM read_parquet('{flights_path}')
            WHERE {spec.where_sql}
        ),
        cells AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class
            FROM base
            GROUP BY flight_date, origin, dest, time_blk, equipment_class
            HAVING COUNT(DISTINCT carrier) >= 2
        )
        SELECT
            b.*,
            DENSE_RANK() OVER (
                ORDER BY b.flight_date, b.origin, b.dest, b.time_blk, b.equipment_class
            ) - 1 AS cell_id,
            DENSE_RANK() OVER (ORDER BY b.flight_date) - 1 AS date_cluster_id,
            DENSE_RANK() OVER (ORDER BY b.origin, b.flight_date) - 1 AS orig_date_cluster_id,
            DENSE_RANK() OVER (ORDER BY b.dest, b.flight_date) - 1 AS dest_date_cluster_id,
            DENSE_RANK() OVER (ORDER BY b.origin, b.dest, b.flight_date) - 1 AS od_date_cluster_id
        FROM base b
        JOIN cells c
          ON b.flight_date = c.flight_date
         AND b.origin = c.origin
         AND b.dest = c.dest
         AND b.time_blk = c.time_blk
         AND b.equipment_class = c.equipment_class
    """
    panel = con.execute(query).pl()
    con.close()
    return panel


def build_demeaned_panel(panel: pl.DataFrame) -> DemeanedPanel:
    carriers = sorted(panel["carrier"].unique().to_list())
    k = len(carriers)
    car_map = {c: i for i, c in enumerate(carriers)}
    n_obs = panel.height
    cell_ids = panel["cell_id"].to_numpy().astype(np.int64)
    n_cells = int(cell_ids.max()) + 1
    car_codes = np.array([car_map[c] for c in panel["carrier"].to_list()], dtype=np.int64)
    counts = np.bincount(car_codes, minlength=k).astype(np.float64)
    shares = counts / counts.sum()
    cov_cols = [
        "origin_min_vsby",
        "origin_max_wind",
        "origin_min_tmpf",
        "dest_min_vsby",
        "dest_max_wind",
        "crs_elapsed_min",
        "prev_leg_arr_delay",
    ]
    num_cov = len(cov_cols)
    x_raw = np.zeros((n_obs, (k - 1) + num_cov), dtype=np.float64)
    for idx in range(k - 1):
        x_raw[car_codes == idx, idx] = 1.0
    for c_i, col_name in enumerate(cov_cols):
        x_raw[:, (k - 1) + c_i] = panel[col_name].to_numpy().astype(np.float64)
    y_raw = panel["y_val"].to_numpy().astype(np.float64)
    cell_n = np.bincount(cell_ids, minlength=n_cells).astype(np.float64)
    y_mean = np.bincount(cell_ids, weights=y_raw, minlength=n_cells) / cell_n
    y_tilde = y_raw - y_mean[cell_ids]
    x_tilde = np.empty_like(x_raw)
    for col in range(x_raw.shape[1]):
        col_mean = np.bincount(cell_ids, weights=x_raw[:, col], minlength=n_cells) / cell_n
        x_tilde[:, col] = x_raw[:, col] - col_mean[cell_ids]
    dates = panel["date_cluster_id"].to_numpy().astype(np.int64)
    orig_dates = panel["orig_date_cluster_id"].to_numpy().astype(np.int64)
    dest_dates = panel["dest_date_cluster_id"].to_numpy().astype(np.int64)
    od_dates = panel["od_date_cluster_id"].to_numpy().astype(np.int64)
    return DemeanedPanel(
        carriers=carriers,
        x_tilde=x_tilde,
        y_tilde=y_tilde,
        dates=dates,
        orig_dates=orig_dates,
        dest_dates=dest_dates,
        od_dates=od_dates,
        carrier_shares=shares,
        n_obs=n_obs,
        n_cells=n_cells,
    )


def cluster_meat(scores: np.ndarray, cluster_ids: np.ndarray) -> np.ndarray:
    n_clusters = int(cluster_ids.max()) + 1
    p = scores.shape[1]
    grouped = np.zeros((n_clusters, p), dtype=np.float64)
    np.add.at(grouped, cluster_ids, scores)
    scale = n_clusters / max(1, n_clusters - 1)
    return scale * (grouped.T @ grouped)


def transform_to_centered_carrier_effects(
    theta_car: np.ndarray,
    cov_car: np.ndarray,
    shares: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    k = len(shares)
    aug = np.zeros((k, k - 1), dtype=np.float64)
    aug[: k - 1, :] = np.eye(k - 1)
    proj = np.eye(k) - np.outer(np.ones(k), shares)
    mat = proj @ aug
    beta_centered = mat @ theta_car
    cov_centered = mat @ cov_car @ mat.T
    return beta_centered, cov_centered


def fit_hdfe_spec(flights_path: Path, spec: HdfeSpec) -> pl.DataFrame:
    panel = load_multi_carrier_panel(flights_path, spec)
    if panel.is_empty():
        return pl.DataFrame()
    dp = build_demeaned_panel(panel)
    xtx = dp.x_tilde.T @ dp.x_tilde
    xty = dp.x_tilde.T @ dp.y_tilde
    xtx_inv = np.linalg.pinv(xtx)
    theta = xtx_inv @ xty
    resid = dp.y_tilde - dp.x_tilde @ theta
    scores = dp.x_tilde * resid[:, None]
    meat_date = cluster_meat(scores, dp.dates)
    meat_2way = (
        cluster_meat(scores, dp.orig_dates)
        + cluster_meat(scores, dp.dest_dates)
        - cluster_meat(scores, dp.od_dates)
    )
    v_date = xtx_inv @ meat_date @ xtx_inv
    v_2way = xtx_inv @ meat_2way @ xtx_inv
    k_minus_1 = len(dp.carriers) - 1
    beta_c, cov_date_c = transform_to_centered_carrier_effects(
        theta[:k_minus_1], v_date[:k_minus_1, :k_minus_1], dp.carrier_shares
    )
    _, cov_2way_c = transform_to_centered_carrier_effects(
        theta[:k_minus_1], v_2way[:k_minus_1, :k_minus_1], dp.carrier_shares
    )
    se_date = np.sqrt(np.maximum(0.0, np.diag(cov_date_c)))
    se_2way = np.sqrt(np.maximum(0.0, np.diag(cov_2way_c)))
    se_cons = np.maximum(se_date, se_2way)
    pvals = [normal_two_sided_pvalue(float(b), float(s)) for b, s in zip(beta_c, se_cons)]
    fdrs = benjamini_hochberg_fdr(pvals)
    rows: list[dict] = []
    for idx, carrier in enumerate(dp.carriers):
        est = spec.scale * float(beta_c[idx])
        se = spec.scale * float(se_cons[idx])
        rows.append(
            {
                "spec": spec.name,
                "carrier": carrier,
                "carrier_name": CARRIER_NAMES.get(carrier, carrier),
                "n_obs": dp.n_obs,
                "n_cells": dp.n_cells,
                "carrier_share": float(dp.carrier_shares[idx]),
                "hdfe_excess": est,
                "se_conservative": se,
                "se_date_cluster": spec.scale * float(se_date[idx]),
                "se_twoway_cluster": spec.scale * float(se_2way[idx]),
                "ci_low": est - 1.96 * se,
                "ci_high": est + 1.96 * se,
                "p_value": pvals[idx],
                "fdr_q_value": fdrs[idx],
            }
        )
    return pl.DataFrame(rows).sort("hdfe_excess", descending=True)


def fit_ppml_fe_check(flights_path: Path, spec: HdfeSpec) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        WITH base AS (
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
        agg AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                carrier,
                COUNT(*) AS n_c,
                SUM(y_val) AS y_c
            FROM base
            GROUP BY flight_date, origin, dest, time_blk, equipment_class, carrier
        ),
        active AS (
            SELECT
                flight_date,
                origin,
                dest,
                time_blk,
                equipment_class,
                SUM(y_c) AS y_tot
            FROM agg
            GROUP BY flight_date, origin, dest, time_blk, equipment_class
            HAVING COUNT(*) >= 2 AND SUM(y_c) > 0
        )
        SELECT
            DENSE_RANK() OVER (
                ORDER BY a.flight_date, a.origin, a.dest, a.time_blk, a.equipment_class
            ) - 1 AS cell_id,
            a.carrier,
            a.n_c,
            a.y_c,
            act.y_tot
        FROM agg a
        JOIN active act
          ON a.flight_date = act.flight_date
         AND a.origin = act.origin
         AND a.dest = act.dest
         AND a.time_blk = act.time_blk
         AND a.equipment_class = act.equipment_class
    """
    df = con.execute(query).pl()
    con.close()
    if df.is_empty():
        return pl.DataFrame()
    carriers = sorted(df["carrier"].unique().to_list())
    k = len(carriers)
    car_map = {c: i for i, c in enumerate(carriers)}
    c_idx = np.array([car_map[c] for c in df["carrier"].to_list()], dtype=np.int64)
    cell_ids = df["cell_id"].to_numpy().astype(np.int64)
    n_cells = int(cell_ids.max()) + 1
    n_c = df["n_c"].to_numpy().astype(np.float64)
    y_c = df["y_c"].to_numpy().astype(np.float64)
    cell_y_tot = np.bincount(cell_ids, weights=y_c, minlength=n_cells)

    def neg_log_lik_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        beta = np.append(params, 0.0)
        lin = np.clip(beta[c_idx], -15.0, 15.0)
        weights = n_c * np.exp(lin)
        denom = np.bincount(cell_ids, weights=weights, minlength=n_cells)
        nll = float(-(np.sum(y_c * lin) - np.sum(cell_y_tot * np.log(np.maximum(denom, 1e-12)))))
        prob_term = (cell_y_tot[cell_ids] * weights) / np.maximum(denom[cell_ids], 1e-12)
        grad_full = np.bincount(c_idx, weights=(prob_term - y_c), minlength=k)
        return nll, grad_full[: k - 1]

    res = minimize(neg_log_lik_and_grad, np.zeros(k - 1), jac=True, method="BFGS")
    beta_raw = np.append(res.x, 0.0)
    beta_centered = beta_raw - float(np.mean(beta_raw))
    rows = [
        {
            "spec": f"{spec.name}_ppml",
            "carrier": carrier,
            "carrier_name": CARRIER_NAMES.get(carrier, carrier),
            "ppml_log_rr": float(beta_centered[i]),
            "ppml_rate_ratio": float(np.exp(beta_centered[i])),
            "active_cells": n_cells,
            "converged": bool(res.success),
        }
        for i, carrier in enumerate(carriers)
    ]
    return pl.DataFrame(rows).sort("ppml_rate_ratio", descending=True)


def run_all_hdfe(cfg: StudyConfig) -> dict[str, Path]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    strict = STRICT_CLEAR_SQL
    specs = [
        HdfeSpec("hdfe_core_wx_any", "y_wx_any", strict, "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_first_wave_wx_any", "y_wx_any", f"{strict} AND is_first_wave", "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_disrupted_wx_share", "y_wx_any", f"{strict} AND is_disrupted", "dep_block_2h", 100.0),
        HdfeSpec("hdfe_core_wx_plus_unas", "y_wx_plus_unas", strict, "dep_block_2h", 1000.0),
        HdfeSpec("hdfe_core_wx_cancel", "y_wx_cancel", strict, "dep_block_2h", 1000.0),
    ]
    hdfe_frames = [fit_hdfe_spec(flights_path, s) for s in specs]
    hdfe_df = pl.concat([f for f in hdfe_frames if not f.is_empty()], how="vertical")
    hdfe_path = cfg.paths.results_dir / "hdfe_carrier_estimates.csv"
    hdfe_df.write_csv(hdfe_path)
    ppml_frames = [fit_ppml_fe_check(flights_path, s) for s in specs[:3]]
    ppml_df = pl.concat([f for f in ppml_frames if not f.is_empty()], how="vertical")
    ppml_path = cfg.paths.results_dir / "ppml_fe_crosscheck.csv"
    ppml_df.write_csv(ppml_path)
    return {"hdfe": hdfe_path, "ppml": ppml_path}
