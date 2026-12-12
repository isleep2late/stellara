#!/usr/bin/env python3
"""Stellara – an endless, energy-frugal galaxy wallpaper for Linux, Windows and macOS.

Usage:
  python3 stellara.py                     # run forever, update every 10 min
  python3 stellara.py --once              # render + set once, then exit
  python3 stellara.py --render out.png --width 3840 --height 2160 --palette pink --mode dark
Requires: Python 3.8+, Pillow (pip install pillow). Nothing else.
"""
import argparse, json, math, os, platform, random, subprocess, sys, time, urllib.request, ctypes
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageEnhance

HERE = Path(__file__).resolve().parent
PALETTES = json.loads((HERE.parent / "palettes.json").read_text()) if (HERE.parent / "palettes.json").exists() \
    else json.loads((HERE / "palettes.json").read_text())
CACHE = Path(os.environ.get("STELLARA_HOME", Path.home() / ".stellara"))
SIDEREAL = 86164.0905
APOD = "https://api.nasa.gov/planetary/apod?api_key={key}&count=10&thumbs=false"


def hexrgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def hash01(*xs):
    """Deterministic, platform-independent hash → [0,1). Same constants in Kotlin/Swift ports."""
    h = 2166136261
    for x in xs:
        for byte in int(x & 0xFFFFFFFF).to_bytes(4, "little"):
            h = ((h ^ byte) * 16777619) & 0xFFFFFFFF
    return h / 4294967296.0


# ---------------------------------------------------------------- online layer
def refresh_cache(api_key="DEMO_KEY", keep=12):
    """Download public-domain NASA images (entries without a copyright field)."""
    d = CACHE / "apod"; d.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(APOD.format(key=api_key), timeout=15) as r:
            items = json.load(r)
    except Exception:
        return False  # offline: keep using what we have
    for it in items:
        if it.get("media_type") != "image" or "copyright" in it:
            continue  # only US-government public domain imagery
        url = it.get("hdurl") or it.get("url"); name = d / (it["date"] + ".jpg")
        if name.exists() or not url:
            continue
        try:
            urllib.request.urlretrieve(url, name)
            (d / (it["date"] + ".json")).write_text(json.dumps({"title": it.get("title"), "url": url}))
        except Exception:
            pass
    imgs = sorted(d.glob("*.jpg"))
    for old in imgs[:-keep]:
        old.unlink(missing_ok=True); old.with_suffix(".json").unlink(missing_ok=True)
    return True


def backdrop(t, w, h):
    imgs = sorted((CACHE / "apod").glob("*.jpg"))
    if not imgs:
        return None
    try:
        im = Image.open(imgs[int(t // 21600) % len(imgs)]).convert("RGB")
    except Exception:
        return None
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.BILINEAR)
    l, tp = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, tp, l + w, tp + h))


# ---------------------------------------------------------------- renderer
def render(t, w, h, palette="natural", mode="dark", seed=7, use_backdrop=True):
    """Light mode = the dark sky seen through a pastel 'daylight' veil (screen blend)."""
    img = _render_dark(t, w, h, palette, seed, use_backdrop)
    if mode != "light":
        return img
    cols = [hexrgb(c) for c in PALETTES.get(palette, PALETTES["natural"])]
    top, bot = mix((225, 225, 245), cols[1], .45), mix((250, 240, 248), cols[0], .35)
    veil = Image.composite(Image.new("RGB", (w, h), bot), Image.new("RGB", (w, h), top), Image.linear_gradient("L").resize((w, h)))
    veil = ImageEnhance.Brightness(veil).enhance(.78)
    return ImageEnhance.Contrast(ImageChops.screen(img, veil)).enhance(1.15)


