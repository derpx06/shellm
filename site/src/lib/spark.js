// A small burst of sparks from a point, for moments that went well.
export function burst(x, y, n = 12) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (let i = 0; i < n; i++) {
    const s = document.createElement("span"), a = (i / n) * 6.2832 + Math.random() * .5, far = 30 + Math.random() * 45;
    s.textContent = "✦"; s.setAttribute("aria-hidden", "true");
    s.style.cssText = `position:fixed;left:${x}px;top:${y}px;z-index:10;pointer-events:none;color:${i % 3 ? "#a9b4ff" : "#fff"};font-size:${8 + Math.random() * 9}px`;
    document.body.append(s);
    s.animate([{ transform: "translate(-50%,-50%) scale(.4)", opacity: 1 }, { transform: `translate(calc(-50% + ${Math.cos(a) * far}px), calc(-50% + ${Math.sin(a) * far}px)) rotate(120deg) scale(0)`, opacity: 0 }],
      { duration: 600 + Math.random() * 250, easing: "cubic-bezier(.2,.8,.3,1)" }).onfinish = () => s.remove();
  }
}
