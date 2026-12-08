> **Beta-Version**: bekommt neue Funktionen zuerst und wird öfter aktualisiert. Sie läuft auf **Port 8766** mit eigenen Daten und kann parallel zur stabilen Version „Orca Server“ (Port 8765) installiert sein. Für den Alltag die stabile Version nehmen.

# Orca Server

Dieses Add-on betreibt **OrcaSlicer 2.5.3** als Server für die Android-App **Orca Mobile** und für die Weboberfläche in der Seitenleiste. Es unterstützt **alle Drucker, die OrcaSlicer kennt** – direkt ansteuerbar sind Elegoo Centauri Carbon (SDCP, mit Canvas), Klipper/Moonraker, OctoPrint, PrusaLink und (neu, noch ungetestet) Bambu Lab im LAN-Modus. Läuft auf amd64 und aarch64 (Raspberry Pi 4/5, 64 Bit, mind. 4 GB RAM).

Handbuch: https://github.com/bastiglaser/orca-mobile/blob/main/docs/README.md
- Schnellstart: https://github.com/bastiglaser/orca-mobile/blob/main/docs/schnellstart.md
- Wo finde ich …? (alle Funktionen mit Weg in der App): https://github.com/bastiglaser/orca-mobile/blob/main/docs/wo-finde-ich.md

## Zugriff

- HA-Seitenleiste **„Orca Beta“** (Ingress, ohne Token). Sichtbar für alle Home-Assistant-Benutzer, auch ohne Admin-Rechte (z. B. Wandtablet). Wer drucken darf, steuerst du also über die HA-Benutzer
- Browser oder Android-App: `http://<HA-IP>:8766`
- Android-App: APK unter https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest

### Von unterwegs

- **Tailscale** (Add-on „Tailscale“ in HA, Handy im selben Tailnet): Browser oder Android-App mit `http://<Tailscale-Name-von-HA>:8766` (oder `http://100.x.y.z:8766`). Nichts weiter einzustellen.
- **Nabu Casa / HA-Link**: im Browser oder in der Home-Assistant-App die Seitenleiste **„Orca Beta“** öffnen. In der Android-App Orca Mobile: im Browser über Nabu Casa „Orca Beta“ öffnen, die Adresse kopieren (sieht aus wie `https://xxxx.ui.nabu.casa/1a2b3c4d_orca_server_beta`), in der App als Server-Adresse eintragen (Token leer lassen) und einmal bei Home Assistant anmelden.
- Anmeldung über die echte HA-Anmeldeseite, auch mit **Zwei-Faktor**. Nur **HA-Administratoren** dürfen das Add-on öffnen.
- Port 8766 **nicht** im Router freigeben – dafür sind Tailscale und Nabu Casa da.
- Ausführlich: https://github.com/bastiglaser/orca-mobile/blob/main/docs/fernzugriff.md

## Konfiguration

| Option | Bedeutung |
|---|---|
| **Drucker** | Liste deiner Drucker: `name`, `type` (`sdcp`, `moonraker`, `octoprint`, `prusalink`, `bambu`, `none`), `host`, ggf. `api_key` bzw. `user`/`password` (bei `bambu`: Seriennummer/Zugangscode), optional `vendor` und `profile` (Orca-Druckerprofil). Beispiel siehe Anleitung „Installation“. Drucker lassen sich auch in der App anlegen (Einrichtungsassistent). |
| **Drucker-IP** | veraltet – nur ein einzelner Centauri Carbon (Version 0.2) |
| **Zugangs-Token** | optional. Ist er gesetzt, braucht jeder Zugriff über Port 8766 diesen Token, auch die App. Empfohlen, wenn das Netz nicht nur dir gehört. |
| **Aufträge aufbewahren (Tage)** | Standard 14. Ältere Slice-Ergebnisse werden automatisch gelöscht (nicht die in der Warteschlange und nicht die letzten drei). Modelle, die auf keiner Platte liegen und so lange (mind. 7 Tage) nicht benutzt wurden, ebenso. |
| **Orca-CAD-Adresse** | nur nötig, wenn das optionale Add-on „Orca CAD“ auf einem anderen Gerät läuft (z. B. `http://192.168.1.10:8767`). Läuft es auf demselben Gerät, wird es automatisch gefunden und Orca Mobile zeigt **＋ → 🧱 Bauen (Orca CAD)**. |
| **Benachrichtigung** | HA-Dienst für „Druck fertig – Platte abräumen“, z. B. `notify.mobile_app_mein_handy`. Standard: `persistent_notification.create` |

Nach einer Änderung das Add-on neu starten.

## Sicherheit

Orca Mobile startet **niemals automatisch** einen Druck – bei keinem Drucker. Jeder Start, auch aus der Warteschlange, braucht deine Bestätigung, dass die Platte leer ist (mit Kamerabild, wenn der Drucker eine Kamera hat). Der Server erzwingt das.

## Ressourcen

- OrcaSlicer läuft **nur während des Slicens** (mit niedriger CPU-/IO-Priorität) und beendet sich danach; immer nur ein Slice gleichzeitig.
- Im Leerlauf braucht der Server etwa 100 MB RAM. Modelle werden nur bei Bedarf geladen (höchstens 6 gleichzeitig im Speicher).
- Nach dem Slicen bleiben nur G-Code, Vorschau und Auftragsdaten; Zwischendateien werden gelöscht.
- Speicherbelegung und „Aufräumen“: in der App unter *Aufträge → Speicher*.

## Orca Cloud (Beta)

In der App unter *Einstellungen → ⇅ PC/Cloud* kannst du dich mit deinem Orca-Cloud-Konto anmelden und eigene Profile abgleichen. Gespeichert wird nur das Anmelde-Token in `/data/orca_cloud.json` (nicht das Passwort). Inoffiziell – nutzt denselben Weg wie OrcaSlicer am PC.

## NAS / Netzwerkspeicher

Bindet Home Assistant ein NAS ein (*Einstellungen → System → Speicher → Netzwerkspeicher*, Verwendung „Medien“ oder „Teilen“), lädt die App die STL/3MF/OBJ-Dateien direkt von dort (*＋ → 🗄️ Vom NAS*) und speichert 3MF, STL und G-Code dort (*Projekte & Export → Ziel NAS*, *Vorschau → 🗄️ Aufs NAS*). Das Add-on legt auf `/share` und `/media` nur neue Dateien/Ordner an, überschreibt nur nach Rückfrage und löscht nichts. Anleitung: docs/nas.md im Repository.

## Daten

Eigene Profile, Modelle, Slice-Ergebnisse, Warteschlange und Statistik liegen unter `/data` und sind in HA-Backups enthalten.

## Netzwerk

Das Add-on nutzt das Host-Netzwerk, damit die Elegoo-Suche (UDP-Broadcast, Port 3000) funktioniert. Ports zum Drucker: Elegoo 3030/3031, Moonraker 7125 (Kamera über den Webserver), OctoPrint/PrusaLink 80, Bambu Lab 8883 (MQTT) und 990 (FTPS).

## Hinweis

Inoffizielles Projekt, weder mit OrcaSlicer noch mit Elegoo verbunden. Lizenz: AGPL-3.0, Quellcode: https://github.com/bastiglaser/orca-mobile
