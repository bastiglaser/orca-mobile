# Technik & eigene Builds

## Architektur

```
Android-App (WebView-Hülle)  ──HTTP──▶  HA-Add-on „Orca Server“ (FastAPI, Port 8765 / Ingress)
                                          ├─ OrcaSlicer 2.5.4 CLI (AppImage, xvfb-run)
                                          ├─ Elegoo-/Orca-Profile (JSON aus dem Orca-Quellcode)
                                          ├─ /data: eigene Profile, Modelle, Aufträge, Warteschlange
                                          └─ SDCP ──▶ Elegoo Centauri Carbon (ws://IP:3030, Upload, Kamera)
```

- Die **Oberfläche** (three.js-SPA unter `addon/orca_server_beta/app/static/`) liefert der Server aus. Die App ist nur eine Hülle: Sie bringt Einrichtung, Dateiauswahl, „Teilen mit“ und Downloads mit. Updates der Oberfläche kommen daher mit dem Add-on, ein neues APK braucht es dafür nicht.
- **Slicen** übernimmt die unveränderte OrcaSlicer-CLI. Modelle werden als Orca-3MF geschrieben (Objekt-Extruder, Objekt-Einstellungen, `paint_color`), Profile werden vorher aufgelöst („flattened“).
- **Vorschau**: Den G-Code wandelt der Server in ein kompaktes Binärformat um (`preview.bin`, 22 Byte je Segment: Start/Ende, Typ, Werkzeug, Schicht-Index).

## Wichtige Dateien

| Datei | Aufgabe |
|---|---|
| `app/main.py` | REST-API, Zustand, Token-Schutz |
| `app/profiles.py` | System-/Eigene Profile, Vererbung, Kompatibilität |
| `app/slicer.py` | Aufträge, CLI-Aufruf, Spülmatrix, Fehlercodes |
| `app/step_import.py` | STEP → Dreiecke mit OpenCASCADE (`cascadio`), eigener Prozess mit Zeitgrenze |
| `app/meshes.py` | STL/OBJ/3MF/STEP lesen, Orca-3MF schreiben, Bemalung |
| `app/gcode.py` | G-Code → Vorschau & Statistik |
| `app/sdcp.py` | Elegoo-Protokoll SDCP (Status, Upload, Start, Kamera, Suche) |
| `app/bambu.py` | Bambu Lab LAN: kleiner MQTT-Client (TLS 8883), FTPS mit implizitem TLS (990), G-Code → `.gcode.3mf` |
| `app/printers.py` | Drucker-Anbindungen (Elegoo, Moonraker, OctoPrint, PrusaLink, Bambu, keine) mit einheitlichen Zustandscodes; `PrinterHub` für mehrere Drucker |
| `app/housekeeping.py` | Modell-Cache, automatisches Aufräumen, Speicheranzeige |
| `app/printqueue.py` | Warteschlange, Plattenprüfung, Benachrichtigung |
| `app/calib.py` | Kalibriermodelle + G-Code-Nachbearbeitung |
| `app/cut.py` | Schneiden (manifold3d) |
| `tools/extract_settings.py` | erzeugt `settings_meta.json` aus dem Orca-Quellcode |

## API (Auszug)

| Methode & Pfad | Zweck |
|---|---|
| `GET /api/meta` | Einstellungsseiten, Optionen, Texte |
| `GET/PUT /api/state` | gewählte Profile, Schnellwahl, Slots, Platten |
| `POST /api/models` | Modell hochladen (STL/OBJ/3MF/STEP) |
| `PUT /api/models/{id}/paint` | Bemalung speichern |
| `POST /api/models/{id}/cut` | Schneiden |
| `POST /api/slice` | Slicen (Platte, Objekte, Overrides) |
| `GET /api/jobs/{id}/gcode` | G-Code herunterladen |
| `POST /api/printer/send/{job}` | hochladen (+ starten nur mit `plate_checked`) |
| `GET /api/printer/snapshot` | Kamerabild |
| `GET/POST /api/queue`, `POST /api/queue/confirm` | Warteschlange, Start nach Bestätigung |
| `POST /api/calib/{kind}`, `POST /api/calib-apply` | Kalibrierung |
| `GET /api/setup/vendors`, `GET /api/setup/printers/{vendor}` | Hersteller und Druckerprofile für den Assistenten |
| `GET /api/printer/types`, `POST /api/printer/test` | Verbindungsarten, Verbindung testen |
| `GET /api/storage`, `POST /api/storage/cleanup` | Speicherbelegung, Aufräumen |

