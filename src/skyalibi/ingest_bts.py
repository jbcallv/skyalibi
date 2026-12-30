from datetime import datetime, timedelta, timezone
from pathlib import Path
import io
import zipfile
from zoneinfo import ZoneInfo
import duckdb
import polars as pl

from skyalibi.airports import AIRPORT_BY_IATA, CARRIER_NAMES, TOP_60_IATA_SET
from skyalibi.config import StudyConfig


BTS_REQUIRED_COLUMNS: tuple[str, ...] = (
    "FlightDate",
    "Marketing_Airline_Network",
    "IATA_Code_Operating_Airline",
    "Tail_Number",
    "Origin",
    "Dest",
    "CRSDepTime",
    "DepTime",
    "CRSArrTime",
    "CRSElapsedTime",
    "DepDelay",
    "ArrDelay",
    "Cancelled",
    "CancellationCode",
    "Diverted",
    "CarrierDelay",
    "WeatherDelay",
    "NASDelay",
    "SecurityDelay",
    "LateAircraftDelay",
)


def extract_csv_bytes_from_zip(zip_path: Path) -> bytes:
    with zipfile.ZipFile(zip_path) as archive:
        csv_members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        return archive.read(csv_members[0])


def read_bts_month_frame(zip_path: Path) -> pl.DataFrame:
    raw_bytes = extract_csv_bytes_from_zip(zip_path)
    frame = pl.read_csv(
        io.BytesIO(raw_bytes),
        columns=list(BTS_REQUIRED_COLUMNS),
        schema_overrides={
            "FlightDate": pl.String,
            "Marketing_Airline_Network": pl.String,
            "IATA_Code_Operating_Airline": pl.String,
            "Tail_Number": pl.String,
            "Origin": pl.String,
            "Dest": pl.String,
            "CRSDepTime": pl.String,
            "DepTime": pl.String,
            "CRSArrTime": pl.String,
            "CRSElapsedTime": pl.Float64,
            "DepDelay": pl.Float64,
            "ArrDelay": pl.Float64,
            "Cancelled": pl.Float64,
            "CancellationCode": pl.String,
            "Diverted": pl.Float64,
            "CarrierDelay": pl.Float64,
            "WeatherDelay": pl.Float64,
            "NASDelay": pl.Float64,
            "SecurityDelay": pl.Float64,
            "LateAircraftDelay": pl.Float64,
        },
        null_values=["", "NA", "NULL"],
        truncate_ragged_lines=True,
    )
    return frame


def parse_hhmm_minutes(hhmm: str | None) -> int | None:
    if hhmm is None:
        return None
    cleaned = hhmm.strip().split(".")[0]
    if not cleaned.isdigit():
        return None
    value = int(cleaned)
    hours = value // 100
    minutes = value % 100
    if minutes >= 60 or hours > 24:
        return None
    return hours * 60 + minutes


def local_dep_to_utc_epoch(date_str: str, hhmm: str | None, tz_name: str) -> int | None:
    dep_minutes = parse_hhmm_minutes(hhmm)
    if dep_minutes is None:
        return None
    base_date = datetime.strptime(date_str, "%Y-%m-%d")
    day_offset, rem_minutes = divmod(dep_minutes, 1440)
    local_dt = (base_date + timedelta(days=day_offset, minutes=rem_minutes)).replace(
        tzinfo=ZoneInfo(tz_name)
    )
    return int(local_dt.astimezone(timezone.utc).timestamp())


def add_utc_timestamps(frame: pl.DataFrame) -> pl.DataFrame:
    tz_map = {iata: spec.timezone for iata, spec in AIRPORT_BY_IATA.items()}
    dates = frame["FlightDate"].to_list()
    times = frame["CRSDepTime"].to_list()
    origins = frame["Origin"].to_list()
    elapsed = frame["CRSElapsedTime"].to_list()
    dep_epochs: list[int | None] = []
    arr_epochs: list[int | None] = []
    local_hours: list[float | None] = []
    for date_str, hhmm, origin, dur_min in zip(dates, times, origins, elapsed):
        tz_name = tz_map.get(origin, "America/Chicago")
        dep_min = parse_hhmm_minutes(hhmm)
        local_hours.append((dep_min % 1440) / 60.0 if dep_min is not None else None)
        dep_ts = local_dep_to_utc_epoch(date_str, hhmm, tz_name)
        dep_epochs.append(dep_ts)
        if dep_ts is not None and dur_min is not None and dur_min > 0:
            arr_epochs.append(int(dep_ts + round(dur_min * 60.0)))
        else:
            arr_epochs.append(None)
    return frame.with_columns(
        pl.Series("crs_dep_utc_sec", dep_epochs, dtype=pl.Int64),
        pl.Series("crs_arr_utc_sec", arr_epochs, dtype=pl.Int64),
        pl.Series("local_dep_hour", local_hours, dtype=pl.Float64),
    )


def normalize_month_frame(frame: pl.DataFrame) -> pl.DataFrame:
    cleaned = frame.filter(
        (pl.col("Diverted").fill_null(0.0) == 0.0)
        & pl.col("Marketing_Airline_Network").is_in(list(CARRIER_NAMES.keys()))
    ).with_columns(
        pl.col("Tail_Number").str.strip_chars().str.to_uppercase().alias("tail_number"),
        pl.col("Marketing_Airline_Network").str.strip_chars().alias("marketing_carrier"),
        pl.col("IATA_Code_Operating_Airline").str.strip_chars().alias("operating_carrier"),
        pl.col("Origin").str.strip_chars().alias("Origin"),
        pl.col("Dest").str.strip_chars().alias("Dest"),
        (pl.col("Cancelled").fill_null(0.0) == 1.0).alias("cancelled"),
        pl.col("CancellationCode").fill_null("").str.strip_chars().alias("cancellation_code"),
        pl.col("CarrierDelay").fill_null(0.0).alias("carrier_delay"),
        pl.col("WeatherDelay").fill_null(0.0).alias("weather_delay"),
        pl.col("NASDelay").fill_null(0.0).alias("nas_delay"),
        pl.col("SecurityDelay").fill_null(0.0).alias("security_delay"),
        pl.col("LateAircraftDelay").fill_null(0.0).alias("late_aircraft_delay"),
    )
    return add_utc_timestamps(cleaned)


