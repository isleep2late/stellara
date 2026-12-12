package com.stellara.wallpaper

import android.content.Context
import android.graphics.*
import org.json.JSONObject
import java.io.File
import kotlin.math.*
import kotlin.random.Random

/** Kotlin port of desktop/stellara.py (see docs/ENGINE.md). Pure function of time. */
class GalaxyEngine(private val ctx: Context) {
    private val palettes: JSONObject = JSONObject(ctx.assets.open("palettes.json").bufferedReader().readText())
    val paletteNames: List<String> get() = palettes.keys().asSequence().toList().sorted()

    private fun cols(name: String): IntArray {
        val a = palettes.optJSONArray(name) ?: palettes.getJSONArray("natural")
        return IntArray(3) { Color.parseColor(a.getString(it)) }
    }

    private fun mix(a: Int, b: Int, f: Float) = Color.rgb(
        (Color.red(a) + (Color.red(b) - Color.red(a)) * f).toInt(),
        (Color.green(a) + (Color.green(b) - Color.green(a)) * f).toInt(),
        (Color.blue(a) + (Color.blue(b) - Color.blue(a)) * f).toInt())

    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val glow = Paint(Paint.ANTI_ALIAS_FLAG).apply { maskFilter = BlurMaskFilter(6f, BlurMaskFilter.Blur.NORMAL) }

    /** Slow layers (sky, backdrop, nebulae, galaxy). Rebuilt every ~15 min – they barely move. */
    fun renderStatic(t: Double, w: Int, h: Int, palette: String, light: Boolean, seed: Int = 7): Bitmap {
        val c = cols(palette)
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.RGB_565) // half the memory of ARGB_8888
        val cv = Canvas(bmp)
        paint.shader = LinearGradient(0f, 0f, 0f, h.toFloat(), Color.rgb(3, 4, 12), mix(Color.rgb(10, 8, 28), c[2], .25f), Shader.TileMode.CLAMP)
        cv.drawRect(0f, 0f, w.toFloat(), h.toFloat(), paint); paint.shader = null

        // cached NASA public-domain image, chosen by 6h slot
        val imgs = File(ctx.filesDir, "apod").listFiles { f -> f.extension == "jpg" }?.sortedBy { it.name }.orEmpty()
        if (imgs.isNotEmpty()) {
            val opts = BitmapFactory.Options().apply { inSampleSize = 2 }
            BitmapFactory.decodeFile(imgs[((t / 21600).toLong() % imgs.size).toInt()].path, opts)?.let { b ->
                val s = max(w / b.width.toFloat(), h / b.height.toFloat())
                val dw = b.width * s; val dh = b.height * s
                paint.alpha = 80
                paint.colorFilter = ColorMatrixColorFilter(ColorMatrix().apply { setSaturation(.35f) })
                cv.drawBitmap(b, null, RectF((w - dw) / 2, (h - dh) / 2, (w + dw) / 2, (h + dh) / 2), paint)
                paint.alpha = 255; paint.colorFilter = null; b.recycle()
            }
        }

        // nebulae (radial gradients, additive)
        val rng = Random(seed)
        paint.xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
        repeat(18) { i ->
            val p1 = rng.nextDouble(4.0, 19.0) * 86400; val p2 = rng.nextDouble(5.0, 23.0) * 86400 * sqrt(2.0)
            val cx = (w * (.5 + .42 * sin(2 * PI * t / p1 + i))).toFloat()
            val cy = (h * (.5 + .42 * sin(2 * PI * t / p2 + i * 1.7))).toFloat()
            val r = (rng.nextDouble(.08, .3) * max(w, h)).toFloat()
            val col = mix(c[i % 3], Color.BLACK, rng.nextDouble(.6, .85).toFloat())
            paint.shader = RadialGradient(cx, cy, r, col, Color.BLACK, Shader.TileMode.CLAMP)
            cv.drawCircle(cx, cy, r, paint)
        }
        paint.shader = null

        // galaxies: one born every 4 h, drifting for 12 h (same schedule as desktop)
        paint.xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
        val scale = hypot(w.toDouble(), h.toDouble()).toFloat() / 2203f
        for (g in galaxies(t, seed)) drawGalaxy(cv, g, w, h, c, scale)
        paint.xfermode = null

