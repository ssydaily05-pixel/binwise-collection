"""Command line entry point.

    python3 -m engine.cli build --out site/data      # build the dashboard data
    python3 -m engine.cli report                     # print the comparison table

Everything the dashboard shows is written by this command; the web page has no
hidden numbers and no server-side magic.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os

from . import kpi
from .planners import FleetParams
from .scenario import build_scenario
from .simulate import run

ASSUMPTIONS = [
    "Synthetic district: 22 apartment complexes, 5x5 grid of 1.1 km blocks, "
    "synthetic coordinates - not real addresses.",
    "Waste generation: 1.50 kg general + 0.55 kg food + 0.55 kg recyclable per "
    "household per day, with weekend and December seasonality and 13% daily noise.",
    "Containers: 1,000 L general @0.30 kg/L, 240 L food @0.60 kg/L, 660 L "
    "recyclable @0.25 kg/L; capacity sized for the long gap of a fixed calendar.",
    "Fleet: 4 trucks, 6 t payload, 8 h shift, 20 km/h average city speed, "
    "6 min per stop + 0.9 min per bin, 1.15 straight-line-to-street factor.",
    "Cost: diesel 1,650 KRW/L at 3.2 km/L, crew 24,000 KRW/h, 2.68 kg CO2 per "
    "litre (1,380 KRW = 1 USD).",
    "A three-day holiday closes the depot on days 12-14; both policies are scored "
    "on the same arrivals, because arrivals are generated once, independently of "
    "any collection policy.",
    "Fourteen warm-up days, run with the baseline calendar, give the forecaster "
    "its history and are not scored.",
]


def build(out_dir: str, seed: int = 7, days: int = 28) -> dict:
    scenario = build_scenario(seed=seed, days=days)
    fleet = FleetParams()
    baseline = run(scenario, "baseline", fleet, record_decisions=False)
    binwise = run(scenario, "binwise", fleet, record_decisions=True)

    sweep = []
    for trucks in (2, 3, 4, 5, 6):
        variant_fleet = FleetParams(trucks=trucks)
        result = run(scenario, "binwise", variant_fleet, record_decisions=False)
        sweep.append(
            {
                "trucks": trucks,
                "km": result["kpis"]["km"],
                "overflow_bin_days": result["kpis"]["overflow_bin_days"],
                "cost_krw": result["kpis"]["cost_krw"],
                "truck_hours": result["kpis"]["truck_hours"],
                "deferred": result["kpis"]["deferred_pickups"],
            }
        )

    comparison = kpi.compare(baseline["kpis"], binwise["kpis"])
    os.makedirs(out_dir, exist_ok=True)

    meta = {
        "project": "Binwise",
        "track": "Theme Track - Rethinking Waste",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "seed": seed,
        "city": scenario["city"],
        "days": scenario["days"],
        "warmup_days": scenario["warmup_days"],
        "start_date": scenario["start_date"],
        "holidays": scenario["holidays"],
        "bins": len(scenario["bins"]),
        "sites": len(scenario["sites"]),
        "bin_days": baseline["kpis"]["bin_days"],
        "fleet": {
            "trucks": fleet.trucks,
            "capacity_kg": fleet.capacity_kg,
            "shift_min": fleet.shift_min,
            "speed_kmh": fleet.speed_kmh,
        },
        "cost_model": {
            "diesel_krw_per_l": kpi.DIESEL_KRW_PER_L,
            "km_per_l": kpi.KM_PER_L,
            "crew_krw_per_hour": kpi.CREW_KRW_PER_HOUR,
            "co2_kg_per_l": kpi.CO2_KG_PER_L,
            "krw_per_usd": kpi.KRW_PER_USD,
        },
        "assumptions": ASSUMPTIONS,
        "categories": scenario["categories"],
    }
    scenario_view = {
        "depot": scenario["depot"],
        "bounds": scenario["scenario_bounds"],
        "sites": scenario["sites"],
        "bins": [
            {
                "id": b["id"],
                "site": b["site"],
                "category": b["category"],
                "capacity_kg": b["capacity_kg"],
                "capacity_l": b["capacity_l"],
            }
            for b in scenario["bins"]
        ],
    }
    runs = {"baseline": baseline, "binwise": binwise}

    _write(os.path.join(out_dir, "meta.json"), meta)
    _write(os.path.join(out_dir, "scenario.json"), scenario_view)
    _write(os.path.join(out_dir, "runs.json"), runs)
    _write(
        os.path.join(out_dir, "summary.json"),
        {"comparison": comparison, "sweep": sweep, "kpis": {
            "baseline": baseline["kpis"], "binwise": binwise["kpis"]}},
    )
    return {"meta": meta, "comparison": comparison, "sweep": sweep,
            "baseline": baseline["kpis"], "binwise": binwise["kpis"]}


def _write(path: str, payload) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {path} ({os.path.getsize(path) / 1024:.0f} KB)")


def seed_sweep(seeds: list[int], days: int = 28) -> list[dict]:
    """Run both policies on several seeds, so one lucky draw cannot carry the claim."""
    rows = []
    for seed in seeds:
        scenario = build_scenario(seed=seed, days=days)
        base = run(scenario, "baseline", record_decisions=False)["kpis"]
        new = run(scenario, "binwise", record_decisions=False)["kpis"]
        rows.append(
            {
                "seed": seed,
                "baseline_overflow": base["overflow_bin_days"],
                "binwise_overflow": new["overflow_bin_days"],
                "overflow_change_pct": round(kpi.pct_change(
                    float(base["overflow_bin_days"]), float(new["overflow_bin_days"])), 1),
                "km_change_pct": round(kpi.pct_change(float(base["km"]), float(new["km"])), 1),
                "cost_change_pct": round(kpi.pct_change(
                    float(base["cost_krw"]), float(new["cost_krw"])), 1),
            }
        )
    return rows


def build_standalone(site_dir: str, out_path: str, data_dir: str | None = None) -> str:
    """Inline CSS, JS and JSON into one HTML file that works from file://.

    A judge (or the demo video) should not need a web server to open the console.
    """
    data_dir = data_dir or os.path.join(site_dir, "data")
    with open(os.path.join(site_dir, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    with open(os.path.join(site_dir, "styles.css"), encoding="utf-8") as fh:
        css = fh.read()
    with open(os.path.join(site_dir, "app.js"), encoding="utf-8") as fh:
        js = fh.read()
    payload = {}
    for name in ("meta", "scenario", "runs", "summary"):
        with open(os.path.join(data_dir, name + ".json"), encoding="utf-8") as fh:
            payload[name] = json.load(fh)
    data_js = "window.__BINWISE__ = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";"
    html = html.replace('<link rel="stylesheet" href="styles.css" />', "<style>\n" + css + "\n</style>")
    html = html.replace(
        '<script src="app.js"></script>',
        "<script>" + data_js + "</script>\n<script>" + js + "</script>",
    )
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"wrote {out_path} ({os.path.getsize(out_path) / 1024:.0f} KB, single file)")
    return out_path


def report(result: dict) -> None:
    base = result["baseline"]
    new = result["binwise"]
    rows = [
        ("overflow bin-days", base["overflow_bin_days"], new["overflow_bin_days"], ""),
        ("spilled waste (kg)", base["overflow_kg"], new["overflow_kg"], ""),
        ("truck km", base["km"], new["km"], ""),
        ("truck hours", base["truck_hours"], new["truck_hours"], ""),
        ("visits", base["visits"], new["visits"], ""),
        ("fleet cost (KRW)", base["cost_krw"], new["cost_krw"], ""),
        ("CO2 (kg)", base["co2_kg"], new["co2_kg"], ""),
    ]
    print(f"{'metric':22}{'baseline':>14}{'binwise':>14}{'change':>12}")
    for name, b, c, _ in rows:
        change = kpi.pct_change(float(b), float(c))
        print(f"{name:22}{b:>14,.1f}{c:>14,.1f}{change:>11.1f}%")
    print(f"forecast WAPE: {new['forecast_wape'] * 100:.1f}%")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Binwise engine")
    sub = parser.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build", help="write dashboard JSON")
    b.add_argument("--out", default="site/data")
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--days", type=int, default=28)

    sub.add_parser("report", help="print the policy comparison")

    s = sub.add_parser("standalone", help="write a single-file binwise.html")
    s.add_argument("--site", default="site")
    s.add_argument("--out", default="binwise.html")

    sd = sub.add_parser("seeds", help="both policies across several seeds")
    sd.add_argument("--seeds", default="1,2,3,5,7,11")
    sd.add_argument("--days", type=int, default=28)

    args = parser.parse_args(argv)
    if args.command == "build":
        result = build(args.out, seed=args.seed, days=args.days)
        report(result)
        return 0
    if args.command == "seeds":
        seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
        rows = seed_sweep(seeds, days=args.days)
        print(f"{'seed':>6}{'baseline':>10}{'binwise':>9}{'overflow':>10}{'km':>8}{'cost':>8}")
        for r in rows:
            print(f"{r['seed']:>6}{r['baseline_overflow']:>10}{r['binwise_overflow']:>9}"
                  f"{r['overflow_change_pct']:>9.1f}%{r['km_change_pct']:>7.1f}%"
                  f"{r['cost_change_pct']:>7.1f}%")
        return 0
    if args.command == "standalone":
        build_standalone(args.site, args.out)
        return 0
    if args.command == "report":
        scenario = build_scenario()
        base = run(scenario, "baseline")["kpis"]
        new = run(scenario, "binwise")["kpis"]
        report({"baseline": base, "binwise": new})
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
