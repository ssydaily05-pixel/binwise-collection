"""Day-by-day simulation.

Both policies run through the same loop against the same pre-generated arrivals:
morning reading -> planner decides -> trucks empty bins -> today's waste arrives ->
the day is scored. A warm-up window (default 14 days) is run with the baseline
calendar first so that the forecaster has real observations to learn from and the
bins start the scored window in a realistic state; the warm-up is not scored.
"""

from __future__ import annotations

import datetime as _dt

from .forecast import FillForecaster
from .planners import (
    BASELINE_SCHEDULE,
    BaselinePlanner,
    BinwisePlanner,
    Context,
    FleetParams,
)
from .scenario import bins_by_site, site_lookup


def forecaster_prior(scenario: dict) -> dict[str, float]:
    """Neutral first guess: a bin is expected to fill in about five days."""
    return {b["id"]: b["capacity_kg"] / 5.0 for b in scenario["bins"]}


def run(
    scenario: dict,
    policy: str = "binwise",
    fleet: FleetParams | None = None,
    *,
    record_decisions: bool = True,
) -> dict:
    fleet = fleet or FleetParams()
    bins = scenario["bins"]
    bin_ids = [b["id"] for b in bins]
    cap = {b["id"]: b["capacity_kg"] for b in bins}
    cat = {b["id"]: b["category"] for b in bins}
    categories = scenario["categories"]
    sites = site_lookup(scenario)
    by_site = bins_by_site(scenario)
    closed = {scenario["warmup_days"] + h["day"] - 1 for h in scenario["holidays"]}

    offset = scenario["warmup_days"]
    total_days = offset + scenario["days"]
    start = _dt.date.fromisoformat(scenario["start_date"])

    mass = {b: 0.0 for b in bin_ids}
    last_collected: dict[str, int | None] = {b: None for b in bin_ids}
    forecaster = FillForecaster(forecaster_prior(scenario))
    warm_planner = BaselinePlanner()
    planner = BinwisePlanner() if policy == "binwise" else BaselinePlanner()

    daily: list[dict] = []
    totals = {
        "km": 0.0,
        "minutes": 0.0,
        "visits": 0,
        "collected_kg": 0.0,
        "overflow_bins": 0,
        "overflow_kg": 0.0,
        "litter_kg": 0.0,
        "deferred": 0,
        "truck_days": 0,
    }
    overflow_by_cat = {c: 0 for c in categories}
    bin_days = 0

    for step in range(total_days):
        absolute = step
        date = start + _dt.timedelta(days=step)
        dow = date.weekday()
        day_no = step - offset + 1
        morning = {b: mass[b] for b in bin_ids}
        ctx = Context(
            scenario=scenario,
            idx=absolute,
            day=day_no,
            date=date,
            dow=dow,
            mass=morning,
            last_collected=last_collected,
            forecaster=forecaster,
            closed=closed,
            fleet=fleet,
            sites=sites,
            bins_by_site=by_site,
            categories=categories,
        )
        active = planner if absolute >= offset else warm_planner
        plan = active.decide(ctx)

        collected_mass = {}
        for bin_id in plan.collected:
            collected_mass[bin_id] = mass[bin_id]
            mass[bin_id] = 0.0
            last_collected[bin_id] = absolute

        for bin_id in bin_ids:
            mass[bin_id] += scenario["arrivals"][bin_id][absolute]

        # What a real sensor-plus-ticket system would observe: today's arrivals.
        for bin_id in bin_ids:
            residual = morning[bin_id] - collected_mass.get(bin_id, 0.0)
            forecaster.observe(bin_id, dow, max(0.0, mass[bin_id] - residual))

        if absolute < offset:
            continue

        day_overflow_bins = 0
        day_overflow_kg = 0.0
        day_litter = 0.0
        for bin_id in bin_ids:
            ratio = mass[bin_id] / cap[bin_id] if cap[bin_id] else 0.0
            if ratio >= 0.9995:
                excess = max(0.0, mass[bin_id] - cap[bin_id])
                day_overflow_bins += 1
                day_overflow_kg += excess
                day_litter += excess * categories[cat[bin_id]]["litter_factor"]
                overflow_by_cat[cat[bin_id]] += 1
                # What spills out is on the pavement, not in tomorrow's reading.
                mass[bin_id] = cap[bin_id]
        bin_days += len(bin_ids)

        collected_kg = sum(collected_mass.values())
        totals["km"] += plan.km
        totals["minutes"] += plan.minutes
        totals["visits"] += plan.visits
        totals["collected_kg"] += collected_kg
        totals["overflow_bins"] += day_overflow_bins
        totals["overflow_kg"] += day_overflow_kg
        totals["litter_kg"] += day_litter
        totals["deferred"] += len(plan.deferred)
        totals["truck_days"] += sum(1 for r in plan.routes if r.stops)

        record = {
            "day": day_no,
            "date": date.isoformat(),
            "dow": dow,
            "closed": absolute in closed,
            "km": round(plan.km, 2),
            "minutes": round(plan.minutes, 1),
            "visits": plan.visits,
            "kg": round(collected_kg, 1),
            "overflow_bins": day_overflow_bins,
            "overflow_kg": round(day_overflow_kg, 1),
            "litter_kg": round(day_litter, 1),
            "deferred": len(plan.deferred),
            "routes": [r.stops for r in plan.routes],
            "trucks": [[round(r.km, 2), round(r.kg, 1), round(r.minutes, 1)] for r in plan.routes],
            "fills": [round(mass[b] / cap[b], 3) if cap[b] else 0.0 for b in bin_ids],
        }
        if record_decisions:
            record["decisions"] = {
                k: list(v) for k, v in plan.decisions.items() if v[0] != "skip" or v[1] != "ok"
            }
        daily.append(record)

    kpis = _kpis(totals, bin_days, forecaster, overflow_by_cat, scenario)
    return {
        "policy": policy,
        "fleet": {
            "trucks": fleet.trucks,
            "capacity_kg": fleet.capacity_kg,
            "shift_min": fleet.shift_min,
        },
        "kpis": kpis,
        "daily": daily,
    }


def _kpis(totals, bin_days, forecaster, overflow_by_cat, scenario) -> dict:
    from .kpi import cost_model

    km = totals["km"]
    hours = totals["minutes"] / 60.0
    cost = cost_model(km, hours)
    collected_t = totals["collected_kg"] / 1000.0
    overflow_bin_days = totals["overflow_bins"]
    return {
        "km": round(km, 1),
        "truck_hours": round(hours, 1),
        "visits": totals["visits"],
        "collected_t": round(collected_t, 1),
        "overflow_bin_days": overflow_bin_days,
        "overflow_kg": round(totals["overflow_kg"], 1),
        "litter_kg": round(totals["litter_kg"], 1),
        "overflow_rate": round(overflow_bin_days / bin_days, 4) if bin_days else 0.0,
        "overflow_by_category": overflow_by_cat,
        "deferred_pickups": totals["deferred"],
        "service_level": round(1.0 - (overflow_bin_days / bin_days), 4) if bin_days else 1.0,
        "forecast_wape": round(forecaster.wape, 4),
        "cost_krw": round(cost["total_krw"]),
        "fuel_l": round(cost["fuel_l"], 1),
        "co2_kg": round(cost["co2_kg"], 1),
        "cost_per_ton_krw": round(cost["total_krw"] / collected_t) if collected_t else 0,
        "bin_days": bin_days,
        "bins": len(scenario["bins"]),
        "sites": len(scenario["sites"]),
        "days": scenario["days"],
    }
