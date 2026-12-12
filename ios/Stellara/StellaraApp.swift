import SwiftUI
import AppIntents
import Photos

@main
struct StellaraApp: App {
    var body: some Scene { WindowGroup { ContentView() } }
}

enum Settings {
    static var palette: String { UserDefaults.standard.string(forKey: "palette") ?? "natural" }
    static var mode: String { UserDefaults.standard.string(forKey: "mode") ?? "dark" }
    static func isLight(_ date: Date = .now) -> Bool {
        switch mode { case "light": return true
        case "auto": let h = Calendar.current.component(.hour, from: date); return (8..<18).contains(h)
        default: return false }
    }
    @MainActor static var screenSize: CGSize { let s = UIScreen.main; return CGSize(width: s.nativeBounds.width, height: s.nativeBounds.height) }
}

struct ContentView: View {
    @AppStorage("palette") var palette = "natural"
    @AppStorage("mode") var mode = "dark"
    @State private var preview: UIImage?
    @State private var status = ""

    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                if let p = preview { Image(uiImage: p).resizable().scaledToFit().frame(maxHeight: 420).clipShape(RoundedRectangle(cornerRadius: 24)) }
                Picker("Mode", selection: $mode) { Text("Dark").tag("dark"); Text("Light").tag("light"); Text("Auto").tag("auto") }.pickerStyle(.segmented)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 5)) {
                    ForEach(GalaxyRenderer.palettes.keys.sorted(), id: \.self) { name in
                        let cols = GalaxyRenderer.palettes[name]!.map { Color(GalaxyRenderer.hex($0)) }
                        RoundedRectangle(cornerRadius: 14).fill(LinearGradient(colors: cols, startPoint: .topLeading, endPoint: .bottomTrailing))
                            .frame(height: 54).overlay(Text(name).font(.caption2).foregroundStyle(.white))
                            .overlay(RoundedRectangle(cornerRadius: 14).stroke(.white, lineWidth: palette == name ? 3 : 0))
                            .onTapGesture { palette = name }
                    }
                }
                Button("Save to Photos") { save() }.buttonStyle(.borderedProminent)
                Text(status).font(.footnote)
                GroupBox("Make it change automatically") {
                    Text("""
                    1. Open Shortcuts ▸ Automation ▸ + ▸ Time of Day (e.g. every hour or at sunrise/sunset), choose “Run Immediately”.
                    2. Add the action “Generate Galaxy Wallpaper” (from Stellara).
                    3. Add “Set Wallpaper” and pass the result. Turn off “Show Preview”.
                    The sky keeps moving forever — even offline — because each frame is computed from the current time.
                    """).font(.footnote).frame(maxWidth: .infinity, alignment: .leading)
                }
                Text("Galaxy photos: NASA Image and Video Library (images.nasa.gov). Credits in photos/credits.json.").font(.caption2).foregroundStyle(.secondary)
            }.padding()
        }
        .background(Color.black).preferredColorScheme(.dark)
        .task { await Photos.refresh(); redraw() }
        .onChange(of: palette) { redraw() }.onChange(of: mode) { redraw() }
    }

    func redraw() {
        let s = Settings.screenSize
        preview = GalaxyRenderer.render(time: Date().timeIntervalSince1970, size: CGSize(width: s.width / 3, height: s.height / 3), palette: palette, light: Settings.isLight())
    }

    func save() {
        let img = GalaxyRenderer.render(time: Date().timeIntervalSince1970, size: Settings.screenSize, palette: palette, light: Settings.isLight())
        PHPhotoLibrary.requestAuthorization(for: .addOnly) { st in
            guard st == .authorized || st == .limited else { status = "Photos access denied"; return }
            UIImageWriteToSavedPhotosAlbum(img, nil, nil, nil); status = "Saved ✨ — set it in Settings ▸ Wallpaper"
        }
    }
}

/// Shortcuts action: renders a frame for *now* at native screen resolution (iPhone or iPad, any size).
struct GenerateWallpaperIntent: AppIntent {
    static var title: LocalizedStringResource = "Generate Galaxy Wallpaper"
    static var description = IntentDescription("Renders the current moment of your endless Stellara sky.")
    @Parameter(title: "Palette", default: nil) var palette: String?

    func perform() async throws -> some IntentResult & ReturnsValue<IntentFile> {
        await Photos.refresh() // no-op when offline
        let size = await Settings.screenSize
        let img = GalaxyRenderer.render(time: Date().timeIntervalSince1970, size: size, palette: palette ?? Settings.palette, light: Settings.isLight())
        return .result(value: IntentFile(data: img.pngData()!, filename: "stellara.png", type: .png))
    }
}

struct StellaraShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: GenerateWallpaperIntent(), phrases: ["Generate a \(.applicationName) wallpaper"], shortTitle: "Galaxy Wallpaper", systemImageName: "sparkles")
    }
}
