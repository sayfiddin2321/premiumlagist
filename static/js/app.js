(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || ($("input[name=csrfmiddlewaretoken]") || {}).value || "";

  // ---- i18n helper ----
  let I18N = {};
  try {
    const el = $("#lms-i18n");
    if (el) I18N = JSON.parse(el.textContent || "{}");
  } catch (e) {}
  window.I18N = I18N;
  const tr = (k, fb) => (I18N && I18N[k]) || fb || k;
  // Yangi (ö ğ ş ç) va eski (o' g' sh ch) yozuvda bir xil qidiriladi
  const FOLD = { "ö": "o'", "ğ": "g'", "ş": "sh", "ç": "ch", "ʻ": "'", "ʼ": "'", "’": "'", "‘": "'", "`": "'" };
  const fold = s => String(s).toLowerCase().replace(/[öğşçʻʼ’‘`]/g, c => FOLD[c]);
  const post = (url, data) => fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf(), "X-Requested-With": "fetch" }, body: new URLSearchParams(data) });

  // ---- Theme toggle ----
  const themeMeta = $('meta[name="theme-color"]');
  const syncTheme = () => {
    const dark = document.documentElement.dataset.theme === "dark";
    $$("[data-theme-toggle]").forEach(b => {
      const label = $("[data-theme-label]", b);
      if (label) label.textContent = dark ? tr("theme.light", "Yorug'") : tr("theme.dark", "Qorong'i");
      b.setAttribute("aria-label", dark ? tr("theme.to_light") : tr("theme.to_dark"));
    });
    if (themeMeta) themeMeta.content = dark ? "#0B1020" : "#F6F8FD";
    window.dispatchEvent(new CustomEvent("themechange"));
  };
  syncTheme();
  $$("[data-theme-toggle]").forEach(b => b.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    const apply = () => {
      document.documentElement.dataset.theme = next;
      document.documentElement.style.colorScheme = next;
      try { localStorage.setItem("premium_logist_theme", next); } catch (e) {}
      syncTheme();
    };
    if (!document.startViewTransition || matchMedia("(prefers-reduced-motion:reduce)").matches) return apply();
    const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const vt = document.startViewTransition(apply);
    vt.finished.catch(() => {});
    vt.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px at ${x}px ${y}px)`] },
      { duration: 480, easing: "cubic-bezier(.4,0,.2,1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
  }));

  // ---- Toast ----
  const box = document.createElement("div");
  box.className = "toasts"; box.setAttribute("role", "status"); box.setAttribute("aria-live", "polite");
  document.body.appendChild(box);
  window.toast = function (text, level) {
    const t = document.createElement("div");
    t.className = "toast " + (level || "info"); t.textContent = text; box.appendChild(t);
    setTimeout(() => t.remove(), level === "error" ? 8000 : 5000);
    t.addEventListener("click", () => t.remove());
  };
  $$("#flash span").forEach(m => toast(m.textContent, m.dataset.level));

  // ---- Chap menyu: telefonda ochiladi, kompyuterda yig'iladi ----
  const sb = $(".sidebar"), app = $(".app"), root = document.documentElement;
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };
  if (sb) {
    const burger = $(".burger");
    const setOpen = open => {
      sb.classList.toggle("open", open); root.classList.toggle("sidebar-open", open);
      if (burger) burger.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) { const a = $("a.on", sb) || $("a", sb); if (a) a.focus({ preventScroll: true }); }
    };
    if (burger) burger.addEventListener("click", () => setOpen(!sb.classList.contains("open")));
    $$("[data-more]").forEach(b => b.addEventListener("click", () => setOpen(true)));
    $$(".sb-backdrop, [data-sb-close]").forEach(b => b.addEventListener("click", () => setOpen(false)));
    document.addEventListener("keydown", e => { if (e.key === "Escape" && sb.classList.contains("open")) { setOpen(false); burger && burger.focus(); } });
    $$(".nav a", sb).forEach(a => { const l = $(".lbl", a); if (l && !a.title) a.title = l.textContent.trim(); });
    const cur = $("a.on", sb), nav = $(".nav", sb);
    if (cur && nav && cur.offsetTop > nav.clientHeight - 80) nav.scrollTop = cur.offsetTop - nav.clientHeight / 2;
  }
  $$("[data-sb-collapse]").forEach(b => b.addEventListener("click", () => {
    const c = app.classList.toggle("sb-collapsed"); store("pl_sb_collapsed", c ? "1" : "0"); b.setAttribute("aria-pressed", c);
    setTimeout(() => window.dispatchEvent(new Event("resize")), 260);
  }));
  $$(".nav-group").forEach(g => {
    const id = "pl_nav_grp_" + (g.dataset.group || ""), btn = $(".nav-group-btn", g);
    if (!btn) return;
    if (store(id) === "closed" && !$("a.on", g)) g.classList.add("closed");
    btn.setAttribute("aria-expanded", !g.classList.contains("closed"));
    btn.addEventListener("click", () => { const c = g.classList.toggle("closed"); store(id, c ? "closed" : "open"); btn.setAttribute("aria-expanded", !c); });
  });
  const sNav = $(".s-nav"), sBurger = $("[data-site-menu]");
  if (sNav && sBurger) {
    sBurger.addEventListener("click", () => sBurger.setAttribute("aria-expanded", sNav.classList.toggle("open")));
    sNav.addEventListener("click", e => { if (e.target.closest("a")) { sNav.classList.remove("open"); sBurger.setAttribute("aria-expanded", "false"); } });
  }

  // ---- Jadval: telefonda karta ko'rinishi uchun ustun nomlari ----
  $$("table.data").forEach(t => {
    const heads = $$("thead th", t).map(h => h.textContent.trim());
    $$("tbody tr, tfoot tr", t).forEach(r => $$("td", r).forEach((c, i) => {
      if (c.dataset.label === undefined) c.dataset.label = c.colSpan > 1 ? "" : (heads[i] || "");
      if (!c.textContent.trim() && !c.children.length) c.classList.add("emp");
    }));
  });

  // ---- Password visibility ----
  $$("[data-toggle-pw]").forEach(b => b.addEventListener("click", () => {
    const i = $(b.dataset.togglePw), show = i.type === "password";
    i.type = show ? "text" : "password";
    $$("span", b).forEach(x => { x.hidden = !x.hidden; });
    b.setAttribute("aria-label", show ? tr("auth.hide_pw") : tr("auth.show_pw"));
  }));

  // ---- Confirmation dialog ----
  const dlg = document.createElement("dialog");
  dlg.innerHTML =
    '<div class="in"><h3 id="cf-title"></h3><p id="cf-text" class="muted"></p>' +
    '<div class="foot"><button type="button" class="btn" id="cf-no"></button>' +
    '<button type="button" class="btn primary" id="cf-yes"></button></div></div>';
  document.body.appendChild(dlg);
  $("#cf-title", dlg).textContent = tr("confirm.title", "Tasdiqlang");
  $("#cf-no", dlg).textContent = tr("confirm.cancel", "Bekor qilish");
  $("#cf-yes", dlg).textContent = tr("confirm.ok", "Tasdiqlash");
  let pending = null;
  $("#cf-no", dlg).onclick = () => dlg.close();
  $("#cf-yes", dlg).onclick = () => { dlg.close(); if (pending) { pending.dataset.confirmed = "1"; pending.requestSubmit ? pending.requestSubmit() : pending.submit(); } };
  document.addEventListener("submit", e => {
    const f = e.target, sub = e.submitter, msg = (sub && sub.dataset.confirm) || f.dataset.confirm;
    if (msg && !f.dataset.confirmed && !(f.checkValidity && !f.noValidate && !f.checkValidity())) {
      e.preventDefault(); pending = f; $("#cf-text", dlg).textContent = msg;
      $("#cf-title", dlg).textContent = (sub && sub.dataset.confirmTitle) || f.dataset.confirmTitle || tr("confirm.title", "Tasdiqlang");
      dlg.showModal(); return;
    }
    if (f.dataset.noload === undefined && sub && !sub.classList.contains("noload")) {
      setTimeout(() => { sub.classList.add("loading"); }, 0);
    }
  }, true);
  window.addEventListener("pageshow", () => $$(".btn.loading").forEach(b => b.classList.remove("loading")));

  // ---- Modals ----
  $$("[data-open]").forEach(b => b.addEventListener("click", () => { const d = $(b.dataset.open); if (d) d.showModal(); }));
  $$("[data-close]").forEach(b => b.addEventListener("click", () => b.closest("dialog").close()));

  // ---- Auto-submit filters & select all ----
  $$("[data-autosubmit]").forEach(s => s.addEventListener("change", () => s.form.submit()));
  $$("[data-select-all]").forEach(b => b.addEventListener("click", () => {
    const t = $(b.dataset.selectAll); const boxes = $$("input[type=checkbox]", t);
    const all = boxes.every(x => x.checked); boxes.forEach(x => x.checked = !all);
  }));
  $$("[data-filter-list]").forEach(inp => inp.addEventListener("input", () => {
    const q = fold(inp.value);
    $$(inp.dataset.filterList + " li, " + inp.dataset.filterList + " label.item").forEach(li => li.style.display = fold(li.textContent).includes(q) ? "" : "none");
  }));

  // ---- Live card/list filtering ----
  $$("[data-filter]").forEach(inp => inp.addEventListener("input", () => {
    const q = fold(inp.value);
    const box = $(inp.dataset.filter);
    if (!box) return;
    $$("[data-item]", box).forEach(it => it.style.display = fold(it.textContent).includes(q) ? "" : "none");
    const visible = $$("[data-item]", box).filter(it => it.style.display !== "none").length;
    const none = $("[data-filter-empty]", box);
    if (none) none.style.display = visible ? "none" : "";
  }));

  // ---- Rich editor ----
  $$(".editor").forEach(ed => {
    const area = $(".area", ed), target = $(ed.dataset.target), form = ed.closest("form");
    area.innerHTML = target.value || "";
    const run = (c, v) => { area.focus(); document.execCommand(c, false, v || null); };
    ed.addEventListener("click", e => {
      const b = e.target.closest("button[data-cmd]"); if (!b) return; e.preventDefault();
      const c = b.dataset.cmd;
      if (c === "h2" || c === "h3") run("formatBlock", c);
      else if (c === "p") run("formatBlock", "p");
      else if (c === "quote") run("formatBlock", "blockquote");
      else if (c === "link") { const u = prompt(tr("editor.link_prompt", "https://...")); if (u && /^(https?:|mailto:)/i.test(u)) run("createLink", u); }
      else if (c === "table") {
        const r = parseInt(prompt(tr("editor.rows_prompt", "3"), "3"), 10), k = parseInt(prompt(tr("editor.cols_prompt", "3"), "3"), 10);
        if (r > 0 && k > 0 && r < 30 && k < 12) {
          let h = "<table><thead><tr>" + "<th>&nbsp;</th>".repeat(k) + "</tr></thead><tbody>";
          for (let i = 1; i < r; i++) h += "<tr>" + "<td>&nbsp;</td>".repeat(k) + "</tr>"; h += "</tbody></table><p></p>";
          run("insertHTML", h);
        }
      } else if (c === "image") { $(".img-input", ed).click(); }
      else if (c === "clear") run("removeFormat");
      else run(c);
    });
    $(".img-input", ed).addEventListener("change", async function () {
      if (!this.files[0]) return;
      const fd = new FormData(); fd.append("image", this.files[0]);
      try {
        const r = await fetch(ed.dataset.upload, { method: "POST", body: fd, headers: { "X-CSRFToken": csrf() }, credentials: "same-origin" });
        const j = await r.json();
        if (j.url) { area.focus(); document.execCommand("insertImage", false, j.url); } else toast(j.error || tr("editor.img_error"), "error");
      } catch (e) { toast(tr("editor.img_upload_error"), "error"); }
      this.value = "";
    });
    if (form) form.addEventListener("submit", () => { target.value = area.innerHTML; });
  });

  // ---- Lesson & question dynamic forms ----
  const kind = $("#id_kind");
  if (kind) {
    const sync = () => $$("[data-kind]").forEach(s => s.hidden = s.dataset.kind.split(" ").indexOf(kind.value) < 0);
    kind.addEventListener("change", sync); sync();
    const vf = $("#id_video_file"), dur = $("#id_duration_seconds");
    if (vf && dur) vf.addEventListener("change", () => {
      const f = vf.files[0]; if (!f) return;
      const v = document.createElement("video"); v.preload = "metadata";
      v.onloadedmetadata = () => { if (isFinite(v.duration)) dur.value = Math.round(v.duration); URL.revokeObjectURL(v.src); };
      v.src = URL.createObjectURL(f);
    });
  }
  const qsync = () => {
    const k = $("select[name=kind]");
    if (!k || !$("[data-qshow]")) return;
    $$("[data-qshow]").forEach(s => {
      s.hidden = s.dataset.qshow.split(" ").indexOf(k.value) < 0;
    });
    const help = $("#question-kind-help");
    if (help) {
      help.textContent = k.value === "text"
        ? tr("quiz.help_text")
        : k.value === "image"
          ? tr("quiz.help_image")
          : tr("quiz.help_single");
    }
  };
  if ($("[data-qshow]")) {
    $("select[name=kind]").addEventListener("change", qsync);
    qsync();
  }

  // ---- Video progress ping ----
  const pl = $("#player");
  if (pl) {
    const url = pl.dataset.ping; let lastSent = 0, viewed = false;
    const ping = (ev) => fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf(), "Content-Type": "application/json" },
      body: JSON.stringify({ event: ev, position: Math.floor(pl.currentTime || 0), duration: Math.floor(pl.duration || 0) }), keepalive: true }).catch(() => {});
    pl.addEventListener("loadedmetadata", () => { const s = parseInt(pl.dataset.start || "0", 10); if (s > 5 && s < pl.duration - 5) pl.currentTime = s; });
    pl.addEventListener("play", () => { if (!viewed) { viewed = true; ping("view"); } });
    pl.addEventListener("timeupdate", () => { if (Date.now() - lastSent > 10000) { lastSent = Date.now(); ping("progress"); } });
    pl.addEventListener("pause", () => ping("progress"));
    window.addEventListener("pagehide", () => ping("progress"));
  } else if ($("[data-view-ping]")) {
    const el = $("[data-view-ping]");
    setTimeout(() => fetch(el.dataset.viewPing, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf(), "Content-Type": "application/json" }, body: JSON.stringify({ event: "view" }) }).catch(() => {}), 6000);
  }

  // ---- Quiz timer & navigation ----
  const tm = $("#timer");
  if (tm) {
    let left = parseInt(tm.dataset.left, 10); const form = tm.closest("form") || $("#testform");
    const out = $("#timer-text");
    const draw = () => { const m = Math.floor(left / 60), s = left % 60; out.textContent = m + ":" + String(s).padStart(2, "0"); tm.classList.toggle("low", left <= 60); };
    draw();
    const iv = setInterval(() => {
      left--; draw();
      if (left <= 0) {
        clearInterval(iv);
        form.dataset.confirmed = "1";
        window.onbeforeunload = null;
        toast(tr("quiz.time_up"), "warning");
        form.submit();
      }
    }, 1000);
  }
  const tf = $("#testform");
  if (tf) {
    let dirty = false;
    tf.addEventListener("change", () => { dirty = true; });
    tf.addEventListener("input", () => { dirty = true; });
    window.onbeforeunload = () => dirty ? tr("quiz.unanswered_warn") : undefined;
    tf.addEventListener("submit", () => { window.onbeforeunload = null; });
    const questions = $$("[data-question]", tf);
    const next = $("#next-question", tf), prev = $("#previous-question", tf), finish = $("#finish-test", tf);
    let current = 0;
    const grid = $("#question-grid"), bar = $("#test-progress-bar"), baseMsg = tf.dataset.confirm;
    const answered = q => {
      const radios = $$("input[type=radio]", q);
      if (radios.length) return radios.some(r => r.checked);
      const area = $("textarea", q);
      return !!(area && area.value.trim());
    };
    const cells = grid ? questions.map((q, i) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = i + 1; b.className = "noload";
      b.addEventListener("click", () => { current = i; syncNavigation(true); });
      grid.appendChild(b); return b;
    }) : [];
    const syncNavigation = moved => {
      if (!questions.length) return;
      const n = questions.filter(answered).length, last = current === questions.length - 1;
      questions.forEach((x, i) => { x.hidden = i !== current; });
      cells.forEach((b, i) => { b.className = "noload" + (i === current ? " on" : answered(questions[i]) ? " done" : ""); b.setAttribute("aria-current", i === current); });
      if (next) next.hidden = last;
      if (prev) prev.disabled = current === 0;
      if (finish) finish.classList.toggle("primary", last || n === questions.length);
      ["#current-question", "#test-current"].forEach(s => { const e = $(s); if (e) e.textContent = current + 1; });
      const c = $("#answered"); if (c) c.textContent = n;
      if (bar) bar.style.width = (n / questions.length * 100) + "%";
      const miss = questions.length - n;
      if (baseMsg) tf.dataset.confirm = miss ? tr("Javobsiz savollar: {n}. Baribir yakunlaysizmi?").replace("{n}", miss) : baseMsg;
      if (moved) { const t = $("input:checked, input[type=radio], textarea", questions[current]); if (t) t.focus({ preventScroll: true }); window.scrollTo({ top: 0 }); }
    };
    const upd = () => syncNavigation();
    if (next) next.addEventListener("click", () => {
      if (current < questions.length - 1) { current++; syncNavigation(true); }
    });
    if (prev) prev.addEventListener("click", () => {
      if (current > 0) { current--; syncNavigation(true); }
    });
    tf.addEventListener("change", upd);
    tf.addEventListener("input", upd);
    syncNavigation();
  }

  // ---- Copy credentials button ----
  $$("[data-copy-creds]").forEach(btn => btn.addEventListener("click", async () => {
    const txt = btn.dataset.copyCreds || "";
    try {
      await navigator.clipboard.writeText(txt);
      toast(tr("Login va parol nusxalandi"), "success");
    } catch (e) {
      const ta = document.createElement("textarea");
      ta.value = txt; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); toast(tr("Login va parol nusxalandi"), "success"); } catch (_e) {}
      ta.remove();
    }
  }));

  // ---- Real Video / File Upload Progress Bar (0% -> 100%) ----
  const fmtMB = bytes => (bytes / (1024 * 1024)).toFixed(1) + " MB";
  $$("form[data-upload-progress]").forEach(form => {
    form.addEventListener("submit", e => {
      const fileInputs = $$("input[type=file]", form);
      const totalBytes = fileInputs.reduce((acc, inp) => {
        if (!inp.files) return acc;
        for (const f of inp.files) acc += f.size;
        return acc;
      }, 0);
      if (totalBytes <= 0) return; // normal submit if no file chosen

      e.preventDefault();
      let box = $(".upload-progress", form);
      if (!box) {
        box = document.createElement("div");
        box.className = "upload-progress";
        box.innerHTML =
          '<div class="upload-progress-top"><span data-up-label></span>' +
          '<span class="row nw"><span data-up-pct>0%</span>' +
          '<button type="button" class="btn sm danger noload" data-up-cancel>' + tr('confirm.cancel') + '</button></span></div>' +
          '<div class="upload-progress-track"><div class="upload-progress-fill" data-up-fill></div></div>' +
          '<div class="muted small" data-up-meta></div>';
        form.appendChild(box);
      }
      box.classList.remove("done");
      const lbl = $("[data-up-label]", box);
      const pctEl = $("[data-up-pct]", box);
      const fill = $("[data-up-fill]", box);
      const meta = $("[data-up-meta]", box);
      const cancelBtn = $("[data-up-cancel]", box);
      const submitBtns = $$("button[type=submit]", form);
      submitBtns.forEach(b => { b.disabled = true; });

      const xhr = new XMLHttpRequest();
      xhr.open("POST", form.getAttribute("action") || window.location.href, true);
      xhr.withCredentials = true;

      xhr.upload.addEventListener("progress", ev => {
        if (!ev.lengthComputable) return;
        const pct = Math.min(100, Math.round((ev.loaded / ev.total) * 100));
        fill.style.width = pct + "%";
        pctEl.textContent = pct + "%";
        meta.textContent = fmtMB(ev.loaded) + " / " + fmtMB(ev.total);
        if (pct >= 100) {
          box.classList.add("done");
          lbl.textContent = tr("Server saqlamoqda...");
        } else {
          lbl.textContent = tr("Fayl yuklanmoqda...");
        }
      });

      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 400) {
          const finalUrl = xhr.responseURL || "";
          if (finalUrl && finalUrl !== window.location.href) {
            window.location.href = finalUrl;
            return;
          }
          // Validation error returned 200 HTML -> render it cleanly
          document.open();
          document.write(xhr.responseText);
          document.close();
        } else {
          toast(tr("Yuklashda xatolik. Qayta urinib ko'ring."), "error");
          submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
        }
      });

      xhr.addEventListener("error", () => {
        toast(tr("Tarmoq xatoligi. Internet aloqasini tekshiring."), "error");
        submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
      });

      xhr.addEventListener("abort", () => {
        toast(tr("Yuklash bekor qilindi."), "warning");
        box.remove();
        submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
      });

      if (cancelBtn) cancelBtn.onclick = () => xhr.abort();
      xhr.send(new FormData(form));
    });
  });

  // ---- Nusxalash tugmalari ----
  const copyText = async txt => {
    try { await navigator.clipboard.writeText(txt); return true; } catch (e) {
      const ta = document.createElement("textarea"); ta.value = txt; ta.style.position = "fixed"; document.body.appendChild(ta); ta.select();
      let ok = false; try { ok = document.execCommand("copy"); } catch (_e) {} ta.remove(); return ok;
    }
  };
  $$("[data-copy]").forEach(b => b.addEventListener("click", async () => {
    const el = b.dataset.copy.startsWith("#") ? $(b.dataset.copy) : null;
    const ok = await copyText(el ? (el.value || el.textContent) : b.dataset.copy);
    toast(tr(ok ? "Nusxalandi" : "Nusxalab bo'lmadi"), ok ? "success" : "error");
  }));

  // ---- Bo'limlar (tab) ----
  $$("[data-tabs]").forEach(box => {
    const btns = $$("button[data-tab]", box);
    const show = b => btns.forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on); const p = $(x.dataset.tab); if (p) p.hidden = !on; });
    btns.forEach(b => b.addEventListener("click", () => { show(b); window.dispatchEvent(new Event("resize")); }));
    show(btns.find(b => b.dataset.tab === location.hash) || btns.find(b => { const p = $(b.dataset.tab); return p && $(".err", p); }) || btns[0]);
  });

  // ---- Katalog: fan bo'yicha saralash va qidirish ----
  $$("[data-catalog]").forEach(box => {
    const items = $$("[data-sub]", box), chips = $$("[data-chip]", box), inp = $("[data-cat-q]", box), none = $("[data-cat-empty]", box);
    let sub = "";
    const run = () => {
      const q = fold(inp ? inp.value : "").trim(); let n = 0;
      items.forEach(i => { const ok = (!sub || i.dataset.sub === sub) && fold(i.textContent).includes(q); i.hidden = !ok; n += ok; });
      if (none) none.hidden = n > 0;
    };
    chips.forEach(c => c.addEventListener("click", () => { sub = c.dataset.chip; chips.forEach(x => { x.classList.toggle("on", x === c); x.setAttribute("aria-pressed", x === c); }); run(); }));
    if (inp) inp.addEventListener("input", run);
  });

  // ---- Uzun ro'yxatdan qidirib tanlash ----
  $$("select[data-search]").forEach(sel => {
    if (sel.options.length < 9) return;
    const wrap = document.createElement("div"), inp = document.createElement("input"), list = document.createElement("div");
    wrap.className = "combo"; list.className = "combo-list"; list.hidden = true;
    inp.type = "text"; inp.autocomplete = "off"; inp.placeholder = sel.options[0] && !sel.options[0].value ? sel.options[0].text : "";
    const cur = () => { const o = sel.selectedOptions[0]; inp.value = o && o.value ? o.text : ""; };
    sel.after(wrap); wrap.append(inp, list); sel.hidden = true; inp.id = sel.id + "_q";
    const lab = $('label[for="' + sel.id + '"]'); if (lab) lab.htmlFor = inp.id;
    cur();
    const draw = q => {
      list.textContent = "";
      const hits = Array.from(sel.options).filter(o => fold(o.text).includes(q)).slice(0, 60);
      hits.forEach(o => { const b = document.createElement("button"); b.type = "button"; b.className = "noload"; b.textContent = o.text || "—"; b.addEventListener("mousedown", e => { e.preventDefault(); pick(o); }); list.appendChild(b); });
      if (!hits.length) { const d = document.createElement("div"); d.className = "muted small"; d.style.padding = "10px"; d.textContent = tr("Hech narsa topilmadi"); list.appendChild(d); }
      list.hidden = false;
    };
    const pick = o => { sel.value = o.value; cur(); list.hidden = true; sel.dispatchEvent(new Event("change", { bubbles: true })); };
    inp.addEventListener("focus", () => { inp.select(); draw(""); });
    inp.addEventListener("input", () => draw(fold(inp.value.trim())));
    inp.addEventListener("blur", () => { list.hidden = true; if (!inp.value.trim() && sel.options[0] && !sel.options[0].value) sel.value = ""; cur(); });
    inp.addEventListener("keydown", e => {
      const bs = $$("button", list), i = bs.findIndex(b => b.classList.contains("on"));
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); const n = bs[(i + (e.key === "ArrowDown" ? 1 : -1) + bs.length) % bs.length]; bs.forEach(b => b.classList.remove("on")); if (n) { n.classList.add("on"); n.scrollIntoView({ block: "nearest" }); } }
      else if (e.key === "Enter" && !list.hidden) { e.preventDefault(); const b = bs[i < 0 ? 0 : i]; if (b) b.dispatchEvent(new MouseEvent("mousedown", { cancelable: true })); }
      else if (e.key === "Escape") list.hidden = true;
    });
  });

  // ---- Lidlar doskasi (kanban) ----
  const board = $(".board[data-status-url]");
  if (board) {
    let drag = null;
    const count = () => $$(".col", board).forEach(c => { const b = $("[data-count]", c); if (b) b.textContent = parseInt(b.dataset.extra || "0", 10) + $$(".lead", c).length; const e = $("[data-col-empty]", c); if (e) e.hidden = !!$(".lead", c); });
    const move = async (card, col) => {
      const from = card.closest(".col"), nxt = card.nextElementSibling, st = col.dataset.status;
      if (from === col) return;
      $(".cards", col).prepend(card); count();
      const sel = $("select", card); if (sel) sel.value = st;
      let ok = false;
      try { ok = (await post(board.dataset.statusUrl.replace("/0/", "/" + card.dataset.id + "/"), { status: st })).ok; } catch (e) {}
      if (!ok) { $(".cards", from).insertBefore(card, nxt); if (sel) sel.value = from.dataset.status; count(); }
      toast(tr(ok ? "Saqlandi" : "Saqlab bo'lmadi. Qayta urinib ko'ring."), ok ? "success" : "error");
    };
    $$(".lead", board).forEach(c => {
      c.addEventListener("dragstart", e => { drag = c; c.classList.add("drag"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.dataset.id); });
      c.addEventListener("dragend", () => { c.classList.remove("drag"); drag = null; $$(".col.over", board).forEach(x => x.classList.remove("over")); });
      const sel = $("select", c); if (sel) sel.addEventListener("change", () => move(c, $('.col[data-status="' + sel.value + '"]', board)));
    });
    $$(".col", board).forEach(col => {
      col.addEventListener("dragover", e => { if (drag) { e.preventDefault(); col.classList.add("over"); } });
      col.addEventListener("dragleave", e => { if (!col.contains(e.relatedTarget)) col.classList.remove("over"); });
      col.addEventListener("drop", e => { e.preventDefault(); col.classList.remove("over"); if (drag) move(drag, col); });
    });
    count();
  }

  // ---- Forma muharririda jonli ko'rinish ----
  $$("[data-live]").forEach(out => {
    const src = document.getElementsByName(out.dataset.live)[0]; if (!src) return;
    const wrap = out.dataset.liveList;
    const sync = () => {
      const v = src.value.trim();
      if (wrap) { out.textContent = ""; v.split("\n").filter(x => x.trim()).forEach(x => { const el = document.createElement(wrap); el.textContent = x.trim(); out.appendChild(el); }); }
      else out.textContent = v || out.dataset.fallback || "";
      const box = out.closest("[data-live-box]"); if (box) box.hidden = !v;
    };
    src.addEventListener("input", sync); sync();
  });

  // ---- Umumiy belgilash va tanlanganlar soni ----
  $$("[data-check-all]").forEach(m => {
    const box = $(m.dataset.checkAll), out = $("[data-checked]"), all = () => $$("input[type=checkbox][name]", box);
    const sync = () => { const n = all().filter(x => x.checked).length; if (out) out.textContent = tr("Tanlangan: {n}").replace("{n}", n); m.checked = n > 0 && n === all().length; };
    m.addEventListener("change", () => { all().forEach(x => { x.checked = m.checked; }); sync(); });
    box.addEventListener("change", sync); sync();
  });

  const goto = document.body.dataset.scrollTo;
  if (goto) { const el = document.getElementById(goto); if (el) el.scrollIntoView(); }
})();


