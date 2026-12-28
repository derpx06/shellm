// All movement on the site, on GSAP. With reduced motion nothing here runs and every element is simply there.
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ScrollSmoother } from "gsap/ScrollSmoother";
import { SplitText } from "gsap/SplitText";
gsap.registerPlugin(ScrollTrigger, ScrollSmoother, SplitText);
// a phone's address bar sliding away is not a resize worth re-measuring for
ScrollTrigger.config({ ignoreMobileResize: true });

const all = (s, root = document) => [...root.querySelectorAll(s)];
const one = s => document.querySelector(s);
const shown = () => document.documentElement.classList.remove("anim");
// a soft light follows the pointer across every window
addEventListener("pointermove", e => {
  const w = e.target.closest?.(".win");
  if (!w) return;
  const r = w.getBoundingClientRect();
  w.style.setProperty("--mx", `${e.clientX - r.left}px`);
  w.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });

document.fonts.ready.then(() => gsap.matchMedia().add(
  { move: "(prefers-reduced-motion: no-preference)", wide: "(min-width: 900px) and (min-height: 640px)", mouse: "(pointer: fine)" },
  ({ conditions: { move, wide, mouse } }) => {
    if (!move) return shown();
    const off = [];
    const listen = (target, type, fn) => { target.addEventListener(type, fn, { passive: type !== "click" }); off.push(() => target.removeEventListener(type, fn)); };
    const home = document.body.classList.contains("home");

    // weighted, smooth wheel scrolling on the home page; touch screens keep their own
    const smoother = home && ScrollSmoother.create({ wrapper: "#smooth-wrapper", content: "#smooth-content", smooth: 1.15,
      // tabbing to something off screen must bring it out from under the header
      onFocusIn: (self, e) => {
        // keyboard only, and only inside the page: a clicked header link must not cancel its own scroll
        if (!e.target.closest("#smooth-content") || !e.target.matches(":focus-visible")) return false;
        const r = e.target.getBoundingClientRect();
        if (r.top < 90 || r.bottom > innerHeight) self.scrollTo(e.target, false, "center center");
        return false;
      } });
    if (smoother) {
      const go = (hash, ease) => { const el = hash && one(hash); if (el) smoother.scrollTo(el, ease, "top 84px"); return el; };
      listen(document, "click", e => {
        const a = e.target.closest("a[href*='#']");
        if (a && !a.classList.contains("skip") && a.pathname === location.pathname && go(a.hash, true)) { e.preventDefault(); history.pushState(null, "", a.hash); }
      });
      // a link straight to a section: jump once every pinned and staggered thing has its final size
      if (location.hash) gsap.delayedCall(.35, () => go(location.hash, false));
    }

    // ---- hero: it assembles itself, then comes apart in layers as you leave ----
    const hero = one(".hero");
    if (hero) {
      const title = SplitText.create(".hero h1", { type: "words,chars", mask: "words" });
      gsap.timeline({ defaults: { ease: "power4.out" } })
        .from("header.top nav > *", { y: -30, opacity: 0, stagger: .08, duration: .8 }, .2)
        .from(".hero .ridge", { yPercent: 45, duration: 1.6, stagger: .1 }, 0)
        .from(".hero .stars", { opacity: 0, duration: 1.8 }, 0)
        .from(title.chars, { yPercent: 115, duration: 1, stagger: .024 }, .1)
        .from(".hero .sub", { y: 26, opacity: 0, duration: .8 }, .6)
        .from(".hero .stage .win", { y: 110, opacity: 0, scale: .9, rotateX: 22, transformPerspective: 1200, duration: 1.4 }, .5)
        .from(".hero .get > *", { y: 30, opacity: 0, stagger: .09, duration: .8 }, .85)
        .from(".hero .shell", { xPercent: 90, yPercent: -60, rotation: 50, scale: .5, opacity: 0, duration: 1.8, ease: "expo.out" }, .7);
      gsap.to(".hero .shell", { yPercent: -6, rotation: 5, duration: 3.6, ease: "sine.inOut", yoyo: true, repeat: -1, delay: 2.6 });
      const leave = { trigger: hero, start: "top top", end: "bottom top", scrub: true, invalidateOnRefresh: true };
      for (const el of all("[data-s]", hero)) gsap.to(el, { y: () => innerHeight * el.dataset.s, ease: "none", scrollTrigger: { ...leave } });
      gsap.to(".hero h1", { scale: .86, opacity: .1, ease: "none", scrollTrigger: { ...leave, end: "60% top" } });
      gsap.to(".hero .stage", { scale: .9, rotateX: -10, transformPerspective: 1200, ease: "none", scrollTrigger: { ...leave, start: "10% top" } });
    }
    shown();

    // ---- the strip of systems runs faster, and turns round, with your scrolling ----
    const rows = all(".runs ul");
    if (rows.length) {
      const run = gsap.to(rows, { xPercent: -100, ease: "none", duration: 34, repeat: -1 });
      run.totalTime(3400); // start deep inside the loop so it can run backwards
      ScrollTrigger.create({ onUpdate: self => {
        const speed = 1 + Math.min(6, Math.abs(self.getVelocity()) / 260), way = self.direction;
        gsap.timeline({ overwrite: true }).to(run, { timeScale: way * speed, duration: .2 }).to(run, { timeScale: way, duration: 1.1 });
      } });
      const strip = one(".runs");
      for (const [type, stop] of [["mouseenter", true], ["focus", true], ["mouseleave", false], ["blur", false]]) listen(strip, type, () => run.paused(stop));
    }

    // ---- headings rise word by word, text follows ----
    const enter = trigger => ({ trigger, start: "top 86%", toggleActions: "play none none reverse" });
    for (const h of all(".sec h2, .cta h2")) {
      const split = SplitText.create(h, { type: "words", mask: "words" });
      gsap.from(split.words, { yPercent: 118, rotation: 7, duration: 1, stagger: .09, ease: "power4.out", scrollTrigger: enter(h) });
    }
    for (const p of all(".sec > header p, .cta .say > p, .links .about")) gsap.from(p, { y: 30, opacity: 0, duration: .9, ease: "power3.out", scrollTrigger: enter(p) });

    // ---- the checks hold still and tick through while you scroll (big screens) ----
    const checking = one(".checking");
    if (checking) {
      const tl = gsap.timeline({ defaults: { ease: "none" }, scrollTrigger: wide
        ? { trigger: checking, start: "top top", end: "+=1300", pin: true, scrub: .5, refreshPriority: 1 }
        : { trigger: checking.querySelector(".win"), start: "top 75%", end: "bottom 60%", scrub: .5 } });
      tl.from(".checking .progress", { scaleX: 0, duration: 4 }, 0)
        .from(".checking .result", { clipPath: "inset(0 100% 0 0)", duration: .6 }, 3.6);
      all(".checking .checks li").forEach((li, i) => {
        tl.from(li, { opacity: .35, y: 30, duration: .6 }, .5 + i * .75)
          .to(li.querySelector("svg"), { backgroundColor: "#d8ff5e", stroke: "#10150a", scale: 1.25, duration: .25 }, .9 + i * .75)
          .to(li.querySelector("svg"), { scale: 1, duration: .2 }, 1.15 + i * .75);
      });
    }

    // ---- windows tip up into place as they arrive ----
    for (const w of all(".rise")) gsap.from(w, { y: 90, rotateX: 11, scale: .93, opacity: .5, transformPerspective: 1500, transformOrigin: "50% 0%", ease: "none",
      scrollTrigger: { trigger: w, start: "top bottom", end: "top 74%", scrub: true } });
    // lists arrive one by one, from below or from the side
    for (const g of all("[data-stagger]")) gsap.from(g.children, { [g.dataset.stagger === "x" ? "x" : "y"]: g.dataset.stagger === "x" ? -90 : 54, opacity: 0, duration: .8, stagger: .1, ease: "power3.out",
      scrollTrigger: { ...enter(g), start: "top 84%" } });
    for (const el of all("[data-count]")) {
      const end = +el.dataset.count, places = +el.dataset.places;
      const state = { v: 0 }, write = () => (el.textContent = state.v.toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places }));
      write();
      gsap.to(state, { v: end, duration: 1.6, ease: "power3.out", onUpdate: write, scrollTrigger: { trigger: el, start: "top bottom", once: true } });
    }
    for (const bar of all(".bars i")) gsap.from(bar, { clipPath: "inset(0 100% 0 0)", duration: 1.3, ease: "power3.out", scrollTrigger: { ...enter(bar), start: "top bottom" } });

    // ---- depth: coloured edges slide, the shell turns, the footer's ranges move at their own speeds ----
    const across = trigger => ({ trigger, start: "top bottom", end: "bottom top", scrub: true });
    for (const f of all(".field")) {   // the hills slide sideways all the way, and rise while the section comes in
      gsap.fromTo(f, { "--p": "360px" }, { "--p": "-360px", ease: "none", scrollTrigger: across(f) });
      gsap.fromTo(f, { "--r": "60px" }, { "--r": "0px", ease: "none", scrollTrigger: { trigger: f, start: "top bottom", end: "top 45%", scrub: .5 } });
    }
    // each range rises in three layers: the far one travels furthest up, the near one furthest sideways
    for (const range of all(".range")) [...range.children].forEach((layer, i) => gsap.fromTo(layer,
      { "--y": () => `${range.offsetHeight * (.5 - i * .14)}px`, "--x": `${(i ? i * 130 : -90) * (i % 2 ? 1 : -1)}px` }, { "--y": "0px", "--x": `${(i ? i * 130 : -90) * (i % 2 ? -1 : 1)}px`, ease: "none",
        scrollTrigger: { trigger: range, start: "top bottom", end: "center 65%", scrub: .5, invalidateOnRefresh: true } }));
    for (const el of all("[data-drift]")) {
      const reach = () => (innerHeight + el.parentElement.offsetHeight) / 2 * el.dataset.drift;
      gsap.fromTo(el, { y: reach, rotation: -16, scale: .84 }, { y: () => -reach(), rotation: 8, scale: 1.06, ease: "none", scrollTrigger: { ...across(el.parentElement), invalidateOnRefresh: true } });
    }
    const land = one(".land");
    if (land) {
      const rise = { trigger: land, start: "top bottom", end: "bottom bottom", scrub: true, invalidateOnRefresh: true };
      for (const el of all("[data-lag]", land)) gsap.fromTo(el, { y: () => -land.offsetHeight * el.dataset.lag }, { y: 0, ease: "none", scrollTrigger: { ...rise } });
      gsap.from(".word span, .word i", { yPercent: 90, rotation: 8, stagger: .12, ease: "power2.out", scrollTrigger: { ...rise, start: "top 80%", scrub: .6 } });
    }

    if (mouse) {
      const movers = all("[data-depth]").map(el => [gsap.quickTo(el, "x", { duration: .9, ease: "power3" }), +el.dataset.depth]);
      listen(window, "pointermove", e => { const x = e.clientX / innerWidth - .5; for (const [to, depth] of movers) to(x * depth); });
    }
    for (const d of all("details")) listen(d, "toggle", () => ScrollTrigger.refresh());
    ScrollTrigger.sort();
    ScrollTrigger.refresh();
    return () => off.forEach(f => f());
  }));