Authentifizierung: Ist `access_token` gesetzt, wird er per Header `X-Orca-Token`, Cookie oder `?token=` erwartet. Zugriffe über HA-Ingress sind davon ausgenommen (erkannt an der echten Gegenstelle, nicht an `X-Forwarded-For`).

Schreibende Anfragen fremder Webseiten lehnt der Server ab (`Origin`/`Sec-Fetch-Site`, 403). Eigene Programme ohne diese Angaben sind nicht betroffen. Hinter einem Reverse-Proxy sollte der `Host`-Header erhalten bleiben. Tests dazu: `tests/security_test.py` und `tests/security_ui_test.py`.

## SDCP (Elegoo)

- Status/Befehle: WebSocket `ws://IP:3030/websocket`, JSON mit `Cmd` (0 Status, 128 Start, 129 Pause, 130 Stopp, 131 Fortsetzen, 258 Dateien, 259 Löschen, 321 Auftragsdetails, 386 Video)
- Zustände (`PrintInfo.Status`): Bedeutung nach Elegoos Code [elegoo-link](https://github.com/ELEGOO-3D/elegoo-link). 15 = nivelliert, 18–21 = Zwischenschritte beim Start und nach einer Pause
- Pausengrund: beim Wechsel auf 5/6 wird `ErrorStatusReason` aus den Auftragsdetails (321) gelesen
- Upload: `POST http://IP:3030/uploadFile/upload` in 1-MB-Blöcken (MD5, Uuid, Offset, TotalSize)
- Suche: UDP-Broadcast `M99999` an Port 3000

## Lokal entwickeln

```bash
cd addon/orca_server_beta/app
pip install -r addon/orca_server_beta/requirements.txt
ORCA_BIN=/pfad/zur/orca-cli ORCA_PROFILES=/pfad/zu/OrcaSlicer/resources/profiles \
  DATA_DIR=/tmp/om uvicorn main:app --port 8765
```

Tests:
- `python tests/api_test.py` mit Mock-Druckern (`tests/mock_printer.py` = Elegoo, `tests/mock_moonraker.py` = Klipper) und Fake-Orca
- `python tests/api_test.py --real` mit echter Orca-CLI (läuft in GitHub Actions im Docker-Image)
- `python tests/all_printers_test.py` alle Druckertypen gegen Simulatoren, jede Funktion über die App-Schnittstelle, startet alles selbst (einzeln: `… cc klipper u1 octo prusa prusapi bambu cloud`)
- `python tests/vendor_profiles_test.py` Lücken in Herstellerprofilen (Bedingungen, Sperrflächen, `G92 E0`)
- `python tests/ui_test.py` als Playwright-Test der Oberfläche; `tests/slicecard_ui_test.py --keep PORT` startet dafür einen Server mit Mini-Profilen, `tests/bed_exclude_ui_test.py` prüft die Sperrflächen

## Einstellungen neu erzeugen (neue Orca-Version)

```bash
git clone --depth 1 --branch v2.5.4 https://github.com/OrcaSlicer/OrcaSlicer src/orca
python tools/extract_settings.py src/orca addon/orca_server_beta/app/data/settings_meta.json
```

Danach Version und Prüfsummen (`ORCA_SHA256_…`) im `Dockerfile` (AppImage, Profile) und in `config.yaml` erhöhen.

## GitHub Actions

| Workflow | macht |
|---|---|
| `addon.yml` | baut das Docker-Image für **amd64 und aarch64** (ARM-Runner) und führt die Tests mit echter Orca-CLI aus |
| `android.yml` | baut das APK und veröffentlicht es als Release `android-latest` |

### Eigener Signaturschlüssel (empfohlen für Forks)

Ohne Secrets wird mit dem Schlüssel `android/app/orca-mobile.jks` aus dem Repo signiert. Der ist öffentlich und damit nicht geheim. Für eigene Builds:

```bash
keytool -genkeypair -v -keystore mein.jks -alias orca -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 mein.jks   # Ausgabe kopieren
```

Unter *GitHub → Settings → Secrets and variables → Actions* anlegen:

| Secret | Inhalt |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | Base64 der `.jks` |
| `ANDROID_KEYSTORE_PASSWORD` | Keystore-Passwort |
| `ANDROID_KEY_ALIAS` | z. B. `orca` |
| `ANDROID_KEY_PASSWORD` | Schlüssel-Passwort (falls abweichend) |

Nach dem Wechsel des Schlüssels muss die App **einmal deinstalliert** und neu installiert werden. Die Einstellungen liegen auf dem Server und bleiben dabei erhalten.
