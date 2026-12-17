// The dot matrix behind the page. Dots part around the pointer, get dragged along as it moves, and sway back, like walking through grass.
const canvas = document.querySelector(".grass"), ctx = canvas.getContext("2d");
const GAP = 26, REACH = 140, LIMIT = 13;
const still = matchMedia("(prefers-reduced-motion: reduce)");
let w = 0, h = 0, cols = 0, rows = 0, x0 = 0, dots, raf = 0, last = 0;
const hand = { x: -999, y: -999, vx: 0, vy: 0 };
let ripple = null; // the ring a click sends out: centre and age in steps

// how visible a resting dot is: a soft patch at the top of the page, and another behind the last section
const patch = (x, y, cx, cy, rx, ry, solid) => Math.max(0, Math.min(1, (1 - Math.hypot((x - cx) / rx, (y - cy) / ry)) / (1 - solid)));
let end = null;
function measure() {
  const r = document.querySelector(".finale")?.getBoundingClientRect();
  end = r && { top: r.top + scrollY + 96, height: r.height - 16 };
}
const rest = (x, y) => Math.max(patch(x, y, w / 2, 294, w * .75, 686, .2),
  end ? patch(x, y, w / 2, end.top + end.height * .55, w * .5, end.height * .55, .1) : 0, .42) * .13;

function size() {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  w = canvas.clientWidth; h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  x0 = ((w / 2) % GAP) - GAP; cols = Math.ceil((w - x0) / GAP) + 1; rows = Math.ceil(h / GAP) + 1;
  dots = new Float32Array(cols * rows * 4); // offset x, y and speed x, y for every dot
  measure(); wake();
}

function step() {
  let moving = false;
  for (let i = 0; i < cols * rows; i++) {
    const k = i * 4, x = x0 + (i % cols) * GAP, y = 13 + Math.floor(i / cols) * GAP;
    let ox = dots[k], oy = dots[k + 1], vx = dots[k + 2], vy = dots[k + 3];
    const dx = x - hand.x, dy = y - hand.y, d = Math.hypot(dx, dy);
    if (d < REACH) {
      const f = (1 - d / REACH) ** 2, stiff = 1 + .35 * Math.sin(i * 12.9898); // no two blades bend quite alike
      vx += ((dx / (d || 1)) * .75 + hand.vx * .08) * f * stiff;
      vy += ((dy / (d || 1)) * .75 + hand.vy * .08) * f * stiff;
    }
    let ring = false;
    if (ripple) {
      const rx = x - ripple.x, ry = y - ripple.y, far = Math.hypot(rx, ry) || 1;
      if (Math.abs(far - ripple.age * 13) < 22) { const push = 2.4 * (1 - ripple.age / 45); vx += (rx / far) * push; vy += (ry / far) * push; ring = true; }
    }
    if (d >= REACH && !ring && !ox && !oy && !vx && !vy) continue;
    vx = (vx - ox * .055) * .9; vy = (vy - oy * .055) * .9;
    ox += vx; oy += vy;
    const far = Math.hypot(ox, oy);
    if (far > LIMIT) { ox *= LIMIT / far; oy *= LIMIT / far; }
    if (Math.abs(ox - dots[k]) + Math.abs(oy - dots[k + 1]) > .02 || (d >= REACH && Math.abs(vx) + Math.abs(vy) > .02)) moving = true; // by what is seen: a dot held at the limit is at rest
    else if (d >= REACH && far < .1) ox = oy = vx = vy = 0;
    dots[k] = ox; dots[k + 1] = oy; dots[k + 2] = vx; dots[k + 3] = vy;
  }
  hand.vx *= .8; hand.vy *= .8;
  if (ripple && ++ripple.age > 45) ripple = null;
  return moving || ripple !== null || Math.abs(hand.vx) + Math.abs(hand.vy) > .1;
}

function draw() {
  ctx.clearRect(0, 0, w, h);
  for (let i = 0; i < cols * rows; i++) {
    const k = i * 4, x = x0 + (i % cols) * GAP, y = 13 + Math.floor(i / cols) * GAP;
    const bent = Math.min(1, Math.hypot(dots[k], dots[k + 1]) / 12);
    const alpha = Math.max(rest(x, y + scrollY), bent * .38);
    if (alpha < .008) continue;
    ctx.globalAlpha = alpha; ctx.fillStyle = bent > .12 ? "#a9b4ff" : "#fff";
    ctx.beginPath(); ctx.arc(x + dots[k], y + dots[k + 1], 1.15 + bent * .3, 0, 6.2832); ctx.fill();
  }
}

// physics at a steady 60 steps a second whatever the screen; the loop sleeps once everything is at rest
function frame(now) {
  let due = Math.max(0, Math.min(4, Math.floor((now - last) / (1000 / 60)))), moving = true; // a frame's time can be older than `last`
  if (due > 0) { last = now; while (due-- > 0) moving = step(); draw(); }
  raf = moving ? requestAnimationFrame(frame) : 0;
}
function wake() { draw(); if (!raf) { last = performance.now() - 17; raf = requestAnimationFrame(frame); } }

const leave = () => { hand.x = hand.y = -999; hand.vx = hand.vy = 0; wake(); };
addEventListener("pointermove", e => {
  if (still.matches) return;
  if (hand.x > -999) { hand.vx = Math.max(-40, Math.min(40, e.clientX - hand.x)); hand.vy = Math.max(-40, Math.min(40, e.clientY - hand.y)); }
  hand.x = e.clientX; hand.y = e.clientY; wake();
}, { passive: true });
addEventListener("pointerup", e => e.pointerType === "touch" && leave());
addEventListener("pointercancel", leave);
addEventListener("pointerdown", e => { if (!still.matches) { ripple = { x: e.clientX, y: e.clientY, age: 0 }; wake(); } });
document.addEventListener("pointerleave", leave);
addEventListener("scroll", wake, { passive: true });
addEventListener("resize", size);
new ResizeObserver(() => { measure(); wake(); }).observe(document.body);
size();
