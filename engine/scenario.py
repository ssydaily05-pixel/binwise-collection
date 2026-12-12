"""Synthetic city generator.

The district is modelled on a Korean apartment-complex collection round in
Saha-gu, Busan (dense mid-rise complexes, shared bin yards, a single transfer
depot).  Coordinates are a synthetic grid, not real addresses: the demo never
claims to reproduce a specific street.

What *is* calibrated against reality:

* per-household daily waste generation for general / food / recyclable streams
  (about 2.6 kg per household per day in total),
* container sizes actually used on Korean rounds (1,000 L general, 240 L food,
  660 L recyclable) and bulk densities of the material in them,
* weekend and seasonal swings (food waste rises at weekends),
* bin capacity sized for the long gap of a fixed weekday schedule, which is why
  a fixed schedule has no slack when a holiday closes the depot for three days.

Every number below is an assumption, is stated in ``README.md`` and travels into
``meta.json`` so a judge can check the model instead of trusting a screenshot.
"""

from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, asdict

from .rng import Rng

CATEGORIES: dict[str, dict] = {
    "general": {
        "label": "General waste",
        "bin_liters": 1000,
        "density_kg_per_l": 0.30,
        "kg_per_household_day": 1.50,
        "litter_factor": 1.0,
        "baseline_max_gap_days": 4,
        "hard_window_days": 5,
    },
    "food": {
        "label": "Food waste",
        "bin_liters": 240,
        "density_kg_per_l": 0.60,
        "kg_per_household_day": 0.55,
        "litter_factor": 1.8,  # odour, leachate, animal scavenging
        "baseline_max_gap_days": 3,
        "hard_window_days": 3,
    },
    "recycle": {
        "label": "Recyclables",
        "bin_liters": 660,
        "density_kg_per_l": 0.25,
        "kg_per_household_day": 0.55,
        "litter_factor": 0.4,  # wind-blown packaging, no leachate
        "baseline_max_gap_days": 7,
        "hard_window_days": 8,
    },
}

# Monday=0 ... Sunday=6
WEEKDAY_FACTOR = {
    "general": [1.00, 0.98, 0.97, 0.99, 1.03, 0.94, 0.91],
    "food": [1.00, 0.96, 0.97, 1.00, 1.08, 1.16, 1.13],
    "recycle": [1.00, 0.97, 0.96, 0.98, 1.05, 1.08, 1.03],
}

# December in Busan: food waste down a little, packaging up.
SEASON_FACTOR = {"general": 1.00, "food": 0.94, "recycle": 1.06}

NEIGHBOURHOODS = {
    "A": "Dangni-dong",
    "B": "Mora-dong",
    "C": "Hadan-dong",
    "D": "Sinpyeong-dong",
}

SITE_WORDS = [
    "Riverside", "Heights", "Green", "Harbor", "Sunrise",
    "Park", "Garden", "Central", "Blue", "Sky",
]

# Grid: 5 columns x 5 rows, 1.1 km apart, three cells left empty, jittered.
GRID_COLS = 5
GRID_ROWS = 5
GRID_SPACING_KM = 1.1
EMPTY_CELLS = {(1, 1), (3, 2), (0, 4)}


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    zone: str
    x: float
    y: float
    households: int


@dataclass(frozen=True)
class Bin:
    id: str
    site: str
    category: str
    capacity_kg: float
    capacity_l: int


def _zone_for(x: float, y: float, mid: float) -> str:
    if y >= mid:
        return "A" if x < mid else "B"
    return "D" if x < mid else "C"


