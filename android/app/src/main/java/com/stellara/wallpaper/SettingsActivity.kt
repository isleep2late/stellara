package com.stellara.wallpaper

import android.app.Activity
import android.app.WallpaperManager
import android.content.ComponentName
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.widget.*
import org.json.JSONObject

class SettingsActivity : Activity() {
    override fun onCreate(s: Bundle?) {
        super.onCreate(s)
        val prefs = getSharedPreferences("stellara", MODE_PRIVATE)
        val palettes = JSONObject(assets.open("palettes.json").bufferedReader().readText())
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(48, 96, 48, 48); setBackgroundColor(Color.rgb(8, 6, 20)) }
        fun label(t: String) = TextView(this).apply { text = t; setTextColor(Color.WHITE); textSize = 20f; setPadding(0, 32, 0, 16) }

        root.addView(label("Mode"))
        val modes = RadioGroup(this).apply { orientation = RadioGroup.HORIZONTAL }
        listOf("dark", "light", "system").forEachIndexed { i, m ->
            modes.addView(RadioButton(this).apply { id = i + 1; text = m; setTextColor(Color.WHITE); isChecked = prefs.getString("mode", "dark") == m
                setOnClickListener { prefs.edit().putString("mode", m).apply() } })
        }
        root.addView(modes)

        root.addView(label("Colour"))
        val grid = GridLayout(this).apply { columnCount = 5 }
        palettes.keys().asSequence().sorted().forEach { name ->
            val arr = palettes.getJSONArray(name)
            grid.addView(TextView(this).apply {
                text = name; textSize = 11f; gravity = Gravity.CENTER; setTextColor(Color.WHITE)
                background = GradientDrawable(GradientDrawable.Orientation.TL_BR, IntArray(3) { Color.parseColor(arr.getString(it)) }).apply { cornerRadius = 24f }
                layoutParams = GridLayout.LayoutParams().apply { width = 180; height = 140; setMargins(8, 8, 8, 8) }
                setOnClickListener { prefs.edit().putString("palette", name).apply(); Toast.makeText(context, name, Toast.LENGTH_SHORT).show() }
            })
        }
        root.addView(grid)

        root.addView(Button(this).apply { text = "Set as wallpaper"; setOnClickListener {
            startActivity(Intent(WallpaperManager.ACTION_CHANGE_LIVE_WALLPAPER).putExtra(WallpaperManager.EXTRA_LIVE_WALLPAPER_COMPONENT,
                ComponentName(this@SettingsActivity, GalaxyWallpaperService::class.java))) } })
        root.addView(TextView(this).apply { setTextColor(Color.GRAY); textSize = 12f; setPadding(0, 32, 0, 0)
            text = "Galaxy photos: NASA Image and Video Library (Hubble Heritage / STScI, NASA, ESA, JPL-Caltech). Works offline; adds new photos on Wi-Fi." })
        setContentView(ScrollView(this).apply { addView(root) })
    }
}
