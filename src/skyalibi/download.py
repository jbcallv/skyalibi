from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
import time
import httpx

from skyalibi.airports import AirportSpec, TOP_60_AIRPORTS
from skyalibi.config import StudyConfig


@dataclass(frozen=True)
class DownloadTask:
    url: str
    destination: Path
    params: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class FetchResult:
    destination: Path
    downloaded: bool
    bytes_written: int


def build_headers() -> dict[str, str]:
    return {"User-Agent": "Mozilla/5.0 (SkyAlibi Research Pipeline)"}


def fetch_single_task(task: DownloadTask, cfg: StudyConfig) -> FetchResult:
    if task.destination.exists() and task.destination.stat().st_size > 128:
        return FetchResult(task.destination, False, task.destination.stat().st_size)
    task.destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = task.destination.with_suffix(task.destination.suffix + ".part")
    max_attempts = max(cfg.download.max_retries, 6)
    for attempt in range(max_attempts):
        try:
            bytes_written = stream_to_file(task, temp_path, cfg.download.timeout_seconds)
            temp_path.replace(task.destination)
            return FetchResult(task.destination, True, bytes_written)
        except httpx.HTTPStatusError as exc:
            if temp_path.exists():
                temp_path.unlink()
            if attempt + 1 >= max_attempts:
                raise
            wait_sec = 5.0 * (2.0 ** attempt) if exc.response.status_code == 429 else 2.0 ** attempt
            time.sleep(min(wait_sec, 60.0))
        except Exception:
            if temp_path.exists():
                temp_path.unlink()
            if attempt + 1 >= max_attempts:
                raise
            time.sleep(2.0 ** attempt)
    raise RuntimeError(f"Unreachable retry state for {task.url}")


def stream_to_file(task: DownloadTask, temp_path: Path, timeout_seconds: int) -> int:
    total = 0
    query = list(task.params) if task.params else None
    with httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout_seconds, connect=30.0),
        headers=build_headers(),
    ) as client:
        with client.stream("GET", task.url, params=query) as response:
            response.raise_for_status()
            with temp_path.open("wb") as handle:
                for chunk in response.iter_bytes(chunk_size=131072):
                    handle.write(chunk)
                    total += len(chunk)
    return total


def run_download_batch(tasks: list[DownloadTask], cfg: StudyConfig) -> list[FetchResult]:
    results: list[FetchResult] = []
    with ThreadPoolExecutor(max_workers=cfg.download.max_workers) as pool:
        futures = {pool.submit(fetch_single_task, task, cfg): task for task in tasks}
        for future in as_completed(futures):
            results.append(future.result())
    return results


def build_bts_tasks(cfg: StudyConfig) -> list[DownloadTask]:
    bts_dir = cfg.paths.raw_dir / "bts"
    tasks: list[DownloadTask] = []
    for year, month in cfg.window.study_months:
        url = cfg.endpoints.bts_marketing_url.format(year=year, month=month)
        dest = bts_dir / f"bts_marketing_{year}_{month:02d}.zip"
        tasks.append(DownloadTask(url=url, destination=dest))
    return tasks


def build_asos_task_for_airport(airport: AirportSpec, cfg: StudyConfig) -> list[DownloadTask]:
    asos_dir = cfg.paths.raw_dir / "asos"
    years = sorted({year for year, _ in cfg.window.study_months})
    tasks: list[DownloadTask] = []
    for year in years:
        params = (
            ("station", airport.iem_station),
            ("data", "tmpf"),
            ("data", "dwpf"),
            ("data", "sknt"),
            ("data", "gust"),
            ("data", "p01i"),
            ("data", "vsby"),
            ("data", "skyc1"),
            ("data", "skyc2"),
            ("data", "skyc3"),
            ("data", "skyl1"),
            ("data", "skyl2"),
            ("data", "skyl3"),
            ("data", "wxcodes"),
            ("year1", str(year)),
            ("month1", "1"),
            ("day1", "1"),
            ("year2", str(year + 1)),
            ("month2", "1"),
            ("day2", "1"),
            ("tz", "Etc/UTC"),
            ("format", "onlycomma"),
            ("latlon", "no"),
            ("elev", "no"),
            ("missing", "M"),
            ("trace", "0.0001"),
            ("direct", "no"),
            ("report_type", "3"),
            ("report_type", "4"),
        )
        dest = asos_dir / f"asos_{airport.iata}_{year}.csv"
        tasks.append(DownloadTask(url=cfg.endpoints.iem_asos_url, destination=dest, params=params))
    return tasks


