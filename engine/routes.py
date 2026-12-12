"""Capacity- and time-constrained vehicle routing.

Both policies share this router, so the comparison in the dashboard isolates one
thing: which bins were sent to it. The baseline sends every bin that its fixed
weekday schedule says is due; Binwise sends only the bins its forecast says are
about to overflow.

Algorithm
---------
1. Clarke-Wright savings, with a merge accepted only if the merged route keeps
   the truck under its payload and inside its shift.
2. 2-opt improvement on every route.
3. If the savings solution needs more trucks than the depot has, the cheapest
   feasible pair of routes is merged; when no pair fits, the least urgent stop is
   left for tomorrow and the plan is rebuilt (that stop is reported as deferred,
   not silently dropped).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DETOUR_FACTOR = 1.15  # straight-line km -> street km in a dense district


@dataclass
class Stop:
    id: str
    x: float
    y: float
    demand_kg: float
    bins: int = 1
    priority: float = 0.0  # lower = more urgent


@dataclass
class Route:
    truck: int
    stops: list[str]
    km: float
    kg: float
    minutes: float
    seq: list[tuple[str, float, float]] = field(default_factory=list)


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1]) * DETOUR_FACTOR


def _matrix(points: list[tuple[float, float]]) -> list[list[float]]:
    n = len(points)
    return [[distance(points[i], points[j]) for j in range(n)] for i in range(n)]


def _route_km(route: list[int], dist: list[list[float]]) -> float:
    return sum(dist[route[i]][route[i + 1]] for i in range(len(route) - 1))


def _route_minutes(km: float, stop_count: int, bin_count: int, speed_kmh: float,
                   service_min: float, per_bin_min: float) -> float:
    return km / speed_kmh * 60.0 + stop_count * service_min + bin_count * per_bin_min


def _two_opt(route: list[int], dist: list[list[float]]) -> list[int]:
    """Classic 2-opt on an open depot->...->depot route (indices 0 and -1 fixed)."""
    best = route[:]
    improved = True
    while improved:
        improved = False
        n = len(best)
        for i in range(1, n - 2):
            for j in range(i + 1, n - 1):
                a, b = best[i - 1], best[i]
                c, d = best[j], best[j + 1]
                delta = dist[a][c] + dist[b][d] - dist[a][b] - dist[c][d]
                if delta < -1e-9:
                    best[i : j + 1] = reversed(best[i : j + 1])
                    improved = True
    return best


def _feasible(route: list[int], demand: list[float], bins: list[int],
              dist: list[list[float]], capacity: float, shift_min: float,
              speed_kmh: float, service_min: float, per_bin_min: float) -> bool:
    kg = sum(demand[i] for i in route if i != 0)
    if kg > capacity + 1e-9:
        return False
    km = _route_km(route, dist)
    stops = len(route) - 2
    n_bins = sum(bins[i] for i in route if i != 0)
    return _route_minutes(km, stops, n_bins, speed_kmh, service_min, per_bin_min) <= shift_min + 1e-9


def plan_routes(
    depot: tuple[float, float],
    stops: list[Stop],
    *,
    trucks: int,
    capacity_kg: float,
    shift_min: float,
    speed_kmh: float = 20.0,
    service_min: float = 6.0,
    per_bin_min: float = 0.9,
) -> tuple[list[Route], list[str]]:
    """Return feasible routes and the ids of stops that could not be served."""
    if trucks <= 0:
        return [], [s.id for s in stops]

    points = [depot] + [(s.x, s.y) for s in stops]
    dist = _matrix(points)
    index = {s.id: i + 1 for i, s in enumerate(stops)}
    demand = [0.0] + [s.demand_kg for s in stops]
    bin_count = [0] + [s.bins for s in stops]
    priority = {s.id: s.priority for s in stops}
    by_index = {i + 1: s for i, s in enumerate(stops)}

    def build(active_ids: list[str]) -> list[list[int]]:
        nodes = [index[i] for i in active_ids]
        routes: dict[int, list[int]] = {n: [0, n, 0] for n in nodes}
        owner: dict[int, int] = {n: n for n in nodes}
        saving_pairs = []
        for a_pos, i in enumerate(nodes):
            for j in nodes[a_pos + 1:]:
                saving_pairs.append((dist[0][i] + dist[0][j] - dist[i][j], i, j))
        saving_pairs.sort(key=lambda t: (-t[0], t[1], t[2]))
        for saving, i, j in saving_pairs:
            if saving <= 1e-6:
                break
            ri, rj = owner[i], owner[j]
            if ri == rj:
                continue
            ri_route, rj_route = routes[ri], routes[rj]
            merged: list[int] | None = None
            if ri_route[-2] == i and rj_route[1] == j:
                merged = ri_route[:-1] + rj_route[1:]
            elif ri_route[-2] == i and rj_route[-2] == j:
                merged = ri_route[:-1] + rj_route[::-1][1:]
            elif ri_route[1] == i and rj_route[1] == j:
                merged = ri_route[::-1][:-1] + rj_route[1:]
            elif ri_route[1] == i and rj_route[-2] == j:
                merged = ri_route[::-1][:-1] + rj_route[::-1][1:]
            if merged is None:
                continue
            if not _feasible(merged, demand, bin_count, dist, capacity_kg, shift_min,
                             speed_kmh, service_min, per_bin_min):
                continue
            del routes[ri]
            del routes[rj]
            new_key = i
            routes[new_key] = merged
            for node in merged:
                if node != 0:
                    owner[node] = new_key
        return list(routes.values())

    active = [s.id for s in stops]
    unserved: list[str] = []
    routes: list[list[int]] = []
    for _ in range(len(stops) + 1):
        raw = build(active)
        failed = {
            tuple(r) for r in raw
            if not _feasible(r, demand, bin_count, dist, capacity_kg, shift_min,
                             speed_kmh, service_min, per_bin_min)
        }
        feasible_routes = [r for r in raw if tuple(r) not in failed]
        for r in raw:
            if tuple(r) in failed:
                for node in r:
                    if node != 0 and by_index[node].id in active:
                        active.remove(by_index[node].id)
                        unserved.append(by_index[node].id)

        if len(feasible_routes) <= trucks:
            routes = feasible_routes
            break

        # Too many routes for the fleet: merge the cheapest feasible pair.
        best = None
        for a_pos in range(len(feasible_routes)):
            for b_pos in range(a_pos + 1, len(feasible_routes)):
                left, right = feasible_routes[a_pos], feasible_routes[b_pos]
                base = _route_km(left, dist) + _route_km(right, dist)
                for tail in (left, left[::-1]):
                    for head in (right, right[::-1]):
                        cand = tail[:-1] + head[1:]
                        if not _feasible(cand, demand, bin_count, dist, capacity_kg,
                                         shift_min, speed_kmh, service_min, per_bin_min):
                            continue
                        cost = _route_km(cand, dist) - base
                        if best is None or cost < best[0]:
                            best = (cost, a_pos, b_pos)
        if best is None:
            widest = max(feasible_routes, key=lambda r: (
                sum(priority[by_index[n].id] for n in r if n != 0), len(r)))
            candidate = max((n for n in widest if n != 0),
                            key=lambda n: priority[by_index[n].id])
            active.remove(by_index[candidate].id)
            unserved.append(by_index[candidate].id)
            continue
        _, a_pos, b_pos = best
        merged = feasible_routes[a_pos][:-1] + feasible_routes[b_pos][1:]
        feasible_routes[a_pos] = merged
        feasible_routes.pop(b_pos)
        routes = feasible_routes
        break

    # Improve and materialise.
    result: list[Route] = []
    for r in routes:
        improved = _two_opt(r, dist)
        km = _route_km(improved, dist)
        stops_seq = [by_index[n].id for n in improved if n != 0]
        kg = sum(demand[n] for n in improved if n != 0)
        minutes = _route_minutes(km, len(stops_seq),
                                 sum(bin_count[n] for n in improved if n != 0),
                                 speed_kmh, service_min, per_bin_min)
        result.append(Route(truck=0, stops=stops_seq, km=round(km, 3),
                            kg=round(kg, 1), minutes=round(minutes, 1)))

    result.sort(key=lambda r: (-r.km, r.stops[0] if r.stops else ""))
    for i, route in enumerate(result):
        route.truck = i
    return result, unserved
