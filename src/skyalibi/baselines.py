from pathlib import Path
import duckdb
import polars as pl

from skyalibi.config import StudyConfig


STRICT_CLEAR_SQL = """
    clear_origin_vfr
    AND clear_dest_vfr
    AND NOT origin_freezing_risk
    AND NOT origin_forecast_severe
    AND NOT dest_forecast_severe
    AND NOT sigmet_50nm_hit
    AND NOT faa_any_tmi
    AND no_inbound_prop
"""


def compute_attrition_waterfall(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    query = f"""
        SELECT
            '0_all_top60_flights' AS stage,
            COUNT(*) AS flights,
            SUM(CAST(y_wx_any AS BIGINT)) AS wx_disruptions,
            SUM(CAST(y_wx_cancel AS BIGINT)) AS wx_cancels,
            SUM(CAST(y_carrier_any AS BIGINT)) AS carrier_disruptions
        FROM read_parquet('{flights_path}')
        UNION ALL
        SELECT
            '1_clear_origin_vfr',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE clear_origin_vfr
        UNION ALL
        SELECT
            '2_clear_origin_and_dest_vfr',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE clear_origin_vfr AND clear_dest_vfr
        UNION ALL
        SELECT
            '3_plus_no_sigmet_50nm',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE clear_origin_vfr AND clear_dest_vfr AND NOT sigmet_50nm_hit
        UNION ALL
        SELECT
            '4_plus_no_faa_tmi',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE clear_origin_vfr AND clear_dest_vfr AND NOT sigmet_50nm_hit AND NOT faa_any_tmi
        UNION ALL
        SELECT
            '5_plus_no_inbound_prop',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE clear_origin_vfr AND clear_dest_vfr AND NOT sigmet_50nm_hit
          AND NOT faa_any_tmi AND no_inbound_prop
        UNION ALL
        SELECT
            '6_strict_dry_no_forecast_storm',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE {STRICT_CLEAR_SQL}
        UNION ALL
        SELECT
            '7_strict_clear_first_wave',
            COUNT(*),
            SUM(CAST(y_wx_any AS BIGINT)),
            SUM(CAST(y_wx_cancel AS BIGINT)),
            SUM(CAST(y_carrier_any AS BIGINT))
        FROM read_parquet('{flights_path}')
        WHERE {STRICT_CLEAR_SQL} AND is_first_wave
    """
    result = con.execute(query).pl()
    con.close()
    return result.with_columns(
        pl.col("flights").cast(pl.Int64),
        pl.col("wx_disruptions").cast(pl.Int64),
        pl.col("wx_cancels").cast(pl.Int64),
        pl.col("carrier_disruptions").cast(pl.Int64),
    ).with_columns(
        (1000.0 * pl.col("wx_disruptions") / pl.col("flights")).alias("wx_rate_per_1k"),
        (1000.0 * pl.col("wx_cancels") / pl.col("flights")).alias("wx_cancel_per_1k"),
    )


def compute_naive_baselines(flights_path: Path) -> pl.DataFrame:
    con = duckdb.connect()
    specs = (
        ("B0_raw_all_flights", "TRUE"),
        ("B1_origin_metar_only", "clear_origin_vfr"),
        ("B2_origin_dest_metar_unmatched", "clear_origin_vfr AND clear_dest_vfr"),
        ("C_strict_clear_unmatched", STRICT_CLEAR_SQL),
    )
    parts: list[pl.DataFrame] = []
    for label, where_sql in specs:
        query = f"""
            SELECT
                '{label}' AS baseline,
                marketing_carrier AS carrier,
                COUNT(*) AS flights,
                SUM(CAST(is_disrupted AS BIGINT)) AS disrupted_flights,
                SUM(CAST(y_wx_any AS BIGINT)) AS wx_disruptions,
                SUM(CAST(y_wx_cancel AS BIGINT)) AS wx_cancels,
                SUM(CAST(y_wx_delay AS BIGINT)) AS wx_delays,
                SUM(CAST(y_wx_plus_unas AS BIGINT)) AS wx_plus_unas,
                SUM(CAST(y_carrier_any AS BIGINT)) AS carrier_disruptions,
                SUM(CASE WHEN NOT cancelled THEN weather_delay ELSE 0.0 END) AS total_wx_min
            FROM read_parquet('{flights_path}')
            WHERE {where_sql}
            GROUP BY marketing_carrier
            ORDER BY marketing_carrier
        """
        part = con.execute(query).pl()
        parts.append(part)
    con.close()
    combined = pl.concat(parts, how="vertical").with_columns(
        pl.col("flights").cast(pl.Int64),
        pl.col("disrupted_flights").cast(pl.Int64),
        pl.col("wx_disruptions").cast(pl.Int64),
        pl.col("wx_cancels").cast(pl.Int64),
        pl.col("wx_delays").cast(pl.Int64),
        pl.col("wx_plus_unas").cast(pl.Int64),
        pl.col("carrier_disruptions").cast(pl.Int64),
        pl.col("total_wx_min").cast(pl.Float64),
    ).with_columns(
        (1000.0 * pl.col("wx_disruptions") / pl.col("flights")).alias("wx_rate_per_1k"),
        (100.0 * pl.col("wx_disruptions") / pl.col("disrupted_flights").clip(lower_bound=1)).alias("wx_share_pct"),
        (1000.0 * pl.col("wx_plus_unas") / pl.col("flights")).alias("wx_unas_per_1k"),
        (1000.0 * pl.col("total_wx_min") / pl.col("flights")).alias("wx_min_per_1k"),
    )
    return combined


def run_baselines(cfg: StudyConfig) -> dict[str, Path]:
    flights_path = cfg.paths.processed_dir / "flights_enriched.parquet"
    waterfall = compute_attrition_waterfall(flights_path)
    baselines = compute_naive_baselines(flights_path)
    waterfall_path = cfg.paths.results_dir / "attrition_waterfall.csv"
    baselines_path = cfg.paths.results_dir / "baselines_carrier.csv"
    waterfall.write_csv(waterfall_path)
    baselines.write_csv(baselines_path)
    return {"waterfall": waterfall_path, "baselines": baselines_path}
