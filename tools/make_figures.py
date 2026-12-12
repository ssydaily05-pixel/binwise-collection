#!/usr/bin/env python3
"""Draw the three data figures used on the Devpost page.

They are plotted from ``site/data/*.json`` - the same files the console reads -
so a caption of "generated from the run" is literally true. They are *not*
screenshots of the console; the console itself is a browser page.

    python3 tools/make_figures.py
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "figures")

BG = "#0a1120"
PANEL = "#111b2c"
GRID = "#1f2f49"
TEXT = "#e8eef7"
MUTED = "#8fa3bf"
GREEN = "#34d399"
GREY = "#64748b"
RED = "#f87171"
AMBER = "#fbbf24"


def load(name):
    with open(os.path.join(ROOT, "site", "data", name), encoding="utf-8") as fh:
        return json.load(fh)


def style(ax, title=None):
    ax.set_facecolor(PANEL)
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, color=TEXT, fontsize=11, loc="left", pad=8)


def footer(fig, text):
    fig.text(0.012, 0.012, text, color=MUTED, fontsize=7.5)


def figure_daily(runs, meta):
    days = [d["day"] for d in runs["baseline"]["daily"]]
    base = [d["overflow_bins"] for d in runs["baseline"]["daily"]]
    wise = [d["overflow_bins"] for d in runs["binwise"]["daily"]]

    fig, ax = plt.subplots(figsize=(9, 3.6), dpi=200)
    fig.patch.set_facecolor(BG)
    style(ax, "Yard bins at or above capacity, each morning")

    holiday = [h["day"] for h in meta["holidays"]]
    ax.add_patch(Rectangle((min(holiday) - 0.5, 0), len(holiday), max(base) * 1.15,
                           color=AMBER, alpha=0.07, zorder=0))
    ax.text(min(holiday) + 0.1, max(base) * 0.93, "depot closed (3 days)",
            color=AMBER, fontsize=8)

    ax.plot(days, base, color=GREY, linewidth=1.8, label="fixed weekday calendar", zorder=3)
    ax.fill_between(days, base, color=GREY, alpha=0.16, zorder=2)
    ax.plot(days, wise, color=GREEN, linewidth=2.2, label="Binwise", zorder=4)
    ax.fill_between(days, wise, color=GREEN, alpha=0.14, zorder=2)

    peak_day = days[base.index(max(base))]
    ax.annotate(f"{max(base)} bins", xy=(peak_day, max(base)),
                xytext=(peak_day + 1.2, max(base) * 0.86), color=GREY, fontsize=8,
                arrowprops=dict(arrowstyle="-", color=GREY, linewidth=0.8))
    ax.annotate(f"{wise[peak_day - 1]} bins", xy=(peak_day, wise[peak_day - 1]),
                xytext=(peak_day + 1.2, wise[peak_day - 1] + max(base) * 0.12),
                color=GREEN, fontsize=8,
                arrowprops=dict(arrowstyle="-", color=GREEN, linewidth=0.8))

    ax.set_xlim(1, max(days))
    ax.set_ylim(0, max(base) * 1.15)
    ax.set_xlabel("day of the scored window", color=MUTED, fontsize=9)
    ax.set_ylabel("bins over capacity", color=MUTED, fontsize=9)
    legend = ax.legend(facecolor=PANEL, edgecolor=GRID, fontsize=9, loc="upper left")
    for label in legend.get_texts():
        label.set_color(TEXT)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footer(fig, "Binwise · seed %d · plotted from site/data/runs.json" % meta["seed"])
    path = os.path.join(OUT, "daily-overflow.png")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)
    return path


def figure_impact(summary, meta):
    comp = summary["comparison"]
    labels = [
        ("overflow_bin_days", "bin-days over capacity"),
        ("overflow_kg", "waste spilled (kg)"),
        ("litter_kg", "odour/litter-weighted spill"),
        ("km", "truck distance"),
        ("truck_hours", "truck-hours"),
        ("visits", "site-visits"),
        ("cost_krw", "fleet cost"),
        ("co2_kg", "CO₂"),
    ]
    names = [n for _, n in labels]
    changes = [comp[k]["change_pct"] for k, _ in labels]

    fig, ax = plt.subplots(figsize=(8.4, 3.6), dpi=200)
    fig.patch.set_facecolor(BG)
    style(ax, "Binwise vs the fixed calendar, 28 days, same 4 trucks")
    y = range(len(names))
    bars = ax.barh(list(y), changes, color=[GREEN if c < 0 else RED for c in changes],
                   height=0.62, zorder=3)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names, color=MUTED, fontsize=9)
    ax.invert_yaxis()
    ax.axvline(0, color=GRID, linewidth=1)
    for bar, change in zip(bars, changes):
        x = change
        ax.text(x - 1.5 if change < 0 else x + 1.5, bar.get_y() + bar.get_height() / 2,
                f"{change:+.1f}%", va="center", ha="right" if change < 0 else "left",
                color=TEXT, fontsize=8.5)
    ax.set_xlim(min(changes) * 1.25, 8)
    ax.set_xlabel("change from baseline (lower is better)", color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footer(fig, "Binwise · seed %d · plotted from site/data/summary.json" % meta["seed"])
    path = os.path.join(OUT, "impact-summary.png")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)
    return path


def figure_fleet(summary, meta):
    sweep = summary["sweep"]
    trucks = [s["trucks"] for s in sweep]
    overflow = [s["overflow_bin_days"] for s in sweep]
    km = [s["km"] for s in sweep]

    fig, ax = plt.subplots(figsize=(8.4, 3.6), dpi=200)
    fig.patch.set_facecolor(BG)
    style(ax, "How many trucks does this district actually need?")
    bars = ax.bar(trucks, overflow, color=[GREEN if t == meta["fleet"]["trucks"] else "#1f4d3d"
                                          for t in trucks], width=0.55, zorder=3)
    for bar, value in zip(bars, overflow):
        ax.text(bar.get_x() + bar.get_width() / 2, value + max(overflow) * 0.02,
                f"{value:,}", ha="center", color=TEXT, fontsize=8.5)
    ax.set_ylabel("bin-days over capacity", color=MUTED, fontsize=9)
    ax.set_xlabel("trucks in the fleet", color=MUTED, fontsize=9)

    ax2 = ax.twinx()
    ax2.plot(trucks, km, color=AMBER, marker="o", linewidth=1.6, markersize=4, zorder=4)
    ax2.set_ylabel("truck distance (km)", color=AMBER, fontsize=9)
    ax2.tick_params(colors=AMBER, labelsize=9)
    for spine in ax2.spines.values():
        spine.set_color(GRID)
    ax2.grid(False)

    fig.tight_layout(rect=(0, 0.04, 1, 1))
    footer(fig, "Binwise · seed %d · same planner, fleet size varied · plotted from "
                "site/data/summary.json" % meta["seed"])
    path = os.path.join(OUT, "fleet-curve.png")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)
    return path


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    meta = load("meta.json")
    runs = load("runs.json")
    summary = load("summary.json")
    for path in (figure_daily(runs, meta), figure_impact(summary, meta),
                 figure_fleet(summary, meta)):
        print("wrote", os.path.relpath(path, ROOT),
              "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
