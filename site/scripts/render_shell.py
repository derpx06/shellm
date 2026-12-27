"""Render the original seashell artwork used by the v1-v4 previews: python3 scripts/render_shell.py
A logarithmic helico-spiral, point-splatted with a z-buffer (numpy), then downsampled by ImageMagick."""
import subprocess
from pathlib import Path
import numpy as np

SIZE = 2400                      # rendered at twice the shipped size for smooth edges
OUT = Path(__file__).parent.parent / "public" / "art"
TURNS, K = 6.2, 0.118            # whorls and growth per radian


def surface(u, v):
    r = np.exp(K * (u - TURNS * 2 * np.pi))
    age = u / (TURNS * 2 * np.pi)
    tube = r * 0.62
    # shoulder knobs, spiral cords and fine growth lines
    knob = np.exp(-((np.angle(np.exp(1j * (v - 0.95)))) / 0.2) ** 2) * np.clip(np.cos(u * 9), 0, 1) ** 6
    cords = 0.017 * np.sin(v * 24) + 0.0022 * np.sin(u * 62)
    lip = 0.20 * np.clip((age - 0.955) / 0.045, 0, 1) ** 2
    a = tube * (1 + 0.34 * knob + cords + lip)
    d = r * 0.66
    x = (d + a * np.cos(v)) * np.cos(u)
    y = (d + a * np.cos(v)) * np.sin(u)
    z = a * np.sin(v) * 1.28 - r * 2.05
    return np.stack([x, y, z])


def rot(ax, t):
    c, s = np.cos(t), np.sin(t)
    m = {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[ax]
    return np.array(m, dtype=np.float32)


def mix(a, b, t):
    return a + (np.array(b, np.float32)[:, None] - a) * t


def render(name, view, key, rim, body, stripe, inner):
    R = view
    umax = TURNS * 2 * np.pi
    zbuf = np.full(SIZE * SIZE, np.inf, np.float32)
    img = np.zeros((SIZE * SIZE, 4), np.uint8)
    rng = np.random.default_rng(7)
    # fit: project a coarse sampling to find the frame
    uu, vv = np.meshgrid(np.linspace(0, umax, 900), np.linspace(0, 2 * np.pi, 180))
    p = R @ surface(uu.ravel(), vv.ravel()).astype(np.float32)
    lo, hi = p[[0, 2]].min(1), p[[0, 2]].max(1)
    scale = SIZE * 0.92 / (hi - lo).max()
    mid = (hi + lo) / 2

    def unit(w):
        w = np.array(w, np.float32)
        return w / np.linalg.norm(w)

    lights = [(unit(key[0]), np.array(key[1], np.float32)), (unit(rim[0]), np.array(rim[1], np.float32))]
    for _ in range(64):
        n = 1_000_000
        # denser where the whorls are larger
        r = rng.uniform(np.exp(-K * umax), 1, n)
        u = (umax + np.log(r) / K).astype(np.float64)
        v = rng.uniform(0, 2 * np.pi, n)
        p0 = surface(u, v)
        e = 1e-4
        nrm = np.cross(surface(u + e, v) - p0, surface(u, v + e) - p0, axis=0)
        nrm /= np.linalg.norm(nrm, axis=0) + 1e-12
        p = R @ p0.astype(np.float32)
        nrm = (R @ nrm.astype(np.float32))
        px = ((p[0] - mid[0]) * scale + SIZE / 2).astype(np.int32)
        py = (SIZE / 2 - (p[2] - mid[1]) * scale).astype(np.int32)
        depth = p[1].astype(np.float32)          # the viewer looks along +y
        ok = (px >= 0) & (px < SIZE) & (py >= 0) & (py < SIZE)
        idx = py[ok] * SIZE + px[ok]
        dk = depth[ok]
        np.minimum.at(zbuf, idx, dk)
        front = dk <= zbuf[idx] + 1e-6
        sel = np.flatnonzero(ok)[front]
        nn, uu_, vv_ = nrm[:, sel], u[sel].astype(np.float32), v[sel].astype(np.float32)
        out = (p0[0, sel] - (0.66 * np.exp(K * (u[sel] - umax))) * np.cos(u[sel])) * np.cos(u[sel]) + (p0[1, sel] - (0.66 * np.exp(K * (u[sel] - umax))) * np.sin(u[sel])) * np.sin(u[sel])
        facing = -nn[1]
        inside = facing < 0
        nn = np.where(inside, -nn, nn)
        facing = np.abs(facing)
        # flame-like brown bands across the whorls
        wave = np.sin(uu_ * 9 + 2.2 * np.sin(vv_ * 3) + 0.8 * np.sin(uu_ * 2.3))
        band = np.clip((wave - 0.15) * 2.2, 0, 1) * (0.55 + 0.45 * np.clip(np.sin(vv_ * 7), 0, 1))
        col = np.repeat(np.array(body, np.float32)[:, None], sel.size, 1)
        col = mix(col, stripe, band * 0.92)
        col = np.where(inside, np.array(inner, np.float32)[:, None], col)
        lit = col * 0.10
        for direction, tint in lights:
            diff = np.clip(direction @ nn, 0, 1)
            half = unit(direction + np.array([0, -1, 0], np.float32))
            spec = np.clip(half @ nn, 0, 1) ** 48
            lit += col * (tint[:, None] / 255) * diff ** 1.25 + tint[:, None] * spec * 0.55
        fres = (1 - facing) ** 2.6
        lit += np.array(rim[1], np.float32)[:, None] * fres * 0.85
        # deeper whorls (the old tip) sit a little darker
        lit *= 0.62 + 0.38 * np.clip(uu_ / umax, 0, 1) ** 0.5
        lit = np.where(inside & (out < 0), lit * 0.8, lit)
        img[idx[front], :3] = np.clip(lit.T, 0, 255).astype(np.uint8)
        img[idx[front], 3] = 255

    OUT.mkdir(parents=True, exist_ok=True)
    pam = OUT / f"{name}.pam"
    with open(pam, "wb") as f:
        f.write(f"P7\nWIDTH {SIZE}\nHEIGHT {SIZE}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n".encode())
        f.write(img.tobytes())
    subprocess.run(["magick", str(pam), "-statistic", "Median", "5x5", "-resize", "50%", "-trim", "+repage",
                    "-quality", "90", "-define", "webp:alpha-quality=100", str(OUT / f"{name}.webp")], check=True)
    pam.unlink()
    print(OUT / f"{name}.webp")


if __name__ == "__main__":
    view = rot("y", 0.55) @ rot("x", -0.12) @ rot("z", 2.45)
    render("conch", view,
           key=([-0.6, -0.7, 0.6], [255, 214, 160]),
           rim=([0.9, 0.25, -0.2], [70, 140, 255]),
           body=[246, 222, 196], stripe=[196, 72, 30], inner=[255, 128, 92])
