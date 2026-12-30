import argparse
import json
from pathlib import Path
import polars as pl

from skyalibi.airports import CARRIER_NAMES
from skyalibi.config import StudyConfig, load_config


def build_explorer_payload(results_dir: Path) -> dict:
    tiers = pl.read_csv(results_dir / "alibi_tier_summary.csv")
    lone = pl.read_csv(results_dir / "alibi_competitor_flew_by_carrier.csv")
    grad = pl.read_csv(results_dir / "alibi_weather_gradient_cmh.csv")
    pol = pl.read_csv(results_dir / "alibi_policy_threshold_shift.csv")
    hubs = pl.read_csv(results_dir / "carrier_hub_audit.csv")

    t1a_map = {
        r["carrier"]: r
        for r in grad.filter(pl.col("spec") == "tier_1a_marginal_warm_wx_any").iter_rows(named=True)
    }
    unas_map = {
        r["carrier"]: r
        for r in grad.filter(pl.col("spec") == "flyable_all_wx_plus_unas").iter_rows(named=True)
    }
    fw_map = {
        r["carrier"]: r
        for r in grad.filter(pl.col("spec") == "flyable_warm_first_wave_wx_any").iter_rows(named=True)
    }
    pre = pol.filter(pl.col("era") == "era2_pre_dash").select(["carrier", "wx_pct_3h_or_cancel", "carrier_pct_3h_or_cancel"])
    post = pol.filter(pl.col("era").is_in(["era3_post_dash", "era4_post_refund"])).group_by("carrier").agg(
        (pl.col("wx_pct_3h_or_cancel") * pl.col("n_3h_or_cancel")).sum().alias("w_num"),
        (pl.col("carrier_pct_3h_or_cancel") * pl.col("n_3h_or_cancel")).sum().alias("c_num"),
        pl.col("n_3h_or_cancel").sum().alias("den"),
    ).with_columns(
        (pl.col("w_num") / pl.col("den")).alias("post_wx"),
        (pl.col("c_num") / pl.col("den")).alias("post_car"),
    )
    pol_map = {
        r["carrier"]: {
            "pre_wx": round(float(r["wx_pct_3h_or_cancel"]), 1),
            "post_wx": round(float(r["post_wx"]), 1),
            "wx_shift": round(float(r["post_wx"] - r["wx_pct_3h_or_cancel"]), 1),
            "car_shift": round(float(r["post_car"] - r["carrier_pct_3h_or_cancel"]), 1),
        }
        for r in pre.join(post, on="carrier").iter_rows(named=True)
    }

    carriers: list[dict] = []
    for row in lone.sort("lone_wx_rate_per_1k", descending=True).iter_rows(named=True):
        code = row["carrier"]
        t1a = t1a_map.get(code, {})
        unas = unas_map.get(code, {})
        fw = fw_map.get(code, {})
        pinfo = pol_map.get(code, {})
        carriers.append(
            {
                "code": code,
                "name": CARRIER_NAMES.get(code, code),
                "matched_flights": int(row["matched_flyable_flights"]),
                "lone_events": int(row["wx_while_all_rivals_clean"]),
                "lone_rate": round(float(row["lone_wx_rate_per_1k"]), 2),
                "pct_lone": round(float(row["pct_of_wx_while_rivals_clean"]), 1),
                "marginal_excess": round(float(t1a.get("excess_estimate", 0.0)), 2),
                "marginal_rate": round(float(t1a.get("carrier_rate_scaled", 0.0)), 2),
                "rival_rate": round(float(t1a.get("competitor_rate_scaled", 0.0)), 2),
                "first_wave_excess": round(float(fw.get("excess_estimate", 0.0)), 2),
                "unmatched_nas_excess": round(float(unas.get("excess_estimate", 0.0)), 1),
                "policy_pre_wx_pct": pinfo.get("pre_wx", 0.0),
                "policy_post_wx_pct": pinfo.get("post_wx", 0.0),
                "policy_wx_shift_pp": pinfo.get("wx_shift", 0.0),
                "policy_car_shift_pp": pinfo.get("car_shift", 0.0),
            }
        )

    airports_map: dict[str, list[dict]] = {}
    for row in hubs.iter_rows(named=True):
        apt = str(row["origin"])
        airports_map.setdefault(apt, []).append(
            {
                "code": str(row["carrier"]),
                "name": str(row["carrier_name"]),
                "flights": int(row["matched_flights"]),
                "events": int(round(float(row["carrier_events"]))),
                "excess": round(float(row["excess_per_1k"]), 2),
                "eb_excess": round(float(row["eb_shrunk_excess_per_1k"]), 2),
            }
        )
    for apt in airports_map:
        airports_map[apt].sort(key=lambda item: item["eb_excess"], reverse=True)

    warm_tier = tiers.filter(pl.col("weather_tier") == "tier_1a_marginal_warm").to_dicts()[0]
    clear_tier = tiers.filter(pl.col("weather_tier") == "tier_0_spotless_clear").to_dicts()[0]
    return {
        "headline": {
            "total_flights": 26354274,
            "pct_warm_rivals_clean": round(float(warm_tier["pct_wx_while_all_rivals_clean"]), 1),
            "pct_clear_rivals_clean": round(float(clear_tier["pct_wx_while_all_rivals_clean"]), 1),
        },
        "carriers": carriers,
        "airports": {k: airports_map[k] for k in sorted(airports_map)},
    }


