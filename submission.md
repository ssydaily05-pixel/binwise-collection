# Devpost submission copy — Binwise (Arbiter Hacks V1, Theme Track: Rethinking Waste)

Paste the section below into **About the project**. Fields are filled in the order
Devpost asks for them.

- **Project name:** Binwise: Predictive Waste Collection
- **Elevator pitch:** Binwise forecasts each apartment bin's fill level from collection history, then routes the smallest fleet that keeps every bin from overflowing — fewer truck-km, less litter, same crew.
- **Track:** Theme — Rethinking Waste
- **Try it out:** https://github.com/ssydaily05-pixel/binwise-collection (code) · https://ssydaily05-pixel.github.io/binwise-collection/ (live console) · https://ssydaily05-pixel.github.io/binwise-collection/binwise.html (single file, opens offline)
- **Built with:** Python · JavaScript · HTML5 Canvas · Clarke-Wright savings algorithm · 2-opt · time-series forecasting · GitHub Pages
- **Demo video:** `<YouTube URL>` (2–3 min, public)

---

## About the project

### Inspiration

A Korean apartment district empties general waste on Monday and Thursday, food
waste three times a week, recyclables once. That calendar is fixed before anyone
knows how full the bins are. So on Monday the truck empties bins that are 30%
full, and on Wednesday a bin in the next block sits at 118% with bags on the
pavement — nobody is dispatched, because the calendar says it is not its day.

We wanted to know how much of a district's litter is not a truck shortage but a
*timing* mistake, and whether one day of history per bin is enough to fix it.

### What it does

Binwise is a planning engine plus an operations console for a district's waste
round.

Each morning it takes one fill reading per bin (a sensor value, or the weight on
a pickup ticket), learns the arrival rate for that bin per weekday, and turns it
into "days until this bin is full". Then it decides:

- **collect** if the bin overflows before its next chance,
- **collect early** if a public holiday will close the depot and the bin cannot
  survive the gap,
- **collect** if the hygiene window for that stream is up (food 2 days, general 4,
  recyclables 7),
- **skip otherwise**, and use the saved time on the bins that actually need it.

Those stops become routes: Clarke-Wright savings with payload and shift
constraints, 2-opt on every route, trips batched by zone. When the fleet runs out
of capacity the least urgent stop is *deferred to tomorrow and counted*, never
silently dropped.

The console replays 28 days of the district — a map of yards whose colour is the
worst bin fill in that yard, the day's truck routes, a day scrubber with a
3-day depot closure in the middle, and a per-bin decision log that says *why*
each bin was emptied or left ("forecast to overflow today", "pre-holiday
pull-forward", "truck already at this yard"). Every figure is clickable back to
the run that produced it.

### How we built it

Pure standard-library Python for the engine, plain JavaScript for the console —
no framework, no build step, so a judge can read all of it and a district IT team
could actually run it.

- `engine/scenario.py` builds a seeded district: 22 apartment yards, 308 bins,
  three streams, per-household generation calibrated to Korean apartment rounds,
  weekend and December seasonality, one moving-day spike per few hundred bin-days.
- `engine/forecast.py` keeps per-bin, per-weekday sums and shrinks a quiet weekday
  towards the bin's own mean — the reason one odd Tuesday does not move the whole
  plan. It reports its own one-day-ahead error (11.9% WAPE).
- `engine/routes.py` is Clarke-Wright savings with capacity and shift feasibility,
  a 2-opt pass, and a merge-or-defer step when the solution needs more trucks than
  the depot has.
- `engine/planners.py` holds both policies. The baseline is a real weekday
  calendar with the *same* router — the comparison isolates the decision, not the
  tour.
- `engine/simulate.py` runs 14 unscored warm-up days so the forecaster has
  history, then 28 scored days. Both policies replay the same pre-generated
  arrivals, so the difference is the policy and nothing else.

### Challenges we ran into

**The baseline had to be fair.** Our first version gave the baseline a naive
nearest-neighbour tour and Binwise an optimised one, and the distance win looked
great and meant nothing. Rewriting both onto the same router cut the headline
number and made the remaining one real.

**Counting spilled waste honestly.** At first a bin that went over capacity
carried its excess into the next day, so the same kilogram was counted again and
again. Now the spill is removed at the reading: what is on the pavement is on the
pavement, the bin stays full, and the number is a rate, not an accumulation.

**Distance is not free.** Collecting urgent bins whenever they need it scatters
trips. Adding sector batching — the fleet stays in two of the four zones on
alternate days, and only an urgent or pre-holiday bin pulls it out — took the
distance saving from −0.5% to −4.2% without giving back the overflow win.

### Accomplishments we are proud of

On identical waste, identical trucks and 8,624 bin-days: **overflow days −72.7%,
spilled waste −75.7%, distance −4.2%, cost −8.0%**, and 117 fewer site-visits.
The console also shows the fleet-sizing curve: with the same planner, 3 trucks
leaves 436 overflow days, 4 leaves 126, 6 leaves 59 — a number a depot manager can
argue with.

It is not one lucky seed: `python3 -m engine.cli seeds` replays six different
generated districts and overflow falls 63–73%, distance 2.5–6.9% and cost
6.5–9.0% in every one.

The engine is 1,000 lines of dependency-free Python with 27 tests, and the
dashboard has 16 headless checks; both run in under a second, from one seed.

### What we learned

Waste collection is a forecasting problem wearing an operations costume. Most of
the environmental damage in this district came from roughly 6% of bin-days, and
almost all of those sat in the eight days around a depot closure. One extra day
of foresight was worth more than a faster truck.

### What's next

Bin weight sensors or NFC pickup tickets on the existing fleet replace the
simulator with real readings — the forecaster is one class behind one method.
After that: contamination hints at the point of disposal, and a crew-facing app
that shows the decision reason for each stop, so the driver can overrule the plan.

---

## Theme paragraph (required for the Theme Track)

**The waste problem we targeted:** overflowing apartment yard bins — the specific
failure where a bin is at 100% with bags on the pavement, food leachate running
to the drain and recyclables soaked into general waste, because a fixed weekday
calendar cannot know which bins are full. In our district that is 461 bin-days
over capacity in 28 days, and 10.8 tonnes of waste that left the bin before the
truck arrived.

**How we would measure whether it worked:** (1) *yard-days over capacity* — the
share of bin-days where the morning reading is at or above 100% of capacity,
which is the outcome; (2) *kilograms spilled per bin-day*, weighted for food
waste because odour and leachate are the harm; and (3) the guard rails that stop
us from buying the first two by running trucks empty — distance, truck-hours and
cost per tonne collected. All five are measured every simulated day, printed on
the Impact tab, and reproducible from `python3 -m engine.cli build` with seed 7.

---

## Attribution

Synthetic data, generated by the repo's own seeded simulator. No third-party
datasets, no real addresses, no personal data. Cost assumptions are stated in the
README and on the Method tab.
