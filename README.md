# ✨ Stellara — an endless galaxy wallpaper

A living galaxy for **Linux, Windows, macOS, Android and iPhone/iPad** that:

* **never loops** — every frame is computed from the current time: the sky turns at the real sidereal rate, a spiral galaxy rotates once a month, nebulae drift on multi-week paths, and meteors/comets appear on a deterministic schedule. Offline for a day or for a year, it keeps moving forward ([engine spec](docs/ENGINE.md)).
* **features real galaxy photos** — 10 Hubble/Spitzer images from the NASA Image and Video Library ship with the app (so it works offline from day one), and a few new ones are added whenever you're online. The featured galaxy changes every 90 minutes with an 8-minute cross-fade, and it **visibly spins** (one turn every 40 min), slowly zooms and drifts. Credits are in [photos/credits.json](photos/credits.json).
* **adds a live sky around the photos** — drawn stars twinkle and turn with the sky, and meteors appear on a fixed schedule. If no photo is available, drawn galaxies take over.
* **sips power** — desktop: a new frame every 20 s on AC power, every 5 min on battery, nothing while the screen is locked. Android: 1 fps while charging, 1 frame / 4 s on battery, 1 / 60 s in battery saver, and nothing while the wallpaper is hidden. iOS: nothing runs between Shortcut updates.
* **15 palettes**: red, orange, yellow, green, blue, indigo, violet (ROYGBIV) plus pink, teal, gold, rose-gold, aurora, sunset, ice and natural. **Light, dark and auto** modes.
* Works at **any resolution / aspect ratio** (phones, tablets, ultrawides, 8K).

> **Why there's no live video feed:** almost no telescope publishes a free-to-use *live video* of moving stars, and streaming video all day would drain the battery. Stellara animates real telescope photos plus a simulated sky instead.
>
> **Image rights:** NASA imagery is generally not copyrighted. Some Hubble images are co-credited to ESA, which licenses them under CC BY 4.0, so keep the credits file with the app. To re-download or change the bundled set, run `python3 tools_fetch_photos.py`.

## Desktop (Linux / Windows / macOS)
**Linux Mint / Cinnamon – real animation (recommended):** a Cinnamon extension draws the animation inside Cinnamon's own wallpaper layer, so desktop icons and windows always stay on top.
```bash
ln -sfn ~/stellara/desktop/cinnamon/stellara@stellara ~/.local/share/cinnamon/extensions/
python3 ~/stellara/desktop/stellara.py --prepare-live     # pre-crop the galaxy photos for the GPU
```
Then enable **Stellara Live Wallpaper** in *System Settings → Extensions*. It runs at 30 fps on AC, 10 fps on battery, 1 fps while a maximized or fullscreen window covers the desktop, and 0 while the screen is locked.

**Other Linux desktops on X11 (GNOME on Xorg, XFCE, MATE…) – real animation:** `desktop/live.py` draws the sky on the GPU in a desktop-layer window. Stars drift continuously in three parallax layers and the sky slowly turns. Real galaxy photos glide across the sky over about 4.5 hours, spinning as they go, and new ones drift in from the edge rather than swapping in. Meteors streak by now and then. It runs at 30 fps on AC, 10 fps on battery, and 0 while the screen is locked, using about 2 % of one CPU core plus a light GPU load.
```bash
python3 desktop/live.py
```
**Windows, macOS, Wayland – still frames:** `desktop/stellara.py` renders a new still every 20 s (5 min on battery) and sets it as the wallpaper.
```bash
pip install pillow
python3 desktop/stellara.py --palette pink --mode dark      # runs forever
python3 desktop/stellara.py --once                           # single update
```
Settings are saved in `~/.stellara/config.json` (`palette`, `mode`, `fps_ac`, `fps_battery`, `interval_sec`, `battery_interval_sec`). Change the colour with `python3 desktop/stellara.py --palette violet --once`; live mode picks the change up within 15 s.

Start it automatically:
* **Linux**: copy `desktop/autostart/stellara.desktop` to `~/.config/autostart/` (it expects the repo at `~/stellara`). It runs live mode on X11 and still frames on Wayland.
* **macOS**: edit the path in `desktop/autostart/com.stellara.plist`, copy it to `~/Library/LaunchAgents/`, then `launchctl load ~/Library/LaunchAgents/com.stellara.plist`.
* **Windows**: `powershell -ExecutionPolicy Bypass -File desktop\autostart\install-windows.ps1`.

## Android (no root needed)
A real **live wallpaper**. Build it with Android Studio (open `android/`) or grab the APK from the GitHub Actions **build** run (`stellara-apk` artifact). Open the Stellara app, pick a colour and mode, then tap **Set as wallpaper**.

## iPhone / iPad (no jailbreak needed)
iOS doesn't let third-party apps run live wallpapers, so Stellara does the next best thing, which also uses the least power:
1. The app renders the current moment of the sky at your screen's native resolution.
2. A **Shortcuts automation** (Time of Day → every hour, or sunrise/sunset) runs **Generate Galaxy Wallpaper** → **Set Wallpaper**.
So the wallpaper keeps changing in step with the sky, and nothing runs in between.

## Building the iOS app
Needs a Mac with Xcode 16+.
```bash
brew install xcodegen
cd ios && xcodegen && open Stellara.xcodeproj
```
In Xcode, under Signing & Capabilities, pick your Team, then run it on your phone.
CI builds an **unsigned** `.ipa` (`stellara-unsigned-ipa` artifact). That's a build check only. An IPA only installs on a device once it's signed with your Apple Developer account.

### Making a signed IPA
Xcode → Product → **Archive** → Organizer → **Distribute App** → *Ad Hoc* (for registered test devices) or *App Store Connect*.

## Publishing on the App Store
1. Join the **Apple Developer Program** ($99/yr) at developer.apple.com.
2. In **Certificates, Identifiers & Profiles**, register the bundle ID `com.stellara.wallpaper` (or your own; also change it in `ios/project.yml`).
3. In **App Store Connect** → My Apps → **+ New App**: name, primary language, bundle ID, SKU.
4. Add an app icon (1024×1024, in an `Assets.xcassets` AppIcon set). You can generate one with `desktop/stellara.py --render icon.png --width 1024 --height 1024`.
5. Xcode → Product → Archive → Distribute App → **App Store Connect** → Upload.
6. In App Store Connect, fill in:
   * Screenshots: 6.9″ iPhone (1320×2868) and 13″ iPad (2064×2752). Render them with `--width/--height`.
   * Description, keywords, support URL, and a **privacy policy URL** (the app collects no data; a GitHub Pages page saying so is enough).
   * **App Privacy**: "Data Not Collected".
   * Age rating questionnaire (4+). Category: Lifestyle or Graphics & Design.
   * Review notes: explain the Shortcuts automation, since reviewers check that a wallpaper app does what it claims.
7. Test with **TestFlight** first (optional but recommended), then **Submit for Review**. Review usually takes 1–3 days.

### Google Play (Android)
1. Create a Play Console account ($25 one-time).
2. Make a release key: `keytool -genkey -v -keystore stellara.jks -alias stellara -keyalg RSA -keysize 2048 -validity 10000`. **Never commit it.**
3. Android Studio → Build → Generate Signed Bundle → **AAB**, then upload it to a Play Console release (internal testing first).

## Credits
Galaxy photos: NASA Image and Video Library (images.nasa.gov) — Hubble Heritage Team (STScI/AURA), NASA, ESA, JPL-Caltech; see photos/credits.json. Downloaded photos store their credit next to the file.