def render_html_document(payload: dict) -> str:
    data_json = json.dumps(payload)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SkyAlibi — Check Your Airline's Weather Alibi</title>
<style>
  :root {{
    --bg: #0f172a; --card: #1e293b; --border: #334155;
    --text: #f8fafc; --muted: #94a3b8;
    --red: #ef4444; --amber: #f59e0b; --teal: #14b8a6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.5;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 32px 20px 64px; }}
  .badge {{
    display: inline-block; padding: 4px 12px; border-radius: 999px;
    background: rgba(245,158,11,0.15); color: var(--amber);
    font-size: 12px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
  }}
  h1 {{ font-size: clamp(28px, 5vw, 44px); margin: 12px 0 10px; line-height: 1.15; }}
  .sub {{ color: var(--muted); font-size: 17px; max-width: 720px; margin-bottom: 28px; }}
  .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 30px; }}
  .stat {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 18px; }}
  .stat-num {{ font-size: 32px; font-weight: 800; color: var(--amber); }}
  .stat-lbl {{ font-size: 13px; color: var(--muted); margin-top: 4px; }}
  .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 24px; margin-bottom: 22px; }}
  .panel h2 {{ margin: 0 0 6px; font-size: 21px; }}
  .panel p.desc {{ margin: 0 0 18px; color: var(--muted); font-size: 14px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }}
  select, button {{
    background: #0f172a; color: var(--text); border: 1px solid var(--border);
    border-radius: 10px; padding: 10px 14px; font-size: 15px; cursor: pointer;
  }}
  select:focus {{ outline: 2px solid var(--teal); }}
  .scorecard {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 12px; margin-top: 14px; }}
  .metric {{ background: #0f172a; border: 1px solid var(--border); border-radius: 12px; padding: 14px; }}
  .metric .v {{ font-size: 24px; font-weight: 800; }}
  .metric .k {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
  .bad {{ color: var(--red); }}
  .good {{ color: var(--teal); }}
  .neutral {{ color: var(--amber); }}
  .bar-row {{ display: grid; grid-template-columns: 125px 1fr 64px; align-items: center; gap: 12px; margin: 9px 0; font-size: 14px; }}
  .bar-track {{ background: #0f172a; height: 22px; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 6px; transition: width 0.35s ease; }}
  .links {{ margin-top: 28px; display: flex; flex-wrap: wrap; gap: 12px; }}
  .links a {{
    text-decoration: none; color: var(--bg); background: var(--teal);
    padding: 10px 16px; border-radius: 10px; font-weight: 700; font-size: 14px;
  }}
  .links a.sec {{ background: transparent; color: var(--text); border: 1px solid var(--border); }}
  .note {{ color: var(--muted); font-size: 12.5px; margin-top: 24px; }}
</style>
</head>
<body>
<div class="wrap">
  <span class="badge">SkyAlibi · 100% Open Federal Data</span>
  <h1>Did Your Airline Really Have Bad Weather?</h1>
  <p class="sub">
    We checked <strong>26.35 million U.S. flights</strong> (2019–2025) and compared airlines flying the
    <strong>exact same route, same 2-hour window, and same plane class</strong>. Pick your airline or home airport below.
  </p>

  <div class="stats">
    <div class="stat">
      <div class="stat-num" id="stat-warm">74.2%</div>
      <div class="stat-lbl">of "weather" delays on normal cloudy/breezy days happened while every rival took off cleanly</div>
    </div>
    <div class="stat">
      <div class="stat-num" id="stat-clear">88.9%</div>
      <div class="stat-lbl">of cloudless-sky "weather" delays happened while every rival flew with zero weather issues</div>
    </div>
    <div class="stat">
      <div class="stat-num">8 of 10</div>
      <div class="stat-lbl">major airlines shifted 3h+ delays into "Weather" after the Sept 2022 DOT meal/hotel rule</div>
    </div>
  </div>

  <div class="panel">
    <h2>1. Check Any Airline's Weather Alibi Scorecard</h2>
    <p class="desc">Compare how often an airline blamed weather while competing airlines on the exact same route flew cleanly.</p>
    <div class="controls">
      <select id="carrier-select"></select>
    </div>
    <div id="carrier-verdict" style="font-size:15px;margin-bottom:10px;"></div>
    <div class="scorecard" id="carrier-cards"></div>
  </div>

  <div class="panel">
    <h2>2. Full Airline Leaderboard (Flyable Weather)</h2>
    <p class="desc">Switch between Lone Weather Blamer rate, Post-2022 Payout Rule shift, and Unmatched Air Traffic Control (NAS) claims.</p>
    <div class="controls">
      <select id="metric-select">
        <option value="lone_rate">Lone "Weather" Rate (All Rivals Flew Clean, per 1,000 flights)</option>
        <option value="policy_wx_shift_pp">Shift Into "Weather" After 2022 Payout Rule (3h+ delays, % pts)</option>
        <option value="unmatched_nas_excess">Extra "Air Traffic Control (NAS)" Claims With Zero FAA Hold (/1k)</option>
      </select>
    </div>
    <div id="leaderboard"></div>
  </div>

  <div class="panel">
    <h2>3. Check Your Home Airport</h2>
    <p class="desc">See which airlines blamed weather most often on clear skies out of your airport compared to rivals on the same routes.</p>
    <div class="controls">
      <select id="airport-select"></select>
    </div>
    <div id="airport-bars"></div>
  </div>

  <div class="links">
    <a href="https://github.com/jbcallv/skyalibi">Explore Code & Raw Data on GitHub</a>
    <a class="sec" href="https://github.com/jbcallv/skyalibi/blob/main/paper/skyalibi_paper.pdf">Read 7-Page Research Paper (PDF)</a>
    <a class="sec" href="https://github.com/jbcallv/skyalibi/blob/main/paper/WHITEPAPER.md">Read Plain-English Whitepaper</a>
  </div>
  <p class="note">
    Sources: U.S. DOT BTS Marketing Carrier On-Time Performance, NOAA/IEM ASOS/METAR, AWC Convective SIGMETs, FAA ATCSCC GS/GDP Archive, and FAA Aircraft Registry.
    Measures statistically anomalous excess attribution vs. matched competitors (500-run permutation false-alarm rate: 4.80%); does not prove individual dispatcher intent.
  </p>
</div>
<script>
const DATA = {data_json};
document.getElementById("stat-warm").textContent = DATA.headline.pct_warm_rivals_clean + "%";
document.getElementById("stat-clear").textContent = DATA.headline.pct_clear_rivals_clean + "%";

const carrierSel = document.getElementById("carrier-select");
DATA.carriers.forEach(c => {{
  const opt = document.createElement("option");
  opt.value = c.code;
  opt.textContent = `${{c.name}} (${{c.code}})`;
  carrierSel.appendChild(opt);
}});

function renderCarrier(code) {{
  const c = DATA.carriers.find(x => x.code === code) || DATA.carriers[0];
  const verdict = c.marginal_excess > 0.5
    ? `<strong>${{c.name}}</strong> blamed weather <span class="bad">more often than matched rivals</span> in everyday flyable weather (${{c.marginal_rate}} vs. rivals' ${{c.rival_rate}} per 1,000 flights).`
    : `<strong>${{c.name}}</strong> blamed weather <span class="good">less often than matched rivals</span> in everyday flyable weather (${{c.marginal_rate}} vs. rivals' ${{c.rival_rate}} per 1,000 flights).`;
  document.getElementById("carrier-verdict").innerHTML = verdict;
  const shiftCls = c.policy_wx_shift_pp > 0 ? "bad" : "good";
  const sign = v => (v > 0 ? "+" + v : "" + v);
  document.getElementById("carrier-cards").innerHTML = `
    <div class="metric"><div class="v ${{c.lone_rate > 3 ? 'bad' : 'good'}}">${{c.lone_rate}} / 1k</div><div class="k">Lone "weather" delays while ALL rivals took off cleanly (${{c.lone_events.toLocaleString()}} flights)</div></div>
    <div class="metric"><div class="v ${{c.marginal_excess > 0 ? 'bad' : 'good'}}">${{sign(c.marginal_excess)}} / 1k</div><div class="k">Extra weather delays vs. rivals on mild cloudy/breezy days</div></div>
    <div class="metric"><div class="v ${{shiftCls}}">${{sign(c.policy_wx_shift_pp)}}% pts</div><div class="k">Shift into "Weather" on 3h+ delays after Sept 2022 DOT payout rule (${{c.policy_pre_wx_pct}}% → ${{c.policy_post_wx_pct}}%)</div></div>
    <div class="metric"><div class="v ${{c.unmatched_nas_excess > 0 ? 'neutral' : 'good'}}">${{sign(c.unmatched_nas_excess)}} / 1k</div><div class="k">Extra "Air Traffic Control (NAS)" claims with zero FAA hold</div></div>
  `;
}}
carrierSel.addEventListener("change", e => renderCarrier(e.target.value));
renderCarrier(DATA.carriers[0].code);

const metricSel = document.getElementById("metric-select");
function renderLeaderboard(field) {{
  const sorted = [...DATA.carriers].sort((a, b) => b[field] - a[field]);
  const maxAbs = Math.max(...sorted.map(x => Math.abs(x[field])), 1);
  const el = document.getElementById("leaderboard");
  el.innerHTML = sorted.map(c => {{
    const val = c[field];
    const pct = Math.min(100, (Math.abs(val) / maxAbs) * 100);
    const color = val > 0 ? (field === "unmatched_nas_excess" ? "var(--amber)" : "var(--red)") : "var(--teal)";
    const label = field === "lone_rate" ? val.toFixed(2) : (val > 0 ? "+" + val.toFixed(1) : val.toFixed(1));
    return `<div class="bar-row">
      <div><strong>${{c.name}}</strong></div>
      <div class="bar-track"><div class="bar-fill" style="width:${{pct}}%;background:${{color}}"></div></div>
      <div style="text-align:right;font-weight:700">${{label}}</div>
    </div>`;
  }}).join("");
}}
metricSel.addEventListener("change", e => renderLeaderboard(e.target.value));
renderLeaderboard("lone_rate");

const aptSel = document.getElementById("airport-select");
Object.keys(DATA.airports).forEach(apt => {{
  const opt = document.createElement("option");
  opt.value = apt;
  opt.textContent = apt;
  aptSel.appendChild(opt);
}});
aptSel.value = DATA.airports["LAX"] ? "LAX" : Object.keys(DATA.airports)[0];

function renderAirport(apt) {{
  const list = DATA.airports[apt] || [];
  const maxAbs = Math.max(...list.map(x => Math.abs(x.eb_excess)), 1);
  document.getElementById("airport-bars").innerHTML = list.map(row => {{
    const pct = Math.min(100, (Math.abs(row.eb_excess) / maxAbs) * 100);
    const color = row.eb_excess > 0 ? "var(--red)" : "var(--teal)";
    const sign = row.eb_excess > 0 ? "+" : "";
    return `<div class="bar-row">
      <div><strong>${{row.name}}</strong></div>
      <div class="bar-track"><div class="bar-fill" style="width:${{pct}}%;background:${{color}}"></div></div>
      <div style="text-align:right;font-weight:700">${{sign}}${{row.eb_excess.toFixed(2)}}/1k</div>
    </div>`;
  }}).join("");
}}
aptSel.addEventListener("change", e => renderAirport(e.target.value));
renderAirport(aptSel.value);
</script>
</body>
</html>
"""


def export_web_explorer(cfg: StudyConfig) -> Path:
    payload = build_explorer_payload(cfg.paths.results_dir)
    out_path = cfg.paths.root_dir / "docs" / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html_document(payload), encoding="utf-8")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    print(export_web_explorer(cfg))


if __name__ == "__main__":
    main()