// ---- Global Smart Search (Ctrl + K) ----
(function () {
  const dlg = document.getElementById("smart-search-dlg");
  const inp = document.getElementById("ss-input");
  const res = document.getElementById("ss-results");
  if (!dlg || !inp || !res) return;
  const url = dlg.dataset.searchUrl;
  let timer = null, activeIdx = -1;

  function openSearch() {
    if (!dlg.open) dlg.showModal();
    inp.focus();
    inp.select();
  }
  function closeSearch() { if (dlg.open) dlg.close(); }

  document.querySelectorAll("[data-smart-search]").forEach(b => b.addEventListener("click", openSearch));
  document.querySelectorAll("[data-ss-close]").forEach(b => b.addEventListener("click", closeSearch));
  dlg.addEventListener("click", (e) => { if (e.target === dlg) closeSearch(); });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      dlg.open ? closeSearch() : openSearch();
    }
  });

  function render(groups, q) {
    activeIdx = -1;
    if (!q) {
      res.innerHTML = '<div class="ss-empty">Qidirish uchun yozing (ism, telefon, guruh, kurs, filial...)</div>';
      return;
    }
    if (!groups || !groups.length) {
      res.innerHTML = '<div class="ss-empty">Hech narsa topilmadi</div>';
      return;
    }
    res.innerHTML = groups.map(g => {
      const items = g.items.map(it =>
        `<a class="ss-item" href="${it.url}"><div><b>${it.title.replace(/</g,"&lt;")}</b>${it.sub ? `<span>${it.sub.replace(/</g,"&lt;")}</span>` : ""}</div><span>→</span></a>`
      ).join("");
      return `<div class="ss-grp-title">${g.title}</div>${items}`;
    }).join("");
  }

  inp.addEventListener("input", () => {
    clearTimeout(timer);
    const q = inp.value.trim();
    if (!q) { render([], ""); return; }
    timer = setTimeout(() => {
      fetch(`${url}?q=${encodeURIComponent(q)}`, { headers: { "X-Requested-With": "XMLHttpRequest" } })
        .then(r => r.json())
        .then(d => render(d.groups || [], q))
        .catch(() => {});
    }, 150);
  });

  inp.addEventListener("keydown", (e) => {
    const links = Array.from(res.querySelectorAll(".ss-item"));
    if (!links.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      activeIdx = (activeIdx + 1) % links.length;
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeIdx = (activeIdx - 1 + links.length) % links.length;
    } else if (e.key === "Enter" && activeIdx >= 0) {
      e.preventDefault();
      links[activeIdx].click();
      return;
    } else {
      return;
    }
    links.forEach((el, i) => el.classList.toggle("on", i === activeIdx));
    if (links[activeIdx]) links[activeIdx].scrollIntoView({ block: "nearest" });
  });
})();
