# Fehlerbehebung

## Installation

| Problem | Ursache / Lösung |
|---|---|
| Repo hinzugefügt, aber **Orca Server erscheint nicht** | Store neu laden: *⋮ → Nach Updates suchen*. Hilft das nicht: unter *Einstellungen → System → Protokolle → Supervisor* nach „orca“ suchen. Unterstützt werden amd64 und aarch64 (Raspberry Pi 4/5 mit 64-Bit-HA-OS, mind. 4 GB RAM). 32-Bit-Systeme und Geräte mit 2 GB RAM (z. B. HA Green) reichen nicht. |
| Build bricht ab mit **`apt-get: not found`** | Das betraf eine alte Version (0.1.1). Aktualisieren, das Basis-Image ist jetzt fest Ubuntu 24.04. |
| **Kein „Aktualisieren“** sichtbar | Repository unter *⋮ → Repositorys* entfernen und neu hinzufügen. Die Daten bleiben erhalten. |
| App: **„Server nicht erreichbar“** | Adresse prüfen (`http://<HA-IP>:8765`, mit `http://` und Port). Läuft das Add-on? Ist das Handy im selben Netz bzw. per VPN verbunden? Ist ein Token gesetzt, muss er in der App eingetragen sein. Von unterwegs: [Fernzugriff](fernzugriff.md). |
| Meldung **„Anfrage von einer fremden Webseite abgelehnt“** | Ein eigener Reverse-Proxy ändert den `Host`-Header. Im Proxy den ursprünglichen Host weitergeben (nginx: `proxy_set_header Host $host;`). |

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

> Bei vielen dieser Fehler steht gleich ein Knopf mit der Lösung dabei, z. B. **Anordnen und neu slicen**.

## Einstellungen

| Problem | Lösung |
|---|---|
| **Prozessliste leer** | Seit 0.1.4 behoben (eigene Druckerprofile). Add-on aktualisieren. |
| Felder **leer** | Seit 0.1.3 zeigen nicht gesetzte Optionen den Orca-Standardwert. Aktualisieren. |
| Änderung **wirkt nicht** | In *Vorbereiten* **Das gilt für diesen Slice** öffnen: Dort steht, welcher Wert gilt und woher er kommt. Eine später angetippte Schnellwahl ersetzt dieselben Werte, **Zurückholen** stellt sie wieder her. Danach neu slicen. |

## Drucker

| Problem | Lösung |
|---|---|
| **„getrennt“** | IP prüfen, Drucker eingeschaltet und im Netz? Beim Centauri Carbon läuft die Kommunikation über Port **3030** (WebSocket + Upload) und **3000** (Suche, UDP). Andere Drucker: Moonraker 7125, OctoPrint und PrusaLink 80, Bambu 8883 und 990. Firewalls und VLANs müssen das erlauben. |
| **Suche findet nichts** | Die Suche nutzt einen Broadcast und funktioniert nur im selben Netzsegment. IP manuell eintragen. |
| **Kein Kamerabild** | Beim Centauri Carbon läuft die Kamera über Port 3031. PrusaLink und Bambu zeigen in der App kein Bild. Kurz warten und **↻ Neues Bild** antippen. Wenn sie nicht geht, direkt am Drucker prüfen. Gestartet wird trotzdem nur nach deiner Bestätigung. |
| **Start abgelehnt: Datei passt nicht zum Druckermodell** | Druckerprofil „Elegoo Centauri Carbon …“ verwenden. |
| **Start abgelehnt: Es läuft schon ein Druck** | Ein zweiter Start wird nie geschickt. Erst den laufenden Druck beenden oder abwarten. |
| **OctoPrint: „nicht mit dem Drucker verbunden“** | In OctoPrint links unter *Verbindung* auf **Verbinden** klicken. OctoPrint läuft, hat aber keine USB-Verbindung zum Drucker. |
| **Zugang abgelehnt** | API-Schlüssel (OctoPrint, Moonraker), Benutzer/Passwort (PrusaLink) oder Zugangscode (Bambu) neu eintragen: *Gerät → Drucker wechseln, Verbindung … → ✎ Verbindung*. |
| **Upload-Fehler** | Speicher am Drucker voll? Unter *Gerät → Dateien* alte Dateien löschen. |

## Benachrichtigungen kommen nicht

- Prüfen, ob in der Add-on-Konfiguration **Benachrichtigung** gesetzt ist, und unter *Entwicklerwerkzeuge → Aktionen* testen, ob der Dienst funktioniert.
- Das Add-on muss nach einer Änderung der Konfiguration **neu gestartet** werden.

## Protokolle

- Add-on-Protokoll: *Einstellungen → Apps → Orca Server → Protokoll*
- Slice-Protokoll: wird bei Fehlern in der App angezeigt, die Rohdaten liegen unter `/data/jobs/<id>/job.json`.

## „liegt im gesperrten Bereich der Platte“

Manche Drucker haben eine Sperrfläche (beim Centauri Carbon vorne rechts, bei anderen ein Streifen oder der Rand, in der Ansicht rot). Teil verschieben oder „Anordnen“ tippen.

Geprüft wird die echte Grundfläche des Teils (die Hülle um alle Punkte), nicht das Rechteck um das Teil. Bei sehr großen Teilen, die fast die ganze Platte füllen, hilft „Anordnen“ oft nicht (es lässt 5 mm Rand). Dann den Hinweis im Vorab-Check nutzen: „Verschieben oder drehen“ legt das Teil dorthin, wo es die Fläche nicht berührt. Gibt es keinen Platz, bleibt nur Verkleinern, Schneiden oder anders Hinlegen. Ein Rand (Brim), der über die Platte oder die gesperrte Fläche ragt, lässt sich mit „Rand ausschalten“ abstellen. „In die Mitte legen“ und „Anordnen“ ändern die Größe nie, nur „Passend verkleinern“.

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
