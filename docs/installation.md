# Installation & Einrichtung

## Voraussetzungen

| Was | Anforderung |
|---|---|
| Home Assistant | **Home Assistant OS** oder Supervised (Add-ons/Apps müssen verfügbar sein) |
| Hardware | **amd64 / x86-64** (Intel NUC, Mini-PC, VM) **oder aarch64**: Raspberry Pi 4/5 mit **64-Bit**-HA-OS und mind. **4 GB RAM** (8 GB empfohlen). Nicht unterstützt: 32-Bit-Systeme, Pi 3 und kleiner, HA Green/Yellow mit 2 GB. |
| Speicher | ca. 2,5 GB Platz für das Add-on-Image (ab 0.9.0 lädt Home Assistant ein fertiges Image, statt das Add-on selbst zu bauen; Updates sind dadurch einfacher und schneller), 2–4 GB freier RAM beim Slicen großer Modelle. Genaue Werte je App: [Ressourcen](ressourcen.md) |
| Drucker | Jeder Drucker, den OrcaSlicer kennt. Direkt ansteuerbar: Elegoo Centauri Carbon (SDCP), Klipper/Moonraker, OctoPrint, PrusaLink, Bambu Lab im LAN-Modus (Test, siehe [Bambu Lab](bambu.md)). Andere: slicen + G-Code herunterladen. |
| Handy | Android 8 oder neuer (für die App). Alternativ jeder Browser. |

## 1. Add-on „Orca Server“ installieren

1. In Home Assistant: **Einstellungen → Apps** (ältere Versionen: *Add-ons*) → **App-Store**.
2. Oben rechts **⋮ → Repositorys** öffnen und `https://github.com/bastiglaser/orca-mobile` hinzufügen.
3. Zurück im Store **⋮ → Nach Updates suchen**. Unter „Orca Mobile Add-ons“ erscheinen **Orca Server** (stabil, empfohlen) und **Orca Server (Beta)** (neueste Funktionen, häufige Updates, Port 8766). Für den Alltag „Orca Server“ wählen.
4. **Installieren** antippen. Home Assistant baut das Add-on jetzt auf deinem Rechner. Dabei werden Ubuntu-Pakete, OrcaSlicer 2.5.3 (passend für Intel/AMD oder ARM) und die Profile aller Hersteller geladen. Das dauert **5–10 Minuten**, auf dem Raspberry Pi auch **20–30 Minuten**, selbst wenn sich zwischendurch nichts bewegt.
5. **Starten**. Optional „Beim Booten starten“ und „In Seitenleiste anzeigen“ aktivieren.

Die Oberfläche ist danach erreichbar:
- in der HA-Seitenleiste unter **„Orca“**
- direkt im Netzwerk unter **`http://<HA-IP>:8765`**, das ist die Adresse für die Android-App

### Konfiguration des Add-ons

| Option | Bedeutung |
|---|---|
| **Drucker** | Liste deiner Drucker (beliebig viele, siehe unten). Drucker lassen sich auch in der App anlegen. |
| **Drucker-IP** | Veraltet (Version 0.2). Nur für einen einzelnen Centauri Carbon – bitte „Drucker“ verwenden. |
| **Aufträge aufbewahren (Tage)** | Ältere Slice-Ergebnisse werden automatisch gelöscht (Standard 14 Tage). |
| **Zugangs-Token** | Optional. Wenn gesetzt, braucht jeder Zugriff über Port 8765 diesen Token (in der App beim Einrichten eintragen). Der Zugriff über die HA-Seitenleiste funktioniert immer. **Empfohlen**, wenn andere Personen in deinem Netzwerk sind: Ohne Token kann jedes Gerät im Netz Orca bedienen. Port 8765 nie im Router ins Internet freigeben, für unterwegs gibt es [Fernzugriff](fernzugriff.md). |
| **Benachrichtigung** | HA-Dienst für Meldungen wie „Druck fertig – Platte abräumen“, z. B. `notify.mobile_app_pixel_9_pro`. Standard: `persistent_notification.create` (Meldung erscheint in HA unter Benachrichtigungen). |

> **Tipp:** Den Namen deines Handy-Dienstes findest du unter *Entwicklerwerkzeuge → Aktionen*. Suche dort nach „notify.mobile_app“.

#### Drucker in der Konfiguration eintragen

Unter *Konfiguration → Drucker* (bzw. *⋮ → Als YAML bearbeiten*):

```yaml
printers:
  - name: Centauri Carbon
    type: sdcp                 # Elegoo Centauri Carbon
    host: 192.168.1.50
    vendor: Elegoo
    profile: Elegoo Centauri Carbon 0.4 nozzle
  - name: Voron
    type: moonraker            # Klipper
    host: 192.168.1.60         # Port 7125 wird ergänzt
    api_key: ""                # nur falls in Moonraker aktiviert
    vendor: Voron
    profile: Voron 2.4 350 0.4 nozzle
  - name: Prusa MK4
    type: prusalink
    host: 192.168.1.70
    user: maker
    password: "PASSWORT"       # am Drucker: Einstellungen → Netzwerk → PrusaLink
    vendor: Prusa
    profile: Prusa MK4 0.4 nozzle
  - name: Bambu X1C
    type: none                 # nur slicen, G-Code herunterladen
    vendor: BBL
    profile: Bambu Lab X1 Carbon 0.4 nozzle
```