def _render_dark(t, w, h, palette, seed, use_backdrop):
    mode = "dark"
    cols = [hexrgb(c) for c in PALETTES.get(palette, PALETTES["natural"])]
    dark = mode == "dark"
    diag = math.hypot(w, h); scale = diag / 2203.0  # 1080p phone ≈ 1.0

    # 1. sky gradient
    top, bot = ((3, 4, 12), mix((10, 8, 28), cols[2], .25)) if dark else (mix((236, 232, 255), cols[1], .35), mix((255, 246, 250), cols[0], .25))
    grad = Image.linear_gradient("L").resize((w, h))
    img = Image.composite(Image.new("RGB", (w, h), bot), Image.new("RGB", (w, h), top), grad)

    # 2. real telescope backdrop (cached; works offline)
    if use_backdrop:
        bd = backdrop(t, w, h)
        if bd is not None:
            g = ImageEnhance.Color(bd).enhance(.35)
            tinted = ImageChops.multiply(g, Image.new("RGB", (w, h), mix(cols[1], (255, 255, 255), .4)))
            img = Image.blend(img, tinted if dark else ImageChops.screen(img, tinted), .32 if dark else .18)

    # 3. nebulae – painted small, upscaled (cheap, smooth)
    sw, sh = max(8, w // 10), max(8, h // 10)
    neb = Image.new("RGB", (sw, sh)); nd = ImageDraw.Draw(neb)
    rng = random.Random(seed)
    for i in range(18):
        p1, p2 = rng.uniform(4, 19) * 86400, rng.uniform(5, 23) * 86400 * math.sqrt(2)
        cx = sw * (.5 + .42 * math.sin(2 * math.pi * t / p1 + i))
        cy = sh * (.5 + .42 * math.sin(2 * math.pi * t / p2 + i * 1.7))
        r = rng.uniform(.08, .3) * max(sw, sh)
        c = mix(cols[i % 3], (0, 0, 0), rng.uniform(.6, .85))
        nd.ellipse((cx - r, cy - r * .7, cx + r, cy + r * .7), fill=c)
    neb = neb.filter(ImageFilter.GaussianBlur(max(sw, sh) / 9)).resize((w, h), Image.BICUBIC)
    img = ImageChops.add(img, neb) if dark else ImageChops.multiply(img, ImageChops.invert(ImageChops.multiply(neb, Image.new("RGB", (w, h), (90, 90, 90)))))

    # 4. spiral galaxy, slowly rotating (1 rev / 30 days)
    gl = Image.new("RGB", (w // 2, h // 2)); gd = ImageDraw.Draw(gl)
    grng = random.Random(seed * 31)
    gx, gy = w / 4 * (0.6 + .8 * grng.random()), h / 4 * (0.5 + .8 * grng.random())
    R = min(w, h) / 2 * .42; arms = 2 + grng.randrange(3); tilt = .45 + .3 * grng.random()
    rot = 2 * math.pi * t / (30 * 86400); tilt_a = grng.random() * math.pi
    ca, sa = math.cos(tilt_a), math.sin(tilt_a)
    for k in range(int(14000 * min(1.6, scale))):
        a = grng.randrange(arms); rr = grng.random() ** 1.6
        th = rr * 4.2 + a * 2 * math.pi / arms + rot + grng.gauss(0, .28 * (1 - rr) + .08)
        x, y = math.cos(th) * rr * R, math.sin(th) * rr * R * tilt
        px, py = gx + x * ca - y * sa, gy + x * sa + y * ca
        c = mix((255, 240, 220), cols[k % 3], min(1, rr * 1.4))
        b = (1 - rr) * .9 + .25; s = .7 if rr > .2 else 1.3; b *= .55
        gd.ellipse((px - s, py - s, px + s, py + s), fill=tuple(int(v * b * (1 if dark else .7)) for v in c))
    core = R * .12; gd.ellipse((gx - core, gy - core * tilt, gx + core, gy + core * tilt), fill=(255, 236, 210))
    gl = gl.filter(ImageFilter.GaussianBlur(1.4 * scale)).resize((w, h), Image.BILINEAR)
    glow = gl.filter(ImageFilter.GaussianBlur(10 * scale))
    gal = ImageChops.add(gl, glow)
    img = ImageChops.add(img, gal) if dark else ImageChops.subtract(img, ImageChops.multiply(gal, Image.new("RGB", (w, h), (110, 110, 140))))

    # 5. stars – rotate around an off-screen celestial pole at the sidereal rate
    sl = Image.new("RGB", (w, h)); sd = ImageDraw.Draw(sl)
    big = []
    pole = (w * 1.15, -h * .35); ang = 2 * math.pi * (t % SIDEREAL) / SIDEREAL * .25  # 0.25 = lens "zoom"
    ca, sa = math.cos(ang), math.sin(ang)
    span = diag * 2.4; n = int(16000 * scale * scale + 4000)
    srng = random.Random(seed * 101)
    for i in range(n):
        u, v = srng.random(), srng.random()
        vx, vy = srng.gauss(0, 1), srng.gauss(0, 1)
        x0 = (u * span + vx * t * 1e-6 * span) % span - span / 2
        y0 = (v * span + vy * t * 1e-6 * span) % span - span / 2
        x, y = pole[0] + x0 * ca - y0 * sa, pole[1] + x0 * sa + y0 * ca
        if not (-4 <= x < w + 4 and -4 <= y < h + 4):
            continue
        mag = srng.random() ** 9
        tw = .75 + .25 * math.sin(t * (0.3 + srng.random()) + srng.random() * 6.28)
        c = cols[srng.randrange(3)] if srng.random() < .6 else (255, 255, 255)
        c = mix((255, 255, 255), c, .55)
        b = (.25 + .75 * mag) * tw
        if not dark:
            c = mix(c, (30, 20, 60), .6)
        col = tuple(int(v * b) for v in c)
        r = (.6 + 1.9 * mag) * scale
        sd.ellipse((x - r, y - r, x + r, y + r), fill=col)
        if mag > .55:
            big.append((x, y, r, col))
    glowl = Image.new("RGB", (w, h)); bd2 = ImageDraw.Draw(glowl)
    for x, y, r, col in big:
        L = r * 9
        bd2.line((x - L, y, x + L, y), fill=col, width=max(1, int(r * .5)))
        bd2.line((x, y - L, x, y + L), fill=col, width=max(1, int(r * .5)))
        bd2.ellipse((x - r * 3, y - r * 3, x + r * 3, y + r * 3), fill=col)
    glowl = glowl.filter(ImageFilter.GaussianBlur(2.5 * scale))
    stars = ImageChops.add(sl, glowl)
    img = ImageChops.add(img, stars) if dark else ImageChops.subtract(img, ImageChops.invert(ImageChops.invert(stars)))

    # 6. deterministic events (meteors / comets)
    win = int(t // 600)
    if hash01(win, seed) < .08:
        ml = Image.new("RGB", (w, h)); md = ImageDraw.Draw(ml)
        x = hash01(win, 1) * w; y = hash01(win, 2) * h * .6; L = diag * .18; a = .5 + hash01(win, 3)
        for k in range(24):
            f = k / 24
            md.line((x + math.cos(a) * L * f, y + math.sin(a) * L * f, x + math.cos(a) * L * (f + .05), y + math.sin(a) * L * (f + .05)),
                    fill=tuple(int(v * (1 - f)) for v in mix((255, 255, 255), cols[1], f)), width=max(1, int(2 * scale)))
        img = ImageChops.add(img, ml.filter(ImageFilter.GaussianBlur(scale)))

    # 7. palette tint – overall hue at a distance
    return Image.blend(img, ImageChops.multiply(img, Image.new("RGB", (w, h), mix(cols[0], (255, 255, 255), .35))), .12)


# ---------------------------------------------------------------- OS integration
def screen_size():
    try:
        if sys.platform == "win32":
            u = ctypes.windll.user32; u.SetProcessDPIAware(); return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        if sys.platform == "darwin":
            out = subprocess.check_output(["system_profiler", "SPDisplaysDataType"], text=True)
            for line in out.splitlines():
                if "Resolution" in line:
                    p = line.split(":")[1].split(); return int(p[0]), int(p[2])
        out = subprocess.check_output(["xrandr", "--current"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if "*" in line:
                a, b = line.split()[0].split("x"); return int(a), int(b)
    except Exception:
        pass
    return 2560, 1440


def set_wallpaper(path):
    p = str(path)
    if sys.platform == "win32":
        ctypes.windll.user32.SystemParametersInfoW(20, 0, p, 3); return
    if sys.platform == "darwin":
        subprocess.run(["osascript", "-e", f'tell application "System Events" to tell every desktop to set picture to "{p}"']); return
    de = (os.environ.get("XDG_CURRENT_DESKTOP") or "").lower()
    uri = "file://" + p
    if "cinnamon" in de:
        subprocess.run(["gsettings", "set", "org.cinnamon.desktop.background", "picture-uri", uri])
        subprocess.run(["gsettings", "set", "org.cinnamon.desktop.background", "picture-options", "zoom"])
    elif "gnome" in de or "unity" in de or "budgie" in de:
        for key in ("picture-uri", "picture-uri-dark"):
            subprocess.run(["gsettings", "set", "org.gnome.desktop.background", key, uri], stderr=subprocess.DEVNULL)
    elif "kde" in de:
        script = ('for (const d of desktops()) {d.wallpaperPlugin="org.kde.image";'
                  'd.currentConfigGroup=["Wallpaper","org.kde.image","General"];d.writeConfig("Image","%s")}' % uri)
        subprocess.run(["qdbus", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script])
    elif "xfce" in de:
        subprocess.run(f"for p in $(xfconf-query -c xfce4-desktop -l | grep last-image); do xfconf-query -c xfce4-desktop -p $p -s '{p}'; done", shell=True)
    else:
        subprocess.run(["feh", "--bg-fill", p], stderr=subprocess.DEVNULL) or subprocess.run(["swaybg", "-i", p])


def on_battery():
    try:
        if sys.platform.startswith("linux"):
            for s in Path("/sys/class/power_supply").glob("*/status"):
                if s.read_text().strip() == "Discharging":
                    return True
        if sys.platform == "darwin":
            return "Battery Power" in subprocess.check_output(["pmset", "-g", "batt"], text=True)
        if sys.platform == "win32":
            class S(ctypes.Structure):
                _fields_ = [("AC", ctypes.c_byte), ("F", ctypes.c_byte), ("P", ctypes.c_byte), ("R", ctypes.c_byte), ("a", ctypes.c_ulong), ("b", ctypes.c_ulong)]
            s = S(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)); return s.AC == 0
    except Exception:
        pass
    return False


def load_cfg():
    f = CACHE / "config.json"
    d = {"palette": "natural", "mode": "dark", "interval_min": 10, "battery_interval_min": 30, "nasa_api_key": "DEMO_KEY", "seed": 7}
    if f.exists():
        d.update(json.loads(f.read_text()))
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--palette", choices=sorted(PALETTES)); ap.add_argument("--mode", choices=["dark", "light", "auto"])
    ap.add_argument("--once", action="store_true"); ap.add_argument("--render"); ap.add_argument("--time", type=float)
    ap.add_argument("--width", type=int); ap.add_argument("--height", type=int); ap.add_argument("--no-net", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg()
    for k in ("palette", "mode"):
        if getattr(a, k):
            cfg[k] = getattr(a, k)
    CACHE.mkdir(parents=True, exist_ok=True); (CACHE / "config.json").write_text(json.dumps(cfg, indent=2))
    last_net = 0
    while True:
        now = a.time or time.time()
        if not a.no_net and now - last_net > 6 * 3600:
            if refresh_cache(cfg["nasa_api_key"]):
                last_net = now
        w, h = (a.width, a.height) if a.width else screen_size()
        mode = cfg["mode"]
        if mode == "auto":
            hr = time.localtime(now).tm_hour; mode = "light" if 8 <= hr < 18 else "dark"
        img = render(now, w, h, cfg["palette"], mode, cfg["seed"])
        if a.render:
            img.save(a.render); return
        out = CACHE / f"wallpaper-{int(now) % 2}.png"  # alternate names so OS caches refresh
        img.save(out, optimize=False)
        set_wallpaper(out)
        if a.once:
            return
        time.sleep(60 * (cfg["battery_interval_min"] if on_battery() else cfg["interval_min"]))


if __name__ == "__main__":
    main()
