from dataclasses import dataclass
from pathlib import Path
import duckdb
import numpy as np
import polars as pl
import shapely
from shapely.geometry import LineString
from shapely.strtree import STRtree

from skyalibi.config import StudyConfig


@dataclass(frozen=True)
class CorridorIndex:
    route_keys: list[tuple[str, str]]
    route_tree: STRtree


def build_route_corridor_index(coords_df: pl.DataFrame, buffer_nm: float) -> CorridorIndex:
    coord_map = {
        row["airport"]: (float(row["lon"]), float(row["lat"]))
        for row in coords_df.iter_rows(named=True)
    }
    buffer_deg = buffer_nm / 60.0
    airports = sorted(coord_map.keys())
    route_keys: list[tuple[str, str]] = []
    route_geoms: list[LineString] = []
    for i, origin in enumerate(airports):
        for dest in airports[i + 1 :]:
            line = LineString([coord_map[origin], coord_map[dest]]).buffer(buffer_deg, quad_segs=4)
            route_keys.append((origin, dest))
            route_geoms.append(line)
    return CorridorIndex(route_keys=route_keys, route_tree=STRtree(route_geoms))


def compute_route_hour_sigmet_hits(cfg: StudyConfig, buffer_nm: float, out_name: str) -> Path:
    output_path = cfg.paths.processed_dir / out_name
    if output_path.exists():
        return output_path
    coords = pl.read_parquet(cfg.paths.processed_dir / "airport_coords.parquet")
    sigmets = pl.read_parquet(cfg.paths.processed_dir / "awc_sigmets.parquet")
    corridor_index = build_route_corridor_index(coords, buffer_nm)
    sig_geoms = shapely.from_wkb(sigmets["wkb"].to_list())
    sig_starts = ((sigmets["start_utc_sec"].to_numpy() - 1800) // 3600).astype(np.int64)
    sig_ends = ((sigmets["end_utc_sec"].to_numpy() + 1800) // 3600).astype(np.int64)
    pairs = corridor_index.route_tree.query(sig_geoms, predicate="intersects")
    sig_idx = pairs[0]
    route_idx = pairs[1]
    origins = [corridor_index.route_keys[int(i)][0] for i in route_idx]
    dests = [corridor_index.route_keys[int(i)][1] for i in route_idx]
    raw_hits = pl.DataFrame(
        {
            "a": origins,
            "b": dests,
            "start_hr": sig_starts[sig_idx],
            "end_hr": np.minimum(sig_ends[sig_idx], sig_starts[sig_idx] + 12),
        }
    )
    con = duckdb.connect()
    con.register("raw_hits", raw_hits)
    query = f"""
        COPY (
            WITH expanded AS (
                SELECT a, b, UNNEST(generate_series(start_hr, end_hr)) AS hour_bucket
                FROM raw_hits
            )
            SELECT DISTINCT a AS origin, b AS dest, hour_bucket FROM expanded
            UNION
            SELECT DISTINCT b AS origin, a AS dest, hour_bucket FROM expanded
        ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    con.execute(query)
    con.close()
    return output_path


def expand_hourly_faa_tmi(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "faa_tmi_hourly.parquet"
    if output_path.exists():
        return output_path
    gdp = pl.read_parquet(cfg.paths.processed_dir / "faa_gs_gdp.parquet")
    pre_sec = cfg.thresholds.faa_pre_buffer_minutes * 60
    post_sec = cfg.thresholds.faa_post_buffer_minutes * 60
    rows: dict[tuple[str, int], tuple[bool, bool]] = {}
    for rec in gdp.iter_rows(named=True):
        airport = rec["airport"]
        is_wx = bool(rec["is_wx_tmi"])
        is_gs = rec["program_type"] == "GS"
        start_hr = int((rec["start_utc_sec"] - pre_sec) // 3600)
        end_hr = int((rec["end_utc_sec"] + post_sec) // 3600)
        for hr in range(start_hr, end_hr + 1):
            prev_wx, prev_gs = rows.get((airport, hr), (False, False))
            rows[(airport, hr)] = (prev_wx or is_wx, prev_gs or (is_wx and is_gs))
    out_rows = [(a, h, wx, gs) for (a, h), (wx, gs) in rows.items()]
    schema = {
        "airport": pl.String,
        "hour_bucket": pl.Int64,
        "has_wx_tmi": pl.Boolean,
        "has_wx_gs": pl.Boolean,
    }
    pl.DataFrame(out_rows, schema=schema, orient="row").write_parquet(output_path, compression="zstd")
    return output_path


def build_airport_window_weather(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "asos_window_flags.parquet"
    if output_path.exists():
        return output_path
    asos_path = cfg.paths.processed_dir / "asos_hourly_flags.parquet"
    buf_h = cfg.thresholds.forecast_buffer_hours
    con = duckdb.connect()
    query = f"""
    COPY (
        WITH base AS (
            SELECT
                airport,
                hour_bucket,
                hour_vfr_clear,
                hour_freezing_risk,
                hour_severe_wx,
                min_vsby_sm,
                max_wind_kt,
                min_tmpf
            FROM read_parquet('{asos_path}')
        ),
        win_pm1 AS (
            SELECT
                b.airport,
                b.hour_bucket,
                COUNT(w.hour_bucket) AS pm1_hours_present,
                BOOL_AND(w.hour_vfr_clear) AS pm1_all_vfr,
                BOOL_OR(w.hour_freezing_risk) AS pm1_any_freezing,
                BOOL_OR(w.hour_severe_wx) AS pm1_any_severe,
                MIN(w.min_vsby_sm) AS pm1_min_vsby,
                MAX(w.max_wind_kt) AS pm1_max_wind,
                MIN(w.min_tmpf) AS pm1_min_tmpf
            FROM base b
            LEFT JOIN base w
              ON w.airport = b.airport
             AND w.hour_bucket BETWEEN b.hour_bucket - 1 AND b.hour_bucket + 1
            GROUP BY b.airport, b.hour_bucket
        ),
        win_forecast AS (
            SELECT
                b.airport,
                b.hour_bucket,
                BOOL_OR(w.hour_severe_wx) AS forecast_any_severe
            FROM base b
            LEFT JOIN base w
              ON w.airport = b.airport
             AND w.hour_bucket BETWEEN b.hour_bucket - {buf_h} AND b.hour_bucket + {buf_h}
            GROUP BY b.airport, b.hour_bucket
        )
        SELECT
            p.airport,
            p.hour_bucket,
            (p.pm1_hours_present >= 2 AND p.pm1_all_vfr) AS clear_vfr_pm1,
            p.pm1_any_freezing AS freezing_risk_pm1,
            p.pm1_any_severe AS severe_wx_pm1,
            COALESCE(f.forecast_any_severe, TRUE) AS forecast_severe_window,
            p.pm1_min_vsby AS min_vsby_sm,
            p.pm1_max_wind AS max_wind_kt,
            p.pm1_min_tmpf AS min_tmpf
        FROM win_pm1 p
        JOIN win_forecast f
          ON p.airport = f.airport AND p.hour_bucket = f.hour_bucket
    ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    con.execute(query)
    con.close()
    return output_path


def build_enriched_flights_dataset(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    if output_path.exists():
        return output_path
    sigmet_50 = compute_route_hour_sigmet_hits(cfg, cfg.thresholds.sigmet_buffer_nm, "sigmet_hits_50nm.parquet")
    sigmet_100 = compute_route_hour_sigmet_hits(cfg, cfg.thresholds.sigmet_wide_buffer_nm, "sigmet_hits_100nm.parquet")
    tmi_path = expand_hourly_faa_tmi(cfg)
    wx_win_path = build_airport_window_weather(cfg)
    flights_path = cfg.paths.processed_dir / "flights_top60_linked.parquet"
    acft_path = cfg.paths.processed_dir / "faa_aircraft_lookup.parquet"
    delay_thr = cfg.thresholds.delay_threshold_min
    prior_thr = cfg.thresholds.prior_leg_max_delay_min
    block_sec = cfg.thresholds.cell_time_block_hours * 3600
    con = duckdb.connect()
    query = f"""
    COPY (
        WITH base AS (
            SELECT
                f.*,
                CAST(f.crs_dep_utc_sec // 3600 AS BIGINT) AS dep_hour_bucket,
                CAST(f.crs_arr_utc_sec // 3600 AS BIGINT) AS arr_hour_bucket,
                CAST(f.crs_dep_utc_sec // {block_sec} AS BIGINT) AS dep_block_2h,
                CAST(f.crs_dep_utc_sec // 3600 AS BIGINT) AS dep_block_1h,
                CAST(f.crs_dep_utc_sec // 10800 AS BIGINT) AS dep_block_3h,
                CASE
                    WHEN a.equipment_class IS NOT NULL AND a.equipment_class != 'unknown' THEN a.equipment_class
                    WHEN f.is_regional_partner THEN 'regional_jet'
                    ELSE 'mainline_narrowbody'
                END AS equipment_class
            FROM read_parquet('{flights_path}') f
            LEFT JOIN read_parquet('{acft_path}') a
              ON f.tail_number = a.tail_number
        ),
        distinct_od_windows AS (
            SELECT DISTINCT origin, dest, dep_hour_bucket, arr_hour_bucket
            FROM base
        ),
        od_hours AS (
            SELECT
                origin,
                dest,
                dep_hour_bucket,
                arr_hour_bucket,
                UNNEST(generate_series(dep_hour_bucket, LEAST(arr_hour_bucket, dep_hour_bucket + 14))) AS hr
            FROM distinct_od_windows
        ),
        sig50_matched AS (
            SELECT DISTINCT h.origin, h.dest, h.dep_hour_bucket, h.arr_hour_bucket
            FROM od_hours h
            INNER JOIN read_parquet('{sigmet_50}') s
              ON h.origin = s.origin AND h.dest = s.dest AND h.hr = s.hour_bucket
        ),
        sig100_matched AS (
            SELECT DISTINCT h.origin, h.dest, h.dep_hour_bucket, h.arr_hour_bucket
            FROM od_hours h
            INNER JOIN read_parquet('{sigmet_100}') s
              ON h.origin = s.origin AND h.dest = s.dest AND h.hr = s.hour_bucket
        )
        SELECT
            b.flight_date,
            b.year,
            b.month,
            b.marketing_carrier,
            b.operating_carrier,
            b.is_regional_partner,
            b.equipment_class,
            b.tail_missing,
            b.origin,
            b.dest,
            b.crs_dep_utc_sec,
            b.local_dep_hour,
            b.dep_block_1h,
            b.dep_block_2h,
            b.dep_block_3h,
            b.crs_elapsed_min,
            b.dep_delay,
            b.arr_delay,
            b.cancelled,
            b.cancellation_code,
            b.carrier_delay,
            b.weather_delay,
            b.nas_delay,
            b.security_delay,
            b.late_aircraft_delay,
            b.prev_leg_arr_delay,
            b.prev_leg_weather_delay,
            b.is_first_wave,
            COALESCE(wo.clear_vfr_pm1, FALSE) AS clear_origin_vfr,
            COALESCE(wd.clear_vfr_pm1, FALSE) AS clear_dest_vfr,
            COALESCE(wo.freezing_risk_pm1, TRUE) AS origin_freezing_risk,
            COALESCE(wo.severe_wx_pm1, FALSE) AS origin_severe_wx,
            COALESCE(wd.severe_wx_pm1, FALSE) AS dest_severe_wx,
            COALESCE(wo.forecast_severe_window, TRUE) AS origin_forecast_severe,
            COALESCE(wd.forecast_severe_window, TRUE) AS dest_forecast_severe,
            wo.min_vsby_sm AS origin_min_vsby,
            wo.max_wind_kt AS origin_max_wind,
            wo.min_tmpf AS origin_min_tmpf,
            wd.min_vsby_sm AS dest_min_vsby,
            wd.max_wind_kt AS dest_max_wind,
            (s50.origin IS NOT NULL) AS sigmet_50nm_hit,
            (s100.origin IS NOT NULL) AS sigmet_100nm_hit,
            (to_tmi.airport IS NOT NULL OR td_tmi.airport IS NOT NULL) AS faa_any_tmi,
            (COALESCE(to_tmi.has_wx_tmi, FALSE) OR COALESCE(td_tmi.has_wx_tmi, FALSE)) AS faa_wx_tmi,
            (COALESCE(to_tmi.has_wx_gs, FALSE) OR COALESCE(td_tmi.has_wx_gs, FALSE)) AS faa_wx_gs,
            (
                b.prev_leg_arr_delay IS NULL
                OR (b.prev_leg_arr_delay < {prior_thr} AND COALESCE(b.prev_leg_weather_delay, 0.0) = 0.0)
            ) AS no_inbound_prop,
            (
                (NOT b.cancelled AND COALESCE(b.arr_delay, 0.0) >= {delay_thr})
                OR b.cancelled
            ) AS is_disrupted,
            (
                (NOT b.cancelled AND b.weather_delay >= {delay_thr} AND b.weather_delay >= b.carrier_delay)
                OR (b.cancelled AND b.cancellation_code = 'B')
            ) AS y_wx_any,
            (
                NOT b.cancelled AND b.weather_delay >= {delay_thr} AND b.weather_delay >= b.carrier_delay
            ) AS y_wx_delay,
            (
                b.cancelled AND b.cancellation_code = 'B'
            ) AS y_wx_cancel,
            (
                (NOT b.cancelled AND b.carrier_delay >= {delay_thr} AND b.carrier_delay >= b.weather_delay)
                OR (b.cancelled AND b.cancellation_code = 'A')
            ) AS y_carrier_any,
            (
                (NOT b.cancelled AND b.security_delay >= {delay_thr})
                OR (b.cancelled AND b.cancellation_code = 'D')
            ) AS y_security_any,
            (
                (
                    (NOT b.cancelled AND b.weather_delay >= {delay_thr} AND b.weather_delay >= b.carrier_delay)
                    OR (b.cancelled AND b.cancellation_code = 'B')
                )
                OR (
                    ((NOT b.cancelled AND b.nas_delay >= {delay_thr}) OR (b.cancelled AND b.cancellation_code = 'C'))
                    AND NOT (to_tmi.airport IS NOT NULL OR td_tmi.airport IS NOT NULL)
                )
            ) AS y_wx_plus_unas
        FROM base b
        LEFT JOIN read_parquet('{wx_win_path}') wo
          ON b.origin = wo.airport AND b.dep_hour_bucket = wo.hour_bucket
        LEFT JOIN read_parquet('{wx_win_path}') wd
          ON b.dest = wd.airport AND b.arr_hour_bucket = wd.hour_bucket
        LEFT JOIN sig50_matched s50
          ON b.origin = s50.origin AND b.dest = s50.dest
         AND b.dep_hour_bucket = s50.dep_hour_bucket AND b.arr_hour_bucket = s50.arr_hour_bucket
        LEFT JOIN sig100_matched s100
          ON b.origin = s100.origin AND b.dest = s100.dest
         AND b.dep_hour_bucket = s100.dep_hour_bucket AND b.arr_hour_bucket = s100.arr_hour_bucket
        LEFT JOIN read_parquet('{tmi_path}') to_tmi
          ON b.origin = to_tmi.airport AND b.dep_hour_bucket = to_tmi.hour_bucket
        LEFT JOIN read_parquet('{tmi_path}') td_tmi
          ON b.dest = td_tmi.airport AND b.arr_hour_bucket = td_tmi.hour_bucket
    ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    con.execute(query)
    con.close()
    return output_path
