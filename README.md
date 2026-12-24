# Orca Mobile

**OrcaSlicer fürs Handy: slicen, bemalen und drucken – für den Elegoo Centauri Carbon und alle anderen Drucker, die OrcaSlicer kennt, gesteuert über Home Assistant.**

[![Add-on-Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fbastiglaser%2Forca-mobile)

[![Android-App herunterladen](https://img.shields.io/badge/Android-App%20(APK)-3DDC84?logo=android&logoColor=white)](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest)
[![Erklärvideos](https://img.shields.io/badge/%E2%96%B6-Erkl%C3%A4rvideos-red)](https://github.com/bastiglaser/orca-mobile/releases/tag/videos)
[![Lizenz AGPL-3.0](https://img.shields.io/badge/Lizenz-AGPL--3.0-blue)](LICENSE)
[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-41BDF5?logo=homeassistant&logoColor=white)](#-installation)

> 🇬🇧 **In short (English):** Orca Mobile runs the real **OrcaSlicer 2.5.3 CLI** as a **Home Assistant add-on** (amd64 + Raspberry Pi 4/5) and gives you a phone UI (Android app or HA sidebar) to **load, arrange, paint (multi-color), slice, preview and print** – with all 632 Orca settings and the original vendor profiles. Printers: **Elegoo Centauri Carbon (SDCP)**, **Klipper/Moonraker**, **OctoPrint**, **PrusaLink**, **Bambu Lab** (LAN mode, cloud in beta; testing), or slice-only with G-code download. Safety first: it **never prints automatically** – you confirm an empty bed with the camera image before every start. **Calibration** is Orca Mobile's own implementation (not the desktop Orca *Calibration* menu): temperature tower, flow, pressure advance (Klipper firmware only), retraction and max volumetric speed; the result is applied to the filament profile with one tap. **Not included:** input shaping, VFA, cornering, tolerance test, bed leveling. Summary for AI assistants: [`llms.txt`](llms.txt). Optional add-on **Orca CAD**: simple CAD on the phone (shapes, holes, text, logos, templates, Gridfinity). UI and docs are currently in German; English feedback and issues are welcome.

Orca Mobile besteht aus zwei Teilen:

| Teil | Läuft auf | Aufgabe |
|---|---|---|
| **Orca Server** (`addon/orca_server`, stabil) · **Orca Server (Beta)** (`addon/orca_server_beta`) | Home-Assistant-Add-on – **amd64** (Intel NUC, Mini-PC) und **aarch64** (Raspberry Pi 4/5, 64 Bit) | Echte **OrcaSlicer-CLI 2.5.3** zum Slicen, Profile aller 70+ Hersteller, Druck-Warteschlange und Steuerung der Drucker im lokalen Netz (Elegoo SDCP, Klipper/Moonraker, OctoPrint, PrusaLink, Bambu Lab LAN) |
| **Orca CAD** (`addon/orca_cad`, optional) | Home-Assistant-Add-on – amd64 und aarch64, schlank (ohne OrcaSlicer) | Einfacher Baukasten-CAD-Editor fürs Handy: Formen, Löcher, Text und Logos (auch an senkrechte Wände), eigener Umriss, 15 Vorlagen mit Schiebereglern (dazu der Ordner Gridfinity mit Box, Grundplatte, Bit- und Werkzeughalter). Schickt fertige Teile direkt auf die Platte in Orca Server |
| **Orca Mobile** (`android/`) | Android-App (APK, ab Android 8, gebaut für Android 16/17) | Mobile Oberfläche: Platte vorbereiten, bemalen, Vorschau, Aufträge, Gerät, **alle** Orca-Einstellungen |
| **Orca Mobile iOS** (`ios/`, Test) | iPhone/iPad (ab iOS 16) – oder einfach als Web-App vom Home-Bildschirm | Wie die Android-App, siehe [iPhone und iPad](docs/ios.md) |

Die Oberfläche geht auch ohne App: über die Home-Assistant-Seitenleiste („Orca“) oder im Browser unter `http://<HA-IP>:8765`.

## 📸 Screenshots

<p>
<img src="docs/bilder/vorbereiten.jpg" width="200" alt="Vorbereiten">
<img src="docs/bilder/vorschau-filament.jpg" width="200" alt="Vorschau nach Filament">
<img src="docs/bilder/einstellungen.jpg" width="200" alt="Einstellungen">
<img src="docs/bilder/platte-pruefen.jpg" width="200" alt="Platte prüfen vor dem Druck">
</p>

## ✨ Was es kann

- **Echter OrcaSlicer** auf dem Server: Ergebnisse wie am PC, mit den Original-Profilen der Hersteller.
- **Jeder Drucker, den Orca kennt**: Einrichtungsassistent beim ersten Start (Hersteller → Modell/Düse → Verbindung). **Mehrere Drucker** gleichzeitig, jeder mit eigenen Profilen, eigener Warteschlange und Plattenprüfung – anlegen in der App oder in der HA-Konfiguration.
- **Verbindungen**: Elegoo Centauri Carbon (SDCP), Klipper/Moonraker (Voron, Creality K1/K2, Qidi, Sovol …), OctoPrint, PrusaLink, Bambu Lab im LAN-Modus und über die Bambu-Cloud ([Anleitung](docs/bambu.md), Test: Status am echten Drucker bestätigt, Druckstart noch nicht) – oder „nur slicen“ mit G-Code-Download.
- **Läuft auch auf dem Raspberry Pi** (4/5 mit 64-Bit-HA-OS).
- **Alle Orca-Einstellungen**: 632 Optionen (Prozess, Filament, Drucker) auf Deutsch, Seiten und Gruppen wie in Orca, mit Hilfetexten, Suche und Modi von Einfach bis Entwickler. Sie werden automatisch aus dem Orca-Quellcode erzeugt.
- **Eigene Profile** wie in Orca: Sie erben vom Systemprofil und speichern nur die Abweichungen. Ungespeicherte Änderungen gelten sofort beim Slicen.
- **Profile vom PC übernehmen**: Preset-Bundles (`.orca_printer`, `.orca_filament`), ZIP, JSON oder Orca-Projekte (3MF) importieren, als ZIP zurück an Orca am PC. **Orca Cloud** (Beta, inoffiziell): mit deinem Orca-Konto anmelden und Profile in beide Richtungen abgleichen.
- **💡 Hilfe-Tipps**: „Ich möchte …“ / „Ich habe das Problem …“ → welche Einstellung in welche Richtung, mit Sprung direkt zur Einstellung.
- **Schnellwahl**: Max. Qualität / Max. Speed / Stabil, Stützen, Rand und Glätten mit einem Tipp.
- **Vorbereiten**: STL/3MF/OBJ und STEP/STP laden, verschieben, drehen, skalieren, auf eine Fläche legen, duplizieren, **schneiden**. „Anordnen“ verteilt automatisch auf **mehrere Platten**.
- **Objekt-Einstellungen**: Wände, Füllung, Stützen und Rand nur für ein bestimmtes Teil.
- **Canvas / Mehrfarbig**: bis zu 4 Filament-Slots, Filament pro Objekt, **Bemalen in der App** (Pinsel, Fläche füllen, Radierer). Bemalte 3MF-Dateien bleiben farbig, die Spülmengen ergeben sich aus den Farben.
- **Vorab-Check und „Das gilt für diesen Slice“** (Beta 0.9.2): Die App zeigt vor dem Slicen, welche Werte gelten, und vermisst jedes Teil (Überhänge, Brücken, dünne Wände, Standfestigkeit) und schlägt bei Problemen eine Lösung per Tipp vor. Dazu 🎯 Empfehlungen passend zum Bauteil und die wichtigsten Werte zum direkten Ändern.
- **Spulen, erste Schicht, Nochmal drucken** (Beta 0.9.2): Restmenge je Spule, Meldung mit Kamerabild nach der ersten Schicht, Wiederholen per Tipp.
- **Kollisionsanzeige** bei „Objekt für Objekt“ (Freiraum und Höhe der X-Achse).
- **Vorschau** nach Linientyp, Filament oder Höhe, mit Schicht-Schieberegler, Druckzeit, Verbrauch und Kosten.
- **Druck-Warteschlange mit Freigabe**: Es wird **nie automatisch** gedruckt. Vor jedem Start zeigt die App das Kamerabild, gestartet wird erst nach deiner Bestätigung „Platte ist leer“. Optional gibt es einen Bildvergleich mit der leeren Platte und eine HA-Benachrichtigung bei Druckende.
- **[Kalibrierung](docs/kalibrierung.md)**: Temperaturturm, Fluss, Pressure Advance, Rückzug, max. Volumenstrom. Eine **eigene Umsetzung** in Orca Mobile, **nicht** das Kalibrier-Menü (Calibration) des Desktop-OrcaSlicer: Der Server baut eigene Testmodelle, slict sie mit der Orca-CLI und schreibt die Testwerte in den G-Code. Den gefundenen Wert übernimmst du per Tipp ins Filamentprofil (bei Systemprofilen entsteht ein eigenes Profil „… (kalibriert)“). Pressure Advance nur bei Klipper-Firmware (Centauri Carbon, Klipper/Moonraker).
- **Gerät**: Status, Temperaturen, Kamera, Pause/Weiter/Stopp, Licht (je nach Drucker), Dateien auf dem Drucker.
- **Slice-Fortschritt und Warnungen** (z. B. „schwebende Bereiche – Stützen einschalten“) auf Deutsch, wie in Orca.
- **Ressourcen-schonend**: Orca läuft nur beim Slicen (niedrige Priorität), alte Aufträge werden automatisch aufgeräumt.
- **Verbrauch & Kosten** pro Druck und gesamt, aufgeteilt nach Filament.

## 🚫 Was es nicht kann

Damit niemand Funktionen erwartet, die es nicht gibt (auch KI-Assistenten raten hier gern):

- **Kein Ersatz für alles am Desktop-Orca.** Orca Mobile nutzt die OrcaSlicer-**CLI**, nicht die Desktop-Oberfläche. Menüs des Desktop-Orca (z. B. *Calibration*, Bambu-/Orca-Netzwerk-Plugin) sind nicht eingebaut.
- **Kalibrierung nur 5 Tests**: Temperatur, Fluss, Pressure Advance, Rückzug, max. Volumenstrom. **Nicht enthalten:** Input Shaping / Resonanz, VFA, Cornering (Jerk/Junction Deviation), Toleranztest, Bettnivellierung, Z-Offset. Dafür Orca am PC oder die Funktionen des Druckers nutzen.
- **Pressure-Advance-Test nur mit Klipper-Firmware** (Centauri Carbon, Klipper/Moonraker). Er schreibt `SET_PRESSURE_ADVANCE` in den G-Code; Marlin (OctoPrint), Prusa (PrusaLink) und Bambu verstehen das nicht.
- **Kein automatischer Druckstart.** Jeder Start braucht die Bestätigung „Platte ist leer“ (in der App mit Kamerabild), der Server lehnt Starts ohne diese Bestätigung ab.
- **Läuft nicht ohne Server.** Das Slicen passiert im Home-Assistant-Add-on (amd64 oder Raspberry Pi 4/5, 64 Bit), nicht auf dem Handy. Die App ist nur die Oberfläche.
- **Kein offizielles Produkt** von Elegoo, Bambu Lab oder dem OrcaSlicer-Team.

## ❓ Kurz gefragt

| Frage | Antwort |
|---|---|
| Ist das der echte OrcaSlicer? | Ja, die OrcaSlicer-**2.5.3-CLI** mit den Original-Herstellerprofilen läuft im Add-on. Die Oberfläche ist eigenständig. |
| Brauche ich Home Assistant? | Ja. Orca Server ist als Home-Assistant-Add-on gebaut, ein Betrieb ohne HA ist nicht vorgesehen. Von unterwegs geht es über Tailscale oder Nabu Casa ([Fernzugriff](docs/fernzugriff.md)). |
| Welche Drucker? | Alle, die OrcaSlicer kennt (zum Slicen). [Welcher Drucker kann was?](docs/drucker.md) Direkt steuern: Elegoo Centauri Carbon, Klipper/Moonraker, OctoPrint, PrusaLink, Bambu Lab (Test). Sonst G-Code herunterladen. |
| Gibt es eine Kalibrierung wie am PC? | Eine eigene mit 5 Tests, Details in [Kalibrierung](docs/kalibrierung.md). Input Shaping, VFA, Cornering, Toleranztest gibt es nicht. |
| Werden Kalibrierwerte von Hand eingetragen? | Nein, ein Tipp übernimmt den Wert ins Filamentprofil. |
| Mehrfarbig? | Ja, bis 4 Filament-Slots (z. B. Elegoo Canvas), Bemalen in der App. [Canvas & Mehrfarbdruck](docs/canvas-mehrfarbig.md) |
| Kostet es etwas? | Nein, Open Source unter AGPL-3.0. |
| Wo steht alles? | Im [Handbuch](docs/README.md), kompakt für KI-Assistenten in [`llms.txt`](llms.txt). |

## 🔧 Installation

1. **Add-on installieren**: In Home Assistant *Einstellungen → Apps (Add-ons) → App-Store → ⋮ → Repositorys* öffnen und `https://github.com/bastiglaser/orca-mobile` hinzufügen. Dann **Orca Server** installieren und starten. Der erste Build dauert 5–10 Minuten.
2. **App installieren**: Unter [Releases → „Orca Mobile App (neuester Build)“](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest) die Datei `OrcaMobile.apk` am Handy herunterladen und installieren. Beim Start `http://<HA-IP>:8765` eintragen. **iPhone/iPad:** siehe [iPhone und iPad](docs/ios.md).
3. **Drucker einrichten**: Beim ersten Start führt ein Assistent durch Hersteller, Modell und Verbindung. Weitere Drucker: oben auf den Druckernamen tippen → *＋ Drucker hinzufügen*, oder in der HA-Konfiguration unter *Drucker*.

Ausführlich: **[Schnellstart](docs/schnellstart.md)** und **[Installation](docs/installation.md)**

## 🧪 Stabil oder Beta?

Im Add-on-Store erscheinen vier Add-ons:

| Add-on | Für wen | Updates | Port |
|---|---|---|---|
| **Orca Server** | Alltag – empfohlen | gesammelt und getestet, nur nach Freigabe | 8765 |
| **Orca Server (Beta)** | Wer Neues sofort ausprobieren will | häufig, kann Fehler enthalten | 8766 |
| **Orca CAD** (optional) | Wer am Handy eigene Teile bauen will | eigene Versionen, nur nach Freigabe | 8767 |
| **Orca CAD Beta** (optional) | Wer neue CAD-Funktionen sofort testen will, zusammen mit Orca Server (Beta) | häufig, kann Fehler enthalten | 8768 |

Beide Orca-Server können parallel installiert sein (eigene Daten, eigener Port). Orca CAD ist ein Zusatz: Ist es installiert, erscheint in Orca Mobile unter **＋** der Eintrag **🧱 Bauen (Orca CAD)**, sonst ändert sich nichts. Orca Server (Beta) nimmt die CAD Beta, wenn sie installiert ist, sonst das normale Orca CAD. In der App trägst du einfach die passende Adresse ein (`http://<HA-IP>:8765` oder `:8766`).

## 🎬 Erklärvideos

Alle Videos als Download: [Release „Erklärvideos“](https://github.com/bastiglaser/orca-mobile/releases/tag/videos)

**Die Reihe zum Anschauen der Reihe nach** (Folge 1–8 je ca. 1–1½ Minuten, mit Untertiteln im Bild):

| Folge | Inhalt |
|---|---|
| ▶ [1 · Einrichten](https://github.com/bastiglaser/orca-mobile/releases/download/videos/01-Einrichten.mp4) | Add-on in Home Assistant installieren, App öffnen, Drucker mit dem Assistenten einrichten, „leere Platte“ merken |
| ▶ [2 · Dein erster Druck](https://github.com/bastiglaser/orca-mobile/releases/download/videos/02-Erster-Druck.mp4) | Modell laden, anordnen, Qualität wählen, slicen, Vorschau prüfen, Druck mit Kamera-Prüfung starten |
| ▶ [3 · Druck überwachen](https://github.com/bastiglaser/orca-mobile/releases/download/videos/03-Druck-ueberwachen.mp4) | Gerät, Temperaturen, Kamera, Pause und Stopp, Aufträge und Warteschlange |
| ▶ [4 · Hilfe & Tipps](https://github.com/bastiglaser/orca-mobile/releases/download/videos/04-Hilfe-und-Tipps.mp4) | 💡 Tipps, Schnellwahl, Einstellungen mit Suche, Kalibrieren, wo es mehr Hilfe gibt |
| ▶ [5 · Platten & Farben](https://github.com/bastiglaser/orca-mobile/releases/download/videos/05-Platten-und-Farben.mp4) | Mehrere Platten, Filament-Plätze (Canvas), Farbe je Teil, Bemalen |
| ▶ [6 · Kopf bewegen & Trocknen](https://github.com/bastiglaser/orca-mobile/releases/download/videos/06-Kopf-bewegen-und-Trocknen.mp4) | Kopfsteuerung am Kamerabild, Temperatur von Hand, Filament auf dem Druckbett trocknen |
| ▶ [7 · Steckdose & Feuchte](https://github.com/bastiglaser/orca-mobile/releases/download/videos/07-Steckdose-und-Feuchte.mp4) | Steckdose, Stromverbrauch, Auto-Aus nach dem Druck, Filament-Feuchte aus Home Assistant |
| ▶ [8 · Filament kalibrieren](https://github.com/bastiglaser/orca-mobile/releases/download/videos/08-Kalibrieren.mp4) | Die fünf Kalibrier-Tests, Testmodell erzeugen und drucken, Wert ins Filamentprofil übernehmen |

**Zur Vertiefung:**

| Video | Inhalt |
|---|---|
| ▶ [Alle Einstellungen erklärt](https://github.com/bastiglaser/orca-mobile/releases/download/videos/Orca-Mobile-Einstellungen-erklaert.mp4) (13 min) | Prozess, Filament und Drucker – jede Seite und Gruppe |
| ▶ [Orca CAD erklärt](https://github.com/bastiglaser/orca-mobile/releases/download/videos/Orca-CAD-erklaert.mp4) (4 min) | Formen, Löcher, Text, Vorlagen, Gridfinity, Werkzeuge – und ein ESP32-Gehäuse Schritt für Schritt |

Deutsch, Stimme „Thorsten“. Auf GitHub öffnen und **„View raw“** bzw. **Download** tippen.

## 📖 Handbuch

**[→ Zum Handbuch](docs/README.md)** – Startseite mit Überblick über die App.

| Ich möchte … | Kapitel |
|---|---|
| zum ersten Mal drucken | [Schnellstart](docs/schnellstart.md) |
| eine Funktion finden („Wo ist Spiegeln?“) | [Wo finde ich …?](docs/wo-finde-ich.md) – alle Funktionen A–Z mit Weg in der App |
| den ganzen Ablauf verstehen | [Bedienungsanleitung](docs/bedienung.md) – nach Arbeitsschritten |
| wissen, was mit meinem Drucker geht | [Welcher Drucker kann was?](docs/drucker.md) |
| eine schnelle Antwort | [Häufige Fragen](docs/faq.md) |
| von unterwegs drucken | [Fernzugriff](docs/fernzugriff.md) – Tailscale, Nabu Casa |
| Add-on, App und Drucker einrichten | [Installation & Einrichtung](docs/installation.md) |
| Profile und Einstellungen verstehen | [Einstellungen & Profile](docs/einstellungen.md) |
| mehrfarbig drucken | [Canvas & Mehrfarbdruck](docs/canvas-mehrfarbig.md) |
| eigene Teile bauen (Text, Logo, Vorlagen) | [Orca CAD](docs/cad.md) – optionales Add-on |
| wissen, warum „Platte ist leer“ nötig ist | [Warteschlange & Sicherheit](docs/warteschlange.md) |
| Filament kalibrieren | [Kalibrierung](docs/kalibrierung.md) |
| eine Fehlermeldung verstehen | [Fehlerbehebung](docs/fehlerbehebung.md) |
| wissen, wie viel RAM und Speicher es braucht | [Ressourcen](docs/ressourcen.md) |
| am Projekt mitentwickeln | [Technik & Entwicklung](docs/technik.md) · [Entstehung](docs/entstehung.md) |

## 🛠 Entwicklung & Freigabe

Entwickelt wird in `addon/orca_server_beta`. Jeder Push baut und testet die Beta mit der echten OrcaSlicer-CLI (amd64 + aarch64). Freigegeben wird über **Actions → „Stabile Version freigeben“ → Run workflow** (Versionsnummer optional): Die Aktion testet die Beta noch einmal und kopiert sie dann als stabile Version nach `addon/orca_server` (`tools/release_stable.py`).

## 💬 Feedback

Ich entwickle Orca Mobile in meiner Freizeit weiter und freue mich über Rückmeldungen: Welcher Drucker läuft bei dir, was fehlt, was würdest du anders machen? Fehler und Wünsche gern als [Issue](https://github.com/bastiglaser/orca-mobile/issues). Besonders hilfreich sind Rückmeldungen zu **OctoPrint**, **PrusaLink** und **Bambu Lab**, die noch nicht an echten Druckern getestet sind.

Wenn dir Orca Mobile gefällt, freue ich mich über einen ⭐ oben rechts – so finden es auch andere.

## ℹ️ Hinweise

> 💡 **Gut zu wissen**
> - **Bei den ersten Tests am besten dabeibleiben:** Wenn du Orca Mobile zum ersten Mal mit deinem Drucker nutzt, schau beim ganzen Druck zu und halte den Netzschalter, Stecker oder die Steckdose griffbereit. So kannst du bei einer Fehlbedienung ganz entspannt von Hand abschalten.
> - **Ein Hobbyprojekt, ohne Gewähr:** Orca Mobile wird kostenlos und ohne Gewähr bereitgestellt. Für Schäden können wir leider keine Haftung übernehmen. Die Nutzung geschieht auf eigene Verantwortung.
> - **Viele Hersteller, unterschiedlich getestet:** Orca Mobile spricht sehr viele Druckertypen an. Wir geben unser Bestes, können aber nicht für jeden Hersteller garantieren, dass alles genau wie geplant läuft. Probier neue Drucker am besten erst mit einem kleinen Testdruck. **Und gib uns gern kurz Rückmeldung, ob es geklappt hat** (auch wenn alles lief): Dann können wir deinen Druckertyp in der Doku als am echten Gerät bestätigt abhaken. Was bei welchem Drucker geht, steht unter [Welcher Drucker kann was?](docs/drucker.md)
> - **Verbesserungsvorschläge sind willkommen:** Wenn dir etwas auffällt oder du eine Idee hast, schick uns gern deine Vorschläge, zum Beispiel als [Issue auf GitHub](https://github.com/bastiglaser/orca-mobile/issues). Danke!

- **Inoffiziell**: Das ist kein Produkt von Elegoo oder vom OrcaSlicer-Team. Die Nutzung erfolgt auf eigene Verantwortung, das gilt besonders für die Druckersteuerung (siehe Kasten oben).
- **Belastungstests**: Bei jedem Build laufen zusätzlich Tests mit vielen Teilen und Farben, parallelen Slices, Teilen am Plattenrand, kaputten Dateien und Fehlbedienung (falsche Eingaben müssen eine verständliche Meldung geben, nie einen Absturz). Die Oberfläche wird lokal auf Handy- und Tabletgröße mit Fehlbedienung, WLAN-Abbruch und Neuladen während des Slicens geprüft (`tests/ui_stress_test.py`).
- **Tests**: Das Slicen (einfarbig, mehrfarbig, bemalt, mit Objekt-Einstellungen und Kalibrierung) wird bei jedem Build mit der echten OrcaSlicer-CLI geprüft (GitHub Actions). Das Add-on wird für amd64 **und** aarch64 (ARM-Runner) gebaut und getestet. Die Druckersteuerung ist für jede Verbindung mit Simulatoren getestet (Elegoo SDCP, Moonraker, Snapmaker U1, OctoPrint, PrusaLink, Bambu Lab LAN und Cloud), alle 1201 Druckerprofile wurden mit der echten Orca-CLI gesliced. Am echten Centauri Carbon laufen Verbindung, Upload und Start; Klipper/Moonraker hat ein Nutzer am echten Drucker bestätigt. OctoPrint und PrusaLink sind nach deren offizieller API gebaut, Bambu Lab nach der öffentlich beschriebenen LAN-Schnittstelle, aber noch nicht an echten Druckern erprobt – Rückmeldungen gern als Issue.
- **Lizenz**: [GNU AGPL-3.0](LICENSE), wie OrcaSlicer. Aus dessen Quellcode stammen die Einstellungs-Metadaten und Übersetzungen. Enthalten ist außerdem [three.js](https://threejs.org) (MIT).
- **Danke** an das [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer)-Projekt und alle Mitwirkenden.
