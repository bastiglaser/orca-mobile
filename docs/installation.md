# Installation & Einrichtung

## Voraussetzungen

| Was | Anforderung |
|---|---|
| Home Assistant | **Home Assistant OS** oder Supervised (Add-ons/Apps müssen verfügbar sein) |
| Hardware | **amd64 / x86-64** (Intel NUC, Mini-PC, VM). Raspberry Pi und HA Green (ARM) werden **nicht** unterstützt, weil OrcaSlicer für Linux nur für x86-64 erscheint. |
| Speicher | ca. 2 GB Platz für das Add-on-Image, 2–4 GB freier RAM beim Slicen großer Modelle |
| Drucker | Elegoo Centauri Carbon (CC1) im selben Netzwerk, optional mit Canvas |
| Handy | Android 8 oder neuer (für die App). Alternativ jeder Browser. |

## 1. Add-on „Orca Server“ installieren

1. In Home Assistant: **Einstellungen → Apps** (ältere Versionen: *Add-ons*) → **App-Store**.
2. Oben rechts **⋮ → Repositorys** öffnen und `https://github.com/bastiglaser/orca-mobile` hinzufügen.
3. Zurück im Store **⋮ → Nach Updates suchen**. Unter „Orca Mobile Add-ons“ erscheint **Orca Server**.
4. **Installieren** antippen. Home Assistant baut das Add-on jetzt auf deinem Rechner. Dabei werden Ubuntu-Pakete, OrcaSlicer 2.5.3 und die Profile geladen. Das dauert **5–10 Minuten**, auch wenn sich zwischendurch nichts bewegt.
5. **Starten**. Optional „Beim Booten starten“ und „In Seitenleiste anzeigen“ aktivieren.

Die Oberfläche ist danach erreichbar:
- in der HA-Seitenleiste unter **„Orca“**
- direkt im Netzwerk unter **`http://<HA-IP>:8765`**, das ist die Adresse für die Android-App

### Konfiguration des Add-ons

| Option | Bedeutung |
|---|---|
| **Drucker-IP** | IP-Adresse des Centauri Carbon. Kann auch in der App gesetzt werden. |
| **Zugangs-Token** | Optional. Wenn gesetzt, braucht jeder Zugriff über Port 8765 diesen Token (in der App beim Einrichten eintragen). Der Zugriff über die HA-Seitenleiste funktioniert immer. **Empfohlen**, wenn andere Personen in deinem Netzwerk sind. |
| **Benachrichtigung** | HA-Dienst für Meldungen wie „Druck fertig – Platte abräumen“, z. B. `notify.mobile_app_pixel_9_pro`. Standard: `persistent_notification.create` (Meldung erscheint in HA unter Benachrichtigungen). |

> **Tipp:** Den Namen deines Handy-Dienstes findest du unter *Entwicklerwerkzeuge → Aktionen*. Suche dort nach „notify.mobile_app“.

## 2. Android-App installieren

1. Am Handy die Seite [Releases → „Orca Mobile App (neuester Build)“](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest) öffnen.
2. **OrcaMobile.apk** herunterladen und öffnen. Beim ersten Mal fragt Android, ob der Browser Apps installieren darf: erlauben.
3. App starten und die **Server-Adresse** eintragen, z. B. `http://192.168.1.10:8765`. Hast du einen Token gesetzt, trägst du ihn mit ein.
4. Die Server-Adresse änderst du später, indem du in der App **oben links auf das Logo** tippst.

**Ohne App:** Die Oberfläche funktioniert auch im Handy-Browser (Chrome: *⋮ → Zum Startbildschirm hinzufügen*).

## 3. Drucker verbinden

1. In der App unten auf **Gerät** tippen.
2. Die IP-Adresse eintragen und **Verbinden** antippen, oder auf **Suchen** tippen. Die Suche findet Drucker per Broadcast im selben Netzwerk.
3. Oben rechts erscheint „verbunden“ mit dem Druckerstatus.

> Dem Drucker in deinem Router am besten eine **feste IP** geben (DHCP-Reservierung).

## 4. Empfohlene Ersteinrichtung

1. **Bild der leeren Platte speichern**: Platte leer räumen, dann unter **Aufträge → „Aktuelles Bild als ‚leere Platte‘ speichern“** antippen. Danach zeigt dir die App vor jedem Start, ob die Platte wieder so aussieht (siehe [Warteschlange & Sicherheit](warteschlange.md)).
2. **Benachrichtigung** in der Add-on-Konfiguration eintragen.
3. **Eigenes Prozessprofil** anlegen (siehe [Einstellungen](einstellungen.md)).
4. Für jedes Filament einmal **Fluss und Pressure Advance kalibrieren** (siehe [Kalibrierung](kalibrierung.md)).

## Updates

**Add-on:** *Einstellungen → Apps → App-Store → ⋮ → Nach Updates suchen*, dann *Orca Server → Aktualisieren*. Deine Profile, Modelle, Aufträge und Einstellungen bleiben erhalten, weil sie unter `/data` liegen. Sie sind auch in HA-Backups enthalten.

**App:** Neue APK von der Release-Seite installieren. Das ist nur nötig, wenn sich an der App selbst etwas ändert. Die Oberfläche kommt immer aktuell vom Server.

Falls kein Update erscheint: Das Repository unter *⋮ → Repositorys* entfernen und neu hinzufügen.

## Deinstallation

Add-on deinstallieren entfernt auch alle gespeicherten Daten (Profile, Modelle, Aufträge). Wenn du sie behalten willst, mach vorher ein HA-Backup.
