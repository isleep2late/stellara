# ✨ Stellara — an endless galaxy wallpaper

A living galaxy for **Linux, Windows, macOS, Android and iPhone/iPad** that:

* **never loops** — every frame is computed from the current time: the sky turns at the real sidereal rate, a spiral galaxy rotates once a month, nebulae drift on multi-week paths, and meteors/comets appear on a deterministic schedule. Offline for a day or for a year, it keeps moving forward ([engine spec](docs/ENGINE.md)).
* **blends in real telescope imagery** when online — NASA APOD pictures, **public-domain entries only** (anything with a `copyright` field is skipped). They're cached, so they still show up offline.
* **sips power** — still frames every 10 min on desktop (30 min on battery), 1 frame / 4 s on Android only while visible (60 s in battery saver), and on iOS nothing runs between updates.
* **15 palettes**: red, orange, yellow, green, blue, indigo, violet (ROYGBIV) plus pink, teal, gold, rose-gold, aurora, sunset, ice and natural. **Light, dark and auto** modes.
* Works at **any resolution / aspect ratio** (phones, tablets, ultrawides, 8K).

> **Why there's no live video feed:** almost no telescope publishes a royalty-free *live video* of moving stars, and streaming video all day would drain the battery. Stellara uses real public-domain telescope imagery plus a physically based simulation instead.

## Desktop (Linux / Windows / macOS)
```bash
pip install pillow
python3 desktop/stellara.py --palette pink --mode dark      # runs forever
python3 desktop/stellara.py --once                           # single update
```
Settings are saved in `~/.stellara/config.json` (`palette`, `mode`, `interval_min`, `battery_interval_min`, `nasa_api_key`). A free key from <https://api.nasa.gov> avoids the DEMO_KEY rate limit.

Start it automatically:
* **Linux** (GNOME, KDE, XFCE, feh/swaybg): copy `desktop/autostart/stellara.desktop` to `~/.config/autostart/` (fix the path).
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
Backdrop imagery: NASA Astronomy Picture of the Day, public-domain items only. Image credits are stored next to each cached file.
