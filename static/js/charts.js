/* Premium Logist — Chart.js yordamchilari.
   Ma'lumot json_script bilan chiqariladi, <canvas data-chart data-source="#id" data-type="bar|line|doughnut"
   data-format="percent|money"> orqali chiziladi. Mavzu almashganda qayta chiziladi. */
(function () {
  "use strict";
  if (typeof Chart === "undefined") return;
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const color = c => (c && c.startsWith("--") ? css(c) : c) || css("--c1");
  const ORDER = ["--c1", "--c2", "--c3", "--c4"];
  const lang = document.documentElement.lang;
  const nf = new Intl.NumberFormat(lang === "en" ? "en-US" : "ru-RU", { maximumFractionDigits: 1 });
  const short = new Intl.NumberFormat(lang === "en" ? "en-US" : lang === "ru" ? "ru-RU" : "en-US", { notation: "compact", maximumFractionDigits: 1 });
  let I18N = {};
  try { I18N = JSON.parse(document.getElementById("lms-i18n").textContent); } catch (e) {}
  const compact = v => {
    if (lang !== "uz") return short.format(v);
    const a = Math.abs(v);
    return a >= 1e9 ? nf.format(v / 1e9) + " " + (I18N.mlrd || "mlrd") : a >= 1e6 ? nf.format(v / 1e6) + " " + (I18N.mln || "mln") : a >= 1e3 ? nf.format(v / 1e3) + " " + (I18N.ming || "ming") : nf.format(v);
  };
  Chart.defaults.font.family = css("--font");
  Chart.defaults.font.size = 12;

  function draw() {
    const ink = css("--ink"), muted = css("--muted"), line = css("--line"), surface = css("--surface");
    document.querySelectorAll("canvas[data-chart]").forEach(cv => {
      const src = cv.dataset.source && document.querySelector(cv.dataset.source);
      if (!src) return;
      let cfg; try { cfg = JSON.parse(src.textContent); } catch (e) { return; }
      if (!cfg || !cfg.labels) return;
      const type = cv.dataset.type || "bar", fmt = cv.dataset.format, pie = type === "doughnut", horiz = cv.dataset.horizontal === "1";
      const full = v => v == null ? "" : fmt === "percent" ? nf.format(v) + "%" : nf.format(v);
      const axis = v => fmt === "percent" ? nf.format(v) + "%" : fmt === "money" ? compact(v) : nf.format(v);
      const list = cfg.series && cfg.series.length ? cfg.series : [{ label: cfg.singleLabel || "", data: cfg.values || [] }];
      const datasets = list.map((s, i) => {
        const c = color(s.color || ORDER[i % ORDER.length]);
        if (pie) return { data: s.data, backgroundColor: (cfg.colors || ORDER).map(color), borderColor: surface, borderWidth: 2, hoverOffset: 4 };
        if (type === "line") return { label: s.label, data: s.data, borderColor: c, borderWidth: 2, tension: .3, pointRadius: 0, pointHoverRadius: 5, pointHitRadius: 18, pointBackgroundColor: c, pointHoverBorderColor: surface, pointHoverBorderWidth: 2,
          fill: list.length === 1, backgroundColor: ctx => { const a = ctx.chart.chartArea; if (!a) return "transparent"; const g = ctx.chart.ctx.createLinearGradient(0, a.top, 0, a.bottom); g.addColorStop(0, c + "2e"); g.addColorStop(1, c + "00"); return g; } };
        return { label: s.label, data: s.data, backgroundColor: c, hoverBackgroundColor: c, borderRadius: 4, borderSkipped: "start", maxBarThickness: 22, categoryPercentage: .7, barPercentage: .88 };
      });
      const val = { beginAtZero: true, suggestedMax: fmt === "percent" ? 100 : undefined, grid: { color: line, drawTicks: false }, border: { display: false }, ticks: { color: muted, padding: 8, maxTicksLimit: 6, precision: 0, callback: axis } };
      const cat = { grid: { display: false }, border: { color: line }, ticks: { color: muted, maxRotation: 0, autoSkipPadding: 14, callback(v) { const l = String(this.getLabelForValue(v)); const m = horiz ? 22 : 16; return l.length > m ? l.slice(0, m - 1) + "…" : l; } } };
      if (cv._chart) cv._chart.destroy();
      cv._chart = new Chart(cv, {
        type, data: { labels: cfg.labels, datasets },
        options: {
          responsive: true, maintainAspectRatio: false, indexAxis: horiz ? "y" : "x", cutout: pie ? "74%" : undefined,
          animation: window.matchMedia("(prefers-reduced-motion:reduce)").matches ? false : { duration: 350 },
          interaction: { mode: pie ? "nearest" : "index", intersect: false, axis: horiz ? "y" : "x" },
          plugins: {
            legend: { display: cv.dataset.legend !== "0" && (pie || list.length > 1), position: pie ? "bottom" : "top", align: pie ? "center" : "end", labels: { color: css("--ink-2"), usePointStyle: true, pointStyle: "circle", boxWidth: 8, boxHeight: 8, padding: 16 } },
            tooltip: { backgroundColor: surface, titleColor: ink, bodyColor: css("--ink-2"), borderColor: css("--line-2"), borderWidth: 1, padding: 11, cornerRadius: 10, usePointStyle: true, boxWidth: 8, boxHeight: 8, boxPadding: 5,
              callbacks: { title: items => items.length ? String(cfg.labels[items[0].dataIndex]) : "", label: c => " " + ((pie ? c.label : c.dataset.label) ? (pie ? c.label : c.dataset.label) + ": " : "") + full(pie ? c.parsed : horiz ? c.parsed.x : c.parsed.y) } },
          },
          scales: pie ? undefined : horiz ? { x: val, y: cat } : { x: cat, y: val },
        },
      });
    });
  }
  window.addEventListener("themechange", draw);
  const start = () => (document.fonts && document.fonts.ready ? document.fonts.ready.then(draw) : draw());
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
