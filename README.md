# Orca Mobile

OrcaSlicer fürs Handy, gedacht für den **Elegoo Centauri Carbon**. Es besteht aus zwei Teilen:

| Teil | Wo | Was |
|---|---|---|
| **Orca Server** (`addon/orca_server`) | Home-Assistant-Add-on (amd64, z. B. Intel NUC) | echte OrcaSlicer-CLI (v2.5.3) zum Slicen, Profile, Druckersteuerung per SDCP über die IP |
| **Orca Mobile** (`android/`) | Android-App (APK) | mobile Oberfläche: Vorbereiten (3D-Platte), Vorschau (G-Code-Schichten), Gerät, alle Orca-Einstellungen |

## Funktionen

- **Vorbereiten**: STL/3MF/OBJ laden, Modelle auf der Platte verschieben (ziehen), drehen, skalieren, auf eine Fläche legen, duplizieren, anordnen. Drucker-, Filament-, Prozessprofil und Druckplatte wählen, Auto-Ausrichtung.
- **Alle Einstellungen**: Seiten, Gruppen und Optionen werden automatisch aus dem Orca-Quellcode erzeugt (`tools/extract_settings.py`): 378 Prozess-, 121 Filament- und 133 Drucker-Optionen, auf Deutsch, mit Tooltips. Es gibt die Modi Einfach/Erweitert/Experte/Entwickler und eine Suche. Geänderte Werte werden markiert und lassen sich zurücksetzen. Eigene Profile werden wie bei Orca gespeichert (`inherits` und nur die Abweichungen). Ungespeicherte Änderungen gelten schon beim Slicen.
- **Vorschau**: G-Code-Linien in Orca-Farben, Schicht-Schieberegler, Linientypen ein- und ausblenden, Druckzeit, Filament, Schichten.
- **Drucken**: Hochladen per IP (wie ElegooLink in Orca: `http://IP:3030/uploadFile/upload`) und Start (SDCP-Befehl 128). Optional mit Bett-Nivellierung und Zeitraffer.
- **Gerät**: Status, Fortschritt, Temperaturen, Kamera, Pause/Weiter/Stopp, Licht, Dateien auf dem Drucker, Drucker im Netzwerk suchen.
- **Android**: Dateien aus anderen Apps mit „Teilen an Orca Mobile“ übergeben, G-Code herunterladen.
- **Schnellwahl**: Max. Qualität / Max. Speed / Stabil, Stützen, Rand und Glätten mit einem Tipp.
- **Mehrere Platten**: „Anordnen“ verteilt automatisch auf Platte 1, 2, …; „Alle Platten“ slict alles.
- **Warteschlange mit Freigabe**: Es wird **nie automatisch** gedruckt. Vor jedem Start zeigt die App das Kamerabild. Gestartet wird erst, wenn du „Platte ist leer“ bestätigst. Optional vergleicht die App mit einem Bild der leeren Platte (nur als Hinweis). Bei Druckende kommt eine HA-Benachrichtigung.
- **Canvas / Mehrfarbig**: bis zu 4 Filament-Slots mit Farben, Filament je Objekt, bemalte 3MF-Modelle bleiben farbig, Spülmengen aus den Farben, Vorschau nach Filament, Verbrauch je Filament.
- **Objekt-Einstellungen**: Wände, Füllung, Stützen, Rand … nur für ein Teil.
- **Schneiden**: Modell auf einer Höhe teilen, die Schnittflächen werden geschlossen.
- **Kalibrierung**: Temperaturturm, Fluss, Pressure Advance, Rückzug. Den Wert übernimmst du per Tipp ins Filamentprofil.
- **Verbrauch & Kosten**: je Druck und gesamt, nach Filament.

## Installation

### 1. Add-on in Home Assistant
1. *Einstellungen → Add-ons → Add-on-Store → ⋮ → Repositories* öffnen und `https://github.com/bastiglaser/orca-mobile` hinzufügen.
2. **Orca Server** installieren. Der erste Build dauert ca. 5–10 Minuten, weil OrcaSlicer heruntergeladen wird.
3. Optional in der Konfiguration die **Drucker-IP** und einen **Zugangs-Token** setzen. Danach starten.
4. Die Oberfläche ist dann in der HA-Seitenleiste („Orca“) und direkt unter `http://<NUC-IP>:8765` erreichbar.

### 2. Android-App
Unter **Releases → „Orca Mobile App (neuester Build)“** die Datei `OrcaMobile.apk` am Handy herunterladen und installieren. Beim ersten Start `http://<NUC-IP>:8765` eintragen (und ggf. den Token).
Um die Server-Adresse später zu ändern, in der App auf das Logo oben links tippen.

## Entwicklung

```bash
# Einstellungs-Metadaten neu erzeugen (nach Orca-Update)
python3 tools/extract_settings.py <OrcaSlicer-Quellcode> addon/orca_server/app/data/settings_meta.json

# lokal testen (ohne echte Orca-CLI / ohne Drucker)
python3 tests/mock_printer.py &
cd addon/orca_server && DATA_DIR=/tmp/om ORCA_PROFILES=<orca>/resources/profiles ORCA_BIN=../../tests/fake_orca.py \
  uvicorn app.main:app --port 8765
python3 tests/api_test.py http://127.0.0.1:8765
```

GitHub Actions baut die APK (`android.yml`). Außerdem wird das Add-on-Image gebaut und mit der echten Orca-CLI ein End-to-End-Slice getestet (`addon.yml`).

## Grenzen (Stand 0.1)
- Einstellungen pro Objekt bzw. pro Platte (Modifier, Höhenbereiche) und Mehrfarb-/Canvas-Druck sind noch nicht enthalten.
- 3MF-Projekte werden nur als Geometrie geladen, Projekt-Einstellungen aus der 3MF werden nicht übernommen.
- Die Steuerung von Geschwindigkeit, Temperaturen und Lüftern (SDCP-Befehl 403) ist experimentell.
- Die App ist für targetSdk 36 gebaut und läuft auch auf Android 17.
- Der Signierschlüssel liegt bewusst im Repo, damit sich Updates einfach installieren lassen. Für ein privates Projekt ist das ok, die App sollte aber nicht öffentlich verteilt werden.
