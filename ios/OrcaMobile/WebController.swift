import SwiftUI
import UIKit
import WebKit

private struct Msg: LocalizedError {
    let text: String
    var errorDescription: String? { text }
}

/// Hält die WKWebView und übernimmt alles, was die Android-App in MainActivity macht:
/// Server-Adresse/Token, Anmeldung über Home Assistant (Nabu Casa), Downloads, geteilte Dateien, JS-Brücke.
@MainActor
final class WebController: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    weak var model: AppModel?
    let webView: WKWebView
    private(set) var started = false
    private var pageReady = false
    /// HA-Modus: Ingress-Sitzung in diesem Lauf frisch (Oberfläche hat setBase gemeldet)
    private var baseFresh = false
    private var backgroundSince: Date?
    private var downloads: [ObjectIdentifier: URL] = [:]

    init(model: AppModel) {
        self.model = model
        let cfg = WKWebViewConfiguration()
        cfg.allowsInlineMediaPlayback = true
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.applicationNameForUserAgent = "Mobile/15E148 OrcaMobileApp/1 OrcaMobileIOS"
        webView = WKWebView(frame: .zero, configuration: cfg)
        super.init()

        let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        // Gleiche Brücke wie in der Android-App (window.OrcaApp). Unter iOS gibt es kein Selbst-Update per APK:
        // versionCode ist absichtlich sehr hoch, damit die Oberfläche nie das Android-Update anbietet.
        let bridge = """
        (function(){ if (window.OrcaApp) return;
          var p = function(a, v){ try { window.webkit.messageHandlers.orca.postMessage({a: a, v: v == null ? '' : String(v)}); } catch (e) {} };
          window.OrcaApp = {
            platform: 'ios',
            openSetup: function(){ p('openSetup'); },
            version: function(){ return '\(ver)'; },
            versionCode: function(){ return 2000000000; },
            setBase: function(b){ p('setBase', b); },
            haSaveRefresh: function(t){ p('haSaveRefresh', t); },
            haLogout: function(){ p('haLogout'); },
            haRetry: function(){ p('haRetry'); }
          };
        })();
        """
        cfg.userContentController.addUserScript(WKUserScript(source: bridge, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        cfg.userContentController.add(self, name: "orca")

        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        webView.isOpaque = false
        webView.backgroundColor = UIColor(red: 0.09, green: 0.098, blue: 0.11, alpha: 1)
        webView.scrollView.backgroundColor = webView.backgroundColor
        webView.scrollView.contentInsetAdjustmentBehavior = .never
    }

    // ------------------------------------------------------------ Adresse / HA-Modus
    private var serverURL: URL? { URL(string: Settings.url) }
    private var token: String { haMode ? "" : Settings.token }

    private static let haPanel = try! NSRegularExpression(
        pattern: "^/(?:hassio/ingress/|app/)?((?:[0-9a-f]{8}|local)_[a-z0-9_]+)/?$")

    /// Add-on-Seite in HA: …/<slug>, …/app/<slug> oder …/hassio/ingress/<slug>
    static func isHaPanel(_ path: String) -> Bool { slug(fromPath: path) != nil }

    private static func slug(fromPath path: String) -> String? {
        let r = NSRange(path.startIndex..., in: path)
        guard let m = haPanel.firstMatch(in: path, range: r), let g = Range(m.range(at: 1), in: path) else { return nil }
        return String(path[g])
    }

    private var haSlug: String { WebController.slug(fromPath: serverURL?.path ?? "") ?? "" }
    private var haMode: Bool { !haSlug.isEmpty }

    /// HA-Modus: https://xxxx.ui.nabu.casa
    private var haOrigin: String {
        guard let u = serverURL, let scheme = u.scheme, let host = u.host else { return "" }
        return "\(scheme)://\(host)" + (u.port.map { ":\($0)" } ?? "")
    }

    private var haRedirect: String { haOrigin + "/?orca_auth=1" }

    private func sameHost(_ u: URL?) -> Bool {
        guard let h = serverURL?.host?.lowercased(), let o = u?.host?.lowercased() else { return false }
        return h == o
    }

    private static func enc(_ s: String) -> String {
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "-._~")
        return s.addingPercentEncoding(withAllowedCharacters: allowed) ?? s
    }

    // ------------------------------------------------------------ Start
    func start() {
        started = true
        pageReady = false
        baseFresh = false
        guard let u = serverURL, !Settings.url.isEmpty else { model?.openSetup(); return }
        if haMode { startHa(); return }
        let tok = token
        if !tok.isEmpty, let host = u.host,
           let c = HTTPCookie(properties: [.domain: host, .path: "/", .name: "orca_token", .value: tok]) {
            webView.configuration.websiteDataStore.httpCookieStore.setCookie(c) { [weak self] in self?.loadStart() }
        } else {
            loadStart()
        }
    }

    private func loadStart() {
        let s = Settings.url + (token.isEmpty ? "" : "?token=" + WebController.enc(token))
        guard let u = URL(string: s) else { model?.openSetup("Ungültige Adresse"); return }
        webView.load(URLRequest(url: u))
    }

    // Ohne die HA-Oberfläche: Anmeldeseite von HA → Token → Ingress-Sitzung → Orca im Vollbild (wie Android).
    private func startHa() {
        baseFresh = false
        if Settings.haRefresh.isEmpty { haLogin() } else { haBootstrap(code: nil) }
    }

    private func haLogin() {
        let o = haOrigin
        let s = o + "/auth/authorize?response_type=code&state=orca&client_id=" + WebController.enc(o + "/")
            + "&redirect_uri=" + WebController.enc(haRedirect)
        if let u = URL(string: s) { webView.load(URLRequest(url: u)) }
    }

    /// Fängt die Rückleitung der HA-Anmeldung ab (…/?orca_auth=1&code=…).
    private func haCatchRedirect(_ url: URL) -> Bool {
        guard haMode, url.absoluteString.hasPrefix(haRedirect) else { return false }
        let code = URLComponents(url: url, resolvingAgainstBaseURL: false)?
            .queryItems?.first(where: { $0.name == "code" })?.value ?? ""
        if code.isEmpty { haLogin() } else { haBootstrap(code: code) }
        return true
    }

    private func haBootstrap(code: String?) {
        guard let file = Bundle.main.url(forResource: "ha_start", withExtension: "html"),
              let html = try? String(contentsOf: file, encoding: .utf8) else {
            model?.openSetup("Start über Home Assistant fehlgeschlagen: ha_start.html fehlt")
            return
        }
        let cfg: [String: String] = ["origin": haOrigin, "slug": haSlug, "code": code ?? "", "refresh": Settings.haRefresh]
        guard let data = try? JSONSerialization.data(withJSONObject: cfg),
              let json = String(data: data, encoding: .utf8) else { return }
        let safe = json.replacingOccurrences(of: "<", with: "\\u003c")
        webView.loadHTMLString(html.replacingOccurrences(of: "__CFG__", with: safe),
                               baseURL: URL(string: haOrigin + "/orca-mobile-start"))
    }

    /// Ingress-Sitzung läuft nach 15 min ohne Anfrage ab → nach längerer Pause neu holen
    func phaseChanged(_ phase: ScenePhase) {
        switch phase {
        case .background:
            backgroundSince = Date()
        case .active:
            if let t = backgroundSince, haMode, started, Date().timeIntervalSince(t) > 10 * 60 { startHa() }
            backgroundSince = nil
        default:
            break
        }
    }

    // ------------------------------------------------------------ JS-Brücke
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame,
              message.frameInfo.securityOrigin.host.lowercased() == serverURL?.host?.lowercased(),
              let body = message.body as? [String: Any], let a = body["a"] as? String else { return }
        let v = body["v"] as? String ?? ""
        switch a {
        case "openSetup":
            model?.openSetup()
        case "setBase":
            guard v.hasPrefix("http"), sameHost(URL(string: v)) else { return }
            Settings.ingressBase = v.hasSuffix("/") ? v : v + "/"
            baseFresh = true
        case "haSaveRefresh":
            if !v.isEmpty { Settings.haRefresh = v }
        case "haLogout":
            Settings.haRefresh = ""
            haLogin()
        case "haRetry":
            startHa()
        default:
            break
        }
    }

    // ------------------------------------------------------------ Navigation
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
        if navigationAction.shouldPerformDownload { decisionHandler(.download); return }
        guard let url = navigationAction.request.url else { decisionHandler(.allow); return }
        if haCatchRedirect(url) { decisionHandler(.cancel); return }
        let scheme = url.scheme?.lowercased() ?? ""
        if ["about", "data", "blob"].contains(scheme) { decisionHandler(.allow); return }
        if let f = navigationAction.targetFrame, !f.isMainFrame { decisionHandler(.allow); return } // iframes
        if url.absoluteString.hasPrefix(Settings.url) || sameHost(url) { decisionHandler(.allow); return }
        // fremde Seiten (GitHub, Anleitung …) im Browser öffnen
        UIApplication.shared.open(url)
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping @MainActor @Sendable (WKNavigationResponsePolicy) -> Void) {
        if let r = navigationResponse.response as? HTTPURLResponse,
           let cd = r.value(forHTTPHeaderField: "Content-Disposition"), cd.lowercased().contains("attachment") {
            decisionHandler(.download)
        } else if !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
        } else {
            decisionHandler(.allow)
        }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        pageReady = true
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        pageReady = false
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let ns = error as NSError
        if ns.domain == NSURLErrorDomain && ns.code == NSURLErrorCancelled { return }
        if ns.domain == "WebKitErrorDomain" && ns.code == 102 { return } // Laden unterbrochen (z. B. Download)
        model?.openSetup("Server nicht erreichbar: " + error.localizedDescription)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.reload()
    }

    // ------------------------------------------------------------ Fenster, Dialoge
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        // target="_blank" / window.open: alles im Browser öffnen (z. B. Anmeldung bei der Orca Cloud)
        if let url = navigationAction.request.url { UIApplication.shared.open(url) }
        return nil
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor @Sendable () -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
        present(a, orElse: completionHandler)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor @Sendable (Bool) -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "Abbrechen", style: .cancel) { _ in completionHandler(false) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
        present(a) { completionHandler(false) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor @Sendable (String?) -> Void) {
        let a = UIAlertController(title: nil, message: prompt, preferredStyle: .alert)
        a.addTextField { $0.text = defaultText }
        a.addAction(UIAlertAction(title: "Abbrechen", style: .cancel) { _ in completionHandler(nil) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(a.textFields?.first?.text) })
        present(a) { completionHandler(nil) }
    }

    private func topController() -> UIViewController? {
        var c = webView.window?.rootViewController
        while let p = c?.presentedViewController { c = p }
        return c
    }

    private func present(_ vc: UIViewController, orElse fallback: () -> Void) {
        guard let top = topController() else { fallback(); return }
        if let pop = vc.popoverPresentationController { // iPad
            pop.sourceView = webView
            pop.sourceRect = CGRect(x: webView.bounds.midX, y: webView.bounds.midY, width: 1, height: 1)
            pop.permittedArrowDirections = []
        }
        top.present(vc, animated: true)
    }

    // ------------------------------------------------------------ Downloads (G-Code, 3MF …)
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping @MainActor @Sendable (URL?) -> Void) {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("downloads", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let dest = dir.appendingPathComponent(suggestedFilename.isEmpty ? "orca-download" : suggestedFilename)
        try? FileManager.default.removeItem(at: dest)
        downloads[ObjectIdentifier(download)] = dest
        completionHandler(dest)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let file = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
        // iOS hat keinen Download-Ordner wie Android: Teilen-Menü öffnen („In Dateien sichern“, AirDrop …)
        let share = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        present(share) { }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloads.removeValue(forKey: ObjectIdentifier(download))
        toast("Download fehlgeschlagen: " + error.localizedDescription)
    }

    // ------------------------------------------------------------ Teilen / Öffnen
    func openFiles(_ urls: [URL]) {
        guard !Settings.url.isEmpty else { toast("Bitte zuerst den Server einrichten"); return }
        toast("Lade \(urls.count) Datei(en) hoch …")
        Task { @MainActor in
            var parts: [String] = []
            var err: String?
            for u in urls {
                do {
                    var inner = try await upload(u).trimmingCharacters(in: .whitespacesAndNewlines)
                    if inner.hasPrefix("[") && inner.hasSuffix("]") { inner = String(inner.dropFirst().dropLast()) }
                    if !inner.isEmpty { parts.append(inner) }
                } catch {
                    err = error.localizedDescription
                }
            }
            if let err { toast("Upload-Fehler: " + err) }
            if parts.isEmpty { return }
            let js = "(function f(w){try{if(w.orcaAddUploaded){w.orcaAddUploaded([" + parts.joined(separator: ",")
                + "]);return true}}catch(e){}for(var i=0;i<w.frames.length;i++)if(f(w.frames[i]))return true;return false})(window)"
            await deliver(js)
        }
    }

    /// JS ausführen, bis die Orca-Oberfläche bereit ist (max. ~30 s).
    private func deliver(_ js: String) async {
        for _ in 0..<60 {
            if pageReady, let ok = try? await webView.evaluateJavaScript(js) as? Bool, ok { return }
            try? await Task.sleep(nanoseconds: 500_000_000)
        }
    }

    private func cookies() async -> [HTTPCookie] {
        await withCheckedContinuation { cont in
            webView.configuration.websiteDataStore.httpCookieStore.getAllCookies { cont.resume(returning: $0) }
        }
    }

    private static func cookie(_ c: HTTPCookie, matches u: URL) -> Bool {
        guard let h = u.host?.lowercased() else { return false }
        var d = c.domain.lowercased()
        if d.hasPrefix(".") {
            d.removeFirst()
            if !(h == d || h.hasSuffix("." + d)) { return false }
        } else if h != d {
            return false
        }
        return c.path == "/" || u.path.hasPrefix(c.path)
    }

    private func upload(_ file: URL) async throws -> String {
        let scoped = file.startAccessingSecurityScopedResource()
        defer { if scoped { file.stopAccessingSecurityScopedResource() } }
        let data = try Data(contentsOf: file)
        var name = file.lastPathComponent
        if !name.contains(".") { name += ".stl" }

        if haMode { // warten, bis HA geladen und die Ingress-Sitzung frisch ist (max. 60 s)
            var i = 0
            while !baseFresh && i < 120 { try await Task.sleep(nanoseconds: 500_000_000); i += 1 }
        }
        let base = haMode ? Settings.ingressBase : Settings.url
        if base.isEmpty || (haMode && !baseFresh) {
            throw Msg(text: "Orca einmal in der App öffnen (bei Home Assistant anmelden), dann erneut teilen")
        }
        guard let endpoint = URL(string: base + "api/models") else { throw Msg(text: "Ungültige Adresse") }

        var req = URLRequest(url: endpoint)
        req.httpMethod = "POST"
        req.timeoutInterval = 180
        req.httpShouldHandleCookies = false
        let boundary = "----orca" + UUID().uuidString
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if !token.isEmpty { req.setValue(token, forHTTPHeaderField: "X-Orca-Token") }
        let jar = await cookies().filter { WebController.cookie($0, matches: endpoint) } // u. a. HA-Ingress-Sitzung
        for (k, v) in HTTPCookie.requestHeaderFields(with: jar) { req.setValue(v, forHTTPHeaderField: k) }

        var body = Data()
        let safeName = name.replacingOccurrences(of: "\"", with: "_")
        body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(safeName)\"\r\nContent-Type: application/octet-stream\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)

        let (resp, response) = try await URLSession.shared.upload(for: req, from: body)
        let text = String(data: resp, encoding: .utf8) ?? ""
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if code >= 400 || code == 0 { throw Msg(text: name + ": " + text) }
        return text
    }

    // ------------------------------------------------------------ kleine Hinweise unten
    func toast(_ text: String) {
        guard let win = webView.window else { return }
        let label = UILabel()
        label.text = text
        label.numberOfLines = 0
        label.textColor = .white
        label.font = .systemFont(ofSize: 14)
        label.textAlignment = .center
        let box = UIView()
        box.backgroundColor = UIColor(white: 0.15, alpha: 0.95)
        box.layer.cornerRadius = 10
        box.translatesAutoresizingMaskIntoConstraints = false
        label.translatesAutoresizingMaskIntoConstraints = false
        box.addSubview(label)
        win.addSubview(box)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: box.leadingAnchor, constant: 14),
            label.trailingAnchor.constraint(equalTo: box.trailingAnchor, constant: -14),
            label.topAnchor.constraint(equalTo: box.topAnchor, constant: 10),
            label.bottomAnchor.constraint(equalTo: box.bottomAnchor, constant: -10),
            box.centerXAnchor.constraint(equalTo: win.centerXAnchor),
            box.leadingAnchor.constraint(greaterThanOrEqualTo: win.leadingAnchor, constant: 24),
            box.bottomAnchor.constraint(equalTo: win.safeAreaLayoutGuide.bottomAnchor, constant: -80),
        ])
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.5) {
            UIView.animate(withDuration: 0.3, animations: { box.alpha = 0 }) { _ in box.removeFromSuperview() }
        }
    }
}
