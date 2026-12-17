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

  // ---- Theme toggle ----
  const themeMeta = $('meta[name="theme-color"]');
  const syncTheme = () => {
    const dark = document.documentElement.dataset.theme === "dark";
    $$("[data-theme-toggle]").forEach(b => {
      const label = $("[data-theme-label]", b);
      if (label) label.textContent = dark ? tr("theme.light", "Yorug'") : tr("theme.dark", "Qorong'i");
      b.setAttribute("aria-label", dark ? tr("theme.to_light") : tr("theme.to_dark"));
    });
    if (themeMeta) themeMeta.content = dark ? "#07111e" : "#f4f7fb";
    window.dispatchEvent(new CustomEvent("themechange"));
  };
  syncTheme();
  $$("[data-theme-toggle]").forEach(b => b.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    document.documentElement.style.colorScheme = next;
    try { localStorage.setItem("premium_logist_theme", next); } catch (e) {}
    syncTheme();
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

  // ---- Sidebar ----
  const sb = $(".sidebar"), bg = $(".burger");
  if (bg && sb) {
    const setSidebar = (open) => {
      sb.classList.toggle("open", open);
      bg.setAttribute("aria-expanded", open ? "true" : "false");
      document.documentElement.classList.toggle("sidebar-open", open);
    };
    bg.setAttribute("aria-expanded", "false");
    bg.addEventListener("click", () => setSidebar(!sb.classList.contains("open")));
    document.addEventListener("click", e => {
      if (sb.classList.contains("open") && !sb.contains(e.target) && e.target !== bg) setSidebar(false);
    });
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && sb.classList.contains("open")) {
        setSidebar(false);
        bg.focus();
      }
    });
  }

  // ---- Password visibility ----
  $$("[data-toggle-pw]").forEach(b => b.addEventListener("click", () => {
    const i = $(b.dataset.togglePw); const show = i.type === "password";
    i.type = show ? "text" : "password";
    b.textContent = show ? tr("auth.hide_pw", "Yashirish") : tr("auth.show_pw", "Ko'rsatish");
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
    if (msg && !f.dataset.confirmed) {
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
    const q = inp.value.toLowerCase();
    $$(inp.dataset.filterList + " li, " + inp.dataset.filterList + " label.item").forEach(li => li.style.display = li.textContent.toLowerCase().includes(q) ? "" : "none");
  }));

  // ---- Live card/list filtering ----
  $$("[data-filter]").forEach(inp => inp.addEventListener("input", () => {
    const q = inp.value.toLowerCase();
    const box = $(inp.dataset.filter);
    if (!box) return;
    $$("[data-item]", box).forEach(it => it.style.display = it.textContent.toLowerCase().includes(q) ? "" : "none");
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
    const names = new Set($$("input[type=radio]", tf).map(r => r.name));
    const questions = $$("[data-question]", tf);
    const next = $("#next-question", tf), prev = $("#previous-question", tf), finish = $("#finish-test", tf);
    let current = 0;
    const answered = (q) => {
      const radios = $$("input[type=radio]", q);
      if (radios.length) return radios.some(r => r.checked);
      const textarea = $("textarea", q);
      return !!(textarea && textarea.value.trim());
    };
    const syncNavigation = () => {
      const q = questions[current];
      if (!q) return;
      questions.forEach((item, i) => { item.hidden = i !== current; });
      if (next) {
        next.disabled = !answered(q);
        next.hidden = current === questions.length - 1 || !answered(q);
      }
      if (prev) prev.hidden = current === 0;
      if (finish) finish.hidden = current !== questions.length - 1 || !answered(q);
      const currentLabel = $("#current-question"), currentNav = $("#test-current");
      if (currentLabel) currentLabel.textContent = current + 1;
      if (currentNav) currentNav.textContent = current + 1;
      const bar = $("#test-progress-bar");
      if (bar) bar.style.width = questions.length ? ((current + 1) / questions.length * 100) + "%" : "0";
      if (finish && current === questions.length - 1) finish.disabled = !answered(q);
      if (q) {
        const focusTarget = $("input[type=radio], textarea", q);
        if (focusTarget) focusTarget.focus({ preventScroll: true });
      }
    };
    const upd = () => {
      const c = $("#answered"); let n = 0;
      names.forEach(nm => { if ($("input[name='" + nm + "']:checked", tf)) n++; });
      $$("textarea", tf).forEach(t => { if (t.value.trim()) n++; });
      if (c) c.textContent = n;
      syncNavigation();
    };
    if (next) next.addEventListener("click", () => {
      if (current < questions.length - 1 && answered(questions[current])) {
        current++;
        syncNavigation();
      }
    });
    if (prev) prev.addEventListener("click", () => {
      if (current > 0) {
        current--;
        syncNavigation();
      }
    });
    tf.addEventListener("change", upd);
    tf.addEventListener("input", upd);
    syncNavigation();
    upd();
  }

  // ---- Copy credentials button ----
  $$("[data-copy-creds]").forEach(btn => btn.addEventListener("click", async () => {
    const txt = btn.dataset.copyCreds || "";
    try {
      await navigator.clipboard.writeText(txt);
      toast("Login va parol nusxalandi!", "success");
    } catch (e) {
      const ta = document.createElement("textarea");
      ta.value = txt; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); toast("Login va parol nusxalandi!", "success"); } catch (_e) {}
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
          '<div class="upload-progress-top"><span data-up-label>Yuklanmoqda...</span>' +
          '<span style="display:flex;align-items:center;gap:8px"><span data-up-pct>0%</span>' +
          '<button type="button" class="btn sm danger noload" data-up-cancel>Bekor qilish</button></span></div>' +
          '<div class="upload-progress-track"><div class="upload-progress-fill" data-up-fill></div></div>' +
          '<div class="muted small" style="margin-top:6px" data-up-meta></div>';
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
          lbl.textContent = "Server saqlamoqda...";
        } else {
          lbl.textContent = "Fayl yuklanmoqda...";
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
          toast("Yuklashda xatolik (" + xhr.status + "). Qayta urinib ko'ring.", "error");
          submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
        }
      });

      xhr.addEventListener("error", () => {
        toast("Tarmoq xatoligi. Internet aloqasini tekshiring.", "error");
        submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
      });

      xhr.addEventListener("abort", () => {
        toast("Yuklash bekor qilindi.", "warning");
        box.remove();
        submitBtns.forEach(b => { b.disabled = false; b.classList.remove("loading"); });
      });

      if (cancelBtn) cancelBtn.onclick = () => xhr.abort();
      xhr.send(new FormData(form));
    });
  });
})();
