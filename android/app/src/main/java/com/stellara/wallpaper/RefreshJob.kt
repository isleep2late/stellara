package com.stellara.wallpaper

import android.app.job.*
import android.content.ComponentName
import android.content.Context
import org.json.JSONArray
import java.io.File
import java.net.URL
import kotlin.concurrent.thread

/** Fetches public-domain NASA APOD imagery every ~12 h, only on unmetered network + idle/charging. */
class RefreshJob : JobService() {
    override fun onStartJob(p: JobParameters): Boolean {
        thread {
            try {
                val dir = File(filesDir, "apod").apply { mkdirs() }
                val key = getSharedPreferences("stellara", MODE_PRIVATE).getString("nasa_key", "DEMO_KEY")
                val arr = JSONArray(URL("https://api.nasa.gov/planetary/apod?api_key=$key&count=10").readText())
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    if (o.optString("media_type") != "image" || o.has("copyright")) continue // public domain only
                    val f = File(dir, o.getString("date") + ".jpg")
                    if (!f.exists()) f.writeBytes(URL(o.optString("hdurl", o.getString("url"))).readBytes())
                }
                dir.listFiles()!!.sortedBy { it.name }.dropLast(12).forEach { it.delete() }
            } catch (_: Exception) { /* offline – keep cache */ }
            jobFinished(p, false)
        }
        return true
    }
    override fun onStopJob(p: JobParameters) = true

    companion object {
        fun schedule(ctx: Context) {
            val js = ctx.getSystemService(JobScheduler::class.java)
            if (js.getPendingJob(42) != null) return
            js.schedule(JobInfo.Builder(42, ComponentName(ctx, RefreshJob::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED)
                .setRequiresBatteryNotLow(true)
                .setPeriodic(12 * 3600 * 1000L).setPersisted(false).build())
        }
    }
}
