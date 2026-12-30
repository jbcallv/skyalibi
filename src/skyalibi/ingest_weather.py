from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import io
import zipfile
import polars as pl
import shapefile
from shapely.geometry import shape

from skyalibi.airports import TOP_60_AIRPORTS, TOP_60_IATA_SET
from skyalibi.config import StudyConfig


HAZARD_WX_TOKENS: tuple[str, ...] = (
    "TS",
    "SQ",
    "FC",
    "GR",
    "GS",
    "FZ",
    "SN",
    "PL",
    "IC",
    "BL",
    "FG",
    "+RA",
    "VA",
    "DS",
    "SS",
)


@dataclass(frozen=True)
class MetarThresholds:
    min_visibility_sm: float
    min_ceiling_ft: float
    max_wind_kt: float
    max_gust_kt: float
    max_precip_in: float
    min_dry_temp_f: float
    frost_temp_upper_f: float
    frost_dewpoint_spread_f: float


def build_metar_thresholds(cfg: StudyConfig) -> MetarThresholds:
    t = cfg.thresholds
    return MetarThresholds(
        min_visibility_sm=t.min_visibility_sm,
        min_ceiling_ft=t.min_ceiling_ft,
        max_wind_kt=t.max_wind_kt,
        max_gust_kt=t.max_gust_kt,
        max_precip_in=t.max_precip_in,
        min_dry_temp_f=t.min_dry_temp_f,
        frost_temp_upper_f=t.frost_temp_upper_f,
        frost_dewpoint_spread_f=t.frost_dewpoint_spread_f,
    )


def parse_iso_utc_epoch(iso_text: str | None) -> int | None:
    if not iso_text:
        return None
    cleaned = iso_text.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.astimezone(timezone.utc).timestamp())


def ceiling_expr() -> pl.Expr:
    layers = []
    for idx in (1, 2, 3):
        skyc = pl.col(f"skyc{idx}")
        skyl = pl.col(f"skyl{idx}")
        layers.append(
            pl.when(skyc.is_in(["BKN", "OVC", "VV"]) & skyl.is_not_null())
            .then(skyl)
            .otherwise(None)
        )
    return pl.min_horizontal(layers)


def has_hazard_wx_expr() -> pl.Expr:
    wx_col = pl.col("wxcodes").fill_null("")
    checks = [wx_col.str.contains(token, literal=True) for token in HAZARD_WX_TOKENS]
    return pl.any_horizontal(checks)


def read_airport_asos_year(csv_path: Path, iata: str, thr: MetarThresholds) -> pl.DataFrame:
    df = pl.read_csv(
        csv_path,
        null_values=["M", "", "NA"],
        schema_overrides={
            "station": pl.String,
            "valid": pl.String,
            "tmpf": pl.Float64,
            "dwpf": pl.Float64,
            "sknt": pl.Float64,
            "gust": pl.Float64,
            "p01i": pl.Float64,
            "vsby": pl.Float64,
            "skyc1": pl.String,
            "skyc2": pl.String,
            "skyc3": pl.String,
            "skyl1": pl.Float64,
            "skyl2": pl.Float64,
            "skyl3": pl.Float64,
            "wxcodes": pl.String,
        },
        ignore_errors=True,
    )
    if df.is_empty():
        return pl.DataFrame()
    return (
        df.with_columns(
            pl.lit(iata).alias("airport"),
            pl.col("valid").str.to_datetime("%Y-%m-%d %H:%M", strict=False).dt.epoch("s").alias("valid_utc_sec"),
            ceiling_expr().alias("ceiling_ft"),
            has_hazard_wx_expr().alias("has_hazard_wx"),
        )
        .filter(pl.col("valid_utc_sec").is_not_null())
        .with_columns(
            (
                (pl.col("vsby").fill_null(-1.0) >= thr.min_visibility_sm)
                & (pl.col("ceiling_ft").fill_null(99999.0) >= thr.min_ceiling_ft)
                & (pl.col("sknt").fill_null(999.0) < thr.max_wind_kt)
                & (pl.col("gust").fill_null(0.0) < thr.max_gust_kt)
                & (pl.col("p01i").fill_null(0.0) < thr.max_precip_in)
                & (~pl.col("has_hazard_wx"))
            ).alias("is_vfr_clear"),
            (
                (pl.col("tmpf").fill_null(-99.0) <= thr.min_dry_temp_f)
                | (
                    (pl.col("tmpf").fill_null(99.0) <= thr.frost_temp_upper_f)
                    & ((pl.col("tmpf") - pl.col("dwpf")).fill_null(0.0) <= thr.frost_dewpoint_spread_f)
                )
            ).alias("is_freezing_risk"),
            (
                (pl.col("vsby").fill_null(10.0) < 1.0)
                | (pl.col("ceiling_ft").fill_null(99999.0) < 500.0)
                | (pl.col("gust").fill_null(0.0) >= 40.0)
                | (pl.col("sknt").fill_null(0.0) >= 30.0)
                | pl.col("has_hazard_wx")
            ).alias("is_severe_wx"),
        )
        .select(
            "airport",
            "valid_utc_sec",
            "tmpf",
            "dwpf",
            "sknt",
            "gust",
            "p01i",
            "vsby",
            "ceiling_ft",
            "is_vfr_clear",
            "is_freezing_risk",
            "is_severe_wx",
        )
    )


