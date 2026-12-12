#!/usr/bin/env python3
"""Headless smoke test for the dashboard.

There is no browser in the build environment, so this runs ``site/app.js`` in a
JavaScript engine against a stubbed DOM: every element returns predictable
innerHTML, the canvas context counts calls. It verifies the data binding - the
page boots, the KPI cards fill, the day slider moves, the policy toggle swaps
plans, the impact tables render - not the pixels.

    python3 tools/smoke_ui.py            # needs: pip install quickjs

Run ``python3 -m engine.cli build --out site/data`` first.
"""

from __future__ import annotations

import json
import os
import re
import sys

import quickjs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PRELUDE = r"""
var __draws = 0;
var __boot = null;
var __tabs = [newEl('button'), newEl('button'), newEl('button')];
__tabs[0].dataset.tab = 'console';
__tabs[1].dataset.tab = 'impact';
__tabs[2].dataset.tab = 'method';

function newEl(tag) {
  var node = {
    tagName: (tag || 'div').toUpperCase(),
    children: [], innerHTML: '', textContent: '', className: '',
    hidden: false, value: '1', max: 1, width: 900, height: 460,
    clientWidth: 900, clientHeight: 460,
    dataset: {}, style: {}, attributes: {}, _listeners: {},
    classList: {
      _set: {},
      add: function (c) { this._set[c] = 1; },
      remove: function (c) { delete this._set[c]; },
      toggle: function (c, on) {
        if (on === undefined) { on = !this._set[c]; }
        if (on) { this._set[c] = 1; } else { delete this._set[c]; }
      },
      contains: function (c) { return !!this._set[c]; }
    },
    appendChild: function (c) { this.children.push(c); return c; },
    addEventListener: function (ev, fn) { (this._listeners[ev] = this._listeners[ev] || []).push(fn); },
    setAttribute: function (k, v) { this.attributes[k] = v; },
    getBoundingClientRect: function () { return { left: 0, top: 0, width: 900, height: 460 }; },
    closest: function () { return this; },
    querySelector: function () { return newEl('div'); },
    querySelectorAll: function () { return []; },
    getContext: function () { return __ctx; }
  };
  return node;
}

var __ctx = {
  setTransform: function () { __draws++; }, clearRect: function () { __draws++; },
  beginPath: function () { __draws++; }, moveTo: function () { __draws++; },
  lineTo: function () { __draws++; }, stroke: function () { __draws++; },
  fill: function () { __draws++; }, arc: function () { __draws++; },
  fillRect: function () { __draws++; }, fillText: function () { __draws++; },
  save: function () {}, restore: function () {}, closePath: function () {},
  measureText: function () { return { width: 10 }; }
};

var __els = {};
var document = {
  _els: __els,
  body: newEl('body'),
  createElement: function (t) { return newEl(t); },
  querySelector: function (sel) {
    if (!__els[sel]) { __els[sel] = newEl('div'); }
    return __els[sel];
  },
  querySelectorAll: function (sel) {
    if (sel === '.tabs button') { return __tabs; }
    return [];
  },
  addEventListener: function (ev, fn) { if (ev === 'DOMContentLoaded') { __boot = fn; } }
};

var window = {
  devicePixelRatio: 1,
  addEventListener: function () {},
  __BINWISE__: null
};
var setInterval = function () { return 1; };
var clearInterval = function () {};
var fetch = function () { throw new Error('fetch is not used in the smoke test'); };
"""


def main() -> int:
    data = {}
    for name in ("meta", "scenario", "runs", "summary"):
        with open(os.path.join(ROOT, "site", "data", name + ".json"), encoding="utf-8") as fh:
            data[name] = json.load(fh)
    with open(os.path.join(ROOT, "site", "app.js"), encoding="utf-8") as fh:
        app = fh.read()

    ctx = quickjs.Context()
    ctx.eval(PRELUDE)
    ctx.eval("window.__BINWISE__ = " + json.dumps(data) + ";")
    ctx.eval(app)
    ctx.eval("__boot();")

    checks = []

    def check(name, condition, detail=""):
        checks.append((name, bool(condition), detail))

    kpi_count = ctx.eval("document.querySelector('#kpis').children.length")
    kpi_html = ctx.eval("document.querySelector('#kpis').children.map(function(c){return c.innerHTML;}).join(' ')")
    check("KPI cards render", kpi_count == 5, str(kpi_count) + " cards")
    check("KPI keeps baseline visible", "baseline" in kpi_html and "Yard-days over capacity" in kpi_html)
    check("map drew something", ctx.eval("__draws") > 0, str(ctx.eval("__draws")) + " ctx calls")
    check("legend renders", "over capacity" in ctx.eval("document.querySelector('#legend').innerHTML"))
    check("day card shows day 1", "Day 1" in ctx.eval("document.querySelector('#dayCard').innerHTML"))
    site_card = ctx.eval("document.querySelector('#siteCard').innerHTML")
    check("site card lists bins", "bins" in site_card and "Dangni" in site_card or "zone" in site_card,
          str(len(site_card)) + " chars")

    # Move the timeline to day 12 (first closed day).
    ctx.eval("document.querySelector('#daySlider')._listeners['input'][0]({target:{value:'12'}});")
    day12 = ctx.eval("document.querySelector('#dayCard').innerHTML")
    check("slider moves the day", "Day 12" in day12)
    check("closed day is labelled", "CLOSED" in day12)

    # Switch to the baseline plan.
    ctx.eval("""
      var btn = newEl('button'); btn.dataset.policy = 'baseline';
      document.querySelector('#policyToggle')._listeners['click'][0]({target: btn});
    """)
    base_card = ctx.eval("document.querySelector('#dayCard').innerHTML")
    check("policy toggle swaps plan", "Baseline on this day" in base_card)
    check("site card explains the baseline", "no per-bin decision log" in
          ctx.eval("document.querySelector('#siteCard').innerHTML"))

    # Open the Impact tab.
    ctx.eval("__tabs[1]._listeners['click'][0]();")
    impact = ctx.eval("document.querySelector('#impactTable').innerHTML")
    check("impact table renders", "28 days, same waste" in impact)
    check("impact shows the improvement", "%" in impact)
    sweep = ctx.eval("document.querySelector('#sweepCard').innerHTML")
    check("fleet sweep table renders", "Deferred pickups" in sweep)
    method = ctx.eval("document.querySelector('#methodData').innerHTML")
    check("method tab renders assumptions", "Seed" in method)
    limits = ctx.eval("document.querySelector('#methodLimits').innerHTML")
    check("limitations listed", "Not modelled" in limits)

    # The single-file build must boot from the same stubbed DOM: this catches an
    # inlining bug (an unescaped sequence in the embedded JSON, a missing block).
    standalone = os.path.join(ROOT, "binwise.html")
    if os.path.exists(standalone):
        with open(standalone, encoding="utf-8") as fh:
            html = fh.read()
        blocks = re.findall(r"<script>(.*?)</script>", html, re.S)
        ctx2 = quickjs.Context()
        ctx2.eval(PRELUDE)
        for block in blocks:
            ctx2.eval(block)
        ctx2.eval("__boot();")
        count = ctx2.eval("document.querySelector('#kpis').children.length")
        check("single-file build boots", count == 5, str(len(blocks)) + " scripts, " +
              str(count) + " cards")

    failures = [c for c in checks if not c[1]]
    for name, ok, detail in checks:
        print(("PASS " if ok else "FAIL ") + name + (("  (" + detail + ")") if detail else ""))
    print()
    if failures:
        print(f"{len(failures)} of {len(checks)} checks failed")
        return 1
    print(f"all {len(checks)} dashboard checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
