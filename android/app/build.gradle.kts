plugins { id("com.android.application") }
android {
    namespace = "com.stellara.wallpaper"
    compileSdk = 36
    defaultConfig { applicationId = "com.stellara.wallpaper"; minSdk = 24; targetSdk = 36; versionCode = 1; versionName = "1.0" }
    buildTypes { release { isMinifyEnabled = true; proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt")) } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}

// Bundle the shared real-galaxy photos (repo /photos) into assets/photos at build time.
val copyPhotos by tasks.registering(Copy::class) {
    from(rootProject.file("../photos")); into(layout.buildDirectory.dir("sharedAssets/photos"))
}
android.sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("sharedAssets"))
tasks.named("preBuild") { dependsOn(copyPhotos) }
