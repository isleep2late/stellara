package com.stellara.wallpaper

import android.app.job.*
import android.content.ComponentName
import android.content.Context
import java.io.File
import java.net.URL
import kotlin.concurrent.thread

/** Fetches new NASA galaxy photos every ~12 h, only on unmetered network + idle/charging. */
class RefreshJob : JobService() {
    override fun onStartJob(p: JobParameters): Boolean {
        thread {
            try {
                // new galaxy photos from the NASA Image Library (images.nasa.gov); offline → keep what we have
                val dir = File(filesDir, "photos").apply { mkdirs() }
                val q = java.net.URLEncoder.encode(listOf("spiral galaxy hubble", "galaxy hubble heritage", "barred spiral galaxy", "interacting galaxies hubble").random(), "UTF-8")
                val items = org.json.JSONObject(URL("https://images-api.nasa.gov/search?q=$q&media_type=image&page=${(1..4).random()}").readText())
                    .getJSONObject("collection").getJSONArray("items")
                var added = 0
                for (i in (0 until items.length()).shuffled()) {
                    if (added >= 3) break
                    val m = items.getJSONObject(i).getJSONArray("data").getJSONObject(0); val id = m.getString("nasa_id")
                    val f = File(dir, "$id.jpg"); if (f.exists() || !m.optString("title").contains("alax")) continue
                    val hrefs = org.json.JSONObject(URL("https://images-api.nasa.gov/asset/" + java.net.URLEncoder.encode(id, "UTF-8")).readText())
                        .getJSONObject("collection").getJSONArray("items").let { a -> (0 until a.length()).map { a.getJSONObject(it).getString("href") } }
                    val url = hrefs.firstOrNull { it.endsWith("~large.jpg") } ?: continue
                    f.writeBytes(URL(url.replace("http://", "https://")).readBytes()); added++
                }
                dir.listFiles()!!.sortedBy { it.lastModified() }.dropLast(24).forEach { it.delete() }
            } catch (_: Exception) { }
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
