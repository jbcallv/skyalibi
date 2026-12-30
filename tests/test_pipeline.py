import ast
import io
from pathlib import Path
import tokenize
import numpy as np
import polars as pl

from skyalibi.hdfe import build_demeaned_panel, fit_hdfe_spec, HdfeSpec
from skyalibi.inference import (
    BootstrapSpec,
    benjamini_hochberg_fdr,
    bootstrap_ratio_matrix,
    empirical_bayes_shrinkage,
)
from skyalibi.ingest_bts import local_dep_to_utc_epoch, parse_hhmm_minutes
from skyalibi.matching import MatchSpec, estimate_matched_spec


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def collect_python_files() -> list[Path]:
    src_files = sorted((PROJECT_ROOT / "src" / "skyalibi").glob("*.py"))
    return src_files + [PROJECT_ROOT / "run_all.py", PROJECT_ROOT / "check_airline.py"]


def test_zero_code_comments_policy() -> None:
    violations: list[str] = []
    for path in collect_python_files():
        text = path.read_text(encoding="utf-8")
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                violations.append(f"{path.name}:{tok.start[0]}")
    assert violations == []


def test_max_three_parameters_per_function() -> None:
    violations: list[str] = []
    for path in collect_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]
                non_self = [a for a in args if a != "self"]
                if len(non_self) > 3:
                    violations.append(f"{path.name}:{node.name}({len(non_self)})")
    assert violations == []


def test_utc_conversion_dst_and_midnight_rollover() -> None:
    assert parse_hhmm_minutes("2400") == 1440
    assert parse_hhmm_minutes("0005") == 5
    winter_ts = local_dep_to_utc_epoch("2024-01-15", "0800", "America/New_York")
    summer_ts = local_dep_to_utc_epoch("2024-07-15", "0800", "America/New_York")
    phx_winter = local_dep_to_utc_epoch("2024-01-15", "0800", "America/Phoenix")
    phx_summer = local_dep_to_utc_epoch("2024-07-15", "0800", "America/Phoenix")
    assert winter_ts is not None and summer_ts is not None
    assert (winter_ts % 86400) == 13 * 3600
    assert (summer_ts % 86400) == 12 * 3600
    assert phx_winter is not None and phx_summer is not None
    assert (phx_winter % 86400) == 15 * 3600
    assert (phx_summer % 86400) == 15 * 3600


def test_bh_fdr_and_eb_shrinkage() -> None:
    q = benjamini_hochberg_fdr([0.001, 0.04, 0.20, 0.80])
    assert q[0] < 0.01
    assert q[0] <= q[1] <= q[2] <= q[3] <= 1.0
    est = np.array([10.0, 0.0, 0.0, 0.0])
    var = np.array([25.0, 1.0, 1.0, 1.0])
    shrunk = empirical_bayes_shrinkage(est, var)
    assert shrunk[0] < est[0]


def test_cmh_and_hdfe_recover_known_synthetic_gap(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    rows: list[dict] = []
    for day in range(1, 31):
        date_str = f"2024-06-{day:02d}"
        for blk in (1, 2):
            cell_shock = 0.01 if blk == 1 else 0.03
            for carrier, true_lift in (("AA", 0.04), ("DL", 0.0), ("UA", 0.0)):
                for _ in range(25):
                    p = min(0.95, max(0.0, cell_shock + true_lift))
                    y = bool(rng.random() < p)
                    rows.append(
                        {
                            "flight_date": date_str,
                            "origin": "ORD",
                            "dest": "LAX",
                            "dep_block_2h": day * 10 + blk,
                            "equipment_class": "mainline_narrowbody",
                            "marketing_carrier": carrier,
                            "y_wx_any": y,
                            "origin_min_vsby": 10.0,
                            "origin_max_wind": 8.0,
                            "origin_min_tmpf": 72.0,
                            "dest_min_vsby": 10.0,
                            "dest_max_wind": 6.0,
                            "crs_elapsed_min": 250.0,
                            "prev_leg_arr_delay": 0.0,
                        }
                    )
    parquet_path = tmp_path / "synthetic.parquet"
    pl.DataFrame(rows).write_parquet(parquet_path)
    cmh = estimate_matched_spec(
        parquet_path,
        MatchSpec("syn", "y_wx_any", "TRUE", "dep_block_2h", 1000.0, "cmh"),
        BootstrapSpec(reps=200, seed=42, block_days=1),
    )
    aa_cmh = float(cmh.filter(pl.col("carrier") == "AA")["excess_estimate"][0])
    assert 20.0 < aa_cmh < 60.0
    hdfe = fit_hdfe_spec(parquet_path, HdfeSpec("syn_hdfe", "y_wx_any", "TRUE", "dep_block_2h", 1000.0))
    aa_hdfe = float(hdfe.filter(pl.col("carrier") == "AA")["hdfe_excess"][0])
    dl_hdfe = float(hdfe.filter(pl.col("carrier") == "DL")["hdfe_excess"][0])
    assert 20.0 < (aa_hdfe - dl_hdfe) < 60.0


def test_bootstrap_ratio_matrix_deterministic() -> None:
    rng = np.random.default_rng(7)
    num = rng.normal(0.05, 0.01, size=(40, 2))
    den = np.ones((40, 2))
    r1 = bootstrap_ratio_matrix(num, den, BootstrapSpec(reps=100, seed=99, block_days=2))
    r2 = bootstrap_ratio_matrix(num, den, BootstrapSpec(reps=100, seed=99, block_days=2))
    assert r1[0].se == r2[0].se
    assert r1[0].ci_low == r2[0].ci_low
