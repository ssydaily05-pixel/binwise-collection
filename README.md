# Binwise

**Forecast-driven waste collection planning for apartment districts.**
Binwise reads one fill level per bin each morning, works out which bins will
overflow before a truck can come back, and plans the shortest set of trips that
keeps them from spilling — including when a public holiday shuts the depot for
three days.

Built for **Arbiter Hacks V1 — Theme Track: Rethinking Waste**.

Console: **https://ssydaily05-pixel.github.io/binwise-collection/** (live, GitHub Pages)
— or open `binwise.html` (single file, no server) or `site/index.html` through any
static server.

Repository: https://github.com/ssydaily05-pixel/binwise-collection

---

## The result in one table

28 days, one synthetic district of 22 apartment yards and 308 bins, the same 4
trucks, the same waste, two policies. The only difference is *which bins the
trucks are sent to*.

| Metric | Fixed weekday calendar | Binwise | Change |
|---|---:|---:|---:|
| Yard-days over capacity | 461 | **126** | **−72.7%** |
| Waste spilled to the street | 10,790 kg | **2,625 kg** | **−75.7%** |
| Odour / litter-weighted spill | 8,839 kg | **3,578 kg** | **−59.5%** |
| Truck distance | 972.1 km | **931.1 km** | **−4.2%** |
| Truck-hours | 119.7 h | **109.4 h** | **−8.6%** |
| Site-visits | 395 | **278** | **−29.6%** |
| Fleet cost | ₩3,374,868 ($2,446) | **₩3,104,919 ($2,250)** | **−8.0%** |
| CO₂ | 814 kg | **780 kg** | **−4.2%** |
| Waste collected | 314 t | 314 t | – |
| Service level (bin-days under capacity) | 94.6% | **98.5%** | +3.9 pt |

Forecast error: one-day-ahead weight forecast is off by **11.9%** (WAPE) across
8,624 bin-days.

These are the numbers the dashboard prints, produced by
`python3 -m engine.cli build` from seed 7. Nothing is hand-entered.

![Bins over capacity each morning, baseline vs Binwise](docs/figures/daily-overflow.png)

![Change against the fixed calendar](docs/figures/impact-summary.png)

![Fleet curve: how many trucks the district needs](docs/figures/fleet-curve.png)

*Figures are plotted from `site/data/*.json` by `python3 tools/make_figures.py`
(matplotlib), not screenshots of the console.*

**Not a lucky seed.** `python3 -m engine.cli seeds` replays both policies on six
different districts: overflow falls by **63–73%**, distance by **2.5–6.9%** and
cost by **6.5–9.0%** in every one of them.

---

## Why this is a waste problem and not a dashboard problem

Every overflowing yard bin is a small spill that nobody is dispatched for:
bags on the pavement, food leachate in the storm drain, recycling that becomes
contaminated and goes to landfill instead of a mill. Cities already own the
trucks and the bins; the miss is *timing*. A fixed weekday calendar empties
half-empty bins on Monday and then leaves a full one sitting until Thursday,
and a holiday turns that into four days without a pickup.

Binwise attacks that specific failure:

1. **Forecast per bin.** One reading a day, per-weekday arrival rates, shrunk
   towards the bin's own average so one moving-day spike does not distort the
   plan.
2. **Decide on risk, not on the calendar.** A bin is collected when it will
   overflow before its next chance, when a depot closure is coming, or when its
   hygiene window is up. Otherwise it is left alone.
3. **Spend the savings on the bins that need it.** Skipping half-empty bins pays
   for the extra trips to the busy ones; trips are batched by zone, and when the
   fleet runs out of capacity the least urgent stop is deferred to tomorrow and
   counted, never silently dropped.

**How you would measure whether it worked:** yard-days over capacity (the share
of bin-days where a bin is at 100% at the morning reading) and kilograms spilled
per bin-day, alongside distance, truck-hours and cost per tonne collected — the
first two are the outcome, the last three prove you did not buy the outcome by
running trucks empty. All five are on the Impact tab, and the repo reproduces
them from a fixed seed.

---

## Run it

No dependencies, Python 3.10+, standard library only.

```bash
python3 -m engine.cli build --out site/data     # simulate, write JSON, print the table
python3 -m engine.cli standalone                # rebuild binwise.html (single file)
python3 -m unittest discover -s tests -v        # 27 engine tests
python3 tools/smoke_ui.py                       # 16 dashboard checks (needs: pip install quickjs)
python3 -m http.server 8080                     # then open site/index.html
```

`binwise.html` is the whole console in one file: open it by double-click, no
server and no network.

## How a morning is planned

