import SwiftUI
import WebKit

/// Orca Mobile für iPhone und iPad: native Hülle um die Oberfläche des Orca-Server-Add-ons
/// (Gegenstück zur Android-App in android/).
@main
struct OrcaMobileApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                // STL/3MF/OBJ über „Teilen → Orca Mobile“ oder „Öffnen mit“
                .onOpenURL { url in model.web.openFiles([url]) }
        }
    }
}

/// Gespeicherte Einstellungen (wie die SharedPreferences der Android-App)
enum Settings {
    private static let d = UserDefaults.standard
    static var url: String { get { d.string(forKey: "url") ?? "" } set { d.set(newValue, forKey: "url") } }
    static var token: String { get { d.string(forKey: "token") ?? "" } set { d.set(newValue, forKey: "token") } }
    /// HA-Modus: Ingress-Adresse, die die Oberfläche meldet (Ziel für geteilte Dateien)
    static var ingressBase: String { get { d.string(forKey: "ingress_base") ?? "" } set { d.set(newValue, forKey: "ingress_base") } }
    /// HA-Modus: Refresh-Token der Home-Assistant-Anmeldung
    static var haRefresh: String { get { d.string(forKey: "ha_refresh") ?? "" } set { d.set(newValue, forKey: "ha_refresh") } }
}

@MainActor
final class AppModel: ObservableObject {
    @Published var showSetup: Bool
    @Published var setupError: String?
    lazy var web = WebController(model: self)

    init() { showSetup = Settings.url.isEmpty }

    var hasServer: Bool { !Settings.url.isEmpty }

    func openSetup(_ error: String? = nil) {
        setupError = error
        showSetup = true
    }

    func cancelSetup() {
        let restart = setupError != nil || !web.started
        setupError = nil
        showSetup = false
        if restart { web.start() }
    }

    /// Adresse prüfen und speichern. Gibt eine Fehlermeldung zurück oder nil.
    func save(url raw: String, token: String) -> String? {
        var u = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if !u.hasPrefix("http://") && !u.hasPrefix("https://") { u = "http://" + u }
        let path = URL(string: u)?.path ?? ""
        if WebController.isHaPanel(path) {
            while u.hasSuffix("/") { u.removeLast() }
        } else if !u.hasSuffix("/") {
            u += "/"
        }
        guard let parsed = URL(string: u), let host = parsed.host, !host.isEmpty,
              ["http", "https"].contains(parsed.scheme?.lowercased() ?? "") else {
            return "Ungültige Adresse"
        }
        Settings.url = u
        Settings.token = token.trimmingCharacters(in: .whitespacesAndNewlines)
        Settings.ingressBase = ""
        Settings.haRefresh = ""
        setupError = nil
        showSetup = false
        web.start()
        return nil
    }
}

struct RootView: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.scenePhase) private var phase

    var body: some View {
        ZStack {
            Color(red: 0.09, green: 0.098, blue: 0.11).ignoresSafeArea()
            WebViewHost(controller: model.web)
                .opacity(model.showSetup ? 0 : 1)
            if model.showSetup { SetupView() }
        }
        .preferredColorScheme(.dark)
        .onAppear { if !model.showSetup && !model.web.started { model.web.start() } }
        .onChange(of: phase) { p in model.web.phaseChanged(p) }
    }
}

struct WebViewHost: UIViewRepresentable {
    let controller: WebController
    func makeUIView(context: Context) -> WKWebView { controller.webView }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

struct SetupView: View {
    @EnvironmentObject var model: AppModel
    @State private var url = ""
    @State private var token = ""
    @State private var error: String?

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("http://192.168.1.10:8765", text: $url)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } header: {
                    Text("Server-Adresse")
                } footer: {
                    Text("Adresse des Orca-Server-Add-ons auf deinem Home Assistant, z. B. http://192.168.1.10:8765. Unterwegs: Tailscale-Name statt IP, oder über Nabu Casa die Adresse der Orca-Seite aus der HA-Seitenleiste (z. B. https://xxxx.ui.nabu.casa/f8a0614d_orca_server_beta), Token dann leer lassen.")
                }
                Section {
                    SecureField("leer lassen, wenn keiner gesetzt", text: $token)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } header: {
                    Text("Zugangs-Token (optional)")
                }
                if let e = error ?? model.setupError {
                    Section { Text(e).foregroundColor(.red) }
                }
                Section {
                    Button("Verbinden") { error = model.save(url: url, token: token) }
                        .frame(maxWidth: .infinity)
                }
            }
            .navigationTitle("Orca Server verbinden")
            .toolbar {
                if model.hasServer {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Abbrechen") { model.cancelSetup() }
                    }
                }
            }
        }
        .onAppear {
            url = Settings.url.isEmpty ? "http://" : Settings.url
            token = Settings.token
            error = nil
        }
    }
}
