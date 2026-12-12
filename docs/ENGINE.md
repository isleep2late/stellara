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

## Real galaxy photos
Bundled: `photos/*.jpg` (NASA Image Library, ≥1400 px; credits in `photos/credits.json`).
Online: a few more galaxy photos are added from `images-api.nasa.gov`, keeping up to 24.
* Slot `s = floor(t / 5400)` (90 min). Each cycle through the pool is shuffled with
  `hash(s // n, seed, i)`, so no photo repeats within a cycle. The last 8 min cross-fade.
* Per slot `hash(s, seed, 900+k)` gives: size 85–100 % of the short screen side, spin
  direction, position, drift direction. Spin is one turn per 40 min (`360·t/2400` degrees),
  zoom goes 1.0 → 1.15 over the slot, and the photo drifts 15 % of the screen.
* Levels pull the sky to true black, the photo is tinted toward the palette (natural = untinted),
  and a soft round mask hides the rotating corners. The sky behind it is darkened, and drawn stars are
  kept off the galaxy.

## Palette
`palette.json` lists hue colours. A palette biases: star colour (60 % of stars
take a hue near the palette), nebula colours, galaxy core/arm colours, and a
final 12 % tint pass. Light mode = pastel twilight sky (bright gradient,
darker stars); dark mode = deep space.

## Energy rules
* Desktop: one frame every 20 s on AC, 5 min on battery, none while locked
  (~0.6–3 s of one CPU core per frame depending on resolution).
* Android: `WallpaperService`; static layers cached in a bitmap, only stars
  re-drawn; 1 fps charging / 0.25 fps battery, **zero frames when not visible**, paused in
  battery-saver mode.
* iOS: Apple forbids third-party live wallpapers. The app renders still frames
  via an App Intent; a Shortcuts *personal automation* runs it every few hours
  and pipes the image to the built-in *Set Wallpaper* action. No background
  CPU between updates.
