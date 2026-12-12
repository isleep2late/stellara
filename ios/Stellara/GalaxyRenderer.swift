import UIKit

/// Swift port of desktop/stellara.py (docs/ENGINE.md). Renders one still frame; pure function of time.
enum GalaxyRenderer {
    static let palettes: [String: [String]] = {
        guard let u = Bundle.main.url(forResource: "palettes", withExtension: "json"),
              let d = try? Data(contentsOf: u),
              let p = try? JSONDecoder().decode([String: [String]].self, from: d) else { return ["natural": ["#ffffff", "#ffd2a1", "#a8c8ff"]] }
        return p
    }()

    struct RNG { // SplitMix64 – deterministic across launches
        var s: UInt64
        mutating func next() -> Double { s &+= 0x9E3779B97F4A7C15; var z = s
            z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9; z = (z ^ (z >> 27)) &* 0x94D049BB133111EB
            return Double((z ^ (z >> 31)) >> 11) / Double(1 << 53) }
        mutating func gauss() -> Double { sqrt(-2 * log(max(1e-12, next()))) * cos(2 * .pi * next()) }
    }

    static func hex(_ h: String) -> UIColor {
        var v: UInt64 = 0; Scanner(string: String(h.dropFirst())).scanHexInt64(&v)
        return UIColor(red: CGFloat((v >> 16) & 255) / 255, green: CGFloat((v >> 8) & 255) / 255, blue: CGFloat(v & 255) / 255, alpha: 1)
    }
    static func mix(_ a: UIColor, _ b: UIColor, _ f: CGFloat) -> UIColor {
        var (r1, g1, b1, r2, g2, b2, x, y) = (CGFloat(0), CGFloat(0), CGFloat(0), CGFloat(0), CGFloat(0), CGFloat(0), CGFloat(0), CGFloat(0))
        a.getRed(&r1, green: &g1, blue: &b1, alpha: &x); b.getRed(&r2, green: &g2, blue: &b2, alpha: &y)
        return UIColor(red: r1 + (r2 - r1) * f, green: g1 + (g2 - g1) * f, blue: b1 + (b2 - b1) * f, alpha: 1)
    }

    static func hash01(_ xs: Int64...) -> Double { // FNV-1a, matches stellara.py
        var h: UInt64 = 2166136261
        for x in xs { for k in 0..<4 { h = ((h ^ (UInt64(bitPattern: x) >> (8 * UInt64(k)) & 0xFF)) &* 16777619) & 0xFFFFFFFF } }
        return Double(h) / 4294967296.0
    }

    struct Gal { var seed: UInt64, x, y, size: Double, kind, arms: Int, tilt, angle, wind: Double, hue: Int, spin, fade: Double }

    static func galaxies(_ t: Double, _ seed: UInt64) -> [Gal] {
        let ep = 4 * 3600.0, e0 = Int64(floor(t / ep)), kinds = [0, 0, 1, 2, 3, 0]; var out: [Gal] = []
        for e in (e0 - 2)...e0 {
            func h(_ k: Int64) -> Double { hash01(e, Int64(seed), k) }
            if h(0) < 0.25 { continue }
            let age = (t - Double(e) * ep) / (ep * 3), fade = min(1, age * 6, (1 - age) * 6)
            let ang = h(3) * 2 * .pi, drift = 0.06 + 0.1 * h(4)
            out.append(Gal(seed: UInt64(h(5) * 2147483648), x: 0.15 + 0.7 * h(1) + cos(ang) * drift * (age - 0.5), y: 0.2 + 0.6 * h(2) + sin(ang) * drift * (age - 0.5),
                           size: 0.12 + 0.33 * pow(h(6), 1.5), kind: kinds[Int(h(7) * 6)], arms: 2 + Int(h(8) * 3), tilt: 0.3 + 0.65 * h(9), angle: h(10) * .pi,
                           wind: 3 + 2.5 * h(11), hue: Int(h(12) * 3), spin: (h(13) < 0.5 ? 1 : -1) * 2 * .pi * t / ((20 + 30 * h(14)) * 86400), fade: fade))
        }
        return out.sorted { $0.size < $1.size }
    }

