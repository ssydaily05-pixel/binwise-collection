"""Binwise engine: predictive, overflow-aware municipal waste collection planning.

The engine is pure Python (standard library only) so that judges can run it
without installing anything:

    python3 -m engine.cli build --out site/data

Modules
-------
rng       deterministic pseudo-random numbers (reproducible scenarios)
scenario  synthetic-but-calibrated city, bins and daily waste arrivals
forecast  weekday-aware fill-rate forecaster built from sensor readings
routes    capacity/time-constrained vehicle routing (savings + 2-opt)
planners  the fixed-schedule baseline and the Binwise planner
simulate  day-by-day simulation that runs a planner and records outcomes
kpi       scoring/aggregation and the cost model
cli       command line entry point that writes the dashboard JSON
"""

__version__ = "1.0.0"
