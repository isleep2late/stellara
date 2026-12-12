#!/usr/bin/env python3
"""Stellara – an endless, energy-frugal galaxy wallpaper for Linux, Windows and macOS.

Usage:
  python3 stellara.py                     # run forever, update every 10 min
  python3 stellara.py --once              # render + set once, then exit
  python3 stellara.py --render out.png --width 3840 --height 2160 --palette pink --mode dark
Requires: Python 3.8+, Pillow (pip install pillow). Nothing else.
"""
import argparse, io, json, urllib.parse, math, os, platform, random, subprocess, sys, time, urllib.request, ctypes
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageEnhance, ImageOps

HERE = Path(__file__).resolve().parent
PALETTES = json.loads((HERE.parent / "palettes.json").read_text()) if (HERE.parent / "palettes.json").exists() \
    else json.loads((HERE / "palettes.json").read_text())
CACHE = Path(os.environ.get("STELLARA_HOME", Path.home() / ".stellara"))
SIDEREAL = 86164.0905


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
BUNDLED = HERE.parent / "photos"
QUERIES = ["spiral galaxy hubble", "galaxy hubble heritage", "barred spiral galaxy", "interacting galaxies hubble", "elliptical galaxy hubble"]


def refresh_cache(api_key=None, keep=24):
    """When online, add a few new galaxy photos from the NASA Image Library (images.nasa.gov).
    Returns False when offline – the bundled + already-cached photos keep being used."""
    d = CACHE / "photos"; d.mkdir(parents=True, exist_ok=True)
    try:
        q = urllib.parse.quote(random.choice(QUERIES))
        with urllib.request.urlopen(f"https://images-api.nasa.gov/search?q={q}&media_type=image&page={random.randint(1, 4)}", timeout=20) as r:
            items = json.load(r)["collection"]["items"]
    except Exception:
        return False
    random.shuffle(items); added = 0
    for it in items:
        m = it["data"][0]; nid = m["nasa_id"]; dest = d / f"{nid}.jpg"
        if added >= 3 or dest.exists() or (BUNDLED / f"{nid}.jpg").exists():
            continue
        if "galax" not in m.get("title", "").lower():
            continue
        try:
            with urllib.request.urlopen(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(nid)}", timeout=20) as r:
                hrefs = [x["href"] for x in json.load(r)["collection"]["items"]]
            url = next(h for suf in ("~orig.jpg", "~large.jpg") for h in hrefs if h.endswith(suf)).replace("http://", "https://")
            with urllib.request.urlopen(url, timeout=60) as r:
                im = Image.open(io.BytesIO(r.read())).convert("RGB")
            if min(im.size) < 1400:  # keep only photos sharp enough for big screens
                continue
            im.thumbnail((2048, 2048), Image.LANCZOS); im.save(dest, quality=86)
            dest.with_suffix(".json").write_text(json.dumps({"title": m.get("title"), "credit": m.get("secondary_creator") or "NASA",
                                                             "source": f"https://images.nasa.gov/details/{nid}"}))
            added += 1
        except Exception:
            continue
    for old in sorted(d.glob("*.jpg"), key=lambda f: f.stat().st_mtime)[:-keep]:
        old.unlink(missing_ok=True); old.with_suffix(".json").unlink(missing_ok=True)
    return True


PHOTO_SLOT = 90 * 60      # each real galaxy is featured for 90 min
PHOTO_XFADE = 8 * 60      # cross-fade into the next one over the last 8 min
PHOTO_SPIN = 40 * 60     # one full turn every 40 min ≈ 3° per 20 s update – clearly visible
_photo_cache = {}


def prepare_live(fetch=True):
    """For the Cinnamon extension: fetch new photos (if online), then write square, galaxy-centred,
    true-black copies to ~/.stellara/live/ that the GPU can use directly."""
    if fetch:
        refresh_cache()
    out = CACHE / "live"; out.mkdir(parents=True, exist_ok=True)
    want = set()
    for path in photo_pool():
        dest = out / (path.stem + ".jpg"); want.add(dest.name)
        if dest.exists():
            continue
        try:
            im, (fx, fy) = _load(path)
            side = max(im.size); sq = Image.new("RGB", (side, side))
            sq.paste(im, (int(side / 2 - fx * im.width), int(side / 2 - fy * im.height)))
            sq.resize((min(side, 2048),) * 2, Image.LANCZOS).save(dest, quality=92)
        except Exception:
            pass
    for f in out.glob("*.jpg"):
        if f.name not in want:
            f.unlink(missing_ok=True)


