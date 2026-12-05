# Orca Server

Dieses Add-on betreibt **OrcaSlicer 2.5.3** als Server für die Android-App **Orca Mobile** und für die Weboberfläche in der Seitenleiste. Es ist für den **Elegoo Centauri Carbon** gedacht (mit und ohne Canvas).

Ausführliche Anleitung: https://github.com/bastiglaser/orca-mobile/tree/main/docs

## Zugriff

- HA-Seitenleiste **„Orca“** (Ingress, ohne Token)
- Browser oder Android-App: `http://<HA-IP>:8765`
- Android-App: APK unter https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest

## Konfiguration

| Option | Bedeutung |
|---|---|
| **Drucker-IP** | IP des Centauri Carbon. Lässt sich auch in der App unter *Gerät* setzen, dort gibt es auch eine Suche. |
| **Zugangs-Token** | optional. Ist er gesetzt, braucht jeder Zugriff über Port 8765 diesen Token, auch die App. Empfohlen, wenn das Netz nicht nur dir gehört. |
| **Benachrichtigung** | HA-Dienst für „Druck fertig – Platte abräumen“, z. B. `notify.mobile_app_mein_handy`. Standard: `persistent_notification.create` |

Nach einer Änderung das Add-on neu starten.

## Sicherheit

Orca Mobile startet **niemals automatisch** einen Druck. Jeder Start, auch aus der Warteschlange, braucht deine Bestätigung, dass die Platte laut Kamerabild leer ist. Der Server erzwingt das.

## Daten

Eigene Profile, Modelle, Slice-Ergebnisse, Warteschlange und Statistik liegen unter `/data` und sind in HA-Backups enthalten.

## Netzwerk

Das Add-on nutzt das Host-Netzwerk, damit die Drucker-Suche (UDP-Broadcast, Port 3000) funktioniert. Zum Drucker werden die Ports 3030 (Steuerung/Upload) und 3031 (Kamera) genutzt.

## Hinweis

Inoffizielles Projekt, weder mit OrcaSlicer noch mit Elegoo verbunden. Lizenz: AGPL-3.0, Quellcode: https://github.com/bastiglaser/orca-mobile