```
 fill readings + pickup tickets          (one row per bin per day)
            │
            ▼
   FillForecaster ── per-bin × weekday rate, shrunk to the bin mean
            │         → "days until this bin is full"
            ▼
   BinwisePlanner ── over capacity? overflows today? depot shut tomorrow?
            │        hygiene window up? otherwise leave it
            ▼
   yard consolidation ── the truck is here anyway: take the >55% bins too
            ▼
   Router ── Clarke-Wright savings + 2-opt, payload & shift constrained
            │        too many routes for the fleet → merge, else defer
            ▼
   Routes for today  +  a per-bin decision log with the reason
```

| Decision reason | When it fires |
|---|---|
| `over` | the bin is at capacity now |
| `urgent` | forecast says it overflows before the end of today |
| `pre` | a depot closure starts tomorrow and the bin would not survive the gap |
| `window` | maximum days between pickups for that stream (food 2, general 4, recyclable 7) |
| `high` | ≥85% full on a zone day |
| `onsite` | a truck is already emptying this yard and the bin is ≥55% full |
| *(skip)* | nothing above — the bin waits |

Sector batching keeps trips short: on alternate days the fleet stays in two of
the four zones, and only an urgent or pre-holiday bin pulls it out of its zone.

## What the baseline is

A competent incumbent, not a strawman: the same router, the same 4 trucks, the
same containers, on the weekday calendar a Korean district actually runs
(general 2×/week, food 3×/week, recyclables 1×/week), emptying every bin on the
round. Its routes are optimised too. Binwise's savings come from choosing stops,
not from touring them better.

## Metrics, defined

* **Yard-day over capacity** — a bin whose morning reading is at or above 100% of
  its capacity. Waste that spills is removed from the bin, so the same kilogram
  is not counted twice on following days.
* **Spilled waste** — kilograms above capacity on those days.
* **Odour / litter-weighted spill** — spill weighted by stream: food ×1.8,
  general ×1.0, recyclables ×0.4.
* **Service level** — 1 − (bin-days over capacity / all bin-days).
* **Cost** — diesel ₩1,650/L at 3.2 km/L plus crew ₩24,000/h; CO₂ 2.68 kg/L;
  ₩1,380 = US$1.

## Data

Everything is **synthetic and seeded** — no real addresses, no personal data,
no third-party datasets. Container sizes, bulk densities, per-household
generation and weekend swings follow Korean apartment-round practice; the
district layout is a 5×5 grid of 1.1 km blocks with a depot on the edge. The
full assumption list is on the dashboard's *Method & data* tab and in
`engine/scenario.py`.

A three-day depot closure (days 12–14) is the stress test. The waste of the whole
window is generated once, before either policy runs, so both policies face
exactly the same arrivals — the comparison isolates the policy.

## Repository layout

```
engine/            simulation, forecaster, router, planners, CLI (stdlib only)
  scenario.py      synthetic district + the seeded arrival series
  forecast.py      per-bin weekday rate model → days-to-full
  routes.py        Clarke-Wright savings + 2-opt, payload/shift feasibility
  planners.py      baseline calendar vs Binwise rules
  simulate.py      28 scored days, 14 warm-up days, per-day scoring
  kpi.py           cost model and comparison helpers
  cli.py           writes site/data/*.json and binwise.html
tests/             27 unittest cases (rng, scenario, forecast, routing, policy, export)
tools/smoke_ui.py  16 headless checks of the dashboard (incl. the single-file build)
site/              the console (vanilla JS, no framework, no build step)
binwise.html       the console inlined into one file
```

## Tests

```
$ python3 -m unittest discover -s tests
Ran 27 tests in 0.4s
OK

$ python3 tools/smoke_ui.py
all 16 dashboard checks passed
```

The engine tests assert the things that would quietly break the claim:
reproducibility from a seed, container capacity matching the container, route
payload and shift feasibility, no duplicate or dropped stops, forecasts staying
inside a sane error band, and Binwise beating the baseline on overflow, distance
and visits on the same arrivals. `tools/smoke_ui.py` runs `site/app.js` in a
JavaScript engine against a stubbed DOM and checks that the KPI cards, map,
timeline, policy toggle and impact tables actually render.

## Limits — what this does not claim

* No real sensor feed: the simulator *is* the sensor. The forecaster sees only
  what a real system would (a daily reading plus pickup tickets), but it has
  never met a noisy municipal dataset.
* Not modelled: bin weight errors, illegal dumping, missed readings, recycling
  contamination, transfer-station queueing, driver break rules, crew
  availability.
* The district is small (22 yards, 308 bins). A real district is 10–50× larger;
  the savings algorithm is O(n²) per merges pass, which is fine at a few
  thousand stops but would want clustering first.
* Feasibility is argued from the cost model and the fleet curve, not measured
  in a live depot.

## Next

Bin weight sensors or NFC pickup tickets on existing trucks → same forecaster.
Two weeks of history per bin → the priors disappear. Contamination-aware
sorting hints at the point of disposal, and a crew-facing app that shows the
decision reason for each stop, are the two features that would earn the
forecast on the street.

## License

MIT — see `LICENSE`. Copyright (c) 2026 ssydaily05-pixel.
