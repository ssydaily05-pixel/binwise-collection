/* Binwise console.
   Plain ES5-ish script on purpose: it runs from file:// (double-click
   binwise.html) as well as from GitHub Pages, with no build step.            */
(function () {
  "use strict";

  var state = { meta: null, scenario: null, runs: null, summary: null,
                policy: "binwise", day: 1, selected: null, playing: false, timer: null };

  var REASONS = {
    over: ["over", "already at capacity"],
    urgent: ["over", "forecast to overflow today"],
    pre: ["collect", "pre-holiday pull-forward"],
    window: ["collect", "maximum days between pickups"],
    high: ["collect", "high fill"],
    onsite: ["collect", "truck already at this yard"],
    ok: ["skip", "no pickup needed"],
    deferred: ["deferred", "fleet out of capacity/time"],
    scheduled: ["collect", "fixed weekday calendar"],
    not_due: ["skip", "not on today's calendar"],
    closed: ["skip", "depot closed"]
  };
  var CAT_SHORT = { general: "General", food: "Food", recycle: "Recyclable" };
  var TRUCK_COLORS = ["#34d399", "#60a5fa", "#f472b6", "#fbbf24", "#a78bfa", "#22d3ee"];

  /* --------------------------------------------------------------- utils */
  function $(sel) { return document.querySelector(sel); }
  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html !== undefined) n.innerHTML = html;
    return n;
  }
  function num(v, d) {
    if (v === null || v === undefined || isNaN(v)) return "–";
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 });
  }
  function money(krw) {
    return "$" + num(krw / state.meta.cost_model.krw_per_usd, 0);
  }
  function weekday(iso) {
    var d = new Date(iso + "T00:00:00");
    return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d.getDay()];
  }
  function dateLabel(iso) {
    var d = new Date(iso + "T00:00:00");
    return d.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
      "Oct", "Nov", "Dec"][d.getMonth()] + " " + d.getFullYear();
  }
  function fillColor(r) {
    if (r >= 1.0) return "#f87171";
    if (r >= 0.9) return "#fb923c";
    if (r >= 0.7) return "#fbbf24";
    if (r >= 0.4) return "#34d399";
    return "#0ea5a1";
  }
  function dayData(policy, day) { return state.runs[policy].daily[day - 1]; }
  function deltaChip(pct, lowerIsBetter) {
    if (pct === null || pct === undefined || !isFinite(pct)) return '<span class="delta flat">–</span>';
    var good = lowerIsBetter === false ? pct > 0 : pct < 0;
    var cls = Math.abs(pct) < 0.05 ? "flat" : (good ? "good" : "bad");
    var arrow = pct > 0 ? "▲" : (pct < 0 ? "▼" : "•");
    return '<span class="delta ' + cls + '">' + arrow + " " + Math.abs(pct).toFixed(1) + "%</span>";
  }

  /* ---------------------------------------------------------------- boot */
  function boot() {
    var inline = window.__BINWISE__;
    if (inline) {
      state.meta = inline.meta; state.scenario = inline.scenario;
      state.runs = inline.runs; state.summary = inline.summary;
      start();
      return;
    }
    var files = ["data/meta.json", "data/scenario.json", "data/runs.json", "data/summary.json"];
    Promise.all(files.map(function (f) {
      return fetch(f).then(function (r) {
        if (!r.ok) throw new Error(f + ": " + r.status);
        return r.json();
      });
    })).then(function (data) {
      state.meta = data[0]; state.scenario = data[1];
      state.runs = data[2]; state.summary = data[3];
      start();
    }).catch(function (err) {
      $("#kpis").innerHTML = '<div class="kpi"><div class="label">Data</div>' +
        '<div class="value" style="font-size:15px">Could not load data</div>' +
        '<div class="sub">' + err.message +
        ' — serve this folder over HTTP (<code>python3 -m http.server</code>) ' +
        'or open the standalone <code>binwise.html</code>.</div></div>';
    });
  }

  function start() {
    state.selected = state.scenario.sites[0].id;
    $("#daySlider").max = state.meta.days;
    $("#footMeta").textContent = "Seed " + state.meta.seed + " · " + state.meta.bins + " bins · " +
      state.meta.sites + " yards · " + state.meta.days + " days · generated " +
      state.meta.generated_at.slice(0, 10);
    renderKpis();
    renderImpact();
    renderMethod();
    bindTabs();
    bindControls();
    setDay(1);
  }

  /* ---------------------------------------------------------------- KPIs */
  function renderKpis() {
    var c = state.summary.comparison, kb = state.runs.baseline.kpis, kw = state.runs.binwise.kpis;
    var box = $("#kpis");
    box.innerHTML = "";
    function card(label, value, unit, sub, delta) {
      box.appendChild(el("div", "kpi",
        '<div class="label">' + label + "</div>" +
        '<div class="value">' + value + (unit ? "<small>" + unit + "</small>" : "") + "</div>" +
        '<div class="sub">' + sub + " " + (delta || "") + "</div>"));
    }
    card("Yard-days over capacity", num(kw.overflow_bin_days), "of " + num(kw.bin_days),
      "baseline " + num(kb.overflow_bin_days), deltaChip(c.overflow_bin_days.change_pct));
    card("Waste spilled to the street", num(kw.overflow_kg / 1000, 1), "tonnes",
      "baseline " + num(kb.overflow_kg / 1000, 1) + " t", deltaChip(c.overflow_kg.change_pct));
    card("Truck distance", num(kw.km), "km",
      "baseline " + num(kb.km) + " km", deltaChip(c.km.change_pct));
    card("Fleet cost", money(kw.cost_krw), "",
      "baseline " + money(kb.cost_krw) + " · CO₂ " + deltaChip(c.co2_kg.change_pct), "");
    card("Pickup visits", num(kw.visits), "",
      "baseline " + num(kb.visits) + " site-visits", deltaChip(c.visits.change_pct));
  }

  /* ---------------------------------------------------------------- tabs */
  function bindTabs() {
    var buttons = document.querySelectorAll(".tabs button");
    Array.prototype.forEach.call(buttons, function (b) {
      b.addEventListener("click", function () {
        Array.prototype.forEach.call(buttons, function (o) {
          o.classList.toggle("active", o === b);
          o.setAttribute("aria-selected", o === b ? "true" : "false");
        });
        ["console", "impact", "method"].forEach(function (name) {
          $("#tab-" + name).hidden = name !== b.dataset.tab;
        });
        if (b.dataset.tab === "impact") renderImpactCharts();
        if (b.dataset.tab === "console") draw();
      });
    });
  }

  function bindControls() {
    $("#daySlider").addEventListener("input", function (e) {
      setDay(parseInt(e.target.value, 10));
    });
    $("#playBtn").addEventListener("click", function () {
      state.playing ? stopPlay() : startPlay();
    });
    var toggle = $("#policyToggle");
    toggle.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      state.policy = b.dataset.policy;
      Array.prototype.forEach.call(toggle.querySelectorAll("button"), function (o) {
        o.classList.toggle("active", o === b);
      });
      renderDay();
      draw();
    });
    var canvas = $("#map");
    canvas.addEventListener("mousemove", onHover);
    canvas.addEventListener("mouseleave", function () { $("#tooltip").hidden = true; });
    canvas.addEventListener("click", onMapClick);
    window.addEventListener("resize", function () { draw(); });
  }

  function startPlay() {
    state.playing = true;
    var btn = $("#playBtn");
    btn.classList.add("playing");
    btn.textContent = "❚❚";
    state.timer = setInterval(function () {
      setDay(state.day >= state.meta.days ? 1 : state.day + 1);
    }, 850);
  }
  function stopPlay() {
    state.playing = false;
    clearInterval(state.timer);
    var btn = $("#playBtn");
    btn.classList.remove("playing");
    btn.textContent = "▶";
  }

  function setDay(d) {
    state.day = Math.min(Math.max(1, d), state.meta.days);
    $("#daySlider").value = state.day;
    renderDay();
    draw();
  }

  /* ------------------------------------------------------------ day card */
  function renderDay() {
    var d = dayData(state.policy, state.day);
    var base = dayData("baseline", state.day);
    var card = $("#dayCard");
    var holiday = state.meta.holidays.filter(function (h) { return h.day === state.day; })[0];
    var rows = [
      ["Pickup visits", num(d.visits)],
      ["Distance", num(d.km, 1) + " km"],
      ["Truck-hours", num(d.minutes / 60, 1) + " h"],
      ["Collected", num(d.kg / 1000, 1) + " t"],
      ["Over capacity", num(d.overflow_bins) + " bins"],
      ["Spilled today", num(d.overflow_kg, 0) + " kg"]
    ];
    var html = "<h3>" + (holiday ? "Depot closed" : "Operating day") + "</h3>" +
      '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px">' +
      "<h4>Day " + d.day + " · " + weekday(d.date) + " " + dateLabel(d.date) + "</h4>" +
      '<span class="badge ' + (d.closed ? "closed" : "open") + '">' +
      (d.closed ? "CLOSED" : "OPEN") + "</span></div>";
    html += '<div style="margin-top:10px">';
    rows.forEach(function (r) {
      html += '<div class="row"><span>' + r[0] + "</span><b>" + r[1] + "</b></div>";
    });
    html += "</div>";
    if (holiday) {
      html += '<p class="hint" style="margin-top:8px">' + holiday.label +
        ". No collections are allowed; the plan works around the gap.</p>";
    }
    var delta = base.overflow_bins ? d.overflow_bins - base.overflow_bins : 0;
    html += '<p class="hint" style="margin-top:8px">Baseline on this day: ' + base.visits +
      " visits · " + num(base.km, 1) + " km · " + base.overflow_bins + " bins over capacity" +
      (delta < 0 ? ' <span class="delta good">(' + delta + ")</span>" : "") + ".</p>";
    card.innerHTML = html;
    renderSite();
  }

  /* ----------------------------------------------------------- site panel */
  function renderSite() {
    var card = $("#siteCard");
    var site = state.scenario.sites.filter(function (s) { return s.id === state.selected; })[0];
    if (!site) { card.innerHTML = '<h3>Yard</h3><p class="hint">Click a yard on the map.</p>'; return; }
    var d = dayData(state.policy, state.day);
    var bins = state.scenario.bins.filter(function (b) { return b.site === site.id; });
    var idx = state.scenario.bins;
    var decisions = d.decisions || {};
    var worst = 0, over = 0;
    bins.forEach(function (b) {
      var i = idx.indexOf(b);
      var r = d.fills[i];
      worst = Math.max(worst, r);
      if (r >= 1) over++;
    });
    var html = "<h3>" + site.zone + " zone · " + num(site.households) + " households</h3>" +
      "<h4>" + site.name + "</h4>" +
      '<p class="hint">' + bins.length + " bins · worst fill " + Math.round(worst * 100) + "%" +
      (over ? ' · <span class="badge over">' + over + " over capacity</span>" : "") + "</p>";
    html += sparkline(site, bins);
    html += '<div style="margin-top:6px">';
    bins.forEach(function (b) {
      var i = idx.indexOf(b);
      var r = d.fills[i];
      var dec = decisions[b.id];
      var onRoute = (d.routes || []).indexOf(site.id) !== -1;
      var actionCls, reasonTxt;
      if (dec) {
        var rr = REASONS[dec[1]] || ["skip", dec[1]];
        actionCls = rr[0]; reasonTxt = rr[1];
      } else if (state.policy === "baseline" && onRoute) {
        actionCls = "collect"; reasonTxt = "emptied on the fixed calendar";
      } else {
        actionCls = "skip"; reasonTxt = "no pickup needed";
      }
      var dtf = dec && dec[2] !== null && dec[2] !== undefined ? dec[2] : null;
      html += '<div class="bin-row"><div class="bin-top"><span class="id">' + b.id +
        '</span><span class="cat">' + CAT_SHORT[b.category] + "</span>" +
        '<span style="margin-left:auto"><span class="badge ' + actionCls + '">' +
        Math.round(r * 100) + "%</span></span></div>" +
        '<div class="bar"><i style="width:' + Math.min(100, r * 100) +
        "%;background:" + fillColor(r) + '"></i></div>' +
        '<div class="bin-meta"><span>' + reasonTxt + "</span><span>" +
        (dtf !== null && dtf !== undefined ? "full in " + dtf + " d" : "") + "</span></div></div>";
    });
    html += "</div>";
    if (state.policy === "baseline") {
      html += '<p class="hint" style="margin-top:8px">The baseline has no per-bin decision log: ' +
        "every bin on the weekday round is emptied.</p>";
    }
    card.innerHTML = html;
  }

  function sparkline(site, bins) {
    var w = 320, h = 54, pad = 4;
    var days = state.meta.days;
    function series(policy) {
      return state.runs[policy].daily.map(function (d) {
        var worst = 0;
        bins.forEach(function (b) {
          var i = state.scenario.bins.indexOf(b);
          worst = Math.max(worst, d.fills[i]);
        });
        return worst;
      });
    }
    var max = 1.15;
    var svg = '<svg class="spark" viewBox="0 0 ' + w + " " + h + '" preserveAspectRatio="none">';
    [0.5, 1.0].forEach(function (level) {
      var y = pad + (1 - level / max) * (h - pad * 2);
      svg += '<line x1="0" y1="' + y + '" x2="' + w + '" y2="' + y + '" stroke="' +
        (level >= 1 ? "rgba(248,113,113,0.35)" : "rgba(148,163,184,0.15)") + '" stroke-width="1"/>';
    });
    [["baseline", "#64748b"], ["binwise", "#34d399"]].forEach(function (pair) {
      var data = series(pair[0]);
      var pts = data.map(function (v, i) {
        var x = (i / (days - 1)) * w;
        var y = pad + (1 - Math.min(v, max) / max) * (h - pad * 2);
        return x.toFixed(1) + "," + y.toFixed(1);
      }).join(" ");
      svg += '<polyline points="' + pts + '" fill="none" stroke="' + pair[1] +
        '" stroke-width="' + (pair[0] === "binwise" ? 2 : 1.4) + '" opacity="' +
        (pair[0] === "binwise" ? 1 : 0.75) + '"/>';
    });
    svg += "</svg>";
    return '<p class="hint" style="margin-top:10px">Worst bin fill at this yard, 28 days ' +
      '(grey = baseline, green = Binwise)</p>' + svg;
  }

  /* ----------------------------------------------------------------- map */
  function bounds() {
    var sites = state.scenario.sites, dep = state.scenario.depot;
    var xs = sites.map(function (s) { return s.x; }).concat([dep.x]);
    var ys = sites.map(function (s) { return s.y; }).concat([dep.y]);
    return { minX: Math.min.apply(null, xs) - 0.8, maxX: Math.max.apply(null, xs) + 0.8,
             minY: Math.min.apply(null, ys) - 0.8, maxY: Math.max.apply(null, ys) + 0.8 };
  }

  function projector(canvas) {
    var w = canvas.clientWidth, h = canvas.clientHeight, b = bounds();
    var pad = 18;
    var sx = (w - pad * 2) / (b.maxX - b.minX);
    var sy = (h - pad * 2) / (b.maxY - b.minY);
    var s = Math.min(sx, sy);
    var ox = pad + ((w - pad * 2) - (b.maxX - b.minX) * s) / 2;
    var oy = pad + ((h - pad * 2) - (b.maxY - b.minY) * s) / 2;
    return function (x, y) {
      return [ox + (x - b.minX) * s, h - (oy + (y - b.minY) * s)];
    };
  }

  function draw() {
    var canvas = $("#map");
    if (!canvas || !canvas.clientWidth) return;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = canvas.clientWidth * dpr;
    canvas.height = canvas.clientHeight * dpr;
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    var P = projector(canvas);
    var d = dayData(state.policy, state.day);
    var sites = state.scenario.sites;
    var bins = state.scenario.bins;

    // district grid
    ctx.strokeStyle = "rgba(148,163,184,0.07)";
    ctx.lineWidth = 1;
    for (var gx = 0; gx <= 5; gx++) {
      var a = P(gx * 1.1, -0.3), bb = P(gx * 1.1, 4.7);
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(bb[0], bb[1]); ctx.stroke();
      var c = P(-0.3, gx * 1.1), e = P(4.7, gx * 1.1);
      ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(e[0], e[1]); ctx.stroke();
    }

    // zone labels
    ctx.fillStyle = "rgba(148,163,184,0.35)";
    ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
    var zones = { A: [1.1, 4.0], B: [3.3, 4.0], C: [3.3, 0.35], D: [1.1, 0.35] };
    var names = { A: "Dangni-dong", B: "Mora-dong", C: "Hadan-dong", D: "Sinpyeong-dong" };
    Object.keys(zones).forEach(function (z) {
      var p = P(zones[z][0], zones[z][1]);
      ctx.fillText(names[z], p[0] - 30, p[1]);
    });

    // routes
    var depot = state.scenario.depot;
    (d.routes || []).forEach(function (route, ti) {
      if (!route.length) return;
      var color = TRUCK_COLORS[ti % TRUCK_COLORS.length];
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.55;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      var start = P(depot.x, depot.y);
      ctx.moveTo(start[0], start[1]);
      route.forEach(function (sid) {
        var site = sites.filter(function (s) { return s.id === sid; })[0];
        var p = P(site.x, site.y);
        ctx.lineTo(p[0], p[1]);
      });
      ctx.lineTo(start[0], start[1]);
      ctx.stroke();
      ctx.globalAlpha = 1;
    });

    // yards
    var siteFill = {};
    sites.forEach(function (site) {
      var worst = 0;
      bins.forEach(function (b, i) {
        if (b.site !== site.id) return;
        worst = Math.max(worst, d.fills[i]);
      });
      siteFill[site.id] = worst;
    });

    sites.forEach(function (site) {
      var p = P(site.x, site.y);
      var r = siteFill[site.id];
      var count = bins.filter(function (b) { return b.site === site.id; }).length;
      var radius = 5 + count * 0.55;
      if (r >= 1) {
        ctx.beginPath();
        ctx.arc(p[0], p[1], radius + 6, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(248,113,113,0.55)";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
      ctx.beginPath();
      ctx.arc(p[0], p[1], radius, 0, Math.PI * 2);
      ctx.fillStyle = fillColor(r);
      ctx.globalAlpha = 0.92;
      ctx.fill();
      ctx.globalAlpha = 1;
      if (state.selected === site.id) {
        ctx.beginPath();
        ctx.arc(p[0], p[1], radius + 3.5, 0, Math.PI * 2);
        ctx.strokeStyle = "#e8eef7";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
    });

    // depot
    var dp = P(depot.x, depot.y);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillRect(dp[0] - 5, dp[1] - 5, 10, 10);
    ctx.fillStyle = "rgba(148,163,184,0.8)";
    ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
    ctx.fillText("depot", dp[0] + 9, dp[1] + 4);

    drawLegend();
  }

  function drawLegend() {
    var box = $("#legend");
    var d = dayData(state.policy, state.day);
    var chips = [
      ['<i style="background:#0ea5a1"></i>&lt;40%', ""],
      ['<i style="background:#34d399"></i>40–70%', ""],
      ['<i style="background:#fbbf24"></i>70–90%', ""],
      ['<i style="background:#fb923c"></i>90–100%', ""],
      ['<i style="background:#f87171"></i>over capacity', ""]
    ].map(function (c) { return "<span>" + c[0] + "</span>"; }).join("");
    var trucks = "<span><i style='background:#60a5fa'></i>" + (d.routes || []).length +
      " truck routes</span>";
    box.innerHTML = chips + trucks;
  }

  function nearestSite(evt) {
    var canvas = $("#map");
    var rect = canvas.getBoundingClientRect();
    var mx = evt.clientX - rect.left, my = evt.clientY - rect.top;
    var P = projector(canvas);
    var best = null, bestD = 18;
    state.scenario.sites.forEach(function (s) {
      var p = P(s.x, s.y);
      var dist = Math.hypot(p[0] - mx, p[1] - my);
      if (dist < bestD) { bestD = dist; best = s; }
    });
    return best;
  }

  function onHover(evt) {
    var site = nearestSite(evt);
    var tip = $("#tooltip");
    if (!site) { tip.hidden = true; return; }
    var d = dayData(state.policy, state.day);
    var bins = state.scenario.bins.map(function (b, i) { return [b, i]; })
      .filter(function (pair) { return pair[0].site === site.id; });
    var worst = 0, over = 0;
    bins.forEach(function (pair) {
      worst = Math.max(worst, d.fills[pair[1]]);
      if (d.fills[pair[1]] >= 1) over++;
    });
    tip.innerHTML = "<b>" + site.name + "</b><br><span>" + site.households +
      " households · " + bins.length + " bins<br>worst fill " + Math.round(worst * 100) + "%" +
      (over ? " · " + over + " over capacity" : "") + "</span>";
    tip.hidden = false;
    var rect = $("#map").getBoundingClientRect();
    tip.style.left = Math.min(evt.clientX - rect.left + 14, rect.width - 210) + "px";
    tip.style.top = Math.max(evt.clientY - rect.top - 10, 4) + "px";
  }

  function onMapClick(evt) {
    var site = nearestSite(evt);
    if (!site) return;
    state.selected = site.id;
    renderSite();
    draw();
  }

  /* -------------------------------------------------------------- impact */
  function renderImpact() {
    var c = state.summary.comparison, kb = state.runs.baseline.kpis, kw = state.runs.binwise.kpis;
    var rows = [
      ["Yard-days over capacity", kb.overflow_bin_days, kw.overflow_bin_days, 0],
      ["Waste spilled (tonnes)", kb.overflow_kg / 1000, kw.overflow_kg / 1000, 1],
      ["Odour / litter weighted spill", kb.litter_kg / 1000, kw.litter_kg / 1000, 1],
      ["Truck distance (km)", kb.km, kw.km, 1],
      ["Truck-hours", kb.truck_hours, kw.truck_hours, 1],
      ["Pickup visits", kb.visits, kw.visits, 0],
      ["Fleet cost (USD)", kb.cost_krw / state.meta.cost_model.krw_per_usd,
        kw.cost_krw / state.meta.cost_model.krw_per_usd, 0],
      ["CO₂ (kg)", kb.co2_kg, kw.co2_kg, 1]
    ];
    var maxv = Math.max.apply(null, rows.map(function (r) { return Math.max(r[1], r[2]); }));
    var html = "<h3>28 days, same waste, same fleet</h3><table class='metrics'><thead><tr>" +
      "<th>Metric</th><th>Baseline</th><th>Binwise</th><th>Change</th><th>Scale</th>" +
      "</tr></thead><tbody>";
    rows.forEach(function (r, i) {
      var pct = r[1] ? ((r[2] - r[1]) / r[1]) * 100 : 0;
      html += "<tr><td>" + r[0] + '</td><td class="num">' + num(r[1], r[3]) +
        '</td><td class="num">' + num(r[2], r[3]) + "</td><td>" +
        deltaChip(pct) + '</td><td><div class="mini-bar">' +
        '<i style="width:' + (r[1] / maxv) * 46 + 'px;background:#475569"></i>' +
        '<i style="width:' + (r[2] / maxv) * 46 + 'px;background:#34d399"></i>' +
        "</div></td></tr>";
    });
    html += "</tbody></table>";
    html += '<p class="hint" style="margin-top:10px">Forecast error: one-day-ahead weight ' +
      "forecast is off by " + (kw.forecast_wape * 100).toFixed(1) + "% (WAPE) across " +
      num(kw.bin_days) + " bin-days. Service level: " +
      (kw.service_level * 100).toFixed(1) + "% of bin-days stayed under capacity, against " +
      (kb.service_level * 100).toFixed(1) + "%.</p>";
    $("#impactTable").innerHTML = html;

    var sweep = state.summary.sweep;
    var best = sweep.filter(function (s) { return s.overflow_bin_days === 0; })[0];
    $("#impactCharts").innerHTML = "<h3>Fleet sizing curve</h3>" +
      "<canvas class='chart' id='sweepChart'></canvas>" +
      '<p class="hint" style="margin-top:8px">Binwise with the same planning engine, run with 2–6 ' +
      "trucks. The knee of the curve is where the district stops spilling: " +
      (best ? best.trucks + " trucks." : "beyond 6 trucks.") + " Collected waste is deferred, " +
      "never dropped — deferred pickups are counted and retried the next day.</p>";

    $("#sweepCard").innerHTML = "<h3>Fleet sweep</h3><table class='metrics'><thead><tr>" +
      "<th>Trucks</th><th>Distance (km)</th><th>Truck-hours</th><th>Over capacity</th>" +
      "<th>Cost (USD)</th><th>Deferred pickups</th></tr></thead><tbody>" +
      sweep.map(function (s) {
        return "<tr><td>" + s.trucks + '</td><td class="num">' + num(s.km, 0) +
          '</td><td class="num">' + num(s.truck_hours, 0) + '</td><td class="num">' +
          num(s.overflow_bin_days) + '</td><td class="num">' +
          money2(s.cost_krw) + '</td><td class="num">' + num(s.deferred) + "</td></tr>";
      }).join("") + "</tbody></table>";

    var byCat = kw.overflow_by_category, byCatB = kb.overflow_by_category;
    $("#impactNotes").innerHTML = "<h3>What the numbers mean</h3><ul class='notes'>" +
      "<li><b>Where the overflow was.</b> The baseline spent " +
      num(byCatB.general) + " general, " + num(byCatB.food) + " food and " +
      num(byCatB.recycle) + " recyclable bin-days over capacity; Binwise " +
      num(byCat.general) + " / " + num(byCat.food) + " / " + num(byCat.recycle) + ".</li>" +
      "<li><b>The holiday is the stress test.</b> The depot is closed for three days in the " +
      "middle of the window. Binwise pulls pickups forward on the eve of the closure and then " +
      "serves the most urgent yards first on the day it reopens, instead of replaying a fixed " +
      "calendar onto bins that have been sitting for four days.</li>" +
      "<li><b>Same router, different stop list.</b> Both policies use the identical savings + " +
      "2-opt router. The distance saved comes from not emptying half-empty bins and from " +
      "batching trips by zone, not from a better tour of the same stops.</li>" +
      "<li><b>Synthetic, reproducible.</b> Arrivals come from one seeded generator and are shared " +
      "by both policies, so the difference is the policy and nothing else.</li></ul>";
    renderImpactCharts();
  }

  function money2(krw) {
    return "$" + num(krw / state.meta.cost_model.krw_per_usd, 0);
  }

  function renderImpactCharts() {
    var canvas = $("#sweepChart");
    if (!canvas) return;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = canvas.clientWidth * dpr;
    canvas.height = canvas.clientHeight * dpr;
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var w = canvas.clientWidth, h = canvas.clientHeight;
    var sweep = state.summary.sweep;
    var padL = 34, padB = 22, padT = 12, padR = 10;
    var maxY = Math.max.apply(null, sweep.map(function (s) { return s.overflow_bin_days; }));
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(148,163,184,0.18)";
    ctx.fillStyle = "rgba(148,163,184,0.8)";
    ctx.font = "10.5px ui-sans-serif, system-ui, sans-serif";
    for (var i = 0; i <= 4; i++) {
      var y = padT + ((h - padT - padB) * i) / 4;
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      ctx.fillText(num(maxY * (1 - i / 4), 0), 4, y + 3);
    }
    var bw = (w - padL - padR) / sweep.length;
    sweep.forEach(function (s, k) {
      var bh = (s.overflow_bin_days / (maxY || 1)) * (h - padT - padB);
      var x = padL + k * bw + bw * 0.2;
      ctx.fillStyle = s.trucks === state.meta.fleet.trucks ? "#34d399" : "rgba(52,211,153,0.45)";
      ctx.fillRect(x, h - padB - bh, bw * 0.6, bh);
      ctx.fillStyle = "rgba(148,163,184,0.85)";
      ctx.fillText(s.trucks + " trucks", x - 4, h - 6);
      if (s.overflow_bin_days > 0) {
        ctx.fillStyle = "#e8eef7";
        ctx.fillText(num(s.overflow_bin_days), x + 2, h - padB - bh - 4);
      }
    });
    ctx.fillStyle = "rgba(148,163,184,0.6)";
    ctx.fillText("yard-days over capacity", padL + 2, padT + 10);
  }

  /* -------------------------------------------------------------- method */
  function renderMethod() {
    var m = state.meta;
    var steps = [
      ["Read", "Each morning the console takes one fill reading per bin plus yesterday's pickup tickets — nothing a city does not already collect."],
      ["Forecast", "A per-bin, per-weekday rate model, shrunk towards the bin's own average, turns readings into “days until this bin is full”."],
      ["Decide", "Collect if the bin overflows before its next chance, if a depot closure is coming, or if its hygiene window is up. Otherwise leave it."],
      ["Route", "Clarke-Wright savings with payload and shift constraints, then 2-opt; trips are batched by zone and the least urgent stops are deferred, never dropped."],
      ["Measure", "Both policies replay the same 28 days and the same waste; every figure on this page comes from that replay."]
    ];
    $("#methodPipeline").innerHTML = "<h3>How a morning is planned</h3><div class='pipeline'>" +
      steps.map(function (s, i) {
        return "<div class='step'><span class='n'>" + (i + 1) + "</span><div><b>" + s[0] +
          "</b><p>" + s[1] + "</p></div></div>";
      }).join("") + "</div>";

    $("#methodData").innerHTML = "<h3>Scenario</h3><dl class='kv'>" +
      row("District", m.city) +
      row("Yards / bins", m.sites + " / " + m.bins) +
      row("Scored window", m.days + " days from " + m.start_date) +
      row("Warm-up", m.warmup_days + " days (not scored)") +
      row("Fleet", m.fleet.trucks + " trucks · " + num(m.fleet.capacity_kg / 1000, 1) +
        " t · " + m.fleet.shift_min / 60 + " h") +
      row("Seed", String(m.seed)) +
      "</dl><h3 style='margin-top:14px'>Cost model</h3><dl class='kv'>" +
      row("Diesel", num(m.cost_model.diesel_krw_per_l) + " KRW/L · " + m.cost_model.km_per_l + " km/L") +
      row("Crew", num(m.cost_model.crew_krw_per_hour) + " KRW/h") +
      row("CO₂", m.cost_model.co2_kg_per_l + " kg/L") +
      row("FX used", num(m.cost_model.krw_per_usd) + " KRW = 1 USD") +
      "</dl><h3 style='margin-top:14px'>Reproduce</h3>" +
      "<p class='hint'><code>python3 -m engine.cli build --out site/data</code><br>" +
      "<code>python3 -m unittest discover -s tests -v</code><br>" +
      "<code>python3 -m http.server 8080</code> then open <code>site/index.html</code></p>";

    $("#methodLimits").innerHTML = "<h3>Assumptions and limits</h3><ul class='assumptions'>" +
      m.assumptions.map(function (a) { return "<li>" + a + "</li>"; }).join("") +
      "<li><b>Not modelled:</b> bin weight errors, illegal dumping, missed-sensor days, " +
      "recycling contamination, transfer-station queueing, and driver break rules. Each is a " +
      "next step, not a claim.</li>" +
      "<li><b>Why the baseline is fair:</b> the fixed calendar uses the same router, the same " +
      "trucks and the same bins. It is a competent incumbent schedule, not a strawman.</li>" +
      "<li><b>What would make this deployable:</b> fill sensors or NFC-scan tickets on the " +
      "existing fleet, and two weeks of history per bin. The forecaster is one class behind one " +
      "method — readings in, days-to-full out — so a city's ticket history can replace the " +
      "simulator without touching the planner or the router.</li></ul>";
  }

  function row(k, v) { return "<div><dt>" + k + "</dt><dd>" + v + "</dd></div>"; }

  document.addEventListener("DOMContentLoaded", boot);
})();