def write_monthly_bts_parquets(cfg: StudyConfig) -> list[Path]:
    out_dir = cfg.paths.processed_dir / "bts_monthly"
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for year, month in cfg.window.study_months:
        out_path = out_dir / f"flights_{year}_{month:02d}.parquet"
        if not out_path.exists():
            zip_path = cfg.paths.raw_dir / "bts" / f"bts_marketing_{year}_{month:02d}.zip"
            raw_df = read_bts_month_frame(zip_path)
            norm_df = normalize_month_frame(raw_df)
            norm_df.write_parquet(out_path, compression="zstd")
        written.append(out_path)
    return written


def link_inbound_legs_and_filter_top60(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "flights_top60_linked.parquet"
    if output_path.exists():
        return output_path
    monthly_glob = str(cfg.paths.processed_dir / "bts_monthly" / "flights_*.parquet")
    top60_sql = ", ".join(f"'{code}'" for code in sorted(TOP_60_IATA_SET))
    excluded_sql = ", ".join(f"'{day}'" for day in cfg.window.excluded_dates)
    fw_start = cfg.thresholds.first_wave_start_hour
    fw_end = cfg.thresholds.first_wave_end_hour
    gap_sec = int(cfg.thresholds.first_wave_overnight_gap_hours * 3600)
    con = duckdb.connect()
    query = f"""
    COPY (
        WITH all_flights AS (
            SELECT
                FlightDate AS flight_date,
                CAST(substr(FlightDate, 1, 4) AS INTEGER) AS year,
                CAST(substr(FlightDate, 6, 2) AS INTEGER) AS month,
                marketing_carrier,
                operating_carrier,
                (operating_carrier != marketing_carrier) AS is_regional_partner,
                tail_number,
                Origin AS origin,
                Dest AS dest,
                crs_dep_utc_sec,
                crs_arr_utc_sec,
                local_dep_hour,
                CRSElapsedTime AS crs_elapsed_min,
                DepDelay AS dep_delay,
                ArrDelay AS arr_delay,
                cancelled,
                cancellation_code,
                carrier_delay,
                weather_delay,
                nas_delay,
                security_delay,
                late_aircraft_delay
            FROM read_parquet('{monthly_glob}')
            WHERE crs_dep_utc_sec IS NOT NULL
              AND crs_arr_utc_sec IS NOT NULL
              AND FlightDate NOT IN ({excluded_sql})
        ),
        chained AS (
            SELECT
                *,
                LAG(arr_delay) OVER (
                    PARTITION BY tail_number
                    ORDER BY crs_dep_utc_sec, crs_arr_utc_sec
                ) AS prev_arr_delay,
                LAG(weather_delay) OVER (
                    PARTITION BY tail_number
                    ORDER BY crs_dep_utc_sec, crs_arr_utc_sec
                ) AS prev_weather_delay,
                LAG(crs_arr_utc_sec) OVER (
                    PARTITION BY tail_number
                    ORDER BY crs_dep_utc_sec, crs_arr_utc_sec
                ) AS prev_crs_arr_utc_sec
            FROM all_flights
        )
        SELECT
            flight_date,
            year,
            month,
            marketing_carrier,
            operating_carrier,
            is_regional_partner,
            tail_number,
            (tail_number IS NULL OR length(tail_number) = 0) AS tail_missing,
            origin,
            dest,
            crs_dep_utc_sec,
            crs_arr_utc_sec,
            local_dep_hour,
            crs_elapsed_min,
            dep_delay,
            arr_delay,
            cancelled,
            cancellation_code,
            carrier_delay,
            weather_delay,
            nas_delay,
            security_delay,
            late_aircraft_delay,
            CASE
                WHEN tail_number IS NULL OR length(tail_number) = 0 THEN NULL
                WHEN prev_crs_arr_utc_sec IS NULL THEN NULL
                WHEN (crs_dep_utc_sec - prev_crs_arr_utc_sec) > 86400 THEN NULL
                ELSE prev_arr_delay
            END AS prev_leg_arr_delay,
            CASE
                WHEN tail_number IS NULL OR length(tail_number) = 0 THEN NULL
                WHEN prev_crs_arr_utc_sec IS NULL THEN NULL
                WHEN (crs_dep_utc_sec - prev_crs_arr_utc_sec) > 86400 THEN NULL
                ELSE prev_weather_delay
            END AS prev_leg_weather_delay,
            CASE
                WHEN local_dep_hour >= {fw_start} AND local_dep_hour <= {fw_end}
                     AND (
                         prev_crs_arr_utc_sec IS NULL
                         OR (crs_dep_utc_sec - prev_crs_arr_utc_sec) >= {gap_sec}
                     )
                THEN TRUE
                ELSE FALSE
            END AS is_first_wave
        FROM chained
        WHERE origin IN ({top60_sql})
          AND dest IN ({top60_sql})
    ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    con.execute(query)
    con.close()
    return output_path
