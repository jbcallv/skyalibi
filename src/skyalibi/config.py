from dataclasses import dataclass
from pathlib import Path
import yaml


@dataclass(frozen=True)
class PathConfig:
    root_dir: Path
    raw_dir: Path
    processed_dir: Path
    results_dir: Path


@dataclass(frozen=True)
class WindowConfig:
    study_months: tuple[tuple[int, int], ...]
    excluded_dates: tuple[str, ...]
    policy_shock_date: str


@dataclass(frozen=True)
class EndpointConfig:
    bts_marketing_url: str
    iem_asos_url: str
    faa_gdp_url: str
    iem_sigmet_url: str
    faa_registry_url: str
    ourairports_url: str


@dataclass(frozen=True)
class ThresholdConfig:
    metar_window_minutes: int
    forecast_buffer_hours: int
    faa_pre_buffer_minutes: int
    faa_post_buffer_minutes: int
    sigmet_buffer_nm: float
    sigmet_wide_buffer_nm: float
    min_visibility_sm: float
    min_ceiling_ft: float
    max_wind_kt: float
    max_gust_kt: float
    max_precip_in: float
    min_dry_temp_f: float
    frost_temp_upper_f: float
    frost_dewpoint_spread_f: float
    delay_threshold_min: float
    prior_leg_max_delay_min: float
    first_wave_start_hour: float
    first_wave_end_hour: float
    first_wave_overnight_gap_hours: float
    cell_time_block_hours: int
    min_carriers_per_cell: int


@dataclass(frozen=True)
class InferenceConfig:
    bootstrap_reps: int
    permutation_reps: int
    severe_placebo_days: int
    alpha: float


@dataclass(frozen=True)
class DownloadConfig:
    max_workers: int
    timeout_seconds: int
    max_retries: int


@dataclass(frozen=True)
class StudyConfig:
    seed: int
    paths: PathConfig
    window: WindowConfig
    endpoints: EndpointConfig
    thresholds: ThresholdConfig
    inference: InferenceConfig
    download: DownloadConfig


def build_paths(root_dir: Path, raw_paths: dict) -> PathConfig:
    return PathConfig(
        root_dir=root_dir,
        raw_dir=(root_dir / raw_paths["raw_dir"]).resolve(),
        processed_dir=(root_dir / raw_paths["processed_dir"]).resolve(),
        results_dir=(root_dir / raw_paths["results_dir"]).resolve(),
    )


def build_window(raw_window: dict) -> WindowConfig:
    months = tuple((int(pair[0]), int(pair[1])) for pair in raw_window["study_months"])
    excluded = tuple(str(day) for day in raw_window["excluded_dates"])
    return WindowConfig(
        study_months=months,
        excluded_dates=excluded,
        policy_shock_date=str(raw_window["policy_shock_date"]),
    )


def load_config(config_path: Path) -> StudyConfig:
    resolved = config_path.resolve()
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    return StudyConfig(
        seed=int(raw["seed"]),
        paths=build_paths(resolved.parent, raw["paths"]),
        window=build_window(raw["window"]),
        endpoints=EndpointConfig(**raw["endpoints"]),
        thresholds=ThresholdConfig(**raw["thresholds"]),
        inference=InferenceConfig(**raw["inference"]),
        download=DownloadConfig(**raw["download"]),
    )


def ensure_directories(paths: PathConfig) -> None:
    for directory in (paths.raw_dir, paths.processed_dir, paths.results_dir):
        directory.mkdir(parents=True, exist_ok=True)