        if (light) { // pastel daylight veil (screen blend), same as desktop
            paint.xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
            paint.shader = LinearGradient(0f, 0f, 0f, h.toFloat(), mix(Color.rgb(176, 176, 191), c[1], .45f), mix(Color.rgb(195, 187, 193), c[0], .35f), Shader.TileMode.CLAMP)
            cv.drawRect(0f, 0f, w.toFloat(), h.toFloat(), paint); paint.shader = null; paint.xfermode = null
        }
        return bmp
    }

    data class Gal(val seed: Long, val x: Double, val y: Double, val size: Double, val kind: Int, val arms: Int, val tilt: Double,
                   val angle: Double, val wind: Double, val hue: Int, val spin: Double, val fade: Double)

    private val kinds = intArrayOf(0, 0, 1, 2, 3, 0) // 0 spiral, 1 barred, 2 elliptical, 3 edge-on

    fun galaxies(t: Double, seed: Int): List<Gal> {
        val ep = 4 * 3600.0; val e0 = floor(t / ep).toLong(); val out = ArrayList<Gal>()
        for (e in e0 - 2..e0) {
            fun h(k: Long) = hash01(e, seed.toLong(), k)
            if (h(0) < .25) continue
            val age = (t - e * ep) / (ep * 3); val fade = minOf(1.0, age * 6, (1 - age) * 6)
            val ang = h(3) * 2 * PI; val drift = .06 + .1 * h(4)
            out += Gal((h(5) * 2147483648.0).toLong(), .15 + .7 * h(1) + cos(ang) * drift * (age - .5), .2 + .6 * h(2) + sin(ang) * drift * (age - .5),
                .12 + .33 * h(6).pow(1.5), kinds[(h(7) * 6).toInt()], 2 + (h(8) * 3).toInt(), .3 + .65 * h(9), h(10) * PI, 3 + 2.5 * h(11),
                (h(12) * 3).toInt(), (if (h(13) < .5) 1 else -1) * 2 * PI * t / ((20 + 30 * h(14)) * 86400), fade)
        }
        return out.sortedBy { it.size }
    }

    private fun drawGalaxy(cv: Canvas, g: Gal, w: Int, h: Int, c: IntArray, scale: Float) {
        val r = Random(g.seed); val R = min(w, h) * g.size / 2; val cx = g.x * w; val cy = g.y * h
        val tilt = if (g.kind == 3) .12 else g.tilt; val ca = cos(g.angle); val sa = sin(g.angle)
        val core = Color.rgb(255, 238, 215); val arm = mix(c[g.hue], Color.WHITE, .25f); val blue = mix(c[(g.hue + 1) % 3], Color.rgb(190, 215, 255), .4f)
        val n = (R * R * .5).toInt() + 1500; val px = max(1f, scale)
        for (k in 0 until n) {
            var rr: Double; var th: Double; val col: Int
            if (g.kind == 2) { rr = abs(gauss(r) * .38); th = r.nextDouble() * 2 * PI; col = mix(core, arm, min(1f, rr.toFloat())) }
            else if (r.nextDouble() < .22) { rr = abs(gauss(r) * .1); th = r.nextDouble() * 2 * PI + g.spin; col = core }
            else {
                rr = r.nextDouble().pow(.9); val a = r.nextInt(g.arms)
                th = (if (g.kind != 1) ln(rr + .05) * g.wind * .45 else rr * g.wind) + a * 2 * PI / g.arms + gauss(r) * (.22 + .15 * rr)
                if (g.kind == 1 && rr < .3) { th = a * PI + gauss(r) * (.3 - rr * .6); rr *= .9 + .2 * r.nextDouble() }
                th += g.spin; col = if (r.nextDouble() < .35) blue else mix(core, arm, min(1f, rr.toFloat() * 1.6f))
            }
            val x = cos(th) * rr * R; val y = sin(th) * rr * R * tilt
            paint.color = col; paint.alpha = (255 * g.fade * (.18 + .55 * exp(-rr * 3)) * (.5 + r.nextDouble())).toInt().coerceIn(0, 255)
            val X = (cx + x * ca - y * sa).toFloat(); val Y = (cy + x * sa + y * ca).toFloat()
            cv.drawRect(X, Y, X + px, Y + px, paint)
        }
        val cr = (R * (if (g.kind == 2) .25 else .14)).toFloat()
        paint.alpha = 255; paint.shader = RadialGradient(cx.toFloat(), cy.toFloat(), cr, mix(Color.BLACK, core, g.fade.toFloat()), Color.BLACK, Shader.TileMode.CLAMP)
        cv.drawCircle(cx.toFloat(), cy.toFloat(), cr, paint); paint.shader = null
    }

    /** Fast layer: stars + meteors, drawn on top of the cached static bitmap. */
    fun drawStars(cv: Canvas, t: Double, w: Int, h: Int, palette: String, seed: Int = 7) {
        val c = cols(palette)
        val diag = hypot(w.toDouble(), h.toDouble()); val scale = (diag / 2203).toFloat()
        val ang = 2 * PI * (t % 86164.0905) / 86164.0905 * .25
        val ca = cos(ang); val sa = sin(ang); val px = w * 1.15; val py = -h * .35
        val span = diag * 2.4; val n = (16000 * scale * scale + 4000).toInt()
        val r = Random(seed * 101)
        for (i in 0 until n) {
            val u = r.nextDouble(); val v = r.nextDouble(); val vx = gauss(r); val vy = gauss(r)
            val mag = r.nextDouble().pow(9); val f = .3 + r.nextDouble(); val ph = r.nextDouble() * 6.28
            val pick = r.nextInt(3); val tinted = r.nextDouble() < .6
            val x0 = ((u * span + vx * t * 1e-6 * span) % span) - span / 2
            val y0 = ((v * span + vy * t * 1e-6 * span) % span) - span / 2
            val x = (px + x0 * ca - y0 * sa).toFloat(); val y = (py + x0 * sa + y0 * ca).toFloat()
            if (x < -4 || y < -4 || x > w + 4 || y > h + 4) continue
            val tw = .75 + .25 * sin(t * f + ph)
            paint.color = mix(Color.WHITE, if (tinted) c[pick] else Color.WHITE, .55f)
            paint.alpha = (255 * (.25 + .75 * mag) * tw).toInt().coerceIn(0, 255)
            val rad = ((.6 + 1.9 * mag) * scale).toFloat()
            cv.drawCircle(x, y, rad, paint)
            if (mag > .55) { glow.color = paint.color; glow.alpha = 140; cv.drawCircle(x, y, rad * 3, glow)
                cv.drawLine(x - rad * 9, y, x + rad * 9, y, glow); cv.drawLine(x, y - rad * 9, x, y + rad * 9, glow) }
        }
        val win = (t / 600).toLong()
        if (hash01(win, seed.toLong()) < .08) {
            val x = (hash01(win, 1) * w).toFloat(); val y = (hash01(win, 2) * h * .6).toFloat()
            val a = .5 + hash01(win, 3); val L = (diag * .18).toFloat()
            paint.shader = LinearGradient(x, y, x + cos(a).toFloat() * L, y + sin(a).toFloat() * L, Color.WHITE, Color.TRANSPARENT, Shader.TileMode.CLAMP)
            paint.strokeWidth = 2 * scale; cv.drawLine(x, y, x + cos(a).toFloat() * L, y + sin(a).toFloat() * L, paint); paint.shader = null
        }
        paint.alpha = 255
    }

    private fun gauss(r: Random): Double { // Box–Muller
        val u = max(1e-12, r.nextDouble()); return sqrt(-2 * ln(u)) * cos(2 * PI * r.nextDouble())
    }

    private fun hash01(vararg xs: Long): Double { // FNV-1a, matches stellara.py
        var h = 2166136261L
        for (x in xs) for (k in 0 until 4) { h = ((h xor ((x shr (8 * k)) and 0xFF)) * 16777619L) and 0xFFFFFFFFL }
        return h / 4294967296.0
    }

}