| Feld | Bedeutung |
|---|---|
| `name` | frei wählbar, erscheint in der App |
| `type` | `sdcp` (Elegoo Centauri Carbon), `moonraker` (Klipper), `octoprint`, `prusalink`, `bambu` (Bambu Lab LAN, siehe [bambu.md](bambu.md)), `none` (nur slicen) |
| `host` | IP oder Adresse (bei OctoPrint gern mit `http://…`) |
| `api_key` | Moonraker (falls aktiviert) / OctoPrint (*Einstellungen → API*) |
| `user`, `password` | PrusaLink; bei `bambu`: Seriennummer und Zugangscode |
| `vendor` | Hersteller wie in OrcaSlicer: `Elegoo`, `BBL` (Bambu Lab), `Prusa`, `Creality`, `Voron`, `Qidi`, `Sovol`, `Anycubic` … |
| `profile` | Name des Orca-Druckerprofils – am einfachsten im Assistenten der App nachsehen |

Drucker aus der Konfiguration sind in der App mit „aus HA-Konfiguration“ markiert und dort nicht änderbar.

## 2. Android-App installieren

1. Am Handy die Seite [Releases → „Orca Mobile App (neuester Build)“](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest) öffnen.
2. **OrcaMobile.apk** herunterladen und öffnen. Beim ersten Mal fragt Android, ob der Browser Apps installieren darf: erlauben.
3. App starten und die **Server-Adresse** eintragen, z. B. `http://192.168.1.10:8765`. Hast du einen Token gesetzt, trägst du ihn mit ein.
4. Die Server-Adresse änderst du später, indem du in der App **oben links auf das Logo** tippst.
5. Updates der App kommen danach über das Add-on, siehe [Updates](#updates).

**Ohne App:** Die Oberfläche funktioniert auch im Handy-Browser (Chrome: *⋮ → Zum Startbildschirm hinzufügen*).

## 3. Drucker einrichten

Beim **ersten Start** erscheint der Einrichtungsassistent:

1. **Hersteller** wählen (die beliebtesten stehen oben, alle anderen darunter, mit Suche).
2. **Modell und Düse** wählen, z. B. „Voron 2.4 350 · 0.4 mm“.
3. **Verbindung**: Elegoo (mit Netzwerksuche), Klipper/Moonraker, OctoPrint, PrusaLink, Bambu Lab (LAN) oder „nur slicen“. Mit **Verbindung testen** prüfst du die Angaben, dann **Fertig**.

Was mit welcher Verbindung geht: [Welcher Drucker kann was?](drucker.md). Bei PrusaLink findet Orca Mobile den Speicher selbst (USB-Stick am MK4/CORE One, SD-Ordner am Raspberry Pi).

Weitere Drucker: oben rechts auf den **Druckernamen** tippen → **＋ Drucker hinzufügen**. Dort wechselst du auch zwischen deinen Druckern. Jeder Drucker merkt sich seine Profile, Filamente und seine Warteschlange.

> Dem Drucker in deinem Router am besten eine **feste IP** geben (DHCP-Reservierung).

## 4. Empfohlene Ersteinrichtung

1. **Bild der leeren Platte speichern**: Platte leer räumen, dann unter **Aufträge → „Aktuelles Bild als ‚leere Platte‘ speichern“** antippen. Danach zeigt dir die App vor jedem Start, ob die Platte wieder so aussieht (siehe [Warteschlange & Sicherheit](warteschlange.md)).
2. **Benachrichtigung** in der Add-on-Konfiguration eintragen.
3. **Eigenes Prozessprofil** anlegen (siehe [Einstellungen](einstellungen.md)).
4. Für jedes Filament einmal **Fluss und Pressure Advance kalibrieren** (siehe [Kalibrierung](kalibrierung.md)).

## Updates

Die stabile Version „Orca Server“ bekommt nur gesammelte, getestete Updates. Wer neue Funktionen sofort möchte, installiert zusätzlich „Orca Server (Beta)“ – sie läuft auf Port 8766 mit eigenen Daten, ohne die stabile Version zu stören.

**Add-on:** *Einstellungen → Apps → App-Store → ⋮ → Nach Updates suchen*, dann *Orca Server → Aktualisieren*. Deine Profile, Modelle, Aufträge und Einstellungen bleiben erhalten, weil sie unter `/data` liegen. Sie sind auch in HA-Backups enthalten.

**App:** Die Oberfläche kommt immer aktuell vom Add-on, auch alle neuen Funktionen. Ändert sich die App selbst (selten), **kommt das Update über das Add-on**: Beim Öffnen erscheint einmal „Neue Version der Orca-Mobile-App verfügbar“ → **⬇ Laden** → oben auf die Benachrichtigung **„Orca Mobile – neue Version“** tippen → **Aktualisieren/Installieren**. Einstellungen und Anmeldung bleiben erhalten.

Die App selbst darf bewusst **keine** Apps installieren. Diese Berechtigung lässt Google Play Protect vor einer „schädlichen App“ warnen. Darum installierst du über die Download-Benachrichtigung. Kommt trotzdem eine Play-Protect-Warnung: Orca Mobile ist quelloffen und wird von GitHub aus diesem Repository gebaut. **„Trotzdem installieren“** ist unbedenklich.

> ⚠ **Einmalig von Hand:** Das Selbst-Update gibt es ab der App, die mit **Orca Server 0.8.3** erschienen ist. Ist bei dir eine ältere App installiert, meldet das Add-on „Neue Orca-Mobile-App verfügbar“ und führt dich zur [Release-Seite](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest). Dort einmal **OrcaMobile.apk** laden und über die alte App installieren. Danach geht es immer von selbst.

Falls kein Update erscheint: Das Repository unter *⋮ → Repositorys* entfernen und neu hinzufügen.

## Deinstallation

Add-on deinstallieren entfernt auch alle gespeicherten Daten (Profile, Modelle, Aufträge). Wenn du sie behalten willst, mach vorher ein HA-Backup.