def build_scenario(
    seed: int = 7,
    days: int = 28,
    warmup_days: int = 14,
    start_date: str = "2026-11-02",
) -> dict:
    """Return the full scenario, including the pre-generated arrival series.

    Arrivals are generated once, independent of any collection policy, so the
    baseline and Binwise runs face exactly the same rubbish.
    """
    rng = Rng(seed)
    total_days = warmup_days + days
    first_day = _dt.date.fromisoformat(start_date)

    width = (GRID_COLS - 1) * GRID_SPACING_KM
    height = (GRID_ROWS - 1) * GRID_SPACING_KM
    mid_x = width / 2.0
    mid_y = height / 2.0

    sites: list[Site] = []
    idx = 0
    for col in range(GRID_COLS):
        for row in range(GRID_ROWS):
            if (col, row) in EMPTY_CELLS:
                continue
            idx += 1
            x = col * GRID_SPACING_KM + rng.uniform(-0.22, 0.22)
            y = row * GRID_SPACING_KM + rng.uniform(-0.22, 0.22)
            households = int(round(rng.uniform(110, 250)))
            if idx % 7 == 0:  # a couple of large complexes
                households = int(round(households * 1.5))
            sites.append(
                Site(
                    id=f"S{idx:02d}",
                    name=f"{NEIGHBOURHOODS[_zone_for(x, y, mid_x)]} "
                    f"{rng.choice(SITE_WORDS)} {1 + idx % 4}",
                    zone=_zone_for(x, y, mid_x),
                    x=round(x, 3),
                    y=round(y, 3),
                    households=households,
                )
            )

    bins: list[Bin] = []
    bin_weights: dict[str, float] = {}
    site_cat_daily: dict[tuple[str, str], float] = {}
    for site in sites:
        for cat, meta in CATEGORIES.items():
            daily = site.households * meta["kg_per_household_day"]
            site_cat_daily[(site.id, cat)] = daily
            capacity_days = meta["baseline_max_gap_days"] + 0.9
            bin_capacity_kg = meta["bin_liters"] * meta["density_kg_per_l"]
            count = max(1, math.ceil(daily * capacity_days / bin_capacity_kg))
            for n in range(1, count + 1):
                bid = f"{site.id}-{cat[0].upper()}{n}"
                weight = rng.uniform(0.82, 1.18)
                bins.append(
                    Bin(
                        id=bid,
                        site=site.id,
                        category=cat,
                        capacity_kg=round(bin_capacity_kg, 1),
                        capacity_l=meta["bin_liters"],
                    )
                )
                bin_weights[bid] = weight

    # Daily arrivals per bin, in kg. Shared by every policy.
    weight_sum: dict[tuple[str, str], float] = {}
    for b in bins:
        key = (b.site, b.category)
        weight_sum[key] = weight_sum.get(key, 0.0) + bin_weights[b.id]

    arrivals: dict[str, list[float]] = {b.id: [] for b in bins}
    cat_of = {b.id: b.category for b in bins}
    for d in range(total_days):
        date = first_day + _dt.timedelta(days=d)
        dow = date.weekday()
        for b in bins:
            cat = b.category
            base = (
                site_cat_daily[(b.site, cat)]
                * bin_weights[b.id]
                / weight_sum[(b.site, cat)]
            )
            factor = (
                WEEKDAY_FACTOR[cat][dow]
                * SEASON_FACTOR[cat]
                * (1.0 + rng.gauss(0.0, 0.13))
            )
            if rng.random() < 0.004:  # moving day / clear-out
                factor *= rng.uniform(1.6, 2.2)
            arrivals[b.id].append(max(0.0, base * factor))

    holidays = []
    for offset, label in ((0, "Holiday closure day 1"),
                          (1, "Holiday closure day 2"),
                          (2, "Holiday closure day 3")):
        day_no = 12 + offset
        holidays.append(
            {
                "day": day_no,
                "date": (first_day + _dt.timedelta(days=warmup_days + day_no - 1)).isoformat(),
                "label": label,
            }
        )

    depot = {"id": "DEPOT", "name": "Saha transfer depot", "x": -0.9, "y": height + 0.8}

    return {
        "seed": seed,
        "days": days,
        "warmup_days": warmup_days,
        "start_date": start_date,
        "city": "Saha-gu, Busan (synthetic coordinates)",
        "depot": depot,
        "sites": [asdict(s) for s in sites],
        "bins": [asdict(b) for b in bins],
        "categories": CATEGORIES,
        "holidays": holidays,
        "arrivals": arrivals,
        "scenario_bounds": {"width": round(width, 2), "height": round(height, 2)},
    }


def site_lookup(scenario: dict) -> dict[str, dict]:
    return {s["id"]: s for s in scenario["sites"]}


def bins_by_site(scenario: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {s["id"]: [] for s in scenario["sites"]}
    for b in scenario["bins"]:
        out[b["site"]].append(b)
    return out