def build_asos_batch_params(stations: list[str], year: int) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = [("station", sta) for sta in stations]
    fields = ("tmpf", "dwpf", "sknt", "gust", "p01i", "vsby", "skyc1", "skyc2", "skyc3", "skyl1", "skyl2", "skyl3", "wxcodes")
    params.extend(("data", field) for field in fields)
    params.extend([
        ("year1", str(year)),
        ("month1", "1"),
        ("day1", "1"),
        ("year2", str(year + 1)),
        ("month2", "1"),
        ("day2", "1"),
        ("tz", "Etc/UTC"),
        ("format", "onlycomma"),
        ("latlon", "no"),
        ("elev", "no"),
        ("missing", "M"),
        ("trace", "0.0001"),
        ("direct", "no"),
        ("report_type", "3"),
        ("report_type", "4"),
    ])
    return params


def split_batched_asos_csv(raw_text: str, station_to_path: dict[str, Path]) -> int:
    lines = raw_text.splitlines()
    if not lines:
        return 0
    header = lines[0]
    buckets: dict[str, list[str]] = {sta: [header] for sta in station_to_path}
    for line in lines[1:]:
        sta = line.split(",", 1)[0].strip()
        if sta in buckets:
            buckets[sta].append(line)
    written = 0
    for sta, out_path in station_to_path.items():
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text("\n".join(buckets[sta]) + "\n", encoding="utf-8")
        written += 1
    return written


def download_missing_asos_batched(cfg: StudyConfig) -> int:
    asos_dir = cfg.paths.raw_dir / "asos"
    asos_dir.mkdir(parents=True, exist_ok=True)
    years = sorted({year for year, _ in cfg.window.study_months})
    total_ready = 0
    for year in years:
        missing: list[AirportSpec] = []
        for airport in TOP_60_AIRPORTS:
            dest = asos_dir / f"asos_{airport.iata}_{year}.csv"
            if dest.exists() and dest.stat().st_size > 128:
                total_ready += 1
            else:
                missing.append(airport)
        for start in range(0, len(missing), 15):
            chunk = missing[start : start + 15]
            station_to_path = {
                a.iem_station: asos_dir / f"asos_{a.iata}_{year}.csv"
                for a in chunk
            }
            params = build_asos_batch_params([a.iem_station for a in chunk], year)
            temp_path = asos_dir / f"batch_{year}_{start}.part"
            task = DownloadTask(cfg.endpoints.iem_asos_url, temp_path, tuple(params))
            fetch_single_task(task, cfg)
            raw_text = temp_path.read_text(encoding="utf-8", errors="ignore")
            temp_path.unlink(missing_ok=True)
            total_ready += split_batched_asos_csv(raw_text, station_to_path)
            time.sleep(1.0)
    return total_ready


def build_sigmet_tasks(cfg: StudyConfig) -> list[DownloadTask]:
    sigmet_dir = cfg.paths.raw_dir / "sigmet"
    years = sorted({year for year, _ in cfg.window.study_months})
    tasks: list[DownloadTask] = []
    for year in years:
        halves = (
            (f"{year}-01-01T00:00Z", f"{year}-07-01T00:00Z", "h1"),
            (f"{year}-07-01T00:00Z", f"{year + 1}-01-01T00:00Z", "h2"),
        )
        for start_ts, end_ts, tag in halves:
            params = (("sts", start_ts), ("ets", end_ts), ("fmt", "shp"))
            dest = sigmet_dir / f"sigmet_{year}_{tag}.zip"
            tasks.append(DownloadTask(url=cfg.endpoints.iem_sigmet_url, destination=dest, params=params))
    return tasks


def build_static_tasks(cfg: StudyConfig) -> list[DownloadTask]:
    static_dir = cfg.paths.raw_dir / "static"
    return [
        DownloadTask(cfg.endpoints.faa_gdp_url, static_dir / "faa_gs_gdp_2000_2026.csv"),
        DownloadTask(cfg.endpoints.faa_registry_url, static_dir / "ReleasableAircraft.zip"),
        DownloadTask(cfg.endpoints.ourairports_url, static_dir / "ourairports.csv"),
    ]


def download_all_sources(cfg: StudyConfig) -> dict[str, int]:
    static_results = run_download_batch(build_static_tasks(cfg), cfg)
    bts_results = run_download_batch(build_bts_tasks(cfg), cfg)
    sigmet_results = run_download_batch(build_sigmet_tasks(cfg), cfg)
    asos_count = download_missing_asos_batched(cfg)
    return {
        "static_files": len(static_results),
        "bts_files": len(bts_results),
        "sigmet_files": len(sigmet_results),
        "asos_files": asos_count,
    }