def photo_pool():
    return sorted(BUNDLED.glob("*.jpg")) + sorted((CACHE / "photos").glob("*.jpg"))


def _load(path):
    """Load a photo, set a true-black background (levels), and find the galaxy's bright centre."""
    if path not in _photo_cache:
        _photo_cache.clear()
        im = Image.open(path).convert("RGB")
        g = im.convert("L"); bp = sorted(g.resize((64, 64)).tobytes())[int(64 * 64 * .35)]  # sky level
        im = im.point(lambda v: max(0, min(255, int((v - bp - 4) * 255 / max(1, 255 - bp)))))
        small = g.resize((96, 96)); px = small.load(); sx = sy = sw = 0
        for y in range(96):
            for x in range(96):
                wgt = px[x, y] ** 3; sx += x * wgt; sy += y * wgt; sw += wgt
        _photo_cache[path] = (im, (sx / sw / 96, sy / sw / 96) if sw else (.5, .5))
    return _photo_cache[path]


def _slot_photo(slot, pool, seed):
    order = sorted(range(len(pool)), key=lambda i: hash01(slot // len(pool), seed, i))  # shuffled, no repeats within a cycle
    return pool[order[slot % len(pool)]]


def photo_layer(t, w, h, cols, palette, seed):
    """Real galaxy photo, slowly spinning, zooming and drifting, palette-graded, soft-edged.
    Returns (photo RGB, mask L) or None."""
    pool = photo_pool()
    if not pool:
        return None
    slot = int(t // PHOTO_SLOT); into = t - slot * PHOTO_SLOT
    ph, mk = _one_photo(t, slot, into, w, h, cols, palette, seed, pool)
    if into > PHOTO_SLOT - PHOTO_XFADE and len(pool) > 1:
        f = (into - (PHOTO_SLOT - PHOTO_XFADE)) / PHOTO_XFADE
        p2, m2 = _one_photo(t, slot + 1, into - PHOTO_SLOT, w, h, cols, palette, seed, pool)
        ph, mk = Image.blend(ph, p2, f), ImageChops.lighter(mk.point(lambda v: int(v * (1 - f))), m2.point(lambda v: int(v * f)))
    return ph, mk


def _one_photo(t, slot, into, w, h, cols, palette, seed, pool):
    src, (fx, fy) = _load(_slot_photo(slot, pool, seed))
    hs = lambda k: hash01(slot, seed, 900 + k)
    m = min(w, h); prog = max(0.0, into) / PHOTO_SLOT
    zoom = 1.0 + .15 * prog
    spin = (1 if hs(1) < .5 else -1) * 360 * t / PHOTO_SPIN
    # whole photo, recentred on the galaxy, fitted so its long side ≈ 85–100 % of the short screen side
    side = max(src.size); sq = Image.new("RGB", (side, side))
    sq.paste(src, (int(side / 2 - fx * src.width), int(side / 2 - fy * src.height)))
    size = int(m * (.85 + .15 * hs(0)) * zoom)
    sq = sq.resize((size, size), Image.LANCZOS).rotate(spin, Image.BICUBIC)
    if palette != "natural":  # keep real colour structure, lean toward the palette hue
        grey = sq.convert("L").convert("RGB")
        col = ImageChops.multiply(grey, Image.new("RGB", sq.size, mix(cols[0], (255, 255, 255), .3)))
        sq = Image.blend(sq, ImageChops.screen(col, ImageChops.multiply(col, col)), .5)
    # soft round mask (hides rotating corners); derived from the galaxy's own light so its shape shows through
    lum = sq.convert("L").point(lambda v: min(255, v * 3)).filter(ImageFilter.GaussianBlur(size * .015))
    circ = Image.new("L", (size, size)); ImageDraw.Draw(circ).ellipse((size * .06, size * .06, size * .94, size * .94), fill=255)
    circ = circ.filter(ImageFilter.GaussianBlur(size * .06))
    mask = ImageChops.multiply(ImageChops.lighter(lum, circ.point(lambda v: v // 3)), circ)
    cx = w * (.38 + .24 * hs(2)) + (hs(3) - .5) * m * .15 * prog
    cy = h * (.4 + .2 * hs(4)) + (hs(5) - .5) * m * .15 * prog
    pos = (int(cx - size / 2), int(cy - size / 2))
    out = Image.new("RGB", (w, h)); out.paste(sq, pos, ImageChops.multiply(circ, lum.point(lambda v: min(255, v * 4))))
    full = Image.new("L", (w, h)); full.paste(mask, pos)
    return out, full


GAL_EPOCH, GAL_LIFE = 4 * 3600, 3  # galaxy spawn period (s), lifetime in epochs
GAL_TYPES = ("spiral", "spiral", "barred", "elliptical", "edge-on", "spiral")


def galaxies(t, seed):
    """Deterministic list of galaxies visible at time t (position, size, shape, fade)."""
    out, e0 = [], int(t // GAL_EPOCH)
    for e in range(e0 - GAL_LIFE + 1, e0 + 1):
        h0 = lambda k: hash01(e, seed, k)
        if h0(0) < .25:
            continue  # some epochs have no galaxy → the count varies (0–3 on screen)
        age = (t - e * GAL_EPOCH) / (GAL_EPOCH * GAL_LIFE)  # 0..1
        fade = min(1, age * 6, (1 - age) * 6)
        sx, sy = .15 + .7 * h0(1), .2 + .6 * h0(2)
        ang = h0(3) * 2 * math.pi; drift = .06 + .1 * h0(4)  # fraction of screen per lifetime
        out.append(dict(seed=int(h0(5) * 2**31), x=sx + math.cos(ang) * drift * (age - .5), y=sy + math.sin(ang) * drift * (age - .5),
                        size=.12 + .33 * h0(6) ** 1.5, kind=GAL_TYPES[int(h0(7) * len(GAL_TYPES))], arms=2 + int(h0(8) * 3),
                        tilt=.3 + .65 * h0(9), angle=h0(10) * math.pi, wind=3 + 2.5 * h0(11), hue=int(h0(12) * 3),
                        spin=(1 if h0(13) < .5 else -1) * 2 * math.pi * t / ((20 + 30 * h0(14)) * 86400), fade=fade))
    return sorted(out, key=lambda g: g["size"])  # small (far) galaxies drawn first


def draw_galaxy(layer, g, w, h, cols, scale):
    """Full-resolution particle galaxy – no upscaling, so it stays crisp."""
    px = layer.load(); r = random.Random(g["seed"])
    R = min(w, h) * g["size"] / 2; cx, cy = g["x"] * w, g["y"] * h
    kind = g["kind"]; tilt = .12 if kind == "edge-on" else g["tilt"]
    ca, sa = math.cos(g["angle"]), math.sin(g["angle"])
    core_c = (255, 238, 215); arm_c = mix(cols[g["hue"]], (255, 255, 255), .25); blue = mix(cols[(g["hue"] + 1) % 3], (190, 215, 255), .4)
    n = int(R * R * .9) + 2000
    for k in range(n):
        if kind == "elliptical":
            rr = abs(r.gauss(0, .38)); th = r.random() * 2 * math.pi; c = mix(core_c, arm_c, min(1, rr))
        else:
            bulge = r.random() < .22
            if bulge:
                rr = abs(r.gauss(0, .1)); th = r.random() * 2 * math.pi
            else:
                rr = r.random() ** .9
                arm = r.randrange(g["arms"])
                th = (math.log(rr + .05) * g["wind"] * .45 if kind != "barred" else rr * g["wind"]) + arm * 2 * math.pi / g["arms"] + r.gauss(0, .22 + .15 * rr)
                if kind == "barred" and rr < .3:
                    th = arm * math.pi + r.gauss(0, .3 - rr * .6); rr *= .9 + .2 * r.random()
            th += g["spin"]
            c = core_c if bulge else (blue if r.random() < .35 else mix(core_c, arm_c, min(1, rr * 1.6)))
        x, y = math.cos(th) * rr * R, math.sin(th) * rr * R * tilt
        X, Y = int(cx + x * ca - y * sa), int(cy + x * sa + y * ca)
        if not (0 <= X < w and 0 <= Y < h):
            continue
        b = g["fade"] * (.18 + .55 * math.exp(-rr * 3)) * (.5 + r.random())
        o = px[X, Y]; px[X, Y] = (min(255, o[0] + int(c[0] * b)), min(255, o[1] + int(c[1] * b)), min(255, o[2] + int(c[2] * b)))
    # bright bulge glow
    core = Image.new("L", layer.size); cr = R * (.06 if kind != "elliptical" else .12)
    ImageDraw.Draw(core).ellipse((cx - cr, cy - cr * max(tilt, .5), cx + cr, cy + cr * max(tilt, .5)), fill=int(200 * g["fade"]))
    core = core.filter(ImageFilter.GaussianBlur(cr * .8 + 1))
    layer.paste(ImageChops.add(layer, Image.merge("RGB", [core.point(lambda v, m=m: v * m // 255) for m in core_c])), (0, 0))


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

    # 4. galaxies – a new one is "born" every 4 h, drifts across the sky for 12 h, then fades out
    photo = photo_layer(t, w, h, cols, palette, seed) if use_backdrop else None
    if photo is not None:
        photo, pmask = photo
        dim = pmask.point(lambda v: 255 - int(v * .75))          # deepen the sky behind the galaxy for contrast
        img = ImageChops.multiply(img, Image.merge("RGB", [dim] * 3))
        img = ImageChops.add(img, photo)
    gal = Image.new("RGB", (w, h))
    for g in ([] if photo is not None else galaxies(t, seed)):  # drawn galaxies only when no photo is available
        draw_galaxy(gal, g, w, h, cols, scale)
    glow = gal.resize((max(1, w // 4), max(1, h // 4)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(4 * scale)).resize((w, h), Image.BILINEAR)
    img = ImageChops.add(img, ImageChops.add(gal, glow))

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
    if photo is not None:  # keep drawn stars off the real galaxy
        keep = pmask.point(lambda v: 255 - min(255, int(v * 1.6)))
        stars = ImageChops.multiply(stars, Image.merge("RGB", [keep] * 3))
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


def screen_locked():
    """True while the screensaver/lock screen is up (Linux Cinnamon/GNOME/MATE, macOS)."""
    for cmd in (["cinnamon-screensaver-command", "-q"], ["gnome-screensaver-command", "-q"], ["mate-screensaver-command", "-q"]):
        try:
            if "is active" in subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout:
                return True
        except Exception:
            pass
    return False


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
    d = {"palette": "natural", "mode": "dark", "interval_sec": 20, "battery_interval_sec": 300, "seed": 7}
    if f.exists():
        d.update(json.loads(f.read_text()))
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--palette", choices=sorted(PALETTES)); ap.add_argument("--mode", choices=["dark", "light", "auto"])
    ap.add_argument("--once", action="store_true"); ap.add_argument("--render"); ap.add_argument("--time", type=float)
    ap.add_argument("--width", type=int); ap.add_argument("--height", type=int); ap.add_argument("--no-net", action="store_true")
    ap.add_argument("--prepare-live", action="store_true", help="fetch + pre-crop photos for the Cinnamon live extension, then exit")
    a = ap.parse_args()
    cfg = load_cfg()
    if a.prepare_live:
        prepare_live(fetch=not a.no_net); return
    for k in ("palette", "mode"):
        if getattr(a, k):
            cfg[k] = getattr(a, k)
    CACHE.mkdir(parents=True, exist_ok=True); (CACHE / "config.json").write_text(json.dumps(cfg, indent=2))
    last_net = 0
    while True:
        now = a.time or time.time()
        if not a.no_net and now - last_net > 6 * 3600:
            if refresh_cache():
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
        while screen_locked():  # nobody is looking: do no work at all
            time.sleep(30)
        time.sleep(cfg["battery_interval_sec"] if on_battery() else cfg["interval_sec"])


if __name__ == "__main__":
    main()
