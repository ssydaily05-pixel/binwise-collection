"""Engine tests. Run with:  python3 -m unittest discover -s tests -v"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import cli, kpi  # noqa: E402
from engine.forecast import FillForecaster  # noqa: E402
from engine.planners import (  # noqa: E402
    BASELINE_SCHEDULE,
    BaselinePlanner,
    BinwisePlanner,
    Context,
    FleetParams,
)
from engine.rng import Rng  # noqa: E402
from engine.routes import Stop, plan_routes  # noqa: E402
from engine.scenario import build_scenario, bins_by_site, site_lookup  # noqa: E402
from engine.simulate import run  # noqa: E402


class RngTests(unittest.TestCase):
    def test_reproducible(self):
        a = [Rng(42).next_u64() for _ in range(3)]
        b = [Rng(42).next_u64() for _ in range(3)]
        self.assertEqual(a, b)
        self.assertNotEqual(a, [Rng(43).next_u64() for _ in range(1)] * 3)

    def test_uniform_bounds(self):
        rng = Rng(7)
        draws = [rng.random() for _ in range(2000)]
        self.assertTrue(all(0.0 <= d < 1.0 for d in draws))
        self.assertAlmostEqual(sum(draws) / len(draws), 0.5, delta=0.03)

    def test_gauss_and_poisson_moments(self):
        rng = Rng(11)
        draws = [rng.gauss(5.0, 2.0) for _ in range(20000)]
        self.assertAlmostEqual(sum(draws) / len(draws), 5.0, delta=0.1)
        pois = [rng.poisson(4.0) for _ in range(4000)]
        self.assertAlmostEqual(sum(pois) / len(pois), 4.0, delta=0.3)


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = build_scenario(seed=7, days=28)

    def test_shape(self):
        self.assertEqual(len(self.scenario["sites"]), 22)
        self.assertGreater(len(self.scenario["bins"]), 200)
        self.assertEqual(self.scenario["days"], 28)
        self.assertEqual([h["day"] for h in self.scenario["holidays"]], [12, 13, 14])

    def test_every_site_has_three_streams(self):
        for site in self.scenario["sites"]:
            cats = {b["category"] for b in self.scenario["bins"] if b["site"] == site["id"]}
            self.assertEqual(cats, {"general", "food", "recycle"})

    def test_deterministic_and_plausible_tonnage(self):
        again = build_scenario(seed=7, days=28)
        self.assertEqual(self.scenario["arrivals"], again["arrivals"])
        total_kg = sum(sum(v) for v in self.scenario["arrivals"].values())
        households = sum(s["households"] for s in self.scenario["sites"])
        days = self.scenario["days"] + self.scenario["warmup_days"]
        per_household_day = total_kg / households / days
        self.assertGreater(per_household_day, 2.0)
        self.assertLess(per_household_day, 3.3)

    def test_bin_capacity_matches_container(self):
        for b in self.scenario["bins"]:
            meta = self.scenario["categories"][b["category"]]
            self.assertAlmostEqual(
                b["capacity_kg"], meta["bin_liters"] * meta["density_kg_per_l"], places=1
            )


class ForecastTests(unittest.TestCase):
    def test_learns_weekday_pattern(self):
        fc = FillForecaster()
        pattern = [10.0, 10.0, 10.0, 10.0, 12.0, 18.0, 16.0]
        for week in range(6):
            for dow in range(7):
                fc.observe("B1", dow, pattern[dow])
        for dow, expected in enumerate(pattern):
            self.assertAlmostEqual(fc.rate("B1", dow), expected, delta=expected * 0.12)
        # The shrink-to-mean prior costs accuracy on the first week only.
        self.assertLess(fc.wape, 0.15)

    def test_days_to_full(self):
        fc = FillForecaster()
        for _ in range(14):
            fc.observe("B2", 0, 10.0)
        self.assertEqual(fc.days_to_full("B2", 100.0, 100.0, 0), 0.0)
        self.assertAlmostEqual(fc.days_to_full("B2", 0.0, 100.0, 0), 10.0, delta=0.6)
        self.assertGreater(
            fc.days_to_full("B2", 50.0, 100.0, 0),
            fc.days_to_full("B2", 80.0, 100.0, 0),
        )

    def test_fill_after_is_monotonic(self):
        fc = FillForecaster({"B3": 5.0})
        values = [fc.fill_after("B3", 10.0, 100.0, 2, k) for k in range(5)]
        self.assertEqual(values, sorted(values))


class RoutingTests(unittest.TestCase):
    def _stops(self, n=24, demand=200.0):
        return [
            Stop(id=f"S{i:02d}", x=(i % 6) * 1.1, y=(i // 6) * 1.1, demand_kg=demand,
                 bins=2, priority=i * 0.1)
            for i in range(n)
        ]

    def test_capacity_and_time_respected(self):
        stops = self._stops()
        routes, unserved = plan_routes((0.0, 0.0), stops, trucks=4, capacity_kg=2000.0,
                                       shift_min=480.0)
        served = [s for r in routes for s in r.stops]
        self.assertEqual(len(served), len(set(served)))
        self.assertEqual(set(served) | set(unserved), {s.id for s in stops})
        for route in routes:
            self.assertLessEqual(route.kg, 2000.0 + 1e-6)
            self.assertLessEqual(route.minutes, 480.0 + 1e-6)

    def test_overweight_stop_is_deferred(self):
        stops = [Stop(id="BIG", x=1.0, y=1.0, demand_kg=9999.0)]
        routes, unserved = plan_routes((0.0, 0.0), stops, trucks=2, capacity_kg=1000.0,
                                       shift_min=480.0)
        self.assertEqual(routes, [])
        self.assertEqual(unserved, ["BIG"])

    def test_no_trucks_means_nothing_served(self):
        routes, unserved = plan_routes((0.0, 0.0), self._stops(5), trucks=0,
                                       capacity_kg=5000.0, shift_min=480.0)
        self.assertEqual(routes, [])
        self.assertEqual(len(unserved), 5)

    def test_improves_on_naive_order(self):
        stops = self._stops(12)
        routes, _ = plan_routes((0.0, 0.0), stops, trucks=1, capacity_kg=10_000.0,
                                shift_min=1000.0)
        self.assertEqual(len(routes), 1)
        naive = [s.id for s in stops]
        by_id = {s.id: s for s in stops}
        naive_km = 0.0
        pts = [(0.0, 0.0)] + [(by_id[i].x, by_id[i].y) for i in naive] + [(0.0, 0.0)]
        for a, b in zip(pts, pts[1:]):
            naive_km += ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 * 1.15
        self.assertLess(routes[0].km, naive_km)


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = build_scenario(seed=7, days=28)
        cls.sites = site_lookup(cls.scenario)
        cls.by_site = bins_by_site(cls.scenario)

    def _context(self, idx, day, closed=()):
        import datetime as dt

        dow = (dt.date.fromisoformat(self.scenario["start_date"]) + dt.timedelta(days=idx)).weekday()
        return Context(
            scenario=self.scenario,
            idx=idx,
            day=day,
            date=None,
            dow=dow,
            mass={b["id"]: b["capacity_kg"] * 0.2 for b in self.scenario["bins"]},
            last_collected={b["id"]: idx - 1 for b in self.scenario["bins"]},
            forecaster=FillForecaster({b["id"]: b["capacity_kg"] / 5 for b in self.scenario["bins"]}),
            closed=set(closed),
            fleet=FleetParams(),
            sites=self.sites,
            bins_by_site=self.by_site,
            categories=self.scenario["categories"],
        )

    def test_closed_day_collects_nothing(self):
        idx = self.scenario["warmup_days"] + 11  # first holiday day
        plan = BaselinePlanner().decide(self._context(idx, 12, closed={idx}))
        self.assertEqual(plan.collected, {})
        self.assertEqual(plan.routes, [])

    def test_baseline_only_visits_due_streams(self):
        idx = self.scenario["warmup_days"] + 1  # day 2
        ctx = self._context(idx, 2)
        plan = BaselinePlanner().decide(ctx)
        bed = {b["id"]: b for b in self.scenario["bins"]}
        for bin_id in plan.collected:
            site = self.sites[bed[bin_id]["site"]]
            dow = ctx.dow
            self.assertIn(dow, BASELINE_SCHEDULE[(site["zone"], bed[bin_id]["category"])])

    def test_binwise_pulls_collections_forward_before_a_closure(self):
        eve = self.scenario["warmup_days"] + 10  # day 11, depot shuts tomorrow
        ctx = self._context(eve, 11, closed={eve + 1, eve + 2, eve + 3})
        plan = BinwisePlanner().decide(ctx)
        reasons = {v[1] for v in plan.decisions.values()}
        self.assertIn("pre", reasons)

    def test_binwise_ignores_bins_that_are_barely_used(self):
        ctx = self._context(self.scenario["warmup_days"], 1)
        ctx.last_collected = {b["id"]: ctx.idx for b in self.scenario["bins"]}
        ctx.mass = {b["id"]: 0.0 for b in self.scenario["bins"]}
        plan = BinwisePlanner().decide(ctx)
        self.assertEqual(plan.collected, {})


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = build_scenario(seed=7, days=16)
        cls.baseline = run(cls.scenario, "baseline", record_decisions=False)
        cls.binwise = run(cls.scenario, "binwise")

    def test_one_record_per_scored_day(self):
        self.assertEqual(len(self.baseline["daily"]), 16)
        self.assertEqual(len(self.binwise["daily"]), 16)
        self.assertEqual(self.binwise["daily"][0]["day"], 1)
        for record in self.binwise["daily"]:
            self.assertEqual(len(record["fills"]), len(self.scenario["bins"]))

    def test_binwise_reduces_overflow_and_distance(self):
        b, w = self.baseline["kpis"], self.binwise["kpis"]
        self.assertLess(w["overflow_bin_days"], b["overflow_bin_days"] * 0.6)
        self.assertLess(w["overflow_kg"], b["overflow_kg"])
        self.assertLess(w["km"], b["km"])
        self.assertLess(w["visits"], b["visits"])

    def test_deterministic(self):
        again = run(self.scenario, "binwise")
        self.assertEqual(again["kpis"], self.binwise["kpis"])

    def test_collected_mass_is_plausible(self):
        warm = self.scenario["warmup_days"]
        generated = sum(
            sum(v[warm: warm + 16]) for v in self.scenario["arrivals"].values()
        )
        collected = self.binwise["kpis"]["collected_t"] * 1000
        # Some waste is still sitting in bins at the end of the window.
        self.assertAlmostEqual(collected / generated, 1.0, delta=0.15)

    def test_forecast_error_is_reported(self):
        self.assertGreater(self.binwise["kpis"]["forecast_wape"], 0.0)
        self.assertLess(self.binwise["kpis"]["forecast_wape"], 0.25)


class KpiTests(unittest.TestCase):
    def test_cost_model(self):
        cost = kpi.cost_model(320.0, 8.0)
        self.assertAlmostEqual(cost["fuel_l"], 100.0)
        self.assertAlmostEqual(cost["total_krw"], 100 * 1650 + 8 * 24000)
        self.assertAlmostEqual(cost["co2_kg"], 268.0)

    def test_pct_change(self):
        self.assertAlmostEqual(kpi.pct_change(100, 80), -20.0)
        self.assertEqual(kpi.pct_change(0, 0), 0.0)

    def test_compare_shape(self):
        out = kpi.compare({"km": 100, "cost_krw": 10}, {"km": 90, "cost_krw": 12})
        self.assertEqual(out["km"]["change_pct"], -10.0)
        self.assertEqual(out["cost_krw"]["delta"], 2)


class ExportTests(unittest.TestCase):
    def test_build_writes_dashboard_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = cli.build(tmp, seed=7, days=16)
            for name in ("meta.json", "scenario.json", "runs.json", "summary.json"):
                self.assertTrue(os.path.exists(os.path.join(tmp, name)), name)
            meta = json.load(open(os.path.join(tmp, "meta.json")))
            self.assertGreaterEqual(len(meta["assumptions"]), 5)
            runs = json.load(open(os.path.join(tmp, "runs.json")))
            self.assertEqual(len(runs["binwise"]["daily"]), 16)
            self.assertNotIn("decisions", runs["baseline"]["daily"][0])
            self.assertIn("decisions", runs["binwise"]["daily"][-1])
            self.assertLess(
                result["binwise"]["overflow_bin_days"], result["baseline"]["overflow_bin_days"]
            )
            summary = json.load(open(os.path.join(tmp, "summary.json")))
            self.assertEqual([s["trucks"] for s in summary["sweep"]], [2, 3, 4, 5, 6])


if __name__ == "__main__":
    unittest.main()