    static func drawGalaxy(_ g: CGContext, _ gal: Gal, _ w: CGFloat, _ h: CGFloat, _ c: [UIColor], _ scale: CGFloat) {
        var r = RNG(s: gal.seed); let R = min(w, h) * gal.size / 2, cx = gal.x * w, cy = gal.y * h
        let tilt = gal.kind == 3 ? 0.12 : gal.tilt, ca = cos(gal.angle), sa = sin(gal.angle)
        let core = UIColor(red: 1, green: 0.93, blue: 0.84, alpha: 1), arm = mix(c[gal.hue], .white, 0.25)
        let blue = mix(c[(gal.hue + 1) % 3], UIColor(red: 0.75, green: 0.84, blue: 1, alpha: 1), 0.4), px = max(1, scale)
        for _ in 0..<(Int(R * R * 0.5) + 1500) {
            var rr: Double, th: Double, col: UIColor
            if gal.kind == 2 { rr = abs(r.gauss() * 0.38); th = r.next() * 2 * .pi; col = mix(core, arm, min(1, rr)) }
            else if r.next() < 0.22 { rr = abs(r.gauss() * 0.1); th = r.next() * 2 * .pi + gal.spin; col = core }
            else {
                rr = pow(r.next(), 0.9); let a = Double(Int(r.next() * Double(gal.arms)))
                th = (gal.kind != 1 ? log(rr + 0.05) * gal.wind * 0.45 : rr * gal.wind) + a * 2 * .pi / Double(gal.arms) + r.gauss() * (0.22 + 0.15 * rr)
                if gal.kind == 1 && rr < 0.3 { th = a * .pi + r.gauss() * (0.3 - rr * 0.6); rr *= 0.9 + 0.2 * r.next() }
                th += gal.spin; col = r.next() < 0.35 ? blue : mix(core, arm, min(1, rr * 1.6))
            }
            let x = cos(th) * rr * R, y = sin(th) * rr * R * tilt
            g.setFillColor(col.withAlphaComponent(gal.fade * (0.18 + 0.55 * exp(-rr * 3)) * (0.5 + r.next())).cgColor)
            g.fill(CGRect(x: cx + x * ca - y * sa, y: cy + x * sa + y * ca, width: px, height: px))
        }
        let cr = R * (gal.kind == 2 ? 0.25 : 0.14)
        let grad = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [core.withAlphaComponent(gal.fade).cgColor, UIColor.clear.cgColor] as CFArray, locations: nil)!
        g.drawRadialGradient(grad, startCenter: CGPoint(x: cx, y: cy), startRadius: 0, endCenter: CGPoint(x: cx, y: cy), endRadius: cr, options: [])
    }

    static func render(time t: Double, size: CGSize, palette: String, light: Bool, seed: UInt64 = 7) -> UIImage {
        let c = (palettes[palette] ?? palettes["natural"]!).map(hex)
        let w = size.width, h = size.height, diag = hypot(w, h), scale = diag / 2203
        let fmt = UIGraphicsImageRendererFormat(); fmt.scale = 1; fmt.opaque = true
        return UIGraphicsImageRenderer(size: size, format: fmt).image { ctx in
            let g = ctx.cgContext, cs = CGColorSpaceCreateDeviceRGB()
            // sky
            let sky = CGGradient(colorsSpace: cs, colors: [UIColor(red: 3/255, green: 4/255, blue: 12/255, alpha: 1).cgColor,
                                                           mix(UIColor(red: 10/255, green: 8/255, blue: 28/255, alpha: 1), c[2], 0.25).cgColor] as CFArray, locations: nil)!
            g.drawLinearGradient(sky, start: .zero, end: CGPoint(x: 0, y: h), options: [])
            // cached public-domain NASA backdrop
            if let img = Backdrop.current(t) {
                let s = max(w / img.size.width, h / img.size.height)
                let dw = img.size.width * s, dh = img.size.height * s
                img.draw(in: CGRect(x: (w - dw) / 2, y: (h - dh) / 2, width: dw, height: dh), blendMode: .luminosity, alpha: 0.3)
            }
            g.setBlendMode(.plusLighter)
            // nebulae
            var r = RNG(s: seed)
            for i in 0..<18 {
                let p1 = (4 + r.next() * 15) * 86400, p2 = (5 + r.next() * 18) * 86400 * 2.0.squareRoot()
                let cx = w * (0.5 + 0.42 * sin(2 * .pi * t / p1 + Double(i)))
                let cy = h * (0.5 + 0.42 * sin(2 * .pi * t / p2 + Double(i) * 1.7))
                let rad = (0.08 + r.next() * 0.22) * max(w, h)
                let col = mix(c[i % 3], .black, 0.6 + r.next() * 0.25)
                let grad = CGGradient(colorsSpace: cs, colors: [col.cgColor, UIColor.black.cgColor] as CFArray, locations: nil)!
                g.drawRadialGradient(grad, startCenter: CGPoint(x: cx, y: cy), startRadius: 0, endCenter: CGPoint(x: cx, y: cy), endRadius: rad, options: [])
            }
            // galaxies: one born every 4 h, drifting for 12 h (same schedule as desktop)
            for gal in galaxies(t, seed) { drawGalaxy(g, gal, w, h, c, scale) }
            // stars rotating around the celestial pole
            let ang = 2 * .pi * t.truncatingRemainder(dividingBy: 86164.0905) / 86164.0905 * 0.25
            let px = w * 1.15, py = -h * 0.35, span = diag * 2.4
            var sr = RNG(s: seed &* 101)
            for _ in 0..<Int(16000 * scale * scale + 4000) {
                let u = sr.next(), v = sr.next(), vx = sr.gauss(), vy = sr.gauss()
                let mag = pow(sr.next(), 9), f = 0.3 + sr.next(), ph = sr.next() * 6.28
                let pick = Int(sr.next() * 3), tinted = sr.next() < 0.6
                let x0 = (u * span + vx * t * 1e-6 * span).truncatingRemainder(dividingBy: span) - span / 2
                let y0 = (v * span + vy * t * 1e-6 * span).truncatingRemainder(dividingBy: span) - span / 2
                let x = px + x0 * cos(ang) - y0 * sin(ang), y = py + x0 * sin(ang) + y0 * cos(ang)
                guard x > -4, y > -4, x < w + 4, y < h + 4 else { continue }
                let col = mix(.white, tinted ? c[pick] : .white, 0.55).withAlphaComponent((0.25 + 0.75 * mag) * (0.75 + 0.25 * sin(t * f + ph)))
                let rad = (0.6 + 1.9 * mag) * scale
                g.setFillColor(col.cgColor); g.fillEllipse(in: CGRect(x: x - rad, y: y - rad, width: 2 * rad, height: 2 * rad))
                if mag > 0.55 {
                    g.setShadow(offset: .zero, blur: 8 * scale, color: col.cgColor)
                    g.setStrokeColor(col.withAlphaComponent(0.6).cgColor); g.setLineWidth(max(1, rad * 0.5))
                    g.strokeLineSegments(between: [CGPoint(x: x - rad * 9, y: y), CGPoint(x: x + rad * 9, y: y), CGPoint(x: x, y: y - rad * 9), CGPoint(x: x, y: y + rad * 9)])
                    g.setShadow(offset: .zero, blur: 0, color: nil)
                }
            }
            if light { // pastel daylight veil
                g.setBlendMode(.screen)
                let veil = CGGradient(colorsSpace: cs, colors: [mix(UIColor(white: 0.7, alpha: 1), c[1], 0.45).cgColor, mix(UIColor(white: 0.76, alpha: 1), c[0], 0.35).cgColor] as CFArray, locations: nil)!
                g.drawLinearGradient(veil, start: .zero, end: CGPoint(x: 0, y: h), options: [])
            }
        }
    }
}

