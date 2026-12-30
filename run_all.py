import argparse
import json
from pathlib import Path
import polars as pl

from skyalibi.alibi import run_full_alibi_suite
from skyalibi.bulletproof import run_bulletproofing_suite
from skyalibi.audit import (
    run_carrier_hub_audit,
    run_multi_year_replication,
    run_sensitivity_sweeps,
    run_skywest_lax_timeline,
    run_within_operator_regional_audit,
    write_master_digest,
)
from skyalibi.baselines import run_baselines
from skyalibi.config import StudyConfig, ensure_directories, load_config
from skyalibi.download import download_all_sources
from skyalibi.enrich import build_enriched_flights_dataset
from skyalibi.hdfe import run_all_hdfe
from skyalibi.ingest_bts import link_inbound_legs_and_filter_top60, write_monthly_bts_parquets
from skyalibi.ingest_weather import (
    ingest_airport_coords,
    ingest_all_asos,
    ingest_all_sigmets,
    ingest_faa_aircraft_registry,
    ingest_faa_gdp_archive,
)
from skyalibi.matching import run_all_matching
from skyalibi.placebos import run_all_placebos
from skyalibi.policy import run_policy_and_congestion_analysis


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--skip-download", action="store_true")
    return parser.parse_args()


def run_ingestion_stage(cfg: StudyConfig) -> None:
    write_monthly_bts_parquets(cfg)
    link_inbound_legs_and_filter_top60(cfg)
    ingest_all_asos(cfg)
    ingest_faa_gdp_archive(cfg)
    ingest_faa_aircraft_registry(cfg)
    ingest_airport_coords(cfg)
    ingest_all_sigmets(cfg)
    build_enriched_flights_dataset(cfg)


def run_analysis_stage(cfg: StudyConfig) -> Path:
    run_baselines(cfg)
    cmh_path = run_all_matching(cfg)
    run_all_hdfe(cfg)
    run_policy_and_congestion_analysis(cfg)
    core_cmh = pl.read_csv(cmh_path)
    placebo_summary = run_all_placebos(cfg, core_cmh)
    run_multi_year_replication(cfg)
    run_sensitivity_sweeps(cfg)
    run_carrier_hub_audit(cfg)
    run_within_operator_regional_audit(cfg)
    run_skywest_lax_timeline(cfg)
    alibi_perm = run_full_alibi_suite(cfg)
    placebo_summary["alibi_flyable_permutation"] = alibi_perm
    placebo_summary["bulletproofing"] = run_bulletproofing_suite(cfg)
    return write_master_digest(cfg, placebo_summary)


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    ensure_directories(cfg.paths)
    if not args.skip_download:
        download_all_sources(cfg)
    run_ingestion_stage(cfg)
    digest_path = run_analysis_stage(cfg)
    print(json.dumps({"status": "ok", "digest": str(digest_path)}))


if __name__ == "__main__":
    main()
