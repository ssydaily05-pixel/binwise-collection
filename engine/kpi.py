"""Cost model and the comparison helpers used by the CLI and the dashboard."""

from __future__ import annotations

# Assumptions (stated in README and in the dashboard's Method tab).
DIESEL_KRW_PER_L = 1650.0     # Korean pump price, 2026 average, KRW per litre
KM_PER_L = 3.2                # 5-ton compaction truck, stop-and-go city duty
CREW_KRW_PER_HOUR = 24000.0   # driver + loader, fully loaded hourly cost
CO2_KG_PER_L = 2.68           # diesel combustion factor
KRW_PER_USD = 1380.0


def cost_model(km: float, hours: float) -> dict:
    fuel_l = km / KM_PER_L
    fuel_krw = fuel_l * DIESEL_KRW_PER_L
    labour_krw = hours * CREW_KRW_PER_HOUR
    total = fuel_krw + labour_krw
    return {
        "fuel_l": fuel_l,
        "fuel_krw": fuel_krw,
        "labour_krw": labour_krw,
        "total_krw": total,
        "co2_kg": fuel_l * CO2_KG_PER_L,
    }


def pct_change(baseline: float, candidate: float) -> float:
    """Percentage change from baseline to candidate (negative = improvement)."""
    if baseline == 0:
        return 0.0 if candidate == 0 else float("inf")
    return (candidate - baseline) / baseline * 100.0


def compare(baseline: dict, candidate: dict) -> dict:
    keys = [
        "km",
        "truck_hours",
        "overflow_bin_days",
        "overflow_kg",
        "litter_kg",
        "cost_krw",
        "co2_kg",
        "visits",
    ]
    out = {}
    for key in keys:
        b = float(baseline.get(key, 0))
        c = float(candidate.get(key, 0))
        out[key] = {
            "baseline": b,
            "candidate": c,
            "change_pct": round(pct_change(b, c), 2),
            "delta": round(c - b, 2),
        }
    return out
