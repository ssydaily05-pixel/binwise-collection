"""The two collection policies that Binwise compares.

``BaselinePlanner`` is today's practice: a fixed weekday calendar per zone and
per waste stream, and every bin at every site on that round is emptied whether it
is full or not. It is not a strawman - the routes it builds use exactly the same
optimiser as Binwise, so any distance Binwise saves comes from *choosing* stops,
not from a better tour.

``BinwisePlanner`` looks at the forecast every morning and sends trucks only to
bins that will overflow before they get another chance, plus a small pull-forward
when a public holiday will close the depot, plus a hygiene window per stream.
When a truck is already in a bin yard it empties the bins that are more than half
full, because the marginal cost of one more bin is about a minute.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .forecast import FillForecaster
from .routes import Route, Stop, plan_routes

# Fixed weekday calendar, Monday=0. This is the shape of a real 구역별 수거 요일표.
BASELINE_SCHEDULE: dict[tuple[str, str], list[int]] = {
    ("A", "general"): [0, 3],
    ("B", "general"): [0, 3],
    ("C", "general"): [1, 4],
    ("D", "general"): [1, 4],
    ("A", "food"): [0, 2, 4],
    ("B", "food"): [1, 3, 5],
    ("C", "food"): [0, 2, 4],
    ("D", "food"): [1, 3, 5],
    ("A", "recycle"): [1],
    ("B", "recycle"): [2],
    ("C", "recycle"): [3],
    ("D", "recycle"): [4],
}

# Yard-consolidation threshold: a truck already at the yard tops up bins this full.
CONSOLIDATION_FILL = 0.55

# Sector batching: on odd scored days the fleet stays in two of the four zones,
# so that trips are short. Any bin that cannot wait for its zone day is still
# collected (urgency always beats batching).
ZONE_PAIRS = (("A", "B"), ("C", "D"))
SOFT_REASONS = {"window", "high"}

REASON_TEXT = {
    "over": "already at capacity",
    "urgent": "forecast to overflow today",
    "pre": "pre-holiday pull-forward",
    "window": "maximum days between pickups reached",
    "high": "high fill",
    "onsite": "truck already at this yard",
    "ok": "no pickup needed",
    "deferred": "deferred: fleet ran out of capacity/time",
}


@dataclass(frozen=True)
class FleetParams:
    trucks: int = 4
    capacity_kg: float = 6000.0
    shift_min: float = 480.0
    speed_kmh: float = 20.0
    service_min_per_stop: float = 6.0
    per_bin_min: float = 0.9


@dataclass
class Context:
    scenario: dict
    idx: int                  # absolute day index (warmup included)
    day: int                  # scoring day number, <= 0 during warmup
    date: object
    dow: int
    mass: dict[str, float]
    last_collected: dict[str, int | None]
    forecaster: FillForecaster
    closed: set[int]          # absolute indices when the depot is shut
    fleet: FleetParams
    sites: dict[str, dict]
    bins_by_site: dict[str, list[dict]]
    categories: dict[str, dict]

    def days_since(self, bin_id: str) -> int:
        last = self.last_collected.get(bin_id)
        if last is None:
            return 99
        return self.idx - last

    def closed_gap_ahead(self) -> int:
        """How many consecutive closed days start tomorrow."""
        gap = 0
        probe = self.idx + 1
        while probe in self.closed:
            gap += 1
            probe += 1
        return gap


@dataclass
class Plan:
    routes: list[Route] = field(default_factory=list)
    collected: dict[str, str] = field(default_factory=dict)   # bin -> site
    decisions: dict[str, list] = field(default_factory=dict)  # bin -> [action, reason, dtf]
    deferred: list[str] = field(default_factory=list)

    @property
    def km(self) -> float:
        return sum(r.km for r in self.routes)

    @property
    def minutes(self) -> float:
        return sum(r.minutes for r in self.routes)

    @property
    def visits(self) -> int:
        return sum(len(r.stops) for r in self.routes)


def _routes_for(ctx: Context, picks: dict[str, list[dict]], priorities: dict[str, float]):
    stops: list[Stop] = []
    for site_id, bins in picks.items():
        if not bins:
            continue
        site = ctx.sites[site_id]
        stops.append(
            Stop(
                id=site_id,
                x=site["x"],
                y=site["y"],
                demand_kg=sum(ctx.mass[b["id"]] for b in bins),
                bins=len(bins),
                priority=priorities.get(site_id, 0.0),
            )
        )
    fleet = ctx.fleet
    return plan_routes(
        (ctx.scenario["depot"]["x"], ctx.scenario["depot"]["y"]),
        stops,
        trucks=fleet.trucks,
        capacity_kg=fleet.capacity_kg,
        shift_min=fleet.shift_min,
        speed_kmh=fleet.speed_kmh,
        service_min=fleet.service_min_per_stop,
        per_bin_min=fleet.per_bin_min,
    )


class BaselinePlanner:
    """Fixed weekday calendar, empty every bin on the round."""

    name = "baseline"

    def decide(self, ctx: Context) -> Plan:
        plan = Plan()
        if ctx.idx in ctx.closed:
            for bin_id in ctx.mass:
                plan.decisions[bin_id] = ["skip", "closed", None]
            return plan

        picks: dict[str, list[dict]] = {}
        for site_id, bins in ctx.bins_by_site.items():
            zone = ctx.sites[site_id]["zone"]
            due = []
            for b in bins:
                cat = b["category"]
                if ctx.dow in BASELINE_SCHEDULE.get((zone, cat), []):
                    due.append(b)
            if due:
                picks[site_id] = due

        priorities = {
            site_id: -min(ctx.days_since(b["id"]) for b in bins)
            for site_id, bins in picks.items()
        }
        routes, unserved = _routes_for(ctx, picks, priorities)
        routed_sites = {s for r in routes for s in r.stops}
        for site_id, bins in picks.items():
            if site_id not in routed_sites:
                continue
            for b in bins:
                cap = b["capacity_kg"]
                plan.collected[b["id"]] = site_id
                plan.decisions[b["id"]] = [
                    "collect",
                    "scheduled",
                    round(ctx.mass[b["id"]] / cap, 2),
                ]
        for bin_id in ctx.mass:
            plan.decisions.setdefault(bin_id, ["skip", "not_due", None])
        plan.deferred = unserved
        plan.routes = [r for r in routes if r.stops]
        return plan


class BinwisePlanner:
    """Forecast-driven planner with holiday pull-forward and yard consolidation."""

    name = "binwise"

    def decide(self, ctx: Context) -> Plan:
        plan = Plan()
        if ctx.idx in ctx.closed:
            for bin_id in ctx.mass:
                plan.decisions[bin_id] = ["skip", "closed", None]
            return plan

        gap = ctx.closed_gap_ahead()
        fc = ctx.forecaster
        focus = ZONE_PAIRS[max(ctx.day, 0) % 2]
        selected: dict[str, list[dict]] = {}
        reasons: dict[str, str] = {}
        dtf: dict[str, float] = {}

        for site_id, bins in ctx.bins_by_site.items():
            for b in bins:
                bin_id, cap = b["id"], b["capacity_kg"]
                mass = ctx.mass[bin_id]
                fill = mass / cap if cap else 0.0
                days_full = fc.days_to_full(bin_id, mass, cap, ctx.dow)
                dtf[bin_id] = round(days_full, 1)
                window = ctx.categories[b["category"]]["hard_window_days"]
                since = ctx.days_since(bin_id)

                reason = None
                if fill >= 0.995:
                    reason = "over"
                elif days_full < 1.0:
                    reason = "urgent"
                elif gap >= 1 and days_full <= 1.0 + gap:
                    reason = "pre"
                elif since >= window - 1:
                    # Hygiene rule: food waste must not sit longer than two days,
                    # general waste four, recyclables seven.
                    reason = "window"
                elif fill >= 0.85:
                    reason = "high"

                if reason in SOFT_REASONS and ctx.sites[site_id]["zone"] not in focus:
                    reason = None  # wait for this zone's day; the trip stays short

                if reason is None:
                    plan.decisions[bin_id] = ["skip", "ok", dtf[bin_id]]
                    continue
                selected.setdefault(site_id, []).append(b)
                reasons[bin_id] = reason

        # Yard consolidation: once a truck is at the yard, top up the half-full bins.
        for site_id, bins in list(selected.items()):
            chosen = {b["id"] for b in bins}
            for b in ctx.bins_by_site[site_id]:
                if b["id"] in chosen:
                    continue
                fill = ctx.mass[b["id"]] / b["capacity_kg"] if b["capacity_kg"] else 0.0
                if fill >= CONSOLIDATION_FILL:
                    bins.append(b)
                    reasons[b["id"]] = "onsite"

        priorities = {}
        for site_id, bins in selected.items():
            site_urgency = min(dtf[b["id"]] for b in bins)
            priorities[site_id] = site_urgency

        routes, unserved = _routes_for(ctx, selected, priorities)
        routed_sites = {s for r in routes for s in r.stops}
        for site_id, bins in selected.items():
            served = site_id in routed_sites
            for b in bins:
                if served:
                    plan.collected[b["id"]] = site_id
                    plan.decisions[b["id"]] = ["collect", reasons[b["id"]], dtf[b["id"]]]
                else:
                    plan.decisions[b["id"]] = ["deferred", "deferred", dtf[b["id"]]]

        # Anything the fleet could not reach stays at the top of tomorrow's list.
        for bin_id in unserved:
            for site_id, bins in selected.items():
                if any(b["id"] == bin_id for b in bins):
                    plan.decisions[bin_id] = ["deferred", "deferred", dtf.get(bin_id)]
                    break
        plan.deferred = unserved
        plan.routes = [r for r in routes if r.stops]
        return plan
