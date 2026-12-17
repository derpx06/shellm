"""Renders the home page's night scene: sky, three mountain ranges, moon and mist.

Real 3D terrain lit by the moon, drawn once here so the page only shows pictures.
Run from site/:  python scripts/render_hero.py      (needs numpy and ImageMagick)
"""
import os, struct, subprocess, tempfile, zlib
import numpy as np

OUT = os.path.join(os.path.dirname(__file__), "..", "public", "hero")
rng = np.random.default_rng(7)


def save(name, img, quality=86):
    """img: float array (h, w, 3 or 4) in 0..1, written as WebP."""
    a = (np.clip(img + (rng.random(img.shape) - .5) / 255, 0, 1) * 255 + .5).astype(np.uint8)  # dither: no banding
    h, w, c = a.shape
    raw = b"".join(b"\0" + a[y].tobytes() for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2 if c == 3 else 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        f.write(png); f.flush()
        subprocess.run(["magick", f.name, "-quality", str(quality), "-define", "webp:alpha-quality=90", os.path.join(OUT, name + ".webp")], check=True)


LATTICE = rng.random((512, 512))


def noise(x, y):
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = LATTICE[yi % 512, xi % 512], LATTICE[yi % 512, (xi + 1) % 512]
    c, d = LATTICE[(yi + 1) % 512, xi % 512], LATTICE[(yi + 1) % 512, (xi + 1) % 512]
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def fbm(x, y, octaves=6):
    total, amp = 0, .5
    for i in range(octaves):
        total = total + amp * noise(x * 2 ** i + i * 17.3, y * 2 ** i + i * 9.1)
        amp *= .5
    return total


def ridged(x, y, octaves=7):
    """Sharp crests and gullies: each octave is folded noise, and detail grows on the crests."""
    total, amp, weight = 0, .55, 1
    for i in range(octaves):
        n = 1 - np.abs(noise(x * 2.03 ** i + i * 31.7, y * 2.03 ** i + i * 11.9) * 2 - 1)
        n = n * n * weight
        weight = np.clip(n * 1.8, 0, 1)
        total = total + amp * n
        amp *= .5
    return total


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


MOON = np.array([-.72, .5, -.48]); MOON /= np.linalg.norm(MOON)  # from the upper left, a little in front


def mountains(name, seed, peaks, base, snow, rock, haze, haze_amount, W=2400, H=600, SS=2):
    """peaks: (x 0..1, height 0..1, half width). Columns are drawn front to back, so near slopes hide far ones."""
    w, h = W * SS, H * SS
    x = np.linspace(0, W / 300, w)

    def height(z):
        env = base * np.ones_like(x)
        for i, (px, ph, pw) in enumerate(peaks):
            # summits sit at different depths, which gives the range its spurs and hollows
            zc = .35 + .3 * ((i * .618) % 1)
            u = np.abs(x / x[-1] - px) / pw
            env = np.maximum(env, ph * np.clip(1 - u, 0, 1) ** 1.05 * np.clip(1 - np.abs(z - zc) / .8, 0, 1))
        wx = x + .35 * (fbm(x * 1.3 + seed, z * 3, 4) - .5)
        r = ridged(wx * 1.35 + seed, z * 2.6 + seed)
        return env * (.66 + .4 * r) * smooth(0, .16, z) + .018 * fbm(x * 9 + seed, z * 25, 3)

    color = np.zeros((h, w, 3)); alpha = np.zeros((h, w)); top = np.full(w, h)  # top: highest row painted so far
    rows = np.arange(h)[:, None]
    dz, dx = 1 / 520, x[1] - x[0]
    for k in range(521):
        z = k * dz
        hz = height(z)
        y = (h - (hz * .9 + z * .07) * h).astype(int)
        new = y < top
        if not new.any():
            continue
        cols = np.nonzero(new)[0]
        gx = np.gradient(hz, dx) * 2.4
        gz = (height(z + .006) - hz) / .006 * .75
        n = np.stack([-gx, np.ones_like(gx), -gz]); n /= np.linalg.norm(n, axis=0)
        lit = np.clip(MOON @ n, 0, 1)
        grain = fbm(x * 23 + seed, z * 60 + hz * 30, 4)
        albedo = np.array(rock)[None, :] * (.72 + .6 * grain)[:, None]
        # snow lies high and on gentler ground; streaks of it run down the gullies
        lie = smooth(snow - .05, snow + .05, hz + .16 * (fbm(x * 6 + seed, z * 14) - .5) + .05 * (grain - .5)) * smooth(.34, .62, n[1] + .5 * (grain - .5))
        albedo = albedo * (1 - lie[:, None]) + np.array([.8, .84, .95]) * lie[:, None]
        light = np.array([.88, .91, 1.0]) * (lit ** 1.15)[:, None] * 1.12 + np.array([.11, .125, .2]) * (.45 + .55 * n[1])[:, None]
        shade = albedo * light
        ylo, yhi = y[cols], top[cols]
        span = slice(ylo.min(), yhi.max())
        mask = (rows[span] >= ylo) & (rows[span] < yhi)
        rr, cc = np.nonzero(mask)
        color[span.start + rr, cols[cc]] = shade[cols[cc]]
        alpha[span.start + rr, cols[cc]] = 1
        top[cols] = ylo
    # air between you and the mountain: a veil over everything, thickest in the valley
    low = smooth(.55, 1, np.linspace(0, 1, h))[:, None, None]
    veil = np.clip(haze_amount + low * .5, 0, 1) * (.85 + .3 * fbm(*np.meshgrid(np.linspace(0, 14, w), np.linspace(0, 5, h)), 4))[:, :, None]
    color = color * (1 - veil) + np.array(haze) * veil
    foot = smooth(.8, .97, np.linspace(0, 1, h))[:, None, None]  # melts into the page colour
    color = color * (1 - foot) + np.array([9, 10, 14]) / 255 * foot
    rgba = np.dstack([color * alpha[:, :, None], alpha]).reshape(H, SS, W, SS, 4).mean((1, 3))
    rgba[:, :, :3] /= np.maximum(rgba[:, :, 3:], 1e-6)
    save(name, rgba, 84)


def sky(W=2400, H=1500):
    gx, gy = np.meshgrid(np.arange(W), np.arange(H))
    v = gy / H
    stops = [0, .35, .65, .85, 1]
    cols = np.array([[3, 3, 5], [5, 6, 10], [10, 11, 18], [18, 20, 30], [26, 29, 40]]) / 255
    img = np.stack([np.interp(v, stops, cols[:, i]) for i in range(3)], -1)
    # moonlight scattered in the air around the moon
    d = np.hypot(gx - W * .12, gy - H * .14) / W
    img += np.array([.07, .085, .13]) * np.exp(-d * 9)[..., None] + np.array([.12, .13, .17]) * np.exp(-d * 38)[..., None]
    # the Milky Way: a tilted band of unresolved stars, broken by lanes of dark dust
    ang = np.radians(-27)
    along = (gx - W * .56) * np.cos(ang) + (gy - H * .34) * np.sin(ang)
    across = -(gx - W * .56) * np.sin(ang) + (gy - H * .34) * np.cos(ang)
    warp = (fbm(gx / 260, gy / 260, 5) - .5) * 190
    band = np.exp(-((across + warp * .7) / 190) ** 2) * (.55 + .45 * np.exp(-(along / 700) ** 2))
    cloud = fbm(gx / 90 + 5, gy / 90, 7) ** 2 * 2.4
    core = np.exp(-((across + warp) / 80) ** 2 - (along / 420) ** 2)
    lanes = smooth(.38, .62, fbm((gx + warp) / 120 + 40, (gy + warp) / 55, 6)) * np.exp(-((across + warp * .5) / 75) ** 2)
    glow = band * cloud * (1 - .78 * lanes)
    img += np.array([.13, .135, .2]) * glow[..., None] + np.array([.14, .11, .12]) * (core * cloud * (1 - .85 * lanes))[..., None]
    img += (fbm(gx / 3.1, gy / 3.1, 3) - .5)[..., None] * (band * .09)[..., None]

    def stars(n, xs, ys, mag, soft):
        temp = rng.random(n)
        tint = np.where(temp[:, None] < .2, [1, .82, .66], np.where(temp[:, None] > .72, [.72, .82, 1], [1, .98, .95]))
        xi, yi = xs.astype(int), ys.astype(int)
        r = 0 if soft == 0 else int(soft * 3) + 1
        for oy in range(-r, r + 1):
            for ox in range(-r, r + 1):
                k = 1 if soft == 0 else np.exp(-((xi + ox - xs) ** 2 + (yi + oy - ys) ** 2) / (2 * soft ** 2))
                np.add.at(img, (np.clip(yi + oy, 0, H - 1), np.clip(xi + ox, 0, W - 1)), tint * (mag * k)[:, None])

    n = 26000; xs, ys = rng.random(n) * W, rng.random(n) ** 1.25 * H
    stars(n, xs, ys, rng.random(n) ** 6 * .55 * (1 - .75 * ys / H), 0)
    n = 30000  # the dense dust of stars inside the band
    a = rng.normal(0, W * .24, n); c = rng.normal(0, 105, n)
    xs, ys = W * .56 + a * np.cos(ang) - c * np.sin(ang), H * .34 + a * np.sin(ang) + c * np.cos(ang)
    keep = (xs >= 0) & (xs < W - 1) & (ys >= 0) & (ys < H - 1)
    xs, ys = xs[keep], ys[keep]
    stars(len(xs), xs, ys, rng.random(len(xs)) ** 3 * .34 * (1 - .8 * lanes[ys.astype(int), xs.astype(int)]), 0)
    for n, lo, hi, soft in [(900, .25, .6, .75), (170, .55, .95, 1.15), (26, .8, 1.1, 1.9)]:
        xs, ys = rng.random(n) * W, rng.random(n) ** 1.3 * H * .82
        stars(n, xs, ys, lo + (hi - lo) * rng.random(n), soft)
    save("sky", img, 88)


def nebula(name, seed, colour, W=1200, H=900):
    gx, gy = np.meshgrid(np.arange(W), np.arange(H))
    wx, wy = fbm(gx / 230 + seed, gy / 230, 5), fbm(gx / 230, gy / 230 + seed, 5)
    n = fbm(gx / 260 + wx * 2.2 + seed, gy / 260 + wy * 2.2, 7)
    edge = np.clip(1 - np.hypot((gx - W / 2) / (W / 2), (gy - H / 2) / (H / 2)), 0, 1) ** 1.6
    a = smooth(.4, .82, n) * edge
    rgb = np.array(colour) * (.7 + .7 * smooth(.5, .85, fbm(gx / 90 + wy, gy / 90 + wx, 6)))[..., None]
    for _ in range(260):
        x, y = rng.integers(2, W - 2), rng.integers(2, H - 2)
        b = rng.random() ** 2 * edge[y, x] ** .5
        rgb[y - 1:y + 1, x - 1:x + 1] = 1; a[y - 1:y + 1, x - 1:x + 1] = np.maximum(a[y - 1:y + 1, x - 1:x + 1], b)
    save(name, np.dstack([rgb, a]), 70)


def moon(S=600):
    y, x = (np.mgrid[0:S, 0:S] - S / 2 + .5) / (S / 2 - 3)
    r2 = x * x + y * y
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    u, v = x / (z + .55), y / (z + .55)  # wrap the surface detail round the ball
    seas = smooth(.47, .62, fbm(u * 2.3 + 3, v * 2.3 + 8, 6))
    tone = .9 - .3 * seas + .2 * (fbm(u * 11, v * 11, 5) - .5)
    for cu, cv, cr, depth in [(*rng.uniform(-.8, .8, 2), rng.uniform(.015, .09) ** 1.0, rng.uniform(.04, .11)) for _ in range(90)]:
        q = np.hypot(u - cu, v - cv) / cr
        tone += depth * (np.exp(-((q - 1) / .22) ** 2) - .55 * np.clip(1 - q * q, 0, 1))
    shade = np.clip(.25 + .85 * (z * .75 - x * .38 - y * .2), 0, 1.05)  # the limb and the side away from the sun are darker
    rgb = np.array([1, .975, .92]) * (tone * shade)[..., None]
    save("moon", np.dstack([rgb, smooth(1, .985, np.sqrt(r2))]), 90)


def mist(W=2400, H=420):
    gx, gy = np.meshgrid(np.arange(W), np.arange(H))
    wx = fbm(gx / 210 + 9, gy / 90, 5)
    n = fbm(gx / 330 + wx * 1.6, gy / 95 + wx, 7)
    band = np.exp(-((gy / H - .66) / .2) ** 2) * smooth(1, .82, gy / H)
    a = smooth(.36, .78, n) * band
    lift = smooth(.3, .8, fbm(gx / 330 + wx * 1.6, gy / 95 + wx - .28, 7))  # lighter on top, where the moon reaches
    rgb = np.array([.19, .2, .26]) + (np.array([.5, .52, .6]) - [.19, .2, .26]) * np.clip(lift - smooth(.3, .8, n) * .35 + .25, 0, 1)[..., None]
    save("mist", np.dstack([rgb, a * .9]), 82)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    sky(); moon(); mist()
    nebula("nebula-blue", 4, (.24, .34, .68)); nebula("nebula-violet", 21, (.46, .32, .66))
    mountains("back", 3, [(.05, .78, .2), (.2, .95, .2), (.38, .68, .18), (.55, .72, .17), (.77, .97, .22), (.96, .8, .2)], .56, .7, (.32, .33, .39), (.11, .12, .18), .28)
    mountains("middle", 11, [(0, .66, .2), (.17, .5, .16), (.33, .6, .17), (.52, .42, .16), (.68, .56, .15), (.9, .68, .22)], .36, .9, (.2, .21, .26), (.06, .068, .105), .22)
    mountains("front", 29, [(.02, .42, .2), (.22, .26, .2), (.45, .2, .2), (.7, .28, .2), (.96, .45, .22)], .17, 2, (.1, .105, .14), (.03, .034, .05), .12)
