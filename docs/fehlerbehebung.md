# Fehlerbehebung

## Installation

| Problem | Ursache / Lösung |
|---|---|
| Repo hinzugefügt, aber **Orca Server erscheint nicht** | Store neu laden: *⋮ → Nach Updates suchen*. Hilft das nicht: unter *Einstellungen → System → Protokolle → Supervisor* nach „orca“ suchen. Unterstützt werden amd64 und aarch64 (Raspberry Pi 4/5 mit 64-Bit-HA-OS, mind. 4 GB RAM). 32-Bit-Systeme und Geräte mit 2 GB RAM (z. B. HA Green) reichen nicht. |
| Build bricht ab mit **`apt-get: not found`** | Das betraf eine alte Version (0.1.1). Aktualisieren, das Basis-Image ist jetzt fest Ubuntu 24.04. |
| **Kein „Aktualisieren“** sichtbar | Repository unter *⋮ → Repositorys* entfernen und neu hinzufügen. Die Daten bleiben erhalten. |
| App: **„Server nicht erreichbar“** | Adresse prüfen (`http://<HA-IP>:8765`, mit `http://` und Port). Läuft das Add-on? Ist das Handy im selben Netz bzw. per VPN verbunden? Ist ein Token gesetzt, muss er in der App eingetragen sein. Von unterwegs: [Fernzugriff](fernzugriff.md). |

## Slicen – Fehlermeldungen von OrcaSlicer

Die App übersetzt die Fehlercodes der Orca-CLI. Häufige Meldungen:

| Meldung | Lösung |
|---|---|
| **Objektkollision bei „Objekt für Objekt“** (Code 193 / −63) | Teile weiter auseinander (siehe Abstandsbereiche) oder *Prozess › Sonstiges › Druckreihenfolge* auf **Nach Ebene**. Teile höher als 36 mm: Nur eines davon ist erlaubt. |
| **Objekte überschneiden sich** (−64) | Teile auseinanderschieben oder **Anordnen**. |
| **Ein Objekt ragt über den Rand** (−52) | Teil auf die Platte schieben, kleiner skalieren oder **Anordnen**. |
| **Nichts zu slicen** (−50) | Kein Teil liegt vollständig auf der aktiven Platte. |
| **Filament passt nicht zur Druckplatte** (−61) | Für den gewählten Plattentyp ist im Filamentprofil keine Betttemperatur eingetragen. Anderen Plattentyp wählen oder die Temperatur im Filamentprofil setzen. |
| **Einstellungen im Vasenmodus nicht erlaubt** (−65) | Im Vasenmodus sind z. B. mehrere Wände oder Füllung nicht möglich. |
| **Einige Slice-Einstellungen sind ungültig** (−51) | Zuletzt geänderte Werte prüfen und mit ↺ zurücksetzen. |
| **Zu wenig Arbeitsspeicher** (−14) | Modell vereinfachen oder weniger Teile pro Platte. |

## Einstellungen

| Problem | Lösung |
|---|---|
| **Prozessliste leer** | Seit 0.1.4 behoben (eigene Druckerprofile). Add-on aktualisieren. |
| Felder **leer** | Seit 0.1.3 zeigen nicht gesetzte Optionen den Orca-Standardwert. Aktualisieren. |
| Änderung **wirkt nicht** | Ist ein Schnellwahl-Modus aktiv? Dann gilt dessen Basisprofil, und Profiländerungen werden ignoriert. Auf **Profil** stellen. |

## Drucker

| Problem | Lösung |
|---|---|
| **„getrennt“** | IP prüfen, Drucker eingeschaltet und im Netz? Die Kommunikation läuft über Port **3030** (WebSocket + Upload) und **3000** (Suche, UDP). Firewalls und VLANs müssen das erlauben. |
| **Suche findet nichts** | Die Suche nutzt einen Broadcast und funktioniert nur im selben Netzsegment. IP manuell eintragen. |
| **Kein Kamerabild** | Die Kamera läuft über Port 3031 des Druckers. Kurz warten und **↻ Neues Bild** antippen. Wenn sie nicht geht, direkt am Drucker prüfen. Gestartet wird trotzdem nur nach deiner Bestätigung. |
| **Start abgelehnt: Datei passt nicht zum Druckermodell** | Druckerprofil „Elegoo Centauri Carbon …“ verwenden. |
| **Upload-Fehler** | Speicher am Drucker voll? Unter *Gerät → Dateien* alte Dateien löschen. |

## Benachrichtigungen kommen nicht

- Prüfen, ob in der Add-on-Konfiguration **Benachrichtigung** gesetzt ist, und unter *Entwicklerwerkzeuge → Aktionen* testen, ob der Dienst funktioniert.
- Das Add-on muss nach einer Änderung der Konfiguration **neu gestartet** werden.

## Protokolle

- Add-on-Protokoll: *Einstellungen → Apps → Orca Server → Protokoll*
- Slice-Protokoll: wird bei Fehlern in der App angezeigt, die Rohdaten liegen unter `/data/jobs/<id>/job.json`.

## „liegt im gesperrten Bereich der Platte“

Manche Drucker haben eine Sperrfläche (beim Centauri Carbon vorne rechts, in der Ansicht grau). Teil verschieben oder „Anordnen“ tippen.

## „Sperrzone wird nicht eingehalten – nicht gedruckt“

Der fertige G-Code würde durch eine von dir gezeichnete Sperrzone fahren. Die Meldung nennt den Grund:
- **Startcode/Spüllinie** des Druckers läuft dort (beim Centauri Carbon vorne in der Mitte und am linken Rand): Das liegende Teil dorthin schieben, wo der Startcode nicht hinfährt.
- **Kein Weg außen herum**: Die Zone teilt die Platte (z. B. von vorne bis hinten). Zone kleiner zeichnen oder alle neuen Teile auf eine Seite legen.
- **Gedruckt in der Zone** (Skirt): Skirt ausschalten.

## „liegt in der Sperrzone“

Ein neues Teil liegt in deiner Sperrzone oder näher als 5 mm daran. Verschieben oder „Anordnen“ tippen.

## „Druckwege verschiedener Teile kommen sich in die Quere“

Zwei Teile überlappen sich oder stehen zu dicht. Auseinanderschieben oder „Anordnen“.

## Orca Cloud: „Anmeldung abgelaufen“ / „nicht erreichbar“

Neu anmelden (*Einstellungen → ⇅ PC/Cloud*). „Nicht erreichbar“ heißt: Home Assistant hat gerade kein Internet, oder Orca hat seine Cloud geändert. Der Datei-Import funktioniert unabhängig davon.
