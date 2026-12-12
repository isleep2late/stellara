package com.stellara.wallpaper

import android.content.Context
import android.content.SharedPreferences
import android.graphics.Bitmap
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.service.wallpaper.WallpaperService
import android.view.SurfaceHolder

/**
 * Energy strategy:
 *  - Draws NOTHING while invisible (screen off, app in front).
 *  - Static layers cached in one RGB_565 bitmap, rebuilt every 15 min.
 *  - Stars redrawn every 4 s (twinkle/drift is slow anyway); every 60 s in battery saver.
 *  - No animation thread, no GL context kept alive, no wakelocks.
 */
class GalaxyWallpaperService : WallpaperService() {
    override fun onCreateEngine(): Engine = GEngine()

    inner class GEngine : Engine(), SharedPreferences.OnSharedPreferenceChangeListener {
        private val handler = Handler(Looper.getMainLooper())
        private val galaxy = GalaxyEngine(this@GalaxyWallpaperService)
        private val photos = PhotoLayer(this@GalaxyWallpaperService)
        private val prefs = getSharedPreferences("stellara", Context.MODE_PRIVATE)
        private var cache: Bitmap? = null; private var cacheT = 0.0
        private var w = 0; private var h = 0; private var visible = false
        private val tick = Runnable { draw() }

        override fun onCreate(holder: SurfaceHolder) { prefs.registerOnSharedPreferenceChangeListener(this); RefreshJob.schedule(applicationContext) }
        override fun onDestroy() { prefs.unregisterOnSharedPreferenceChangeListener(this); handler.removeCallbacks(tick); cache?.recycle() }
        override fun onSharedPreferenceChanged(p: SharedPreferences?, k: String?) { cacheT = 0.0; if (visible) draw() }
        override fun onSurfaceChanged(holder: SurfaceHolder, f: Int, width: Int, height: Int) { w = width; h = height; cacheT = 0.0; draw() }
        override fun onVisibilityChanged(v: Boolean) { visible = v; if (v) draw() else handler.removeCallbacks(tick) }

        private fun isLight(): Boolean = when (prefs.getString("mode", "dark")) {
            "light" -> true
            "system" -> (resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_NO
            else -> false
        }

        private fun draw() {
            handler.removeCallbacks(tick)
            if (!visible || w == 0) return
            val t = System.currentTimeMillis() / 1000.0
            val palette = prefs.getString("palette", "natural")!!
            if (cache == null || t - cacheT > 900 || cache!!.width != w) {
                cache?.recycle(); cache = galaxy.renderStatic(t, w, h, palette, isLight()); cacheT = t
            }
            val holder = surfaceHolder
            // GPU canvas where available: rotating the photo is then a cheap matrix transform
            val cv = try { if (android.os.Build.VERSION.SDK_INT >= 26) holder.lockHardwareCanvas() else holder.lockCanvas() } catch (e: Exception) { null } ?: return
            try {
                cv.drawBitmap(cache!!, 0f, 0f, null); galaxy.drawStars(cv, t, w, h, palette)
                photos.draw(cv, t, w, h, palette, galaxy.tint(palette))
            } finally { holder.unlockCanvasAndPost(cv) }
            val saver = (getSystemService(POWER_SERVICE) as PowerManager).isPowerSaveMode
            val charging = (getSystemService(BATTERY_SERVICE) as android.os.BatteryManager).isCharging
            // charging: 1 fps (smooth visible spin) · on battery: every 4 s · battery saver: every 60 s
            handler.postDelayed(tick, if (saver) 60_000 else if (charging) 1_000 else 4_000)
        }
    }
}
