plugins { id("com.android.application") }
android {
    namespace = "com.stellara.wallpaper"
    compileSdk = 36
    defaultConfig { applicationId = "com.stellara.wallpaper"; minSdk = 24; targetSdk = 36; versionCode = 1; versionName = "1.0" }
    buildTypes { release { isMinifyEnabled = true; proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt")) } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}

// Bundle the shared real-galaxy photos (repo /photos) into the APK as assets/photos.
abstract class CopyPhotos : DefaultTask() {
    @get:InputDirectory abstract val source: DirectoryProperty
    @get:OutputDirectory abstract val outputDir: DirectoryProperty
    @TaskAction fun copy() {
        val out = outputDir.get().asFile.resolve("photos")
        out.deleteRecursively(); source.get().asFile.copyRecursively(out, overwrite = true)
    }
}
val copyPhotos = tasks.register<CopyPhotos>("copyPhotos") {
    source.set(rootProject.layout.projectDirectory.dir("../photos"))
}
androidComponents {
    onVariants { variant -> variant.sources.assets?.addGeneratedSourceDirectory(copyPhotos, CopyPhotos::outputDir) }
}
