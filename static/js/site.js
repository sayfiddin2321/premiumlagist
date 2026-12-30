/* Premium Logist — ommaviy sayt harakatlari (GSAP, ScrollTrigger, SplitText, Lenis).
   Harakatni kamaytirish yoqilgan bo'lsa, sahifa to'liq va harakatsiz ko'rinadi. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const root = document.documentElement, motion = root.classList.contains("anim") && window.gsap && window.ScrollTrigger;
  const fine = matchMedia("(hover:hover) and (pointer:fine)").matches;
  let lenis = null;

  if (motion) {
    gsap.registerPlugin(ScrollTrigger);
    if (window.SplitText) gsap.registerPlugin(SplitText);
    if (window.Lenis) {
      lenis = new Lenis({ lerp: 0.11, anchors: false });
      lenis.on("scroll", ScrollTrigger.update);
      gsap.ticker.add(t => lenis.raf(t * 1000));
      gsap.ticker.lagSmoothing(0);
    }
  }
  const go = (el, now) => {
    if (now && lenis) { lenis.resize(); lenis.scrollTo(el, { offset: -90, immediate: true, force: true }); }
    else if (lenis) lenis.scrollTo(el, { offset: -90, immediate: !!now });
    else { const y = el.getBoundingClientRect().top + scrollY - 90; scrollTo({ top: y, behavior: motion ? "smooth" : "auto" }); }
  };

  // ---- Bo'lim havolalari ----
  document.addEventListener("click", e => {
    const a = e.target.closest('a[href*="#"]');
    if (!a || a.origin !== location.origin || a.pathname !== location.pathname || a.hash.length < 2 || e.ctrlKey || e.metaKey) return;
    const el = document.getElementById(decodeURIComponent(a.hash.slice(1)));
    if (!el) return;
    e.preventDefault();
    if (a.dataset.pick) { const c = $('[data-chip="' + a.dataset.pick + '"]'); if (c) c.click(); }
    history.pushState(null, "", a.hash); go(el);
    el.setAttribute("tabindex", "-1"); el.focus({ preventScroll: true });
  });

  // ---- Karusel ----
  $$("[data-carousel]").forEach(box => {
    const slides = $$(".slide", box), ctl = $(".ctl", box), pauseBtn = $("[data-pause]", box);
    if (slides.length < 2) return;
    ctl.hidden = false;
    let i = slides.findIndex(s => s.classList.contains("on")), timer = 0, busy = false, paused = !motion, hold = false;
    const sync = () => {
      $("[data-count]", box).textContent = String(i + 1).padStart(2, "0") + " / " + String(slides.length).padStart(2, "0");
      slides.forEach((s, k) => { s.inert = k !== i; });
      pauseBtn.textContent = paused ? pauseBtn.dataset.off : pauseBtn.dataset.on;
    };
    const plan = () => { clearTimeout(timer); if (!paused && !hold && !document.hidden) timer = setTimeout(() => show(1), 6000); };
    const show = d => {
      if (busy) return;
      const from = slides[i]; i = (i + d + slides.length) % slides.length; const to = slides[i];
      $$("img[loading=lazy]", to).forEach(m => { m.loading = "eager"; });
      const nx = $("img", slides[(i + 1) % slides.length]); if (nx) nx.loading = "eager";
      sync();
      if (!motion) { from.classList.remove("on"); to.classList.add("on"); return; }
      busy = true;
      gsap.set(to, { visibility: "visible", zIndex: 2, clipPath: d > 0 ? "inset(0 0 0 100%)" : "inset(0 100% 0 0)" });
      const tl = gsap.timeline({ onComplete() { from.classList.remove("on"); to.classList.add("on"); gsap.set([from, to], { clearProps: "visibility,zIndex,clipPath" }); gsap.set($("img", from), { clearProps: "transform" }); busy = false; plan(); } });
      tl.to(to, { clipPath: "inset(0 0% 0 0%)", duration: 1.1, ease: "power3.inOut" }, 0)
        .fromTo($("img", to), { scale: 1.18, xPercent: d * 8 }, { scale: 1, xPercent: 0, duration: 1.5, ease: "power3.out" }, 0)
        .to($("img", from), { xPercent: -d * 10, duration: 1.1, ease: "power3.inOut" }, 0);
      const cap = $(".cap", to);
      if (cap) tl.from(cap.children, { y: 34, opacity: 0, duration: .7, stagger: .08, ease: "power3.out", clearProps: "all" }, .55);
    };
    $("[data-next]", box).onclick = () => { clearTimeout(timer); show(1); };
    $("[data-prev]", box).onclick = () => { clearTimeout(timer); show(-1); };
    pauseBtn.onclick = () => { paused = !paused; sync(); plan(); };
    ["mouseenter", "focusin"].forEach(e => box.addEventListener(e, () => { hold = true; clearTimeout(timer); }));
    ["mouseleave", "focusout"].forEach(e => box.addEventListener(e, () => { hold = false; plan(); }));
    document.addEventListener("visibilitychange", plan);
    let x0 = null;
    box.addEventListener("touchstart", e => { x0 = e.touches[0].clientX; }, { passive: true });
    box.addEventListener("touchend", e => { const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 45) show(dx < 0 ? 1 : -1); }, { passive: true });
    sync(); plan();
  });

  // ---- Filiallar xaritasi ----
  $$("[data-places]").forEach(box => {
    const map = $("[data-map]", box), open = $("[data-map-open]", box), items = $$(".place-i", box);
    const pick = it => {
      items.forEach(x => { x.classList.toggle("on", x === it); $("button", x).setAttribute("aria-pressed", x === it); });
      const q = encodeURIComponent(it.dataset.q.trim()), lang = root.lang;
      map.src = "https://www.google.com/maps?q=" + q + "&hl=" + lang + "&z=14&output=embed";
      open.href = "https://www.google.com/maps/search/?api=1&query=" + q;
    };
    items.forEach(it => $("button", it).addEventListener("click", () => pick(it)));
    if ("IntersectionObserver" in window) { const io = new IntersectionObserver(e => { if (e[0].isIntersecting) { io.disconnect(); pick(items[0]); } }, { rootMargin: "300px" }); io.observe(box); } else pick(items[0]);
  });

  // ---- Sichqoncha ortidan yoritish va tugma tortilishi ----
  if (fine) $$("[data-spot]").forEach(c => c.addEventListener("pointermove", e => { const r = c.getBoundingClientRect(); c.style.setProperty("--mx", e.clientX - r.left + "px"); c.style.setProperty("--my", e.clientY - r.top + "px"); }));

  const jump = document.body.dataset.scrollTo || location.hash.slice(1);
  if (!motion) { root.classList.add("ready"); if (jump && document.getElementById(jump)) go(document.getElementById(jump), true); return; }

  if (fine) $$("[data-magnet]").forEach(b => {
    const x = gsap.quickTo(b, "x", { duration: .4, ease: "power3" }), y = gsap.quickTo(b, "y", { duration: .4, ease: "power3" });
    b.addEventListener("pointermove", e => { const r = b.getBoundingClientRect(); x((e.clientX - r.left - r.width / 2) * .22); y((e.clientY - r.top - r.height / 2) * .3); });
    b.addEventListener("pointerleave", () => { x(0); y(0); });
  });

  const run = () => {
    // Bosh ekran: sarlavha so'zma-so'z ko'tariladi, keyin rasm ochiladi
    root.classList.add("ready");
    const hero = $("[data-hero]");
    if (hero) {
      const h = $("[data-split]", hero), tl = gsap.timeline({ defaults: { ease: "power4.out" } });
      let split = null;
      if (window.SplitText) { split = SplitText.create(h, { type: "words", mask: "words" }); tl.from(split.words, { yPercent: 110, duration: 1, stagger: .07, onComplete: () => split.revert() }, .05); }
      tl.from($$(".place,.lead-t,.hero-copy .row>*", hero), { y: 26, opacity: 0, duration: .8, stagger: .07, clearProps: "opacity,transform" }, .35)
        .from($(".carousel", hero), { y: 90, scale: .95, opacity: 0, duration: 1.2, clearProps: "transform,opacity" }, .3);
    }

    // Raqamlar sanaladi, shakllar joyiga tushadi
    $$("[data-num]").forEach(el => {
      const full = el.textContent.trim(), m = full.match(/^(\D*)([\d\s]+)(.*)$/);
      if (!m) return;
      const end = parseInt(m[2].replace(/\s/g, ""), 10), o = { v: 0 };
      if (!end) return;
      gsap.to(o, { v: end, duration: 1.6, ease: "power2.out", onUpdate: () => { el.textContent = m[1] + Math.round(o.v) + m[3]; }, onComplete: () => { el.textContent = full; }, scrollTrigger: { trigger: el, start: "top 90%", once: true } });
    });
    $$(".shape").forEach(s => gsap.from(s.children, { x: 60, y: 60, rotation: 40, transformOrigin: "50% 50%", opacity: 0, duration: 1.1, stagger: .1, ease: "back.out(1.6)", scrollTrigger: { trigger: s.parentNode, start: "top 88%", once: true } }));

    // Kartalar qatorma-qator chiqadi
    const cards = $$(".site .grid>.course,.site .grid>.quote,.mentor,.way>.card,.gal>figure,details.faq,.place-i").filter(c => c.getBoundingClientRect().top > innerHeight * .8);
    gsap.set(cards, { y: 46, opacity: 0 });
    ScrollTrigger.batch(cards, { start: "top 92%", once: true, onEnter: b => gsap.to(b, { y: 0, opacity: 1, duration: .8, stagger: .08, ease: "power3.out", clearProps: "transform,opacity" }) });

    // Rasm pardadek ochiladi
    $$("[data-reveal]").forEach(f => {
      gsap.from(f, { clipPath: "inset(0 100% 0 0 round 26px)", duration: 1.2, ease: "power3.inOut", clearProps: "clipPath", scrollTrigger: { trigger: f, start: "top 82%", once: true } });
      gsap.fromTo($("img", f), { yPercent: 0 }, { yPercent: -12, ease: "none", scrollTrigger: { trigger: f, start: "top bottom", end: "bottom top", scrub: true } });
    });

    // Yo'nalishlar: sahifa pastga surilganda qator yon tomonga yuradi
    gsap.matchMedia().add("(min-width:1000px) and (min-height:640px)", () => {
      const sec = $("[data-rail]"); if (!sec) return;
      const pin = $(".rail-pin", sec), row = $(".rail-in", sec), rail = $(".rail", sec);
      const dist = () => Math.max(0, row.scrollWidth - (rail.clientWidth - parseFloat(getComputedStyle(rail).paddingLeft) * 2));
      if (dist() < 80) return;
      sec.classList.add("pinned"); rail.scrollLeft = 0;
      gsap.set(pin, { minHeight: "100vh" });
      const tw = gsap.to(row, { x: () => -dist(), ease: "none", scrollTrigger: { trigger: pin, start: "top top", end: () => "+=" + dist(), pin: true, scrub: .6, invalidateOnRefresh: true } });
      $$(".tall .ph img", sec).forEach(im => gsap.fromTo(im, { xPercent: 0 }, { xPercent: -10, ease: "none", scrollTrigger: { trigger: im, containerAnimation: tw, start: "left right", end: "right left", scrub: true } }));
      const onFocus = e => { const c = e.target.closest(".tall"); if (!c) return; const st = tw.scrollTrigger, p = Math.min(1, c.offsetLeft / dist()); lenis ? lenis.scrollTo(st.start + p * (st.end - st.start), { immediate: true }) : scrollTo(0, st.start + p * (st.end - st.start)); };
      row.addEventListener("focusin", onFocus);
      return () => { sec.classList.remove("pinned"); row.removeEventListener("focusin", onFocus); };
    });
    ScrollTrigger.refresh();
    // Ariza yuborilganda yoki #havola bilan kirilganda: blok balandliklari (pin) hisoblab bo'lingach suriladi
    const target = jump && document.getElementById(jump);
    if (target) {
      let moved = false;
      ["wheel", "touchstart", "keydown"].forEach(t => addEventListener(t, () => { moved = true; }, { once: true, passive: true }));
      const land = () => { if (!moved) go(target, true); };
      requestAnimationFrame(land);
      if (document.readyState !== "complete") addEventListener("load", () => setTimeout(land, 60));
      else setTimeout(land, 250);
    }
  };
  (document.fonts && document.fonts.ready ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 1200))]) : Promise.resolve()).then(run);
  addEventListener("load", () => ScrollTrigger.refresh());
  // Filtr kartalarni yashirganda bo'limlar o'rni qayta hisoblanadi
  $$("[data-catalog]").forEach(c => c.addEventListener("click", () => setTimeout(() => ScrollTrigger.refresh(), 60)));
})();