def ingest_all_asos(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "asos_hourly_flags.parquet"
    if output_path.exists():
        return output_path
    thr = build_metar_thresholds(cfg)
    years = sorted({year for year, _ in cfg.window.study_months})
    frames: list[pl.DataFrame] = []
    for airport in TOP_60_AIRPORTS:
        for year in years:
            csv_path = cfg.paths.raw_dir / "asos" / f"asos_{airport.iata}_{year}.csv"
            if csv_path.exists():
                part = read_airport_asos_year(csv_path, airport.iata, thr)
                if not part.is_empty():
                    frames.append(part)
    combined = pl.concat(frames, how="vertical_relaxed").with_columns(
        (pl.col("valid_utc_sec") // 3600).alias("hour_bucket")
    )
    hourly = combined.group_by(["airport", "hour_bucket"]).agg(
        pl.len().alias("obs_count"),
        pl.col("is_vfr_clear").all().alias("hour_vfr_clear"),
        pl.col("is_freezing_risk").any().alias("hour_freezing_risk"),
        pl.col("is_severe_wx").any().alias("hour_severe_wx"),
        pl.col("vsby").min().alias("min_vsby_sm"),
        pl.col("sknt").max().alias("max_wind_kt"),
        pl.col("tmpf").min().alias("min_tmpf"),
    )
    hourly.write_parquet(output_path, compression="zstd")
    return output_path


def ingest_faa_gdp_archive(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "faa_gs_gdp.parquet"
    if output_path.exists():
        return output_path
    raw_csv = cfg.paths.raw_dir / "static" / "faa_gs_gdp_2000_2026.csv"
    df = pl.read_csv(raw_csv, ignore_errors=True)
    filtered = df.filter(pl.col("airport").is_in(list(TOP_60_IATA_SET)))
    starts = [parse_iso_utc_epoch(val) for val in filtered["start_utc"].to_list()]
    ends = [parse_iso_utc_epoch(val) for val in filtered["end_utc"].to_list()]
    cleaned = (
        filtered.with_columns(
            pl.Series("start_utc_sec", starts, dtype=pl.Int64),
            pl.Series("end_utc_sec", ends, dtype=pl.Int64),
            pl.col("reason").fill_null("").str.to_uppercase().alias("reason_upper"),
        )
        .filter(pl.col("start_utc_sec").is_not_null())
        .with_columns(
            pl.when(pl.col("end_utc_sec").is_null() | (pl.col("end_utc_sec") < pl.col("start_utc_sec")))
            .then(pl.col("start_utc_sec") + 7200)
            .otherwise(pl.col("end_utc_sec"))
            .alias("end_utc_sec"),
            pl.col("reason_upper").str.contains("WX|WEATHER|THUNDER|WIND|CEIL|FOG|SNOW|ICE|RAIN|STORM|CONV").alias("is_wx_tmi"),
        )
        .select(
            "program_id",
            "airport",
            "program_type",
            "advisory_date",
            "reason_upper",
            "is_wx_tmi",
            "start_utc_sec",
            "end_utc_sec",
        )
    )
    cleaned.write_parquet(output_path, compression="zstd")
    return output_path


def classify_equipment_row(seats: int, engine_type: int) -> str:
    if engine_type == 2:
        return "turboprop"
    if seats <= 0:
        return "unknown"
    if seats <= 95:
        return "regional_jet"
    if seats >= 230:
        return "mainline_widebody"
    return "mainline_narrowbody"


def ingest_faa_aircraft_registry(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "faa_aircraft_lookup.parquet"
    if output_path.exists():
        return output_path
    zip_path = cfg.paths.raw_dir / "static" / "ReleasableAircraft.zip"
    with zipfile.ZipFile(zip_path) as archive:
        master_bytes = archive.read("MASTER.txt")
        acft_bytes = archive.read("ACFTREF.txt")
    master = pl.read_csv(
        io.BytesIO(master_bytes),
        columns=["N-NUMBER", "MFR MDL CODE"],
        schema_overrides={"N-NUMBER": pl.String, "MFR MDL CODE": pl.String},
        quote_char=None,
        truncate_ragged_lines=True,
        ignore_errors=True,
    ).with_columns(
        ("N" + pl.col("N-NUMBER").str.strip_chars().str.to_uppercase()).alias("tail_number"),
        pl.col("MFR MDL CODE").str.strip_chars().alias("mfr_mdl_code"),
    )
    acft = pl.read_csv(
        io.BytesIO(acft_bytes),
        columns=["CODE", "MFR", "MODEL", "TYPE-ENG", "NO-SEATS"],
        schema_overrides={"CODE": pl.String, "MFR": pl.String, "MODEL": pl.String, "TYPE-ENG": pl.String, "NO-SEATS": pl.String},
        quote_char=None,
        truncate_ragged_lines=True,
        ignore_errors=True,
    ).with_columns(
        pl.col("CODE").str.strip_chars().alias("mfr_mdl_code"),
        pl.col("MFR").str.strip_chars().alias("mfr"),
        pl.col("MODEL").str.strip_chars().alias("model"),
        pl.col("TYPE-ENG").str.strip_chars().cast(pl.Int64, strict=False).fill_null(0).alias("engine_type"),
        pl.col("NO-SEATS").str.strip_chars().cast(pl.Int64, strict=False).fill_null(0).alias("seats"),
    )
    joined = master.join(acft, on="mfr_mdl_code", how="left")
    classes = [
        classify_equipment_row(int(s or 0), int(e or 0))
        for s, e in zip(joined["seats"].to_list(), joined["engine_type"].to_list())
    ]
    result = (
        joined.with_columns(pl.Series("equipment_class", classes, dtype=pl.String))
        .select("tail_number", "mfr", "model", "seats", "equipment_class")
        .unique(subset=["tail_number"], keep="first")
    )
    result.write_parquet(output_path, compression="zstd")
    return output_path


def airport_icao_code(iata: str, iem_station: str) -> str:
    return iem_station if len(iem_station) == 4 else f"K{iata}"


def ingest_airport_coords(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "airport_coords.parquet"
    if output_path.exists():
        return output_path
    raw_csv = cfg.paths.raw_dir / "static" / "ourairports.csv"
    df = pl.read_csv(raw_csv, ignore_errors=True)
    icao_to_iata = {airport_icao_code(a.iata, a.iem_station): a.iata for a in TOP_60_AIRPORTS}
    matched = df.filter(pl.col("ident").is_in(list(icao_to_iata.keys())))
    airports = [icao_to_iata[val] for val in matched["ident"].to_list()]
    coords = (
        matched.with_columns(pl.Series("airport", airports, dtype=pl.String))
        .select(
            "airport",
            pl.col("latitude_deg").cast(pl.Float64).alias("lat"),
            pl.col("longitude_deg").cast(pl.Float64).alias("lon"),
        )
        .unique(subset=["airport"], keep="first")
    )
    coords.write_parquet(output_path, compression="zstd")
    return output_path


def read_sigmet_zip_rows(zip_path: Path) -> list[tuple]:
    rows: list[tuple] = []
    with zipfile.ZipFile(zip_path) as archive:
        shp_name = [n for n in archive.namelist() if n.endswith(".shp")][0]
        dbf_name = [n for n in archive.namelist() if n.endswith(".dbf")][0]
        reader = shapefile.Reader(shp=io.BytesIO(archive.read(shp_name)), dbf=io.BytesIO(archive.read(dbf_name)))
        for sr in reader.iterShapeRecords():
            rec = sr.record.as_dict()
            sig_type = str(rec.get("TYPE", "")).strip().upper()
            if sig_type not in ("C", "N"):
                continue
            start_ts = parse_iso_utc_epoch(rec.get("ISSUE"))
            end_ts = parse_iso_utc_epoch(rec.get("EXPIRE"))
            if start_ts is None or end_ts is None or not sr.shape.points:
                continue
            geom = shape(sr.shape.__geo_interface__)
            if geom.is_empty:
                continue
            minx, miny, maxx, maxy = geom.bounds
            if maxx < -170.0 or minx > -60.0 or maxy < 15.0 or miny > 72.0:
                continue
            rows.append((start_ts, end_ts, sig_type, minx, miny, maxx, maxy, geom.wkb))
    return rows


def ingest_all_sigmets(cfg: StudyConfig) -> Path:
    output_path = cfg.paths.processed_dir / "awc_sigmets.parquet"
    if output_path.exists():
        return output_path
    all_rows: list[tuple] = []
    sigmet_dir = cfg.paths.raw_dir / "sigmet"
    for zip_path in sorted(sigmet_dir.glob("sigmet_*.zip")):
        all_rows.extend(read_sigmet_zip_rows(zip_path))
    schema = {
        "start_utc_sec": pl.Int64,
        "end_utc_sec": pl.Int64,
        "sigmet_type": pl.String,
        "min_lon": pl.Float64,
        "min_lat": pl.Float64,
        "max_lon": pl.Float64,
        "max_lat": pl.Float64,
        "wkb": pl.Binary,
    }
    df = pl.DataFrame(all_rows, schema=schema, orient="row")
    df.write_parquet(output_path, compression="zstd")
    return output_path
