/* Logistika LMS — Chart.js yordamchilari.
   Sahifa shablonida ma'lumot json_script bilan chiqariladi va
   <canvas data-chart data-source="#chart-id" data-type="bar"> orqali chiziladi.
   Tema almashtirilganda grafiklar avtomatik qayta chiziladi. */
(function () {
  "use strict";
  if (typeof Chart === "undefined") return;

  const css = (v, d) => {
    const x = getComputedStyle(document.documentElement).getPropertyValue(v);
    return (x || "").trim() || d;
  };
  const vars = () => ({
    ink: css("--ink", "#0f172a"),
    muted: css("--muted", "#64748b"),
    line: css("--line", "#dbe4ef"),
    signal: css("--signal", "#f37021"),
    info: css("--info", "#2563eb"),
    ok: css("--ok", "#16855b"),
    warn: css("--warn", "#b56a12"),
    bad: css("--bad", "#c74646"),
    dock3: css("--dock-3", "#163552"),
  });
  const FONT = css("--font", '"Inter","Segoe UI",system-ui,sans-serif').split(",")[0].replace(/"/g, "") ||
    "Inter";
  Chart.defaults.font.family = FONT;
  Chart.defaults.font.size = 12;

  const COLORS = ["--signal", "--info", "--ok", "--dock-3", "--warn", "--bad"];

  function draw() {
    const v = vars();
    document.querySelectorAll("canvas[data-chart]").forEach(cv => {
      const src = cv.dataset.source ? document.querySelector(cv.dataset.source) : null;
      if (!src) return;
      let cfg;
      try { cfg = JSON.parse(src.textContent); } catch (e) { return; }
      if (!cfg || !cfg.labels) return;
      const type = cv.dataset.type || "bar";
      const stacked = cv.dataset.stacked === "1";
      const hideLegend = cv.dataset.legend === "0";
      const currency = cv.dataset.format === "percent";

      const palette = i => {
        const c = (cfg.series && cfg.series[i] && cfg.series[i].color) || COLORS[i % COLORS.length];
        const hex = v[COLORS.includes(c) ? c : COLORS[i % COLORS.length]] || v.signal;
        return css(c, hex);
      };
      const perSlice = cfg.colors && cfg.colors.length
        ? cfg.colors.map(c => "rgba(" + hexToRgb(css(c, v.signal)) + ",.82)")
        : null;
      const series = cfg.series && cfg.series.length
        ? cfg.series.map((s, i) => ({
            label: s.label || "",
            data: s.data || [],
            backgroundColor: type === "line" ? "transparent"
              : s.color ? "rgba(" + hexToRgb(palette(i)) + ",.82)" : "rgba(" + hexToRgb(palette(i)) + ",.82)",
            borderColor: palette(i),
            borderWidth: 2,
            borderRadius: type === "bar" ? 6 : 0,
            pointRadius: type === "line" ? 3 : 0,
            pointBackgroundColor: palette(i),
            tension: .35,
            fill: type === "line" && s.fill !== false,
          }))
        : [{
            label: cfg.singleLabel || "",
            data: cfg.values || [],
            backgroundColor: perSlice || "rgba(" + hexToRgb(palette(0)) + ",.82)",
            borderColor: palette(0),
            borderWidth: 2,
            borderRadius: type === "bar" ? 6 : 0,
            pointRadius: type === "line" ? 3 : 0,
            pointBackgroundColor: palette(0),
            tension: .35,
          }];

      const showLegend = !hideLegend && (type === "doughnut"
        ? (cfg.values || []).length > 1
        : !!(cfg.series && cfg.series.length > 1 && cfg.series.some(s => s.label)));
      const opts = {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 550, easing: "easeOutQuart" },
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            display: showLegend,
            position: type === "doughnut" ? "bottom" : "top",
            labels: { color: v.muted, boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 3, padding: 16 },
          },
          tooltip: {
            backgroundColor: v.ink, titleColor: "#fff", bodyColor: "#fff", padding: 10, cornerRadius: 8,
            callbacks: currency ? { label: c => " " + (c.dataset.label ? c.dataset.label + ": " : "") + fmt(c.parsed.y) } : undefined,
          },
        },
        scales: type === "bar" || type === "line" ? {
          x: { stacked: stacked, grid: { display: false }, ticks: { color: v.muted, maxRotation: 0 } },
          y: { stacked: stacked, beginAtZero: true, grid: { color: v.line }, border: { display: false },
               ticks: { color: v.muted, precision: 0, callback: currency ? v2 => fmt(v2) : undefined } },
        } : undefined,
      };
      if (type === "doughnut") opts.cutout = "72%";

      if (cv._chart) cv._chart.destroy();
      cv._chart = new Chart(cv, { type, data: { labels: cfg.labels, datasets: series }, options: opts });
    });
  }

  const fmt = v2 => (v2 === null || v2 === undefined) ? "" : (Math.round(v2 * 10) / 10).toLocaleString("ru") + "%";
  const hexToRgb = hex => {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return m ? parseInt(m[1], 16) + "," + parseInt(m[2], 16) + "," + parseInt(m[3], 16) : "243,112,33";
  };

  window.addEventListener("themechange", draw);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", draw);
  else draw();
})();
