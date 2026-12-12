# Stellara engine spec (shared by desktop, Android, iOS)

Every platform implements the same deterministic algorithm, so the sky looks
the same everywhere and **never loops**: the frame is a pure function of
`(unix_time, width, height, palette, mode, seed)`.

## Continuous offline animation ("guessing" the future)
* **Sky rotation** – the whole star field rotates around an off-screen
  celestial pole at the real sidereal rate (360° / 86164 s). Stars rise and
  set across the screen exactly as a fixed camera pointed at the sky would see.
* **Proper drift** – each star has a tiny deterministic velocity; positions
  wrap, so the field evolves forever with no repeat period.
* **Twinkle** – brightness modulated by `sin(t * f_i + phase_i)`.
* **Galaxies** – every 4 h epoch `e` may spawn a galaxy (75 %), seeded by
  `hash(e, seed)`: spiral, barred spiral, elliptical or edge-on, with its own size,
  tilt, arm count, winding and colour. Each lives 12 h, fading in/out and
  drifting slowly, so 0–3 different galaxies are on screen and the set keeps
  changing. Drawn as full-resolution particles (no upscaling) to stay crisp.
* **Events** – each 10-minute window `w = floor(t/600)` is hashed; ~8 % of
  windows contain a meteor, ~0.5 % a comet. Deterministic, so all devices agree.
* **Nebula clouds** – a few soft gaussian blobs whose centres follow slow
  Lissajous paths (periods of days–weeks, incommensurate ⇒ no repeat).

## Online refresh (real telescope imagery)
When the network is available (and on unmetered/charging where the OS allows)
the app fetches NASA APOD (`api.nasa.gov/planetary/apod`, `count=10`) and keeps
**only entries with no `copyright` field and `media_type == "image"`** – these
are US-Government public-domain works. Up to 12 images are cached on disk.
The current backdrop is chosen by `floor(t / 6h) % cached_count` and blended
at 25–40 % under the procedural layer, colour-graded to the palette.
Offline, the cache keeps being used; with an empty cache the procedural layer
alone is drawn.

## Palette
`palette.json` lists hue colours. A palette biases: star colour (60 % of stars
take a hue near the palette), nebula colours, galaxy core/arm colours, and a
final 12 % tint pass. Light mode = pastel twilight sky (bright gradient,
darker stars); dark mode = deep space.

## Energy rules
* Desktop: render one still frame every 10 min (configurable) and hand it to
  the OS wallpaper API. CPU is busy ~1 s per update; idle otherwise.
* Android: `WallpaperService`; static layers cached in a bitmap, only stars
  re-drawn, at 0.5 fps max, **zero frames when not visible**, paused in
  battery-saver mode.
* iOS: Apple forbids third-party live wallpapers. The app renders still frames
  via an App Intent; a Shortcuts *personal automation* runs it every few hours
  and pipes the image to the built-in *Set Wallpaper* action. No background
  CPU between updates.
