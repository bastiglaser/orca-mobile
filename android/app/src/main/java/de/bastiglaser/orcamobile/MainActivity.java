package de.bastiglaser.orcamobile;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Orca Mobile: native Hülle um die Oberfläche des Orca-Server-Add-ons.
 * - Server-Adresse + optionaler Token
 * - Dateiauswahl (STL/3MF/OBJ) und "Teilen an Orca Mobile"
 * - Downloads (G-Code, 3MF, ZIP) über den Speicherdialog, die App lädt selbst mit der HA-Anmeldung
 */
public class MainActivity extends Activity {
    private static final int REQ_FILES = 41;
    private static final int REQ_SAVE_TEXT = 42;
    private static final int REQ_SAVE_URL = 43;
    private String pendingUrl; // Adresse, die nach der Ordnerwahl heruntergeladen wird
    private String pendingText; // Text, der nach der Ordnerwahl gespeichert wird
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private SharedPreferences prefs;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private boolean pageReady = false;
    /** HA-Modus: Ingress-Sitzung in diesem Lauf frisch (Oberfläche hat setBase gemeldet) */
    private volatile boolean baseFresh = false;
    private long pausedAt = 0;
    private final List<String> pendingJs = new ArrayList<>();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("orca", MODE_PRIVATE);
        if (serverUrl().isEmpty()) showSetup(null);
        else showWeb();
        handleIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleIntent(intent);
    }

    private String serverUrl() { return prefs.getString("url", ""); }
    private String token() { return haMode() ? "" : prefs.getString("token", ""); }

    /** Über Home Assistant (Nabu Casa / HA-Link): Adresse der Seitenleiste …/hassio/ingress/… */
    private boolean haMode() { return !haSlug().isEmpty(); }

    /** Add-on-Seite in HA: …/<slug>, …/app/<slug> oder …/hassio/ingress/<slug> (slug z. B. f8a0614d_orca_server_beta) */
    private static final java.util.regex.Pattern HA_PANEL =
            java.util.regex.Pattern.compile("^/(?:hassio/ingress/|app/)?((?:[0-9a-f]{8}|local)_[a-z0-9_]+)/?$");

    /** Wohin geteilte Dateien hochgeladen werden. Im HA-Modus meldet die Oberfläche ihre Ingress-Adresse. */
    private String uploadBase() {
        return haMode() ? prefs.getString("ingress_base", "") : serverUrl();
    }

    /** HA-Modus: https://xxxx.ui.nabu.casa */
    private String haOrigin() {
        Uri u = Uri.parse(serverUrl());
        return u.getScheme() + "://" + u.getEncodedAuthority();
    }

    /** HA-Modus: Add-on-Slug aus …/hassio/ingress/<slug> */
    private String haSlug() {
        String path = Uri.parse(serverUrl()).getPath();
        if (path == null) return "";
        java.util.regex.Matcher m = HA_PANEL.matcher(path);
        return m.matches() ? m.group(1) : "";
    }

    private String haRedirect() { return haOrigin() + "/?orca_auth=1"; }

    // ------------------------------------------------------------ HA-Modus (Nabu Casa / HA-Link)
    // Ohne die HA-Oberfläche: Anmeldeseite von HA → Token → Ingress-Sitzung → Orca im Vollbild.
    private void startHa() {
        if (web == null) return;
        baseFresh = false;
        String rt = prefs.getString("ha_refresh", "");
        if (rt.isEmpty()) haLogin();
        else haBootstrap(null);
    }

    private void haLogin() {
        if (web == null) return;
        String o = haOrigin();
        web.loadUrl(o + "/auth/authorize?response_type=code&state=orca"
                + "&client_id=" + Uri.encode(o + "/") + "&redirect_uri=" + Uri.encode(haRedirect()));
    }

    /** Fängt die Rückleitung der HA-Anmeldung ab (…/?orca_auth=1&code=…). */
    private boolean haCatchRedirect(WebView view, String url) {
        if (!haMode() || url == null || !url.startsWith(haRedirect())) return false;
        String code = Uri.parse(url).getQueryParameter("code");
        view.stopLoading();
        if (code == null || code.isEmpty()) haLogin();
        else haBootstrap(code);
        return true;
    }

    private void haBootstrap(String code) {
        if (web == null) return;
        try {
            String html;
            try (InputStream in = getAssets().open("ha_start.html")) {
                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
                html = bos.toString("UTF-8");
            }
            JSONObject cfg = new JSONObject();
            cfg.put("origin", haOrigin());
            cfg.put("slug", haSlug());
            cfg.put("code", code == null ? "" : code);
            cfg.put("refresh", prefs.getString("ha_refresh", ""));
            String json = cfg.toString().replace("<", "\\u003c");
            web.loadDataWithBaseURL(haOrigin() + "/orca-mobile-start", html.replace("__CFG__", json),
                    "text/html", "UTF-8", null);
        } catch (Exception e) {
            showSetup("Start über Home Assistant fehlgeschlagen: " + e.getMessage());
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        pausedAt = System.currentTimeMillis();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Ingress-Sitzung läuft nach 15 min ohne Anfrage ab → nach längerer Pause neu holen
        if (haMode() && web != null && pausedAt > 0 && System.currentTimeMillis() - pausedAt > 10 * 60 * 1000) startHa();
        pausedAt = 0;
        // Kamerastrom nach Hintergrund neu starten (WebView meldet das selbst nicht zuverlässig)
        if (web != null) web.evaluateJavascript("window.dispatchEvent(new Event('orca-resume'))", null);
    }

    private boolean sameHost(Uri u) {
        String h = Uri.parse(serverUrl()).getHost();
        return h != null && h.equalsIgnoreCase(u.getHost());
    }

    // ------------------------------------------------------------ Einrichtung
    private void showSetup(String error) {
        web = null;
        pageReady = false;
        setContentView(R.layout.setup);
        View root = findViewById(R.id.setup_root);
        applyInsets(root);
        EditText url = findViewById(R.id.url);
        EditText tok = findViewById(R.id.token);
        TextView err = findViewById(R.id.error);
        url.setText(serverUrl().isEmpty() ? "http://" : serverUrl());
        tok.setText(token());
        if (error != null) err.setText(error);
        Button save = findViewById(R.id.save);
        save.setOnClickListener(v -> {
            String u = url.getText().toString().trim();
            if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
            String path = Uri.parse(u).getPath();
            if (path != null && HA_PANEL.matcher(path).matches()) {
                while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
            } else if (!u.endsWith("/")) u = u + "/";
            if (URLUtil.isValidUrl(u)) {
                prefs.edit().putString("url", u).putString("token", tok.getText().toString().trim())
                        .remove("ingress_base").remove("ha_refresh").apply();
                showWeb();
            } else {
                err.setText("Ungültige Adresse");
            }
        });
    }

    private void applyInsets(View v) {
        v.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime() | WindowInsets.Type.displayCutout());
                view.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                        insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            }
            return insets;
        });
        v.requestApplyInsets();
    }

    // ------------------------------------------------------------ WebView
    private void showWeb() {
        pageReady = false;
        baseFresh = false;
        web = new WebView(this);
        web.setBackgroundColor(0xFF17191C);
        // Android 15+ zeichnet bis unter Status- und Navigationsleiste. Eine WebView beachtet ihr eigenes
        // Padding nicht – deshalb liegt sie in einem Rahmen, der um die Leisten eingerückt wird.
        android.widget.FrameLayout frame = new android.widget.FrameLayout(this);
        frame.setBackgroundColor(0xFF1E2124);
        frame.addView(web, new android.widget.FrameLayout.LayoutParams(-1, -1));
        setContentView(frame);
        applyInsets(frame);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        s.setUserAgentString(s.getUserAgentString() + " OrcaMobileApp/1");
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        if (!token().isEmpty()) cm.setCookie(serverUrl(), "orca_token=" + token() + "; Path=/");
        cm.flush();

        web.addJavascriptInterface(new Bridge(), "OrcaApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (haCatchRedirect(view, u.toString())) return true;
                if (u.toString().startsWith(serverUrl()) || sameHost(u)) return false; // gleicher Server, z. B. HA-Anmeldung
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                haCatchRedirect(view, url);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                pageReady = true;
                for (String js : pendingJs) view.evaluateJavascript(js, null);
                pendingJs.clear();
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) {
                    showSetup("Server nicht erreichbar: " + error.getDescription());
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try {
                    startActivityForResult(i, REQ_FILES);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });
        // Downloads (G-Code, 3MF, ZIP, Video …): Speicherdialog, dann lädt die App selbst – mit denselben Cookies/Token wie die
        // Oberfläche. Der Android-Downloadmanager kennt die HA-Anmeldung (Nabu Casa/VPN) nicht und scheiterte dort.
        web.setDownloadListener((url, ua, disposition, mime, length) -> {
            String name = URLUtil.guessFileName(url, disposition, mime);
            try {
                pendingUrl = url;
                Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("application/octet-stream"); // nie text/plain o. Ä.: sonst hängt Android „.txt“ an den Namen
                i.putExtra(Intent.EXTRA_TITLE, name);
                startActivityForResult(i, REQ_SAVE_URL);
            } catch (Exception e) {
                pendingUrl = null;
                downloadViaManager(url, name, mime, disposition);
            }
        });
        if (haMode()) { startHa(); return; }
        String start = serverUrl() + (token().isEmpty() ? "" : "?token=" + Uri.encode(token()));
        web.loadUrl(start);
    }

    /** Notbehelf, falls der Speicherdialog fehlt: Android-Downloadmanager (geht nur ohne HA-Anmeldung). */
    private void downloadViaManager(String url, String name, String mime, String disposition) {
        try {
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
            r.setTitle(name);
            String ck = CookieManager.getInstance().getCookie(url);
            if (ck != null) r.addRequestHeader("Cookie", ck);
            if (!token().isEmpty()) r.addRequestHeader("X-Orca-Token", token());
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(r);
            Toast.makeText(this, "Download: " + name, Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            Toast.makeText(this, "Download fehlgeschlagen: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    /** Datei von der Server-Adresse in die gewählte Datei streamen (auch große G-Codes, ohne alles im RAM zu halten). */
    private void saveUrlTo(String url, Uri dest) {
        Toast.makeText(this, "Lade herunter …", Toast.LENGTH_SHORT).show();
        io.execute(() -> {
            HttpURLConnection con = null;
            try {
                con = (HttpURLConnection) new URL(url).openConnection();
                String ck = CookieManager.getInstance().getCookie(url); // HA-Ingress-Sitzung
                if (ck != null) con.setRequestProperty("Cookie", ck);
                if (!token().isEmpty()) con.setRequestProperty("X-Orca-Token", token());
                con.setConnectTimeout(15000);
                con.setReadTimeout(120000);
                int code = con.getResponseCode();
                if (code >= 400) throw new Exception("Server antwortet " + code + (code == 404 ? " (nicht mehr vorhanden – neu erzeugen)" : ""));
                long total = 0;
                try (InputStream in = con.getInputStream(); OutputStream os = getContentResolver().openOutputStream(dest, "wt")) {
                    if (os == null) throw new Exception("Datei nicht beschreibbar");
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) { os.write(buf, 0, n); total += n; }
                }
                final long size = total;
                main.post(() -> Toast.makeText(this, "Gespeichert: " + displayName(dest) + " (" + (size < 1048576 ? (size / 1024) + " KB" : String.format(java.util.Locale.GERMANY, "%.1f MB", size / 1048576.0)) + ")", Toast.LENGTH_LONG).show());
            } catch (Exception e) {
                try { getContentResolver().delete(dest, null, null); } catch (Exception ignored) { } // keine halbe Datei zurücklassen
                main.post(() -> Toast.makeText(this, "Download fehlgeschlagen: " + e.getMessage(), Toast.LENGTH_LONG).show());
            } finally {
                if (con != null) con.disconnect();
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_SAVE_URL) {
            String url = pendingUrl;
            pendingUrl = null;
            if (resultCode != RESULT_OK || data == null || data.getData() == null || url == null) return;
            saveUrlTo(url, data.getData());
            return;
        }
        if (requestCode == REQ_SAVE_TEXT) {
            String text = pendingText;
            pendingText = null;
            if (resultCode != RESULT_OK || data == null || data.getData() == null || text == null) return;
            Uri dest = data.getData();
            io.execute(() -> {
                try (OutputStream os = getContentResolver().openOutputStream(dest, "wt")) {
                    if (os == null) throw new Exception("Datei nicht beschreibbar");
                    os.write(text.getBytes(StandardCharsets.UTF_8));
                    main.post(() -> Toast.makeText(this, "Gespeichert: " + displayName(dest), Toast.LENGTH_LONG).show());
                } catch (Exception e) {
                    main.post(() -> Toast.makeText(this, "Speichern fehlgeschlagen: " + e.getMessage(), Toast.LENGTH_LONG).show());
                }
            });
            return;
        }
        if (requestCode != REQ_FILES || fileCallback == null) return;
        Uri[] result = null;
        if (resultCode == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                ClipData c = data.getClipData();
                result = new Uri[c.getItemCount()];
                for (int i = 0; i < c.getItemCount(); i++) result[i] = c.getItemAt(i).getUri();
            } else if (data.getData() != null) {
                result = new Uri[]{data.getData()};
            }
        }
        fileCallback.onReceiveValue(result);
        fileCallback = null;
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    // ------------------------------------------------------------ Teilen / Öffnen
    private void handleIntent(Intent intent) {
        if (intent == null) return;
        List<Uri> uris = new ArrayList<>();
        String action = intent.getAction();
        if (Intent.ACTION_SEND.equals(action)) {
            Uri u = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u != null) uris.add(u);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            ArrayList<Uri> list = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (list != null) uris.addAll(list);
        } else if (Intent.ACTION_VIEW.equals(action) && intent.getData() != null) {
            uris.add(intent.getData());
        }
        // Nur Dateien, die eine andere App freigibt – nie Pfade (file:), damit niemand eigene App-Daten hochladen lässt
        uris.removeIf(u -> !"content".equals(u.getScheme()));
        if (uris.isEmpty()) return;
        intent.setAction(null);
        if (serverUrl().isEmpty()) {
            Toast.makeText(this, "Bitte zuerst den Server einrichten", Toast.LENGTH_LONG).show();
            return;
        }
        Toast.makeText(this, "Lade " + uris.size() + " Datei(en) hoch …", Toast.LENGTH_SHORT).show();
        io.execute(() -> {
            StringBuilder all = new StringBuilder("[");
            String error = null;
            for (Uri u : uris) {
                try {
                    String json = upload(u);
                    String inner = json.trim();
                    if (inner.startsWith("[") && inner.endsWith("]")) inner = inner.substring(1, inner.length() - 1);
                    if (!inner.isEmpty()) {
                        if (all.length() > 1) all.append(',');
                        all.append(inner);
                    }
                } catch (Exception e) {
                    error = e.getMessage();
                }
            }
            all.append(']');
            // Orca-Oberfläche suchen – im HA-Modus steckt sie in einem iframe der HA-Seite
            final String js = "(function f(w){try{if(w.orcaAddUploaded){w.orcaAddUploaded(" + all + ");return true}}catch(e){}"
                    + "for(var i=0;i<w.frames.length;i++)if(f(w.frames[i]))return true;return false})(window)";
            final String err = error;
            main.post(() -> {
                if (err != null) Toast.makeText(this, "Upload-Fehler: " + err, Toast.LENGTH_LONG).show();
                if (web == null) showWeb();
                deliver(js, 0);
            });
        });
    }

    /** JS ausführen, bis die Orca-Oberfläche bereit ist (max. ~30 s). */
    private void deliver(String js, int attempt) {
        if (web == null) return;
        if (!pageReady) { main.postDelayed(() -> deliver(js, attempt), 500); return; }
        web.evaluateJavascript(js, r -> {
            if (!"true".equals(r) && attempt < 60) main.postDelayed(() -> deliver(js, attempt + 1), 500);
        });
    }

    private String displayName(Uri uri) {
        String name = null;
        try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) name = c.getString(idx);
            }
        } catch (Exception ignored) { }
        if (name == null) name = uri.getLastPathSegment();
        if (name == null || !name.contains(".")) name = (name == null ? "modell" : name) + ".stl";
        return name;
    }

    private String upload(Uri uri) throws Exception {
        String name = displayName(uri);
        byte[] data;
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            data = bos.toByteArray();
        }
        if (haMode()) { // warten, bis HA geladen und die Ingress-Sitzung frisch ist (max. 60 s)
            for (int i = 0; i < 120 && !baseFresh; i++) Thread.sleep(500);
        }
        String base = uploadBase();
        if (base.isEmpty() || (haMode() && !baseFresh)) throw new Exception("Orca einmal in der App öffnen (bei Home Assistant anmelden), dann erneut teilen");
        String boundary = "----orca" + UUID.randomUUID();
        HttpURLConnection con = (HttpURLConnection) new URL(base + "api/models").openConnection();
        String cookies = CookieManager.getInstance().getCookie(base); // HA-Ingress-Sitzung
        if (cookies != null) con.setRequestProperty("Cookie", cookies);
        con.setDoOutput(true);
        con.setRequestMethod("POST");
        con.setConnectTimeout(15000);
        con.setReadTimeout(180000);
        con.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
        if (!token().isEmpty()) con.setRequestProperty("X-Orca-Token", token());
        try (OutputStream os = con.getOutputStream()) {
            String head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\""
                    + name.replace("\"", "_") + "\"\r\nContent-Type: application/octet-stream\r\n\r\n";
            os.write(head.getBytes(StandardCharsets.UTF_8));
            os.write(data);
            os.write(("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
        }
        int code = con.getResponseCode();
        InputStream in = code < 400 ? con.getInputStream() : con.getErrorStream();
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while (in != null && (n = in.read(buf)) > 0) bos.write(buf, 0, n);
        String body = bos.toString("UTF-8");
        if (code >= 400) throw new Exception(name + ": " + body);
        return body;
    }

    // ------------------------------------------------------------ Selbst-Update über das Add-on
    private int versionCode() {
        try {
            android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return (int) (Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode);
        } catch (Exception e) { return 0; }
    }

    private String versionName() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return "?"; }
    }

    /** Lädt die APK vom Add-on (…/api/app/apk) über den Speicherdialog. Installiert wird die Datei vom Nutzer –
     *  die App selbst darf bewusst keine Apps installieren (sonst warnt Google Play Protect vor „schädlicher App“). */
    private void installUpdate(String url) {
        // Speicherdialog + eigener Download (wie bei G-Code): der Android-Downloadmanager kennt die HA-Anmeldung (Nabu Casa/VPN)
        // nicht und scheiterte dort. Installiert wird die gespeicherte Datei danach per Antippen im Dateimanager.
        try {
            pendingUrl = url;
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/octet-stream");
            // Eindeutiger Name (Zeitstempel): liegt noch eine alte OrcaMobile.apk im Ordner, hängt Android sonst
            // „ (1)“ hinter „.apk“ an („OrcaMobile.apk (1)“) und die Datei lässt sich nicht installieren.
            String apkName = "OrcaMobile-" + new java.text.SimpleDateFormat("yyyyMMdd-HHmm", java.util.Locale.US).format(new java.util.Date()) + ".apk";
            i.putExtra(Intent.EXTRA_TITLE, apkName);
            startActivityForResult(i, REQ_SAVE_URL);
            Toast.makeText(this, "Ordner wählen und speichern. Danach die Datei „" + apkName + "“ antippen und installieren.", Toast.LENGTH_LONG).show();
        } catch (Exception e) {
            pendingUrl = null;
            Toast.makeText(this, "Update fehlgeschlagen: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    // ------------------------------------------------------------ JS-Brücke
    private class Bridge {
        @JavascriptInterface
        public void openSetup() {
            main.post(() -> showSetup(null));
        }

        @JavascriptInterface
        public String version() {
            return versionName();
        }

        /** Build-Nummer der App – die Oberfläche vergleicht sie mit der neuesten Version (Selbst-Update). */
        @JavascriptInterface
        public int versionCode() {
            return MainActivity.this.versionCode();
        }

        /** Neue App-Version vom eigenen Server in „Downloads“ laden (nur Adressen dieses Servers). */
        @JavascriptInterface
        public void installUpdate(String url) {
            if (url == null || !url.startsWith("http")) return;
            Uri u = Uri.parse(url);
            if (!sameHost(u) || u.getPath() == null || !u.getPath().endsWith("/api/app/apk")) return;
            main.post(() -> MainActivity.this.installUpdate(url));
        }

        /** Die Oberfläche meldet ihre eigene Adresse (wichtig hinter HA-Ingress). */
        @JavascriptInterface
        public void setBase(String base) {
            if (base == null || !base.startsWith("http")) return;
            if (!sameHost(Uri.parse(base))) return;
            prefs.edit().putString("ingress_base", base.endsWith("/") ? base : base + "/").apply();
            baseFresh = true;
        }

        @JavascriptInterface
        public void haSaveRefresh(String t) {
            if (t != null && !t.isEmpty()) prefs.edit().putString("ha_refresh", t).apply();
        }

        @JavascriptInterface
        public void haLogout() {
            prefs.edit().remove("ha_refresh").apply();
            main.post(MainActivity.this::haLogin);
        }

        /** Text (z. B. Slice-Einstellungen für die KI) über den Android-Speicherdialog als Datei sichern.
         *  Der Text kommt direkt aus der Oberfläche – ohne erneuten Download, daher auch über Nabu Casa/VPN sicher. */
        @JavascriptInterface
        public boolean saveText(String name, String text) {
            if (text == null || name == null || name.isEmpty()) return false;
            main.post(() -> {
                try {
                    pendingText = text;
                    Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    i.addCategory(Intent.CATEGORY_OPENABLE);
                    i.setType("text/plain");
                    i.putExtra(Intent.EXTRA_TITLE, name);
                    startActivityForResult(i, REQ_SAVE_TEXT);
                } catch (Exception e) {
                    pendingText = null;
                    Toast.makeText(MainActivity.this, "Speichern nicht möglich: " + e.getMessage(), Toast.LENGTH_LONG).show();
                }
            });
            return true;
        }

        @JavascriptInterface
        public void haRetry() {
            main.post(MainActivity.this::startHa);
        }
    }
}
