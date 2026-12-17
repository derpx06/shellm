// Depth, one rule for the whole hero: data-s is how far away a thing seems (the farther, the more it stays behind as you scroll),
// data-depth how much it answers the pointer. Everything glides to its place instead of jumping with each scroll tick.
// once you leave the top, the header turns solid so nothing shows through it
const bar = () => document.documentElement.classList.toggle("scrolled", scrollY > 8);
addEventListener("scroll", bar, { passive: true }); bar();
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const items = [...document.querySelectorAll("[data-s]")];
const drifters = [...document.querySelectorAll("[data-drift]")];
const words = document.querySelector(".night-sky .title");
const risers = [...document.querySelectorAll("[data-rise]")], land = document.querySelector("footer .scene");
let tx = 0, ty = 0, x = 0, y = 0, at = scrollY, running = false;
function frame() {
  at = scrollY; x += (tx - x) * .06; y += (ty - y) * .06;
  const scrolled = Math.min(at, innerHeight * 1.4);
  document.documentElement.style.setProperty("--tx", x.toFixed(3)); document.documentElement.style.setProperty("--ty", y.toFixed(3)); // the same tilt, for plain CSS
  for (const el of items) {
    const depth = +el.dataset.depth || 0;
    const out = +el.dataset.out || 0; // -1 leaves by the left edge, 1 by the right
    if (el.dataset.zoom) el.style.scale = (1 + +el.dataset.zoom * scrolled / innerHeight).toFixed(4); // walking towards it
    el.style.translate = `${(x * depth * .6 + out * scrolled * .35).toFixed(2)}px ${(scrolled * +el.dataset.s + y * depth * .2).toFixed(2)}px`;
  }
  if (words) words.style.opacity = Math.max(0, 1 - Math.max(0, at - 120) / 320).toFixed(3);
  // the middle: each nebula moves by how far its place is from the middle of the screen
  for (const el of drifters) {
    const box = el.parentElement.getBoundingClientRect(), lag = scrollY - at;
    const from = box.top + lag + el.offsetTop + el.offsetHeight / 2 - innerHeight / 2;
    if (Math.abs(from) < innerHeight * 2) el.style.translate = `${(x * 40 * +el.dataset.drift).toFixed(2)}px ${(-from * +el.dataset.drift).toFixed(2)}px`;
  }
  // the footer: everything starts low and settles into place as you arrive, far things and near things from different depths
  if (land) {
    const top = land.getBoundingClientRect().top + (scrollY - at);
    const left = 1 - Math.max(0, Math.min(1, (innerHeight - top) / Math.min(land.offsetHeight, innerHeight)));
    const small = innerWidth < 720 ? .4 : 1;
    for (const el of risers) {
      const depth = +el.dataset.depth || 0;
      el.style.translate = `${(x * depth * .3).toFixed(2)}px ${(left * +el.dataset.rise * small + y * depth * .1).toFixed(2)}px`;
    }
  }
  running = Math.abs(scrollY - at) > .3 || Math.abs(tx - x) > .002 || Math.abs(ty - y) > .002;
  if (running) requestAnimationFrame(frame);
}
const wake = () => { if (!running) { running = true; requestAnimationFrame(frame); } };
if (!still) {
  addEventListener("scroll", wake, { passive: true });
  addEventListener("resize", wake, { passive: true });
  addEventListener("pointermove", e => { if (e.pointerType !== "mouse") return; tx = e.clientX / innerWidth - .5; ty = e.clientY / innerHeight - .5; wake(); }, { passive: true });
  // on a phone the tilt does what the mouse does. "Level" is however you happen to hold it, and drifts after you.
  let level;
  const clamp = v => Math.max(-.5, Math.min(.5, v));
  const tilt = e => {
    if (e.gamma === null) return; // no gyroscope
    const turn = screen.orientation?.angle || 0; // held sideways, the two axes swap
    const now = turn === 90 ? [e.beta, -e.gamma] : turn === 270 ? [-e.beta, e.gamma] : [e.gamma, e.beta];
    level ||= [...now];
    [tx, ty] = now.map((v, i) => { level[i] += (v - level[i]) * .005; return clamp((v - level[i]) / 30); });
    wake();
  };
  const listen = () => addEventListener("deviceorientation", tilt, { passive: true });
  const ask = window.DeviceOrientationEvent?.requestPermission; // iPhone: only allowed from a tap
  listen();
  if (ask) { // keep asking on taps until one counts: a swipe's end is not allowed to ask, a real tap is
    const go = () => ask.call(DeviceOrientationEvent).then(() => ["click", "touchend"].forEach(n => removeEventListener(n, go))).catch(() => {});
    ["click", "touchend"].forEach(n => addEventListener(n, go));
  }
  wake();
  // each part of the page arrives as you reach it, neighbours one after another
  const parts = "main .sec > header, main #try .stage, main .jobs li, main .warn, main .tools-table > li, main .soon-line, main .faq details, main .help li, main .finale";
  // Both ways: a part that has fully left the screen is set aside again, so it arrives from below on the way down
  // and from above on the way back up.
  const timers = new WeakMap();
  const show = new IntersectionObserver(found => found.filter(f => f.isIntersecting && f.target.classList.contains("reveal")).forEach((f, n) => {
    const el = f.target;
    clearTimeout(timers.get(el));
    timers.set(el, setTimeout(() => {
      el.classList.add("in");
      // then it is ordinary again, so hovering behaves as written
      timers.set(el, setTimeout(() => el.classList.remove("reveal", "in", "from-top"), 1000));
    }, Math.min(n, 8) * 90));
  }), { rootMargin: "-6% 0px -6% 0px" });
  const hide = new IntersectionObserver(found => found.filter(f => !f.isIntersecting).forEach(({ target: el, boundingClientRect: box }) => {
    clearTimeout(timers.get(el));
    el.classList.remove("in");
    el.classList.toggle("from-top", box.top < 0);
    el.classList.add("reveal");
  }));
  document.querySelectorAll(parts).forEach(el => { hide.observe(el); show.observe(el); });
}