/// Public-domain NASA APOD cache (entries without a `copyright` field only).
enum Backdrop {
    static var dir: URL { let d = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("apod")
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true); return d }

    static func current(_ t: Double) -> UIImage? {
        let files = ((try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? []).filter { $0.pathExtension == "jpg" }.sorted { $0.path < $1.path }
        guard !files.isEmpty else { return nil }
        return UIImage(contentsOfFile: files[Int(t / 21600) % files.count].path)
    }

    static func refresh(apiKey: String = "DEMO_KEY") async {
        guard let url = URL(string: "https://api.nasa.gov/planetary/apod?api_key=\(apiKey)&count=10"),
              let (data, _) = try? await URLSession.shared.data(from: url),
              let items = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return } // offline → keep cache
        for it in items where it["copyright"] == nil && (it["media_type"] as? String) == "image" {
            guard let date = it["date"] as? String, let s = (it["hdurl"] ?? it["url"]) as? String, let u = URL(string: s) else { continue }
            let dest = dir.appendingPathComponent(date + ".jpg")
            if FileManager.default.fileExists(atPath: dest.path) { continue }
            if let (d, _) = try? await URLSession.shared.data(from: u) { try? d.write(to: dest) }
        }
        let all = ((try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? []).sorted { $0.path < $1.path }
        all.dropLast(12).forEach { try? FileManager.default.removeItem(at: $0) }
    }
}
