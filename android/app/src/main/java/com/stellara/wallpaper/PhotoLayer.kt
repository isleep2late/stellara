package com.stellara.wallpaper

import android.content.Context
import android.graphics.*
import java.io.File
import kotlin.math.*

/**
 * Real galaxy photos (bundled NASA images + ones downloaded when online), slowly spinning,
 * zooming and drifting. Same schedule as desktop/stellara.py: 90-min slots, 8-min cross-fade.
 * The prepared (masked, palette-graded) bitmap is built once per slot; each frame is only a
 * matrix transform, which the GPU canvas does almost for free.
 */
class PhotoLayer(private val ctx: Context) {
    companion object {
        const val SLOT = 90 * 60.0; const val XFADE = 8 * 60.0; const val SPIN = 40 * 60.0
    }

    private data class Prepared(val slot: Long, val bmp: Bitmap, val palette: String)
    private val prepared = HashMap<Long, Prepared>()
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)

    private fun pool(): List<() -> Bitmap?> {
        val bundled = ctx.assets.list("photos").orEmpty().filter { it.endsWith(".jpg") }.sorted()
            .map { n -> { ctx.assets.open("photos/$n").use { decode(it.readBytes()) } } }
        val cached = File(ctx.filesDir, "photos").listFiles { f -> f.extension == "jpg" }.orEmpty().sortedBy { it.name }
            .map { f -> { decode(f.readBytes()) } }
        return bundled + cached
    }

    private fun decode(b: ByteArray): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }; BitmapFactory.decodeByteArray(b, 0, b.size, o)
        val s = max(1, max(o.outWidth, o.outHeight) / 1600)
        return BitmapFactory.decodeByteArray(b, 0, b.size, BitmapFactory.Options().apply { inSampleSize = s })
    }

    private fun h(slot: Long, seed: Int, k: Int) = Hash.h01(slot, seed.toLong(), (900 + k).toLong())

    private fun prepare(slot: Long, seed: Int, palette: String, tint: Int, size: Int): Prepared? {
        prepared[slot]?.let { if (it.palette == palette && it.bmp.width == size) return it }
        val p = pool(); if (p.isEmpty()) return null
        val order = p.indices.sortedBy { Hash.h01(slot / p.size, seed.toLong(), it.toLong()) }
        val src = p[order[(slot % p.size).toInt()]]() ?: return null
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888); val c = Canvas(out)
        val s = size.toFloat() / max(src.width, src.height)
        val pt = Paint(Paint.FILTER_BITMAP_FLAG)
        // levels: true-black sky + palette lean (luminance → tint, 45 %)
        val cm = ColorMatrix(floatArrayOf(1.1f, 0f, 0f, 0f, -18f, 0f, 1.1f, 0f, 0f, -18f, 0f, 0f, 1.1f, 0f, -18f, 0f, 0f, 0f, 1f, 0f))
        if (palette != "natural") {
            val k = .45f; val r = Color.red(tint) / 255f; val g = Color.green(tint) / 255f; val b = Color.blue(tint) / 255f
            val l = floatArrayOf(.3f, .59f, .11f)
            cm.postConcat(ColorMatrix(floatArrayOf(
                1 - k + k * r * l[0], k * r * l[1], k * r * l[2], 0f, 0f,
                k * g * l[0], 1 - k + k * g * l[1], k * g * l[2], 0f, 0f,
                k * b * l[0], k * b * l[1], 1 - k + k * b * l[2], 0f, 0f, 0f, 0f, 0f, 1f, 0f)))
        }
        pt.colorFilter = ColorMatrixColorFilter(cm)
        c.drawBitmap(src, null, RectF((size - src.width * s) / 2, (size - src.height * s) / 2, (size + src.width * s) / 2, (size + src.height * s) / 2), pt)
        src.recycle()
        // soft round edge – hides the rotating corners
        val mask = Paint().apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN)
            shader = RadialGradient(size / 2f, size / 2f, size * .47f, intArrayOf(Color.BLACK, Color.BLACK, Color.TRANSPARENT), floatArrayOf(0f, .7f, 1f), Shader.TileMode.CLAMP) }
        c.drawRect(0f, 0f, size.toFloat(), size.toFloat(), mask)
        prepared.keys.filter { it < slot - 1 }.forEach { prepared.remove(it)?.bmp?.recycle() }
        return Prepared(slot, out, palette).also { prepared[slot] = it }
    }

    /** Draws the photo(s) for time t. Returns false if no photos are available. */
    fun draw(cv: Canvas, t: Double, w: Int, h: Int, palette: String, tint: Int, seed: Int = 7): Boolean {
        val slot = floor(t / SLOT).toLong(); val into = t - slot * SLOT
        val m = min(w, h); val size = min(m, 1600)
        if (!one(cv, t, slot, into, w, h, m, size, palette, tint, seed, 255)) return false
        if (into > SLOT - XFADE) one(cv, t, slot + 1, into - SLOT, w, h, m, size, palette, tint, seed, (255 * (into - (SLOT - XFADE)) / XFADE).toInt())
        return true
    }

    private fun one(cv: Canvas, t: Double, slot: Long, into: Double, w: Int, h: Int, m: Int, size: Int, palette: String, tint: Int, seed: Int, alpha: Int): Boolean {
        val p = prepare(slot, seed, palette, tint, size) ?: return false
        val prog = max(0.0, into) / SLOT
        val target = m * (.85 + .15 * h(slot, seed, 0)) * (1 + .15 * prog)
        val spin = (if (h(slot, seed, 1) < .5) 1 else -1) * 360.0 * (t % SPIN) / SPIN
        val cx = w * (.38 + .24 * h(slot, seed, 2)) + (h(slot, seed, 3) - .5) * m * .15 * prog
        val cy = h * (.4 + .2 * h(slot, seed, 4)) + (h(slot, seed, 5) - .5) * m * .15 * prog
        val mx = Matrix().apply {
            postTranslate(-size / 2f, -size / 2f); postScale((target / size).toFloat(), (target / size).toFloat())
            postRotate(spin.toFloat()); postTranslate(cx.toFloat(), cy.toFloat())
        }
        // deepen the sky behind the galaxy, then lay the photo on top
        paint.shader = RadialGradient(cx.toFloat(), cy.toFloat(), (target * .55).toFloat(), Color.argb(alpha * 3 / 4, 0, 0, 0), Color.TRANSPARENT, Shader.TileMode.CLAMP)
        cv.drawCircle(cx.toFloat(), cy.toFloat(), (target * .55).toFloat(), paint); paint.shader = null
        paint.alpha = alpha; paint.xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
        cv.drawBitmap(p.bmp, mx, paint); paint.xfermode = null; paint.alpha = 255
        return true
    }
}

object Hash { // FNV-1a, identical to stellara.py hash01
    fun h01(vararg xs: Long): Double {
        var h = 2166136261L
        for (x in xs) for (k in 0 until 4) h = ((h xor ((x shr (8 * k)) and 0xFF)) * 16777619L) and 0xFFFFFFFFL
        return h / 4294967296.0
    }
}
