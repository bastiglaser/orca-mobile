# Bambu Lab im LAN-Modus (Test)

> ⚠️ **Neu und noch nicht am echten Drucker getestet.** Die Anbindung ist nach der öffentlich beschriebenen LAN-Schnittstelle der Bambu-Drucker gebaut und mit einem Simulator geprüft. Wer einen Bambu-Drucker hat: Rückmeldung gern als [Issue](https://github.com/bastiglaser/orca-mobile/issues), am besten mit Modell und Firmware-Version.

Orca Mobile kann Bambu-Drucker (X1, P1, A1, H2, P2 …) direkt im Heimnetz ansteuern, **ohne Bambu-Cloud** und **ohne das „Bambu Network Plugin“**:

| Was | Wie |
|---|---|
| Datei senden | per FTPS (Port 990). Der G-Code wird dabei wie bei Bambu Studio in eine `.gcode.3mf` verpackt |
| Druck starten, Pause, Weiter, Stopp, Licht | per MQTT (Port 8883) |
| Status (Zustand, Fortschritt, Schicht, Restzeit, Temperaturen) | per MQTT |
| AMS-Fächer (Typ, Farbe, Rest in %) | im Fenster ⚙ Drucker-Details und bei „Filamente vom Drucker“ |
| Dateien auf der SD-Karte ansehen, drucken, löschen | per FTPS |
| Kamera | **noch nicht** |

Auch bei Bambu gilt: **Es wird nie automatisch gedruckt.** Vor jedem Start bestätigst du, dass die Platte leer ist.

## 1. Am Drucker einschalten

Am Drucker-Display unter **Einstellungen → WLAN / Netzwerk** (je nach Modell etwas anders benannt):

1. **„Nur LAN“ (LAN Only Mode)** einschalten.
2. **„Entwicklermodus“ (Developer Mode)** einschalten. Bei neuerer Firmware lässt der Drucker fremde Programme sonst nicht steuern. Ältere Firmware hat den Schalter nicht, dort reicht „Nur LAN“.
3. Auf derselben Seite **IP-Adresse** und **Zugangscode** (Access Code, 8 Zeichen) ablesen.
4. Die **Seriennummer** steht unter **Einstellungen → Gerät** (oder auf dem Typenschild), z. B. `01P00A…`.

> Hinweis: Im Modus „Nur LAN“ ist der Drucker nicht mehr mit der Bambu-Cloud und der Bambu-Handy-App verbunden. Das ist eine Einstellung am Drucker und lässt sich jederzeit zurückschalten. Am besten der IP-Adresse im Router eine feste Adresse geben.

## 2. In Orca Mobile einrichten

Drucker-Status oben rechts antippen → **＋ Neuer Drucker**:

1. Hersteller **BBL** (= Bambu Lab) wählen.
2. Modell und Düse wählen.
3. Verbindung **„Bambu Lab im LAN-Modus“** (ist schon vorausgewählt), dann **Adresse** (IP), **Seriennummer** und **Zugangscode** eintragen.
4. **Verbindung testen** → es sollte „Verbunden ✔ – Bambu Lab P1S: Bereit“ (o. ä.) kommen → **Fertig**.

Oder in der Add-on-Konfiguration:

```yaml
printers:
  - name: P1S
    type: bambu
    host: 192.168.1.70
    user: "01P00A000000000"     # Seriennummer
    password: "12345678"        # Zugangscode vom Drucker-Display
    vendor: BBL
    profile: "Bambu Lab P1S 0.4 nozzle"
```

## 3. Drucken

Wie bei jedem anderen Drucker: slicen → **▶ Drucken** → Platte bestätigen. Die Häkchen **Nivellieren** und **Zeitraffer** werden an den Drucker weitergegeben.

**AMS:** Ist ein AMS mit Spulen erkannt, druckt der Drucker daraus. Die Zuordnung ist fest: **Filament 1 = AMS-Fach 1, Filament 2 = Fach 2** usw. Lege die Filamente in Orca Mobile also in derselben Reihenfolge an, wie sie im AMS stecken. Ohne AMS wird von der externen Spule gedruckt.

## Drucken OHNE Entwicklermodus – über dein Bambu-Konto (Cloud, empfohlen)

Neuere Bambu-Firmware lehnt selbst signierte Druckbefehle ab (Fehler am Drucker: „Überprüfung des MQTT-Befehls fehlgeschlagen“, HMS 0500-0500-0001-0007) – das ist auch in der Community nicht zuverlässig gelöst. Der verlässliche Weg ist der, den auch **Bambu Handy** nutzt: **Anmeldung über dein Bambu-Konto**. Der Drucker bleibt im **normalen Cloud-Modus** (kein Entwicklermodus, die Companion-App läuft weiter), und **Bambus Cloud signiert den Druckbefehl selbst**.

**So geht's:**
1. Drucker-Status → beim Bambu-Drucker auf **✎ Bearbeiten** (oder einen neuen Drucker anlegen), bei **Verbindung** „**Bambu Lab über Cloud-Konto**“ wählen.
2. **E-Mail + Passwort** des Bambu-Kontos eingeben, Region (Europa/USA oder China), **Anmelden**. Verlangt das Konto einen **Code per E-Mail**, diesen eingeben.
3. Den eigenen **Drucker aus dem Konto** auswählen – fertig. Der Zugangs-Token wird **lokal** wie ein Passwort gespeichert (keine Dauerverbindung nötig).

> In diesem Schritt funktionieren **Anmeldung und Live-Status** über die Cloud. Der **Cloud-Druckstart** (Datei in die Cloud laden und starten) folgt im nächsten Update.
>
> Hinweise: Es wird **kein geschlossenes Bambu-Plugin** verwendet – alles ist eigener, offener Code. Es ist dein **eigenes Konto und dein eigener Drucker**; die inoffizielle Cloud-Schnittstelle ist eine **Grauzone** (Nutzung auf eigene Verantwortung). Firmware-/Cloud-Änderungen seitens Bambu können den Weg beeinflussen.

## Drucken OHNE Entwicklermodus per Signatur (LAN, experimentell)

> ⚠️ **Für Fortgeschrittene und noch nicht am echten Drucker bestätigt.** Hinweis: Auf aktueller Firmware wird die Signatur derzeit abgelehnt – nutze besser den **Cloud-Weg oben**. Dieser Abschnitt bleibt für ältere Firmware und Neugierige.

Neuere Bambu-Firmware nimmt Druckaufträge nur an, wenn am Drucker der Entwicklermodus (= „Nur LAN“) an ist – **oder** wenn der Druckbefehl kryptografisch **signiert** ist. Mit Signatur bleibt die Cloud/App nutzbar.

**Was du dafür brauchst:** zwei Schlüsseldateien, die zu deinem Bambu-Konto gehören:
- `slicer_key.pem` – privater Slicer-Schlüssel
- `slicer_cert.pem` – zugehöriges Zertifikat

> Diese Dateien werden aus **Lizenzgründen nicht mit dem Add-on ausgeliefert**. Du stellst sie selbst bereit (sie gehören zu deinem eigenen Bambu-Login). Lege sie nie in ein öffentliches Repository.

### Woher bekomme ich `slicer_key.pem` und `slicer_cert.pem`?

Es gibt zwei gängige Wege. **Weg A ist der einfachste** und braucht kein Herumbasteln an Bambus Programmen:

**Weg A – über die Home-Assistant-Integration „Bambu Open Network" (empfohlen):**
Diese Integration meldet sich mit deinem Bambu-Konto an und **holt die Zertifikate automatisch** von Bambus Zertifikatsdienst – du musst nichts von Hand kopieren.
1. In HACS die Integration **„Bambu Open Network"** (`odggg/ha-openbamboo`) installieren, Home Assistant neu starten.
2. Unter *Einstellungen → Geräte & Dienste* hinzufügen → **„Bambu Cloud login"** → Region, Konto, Passwort (ggf. Code) eingeben, Drucker wählen.
3. Die Integration legt die Dateien unter `/config/bambu_open_network/credentials/` ab. Dort heißen sie meist `slicer_cert.pem` und `slicer_key.pem` (oder ähnlich).
4. Diese beiden Dateien in den `sign_dir`-Ordner von Orca kopieren (siehe unten) – fertig.

> Tipp: Du kannst `sign_dir` auch direkt auf diesen Ordner zeigen lassen, dann sparst du dir das Kopieren. Prüfe aber, dass die Dateinamen genau `slicer_key.pem` und `slicer_cert.pem` sind, sonst umbenennen oder kopieren.

**Weg B – aus Bambus eigener Software:**
Die Schlüssel stecken im geschlossenen „Bambu Network Plugin" von Bambu Studio / OrcaSlicer. Sie dort herauszuholen ist aufwändiger und bewegt sich lizenzrechtlich in einer Grauzone – **auf eigene Verantwortung**. Die Community dokumentiert den Stand hier:
- `github.com/ClusterM/open-bamboo-networking` (README + Ordner `research/`)
- `github.com/persano/open-bambu-networking-plugin`

Orca liefert diese Schlüssel bewusst nicht mit und gibt keine Extraktions-Anleitung – das musst du selbst entscheiden.

### Einrichten

1. **Am einfachsten:** Das Add-on legt beim Start schon den Ordner **`/share/orca_mobile/bambu`** an (mit einer Lies-mich). Leg die Dateien einfach dort hinein. **Wichtig:** Der Ordner muss unter **`/share`** oder **`/media`** liegen. Den HA-Ordner `/config` sieht das Add-on **nicht** – Dateien dort werden nicht gefunden.
2. Dort `slicer_key.pem` und `slicer_cert.pem` ablegen (aus Weg A oder B). Optional:
   - `device.pem` – öffentliches Zertifikat deines Druckers. Fehlt es, holt Orca den öffentlichen Schlüssel beim Verbinden automatisch aus dem TLS-Zertifikat des Druckers.
   - `cert_id.txt` – überschreibt die berechnete `cert_id`, falls der Drucker sie in anderer Form erwartet.
3. Den Signatur-Ordner beim Drucker eintragen – **zwei Wege**:
   - **In der App (am einfachsten):** Drucker-Status → beim Bambu-Drucker auf **✎ Bearbeiten**, dann **„Drucken ohne Entwicklermodus (optional)"** aufklappen → auf **„Standardordner verwenden"** tippen (trägt `/share/orca_mobile/bambu` ein) oder den Ordner von Hand eintragen → Speichern. *(Drucker, die über die Add-on-Konfiguration angelegt wurden, lassen sich nicht in der App bearbeiten – dann Weg unten nehmen oder den Drucker in der App neu anlegen.)*
   - **In der Add-on-Konfiguration:** beim Bambu-Drucker `sign_dir` auf den Ordner setzen:

```yaml
printers:
  - name: P1S
    type: bambu
    host: 192.168.1.70
    user: "01P00A000000000"
    password: "12345678"
    vendor: BBL
    profile: "Bambu Lab P1S 0.4 nozzle"
    sign_dir: /share/orca/bambu     # ← aktiviert die Signatur
```

4. Am Drucker bleibt der **Entwicklermodus AUS**, die Cloud bleibt an. Add-on neu starten.
5. Im **Drucker-Fenster** steht jetzt direkt unter der Verbindung eine Zeile **🔐 Signatur** (grün = aktiv und Druckerschlüssel vorhanden) bzw. **⚠️ Signatur** (gelb = etwas fehlt, z. B. „Im Ordner … fehlen slicer_key.pem und/oder slicer_cert.pem“). Dieselbe Info steht auch in ⚙ **Drucker-Details**.

Gedruckt wird auch hier **nie automatisch** – der Start muss wie immer bestätigt werden.

> Hinweis: Das Signaturverfahren beruht auf öffentlich beschriebenen Arbeiten der Community (z. B. „open-bamboo-networking“, „Bambu Open Network“). Firmware-Updates können das Verfahren ändern; dann hilft meist ein neuer `slicer_key`/`slicer_cert`. Rückmeldungen willkommen.

## Fehlersuche

| Meldung | Ursache / Abhilfe |
|---|---|
| „Zugangscode abgelehnt“ | Code am Display neu ablesen. Er ändert sich, wenn „Nur LAN“ aus- und wieder eingeschaltet wird |
| „Drucker nicht erreichbar“ | IP prüfen, Drucker an, gleiches Netz (bei VLANs: Ports 8883 und 990 freigeben) |
| „Verbunden, aber keine Statusmeldung“ | Seriennummer falsch (Groß-/Kleinschreibung ist egal) |
| „Drucker hat abgelehnt … Entwicklermodus?“ | Entwicklermodus am Drucker einschalten – oder Signatur-Modul einrichten (siehe oben) |
| „Druckbefehl abgelehnt … Signatur nicht akzeptiert“ | Das Signaturformat passt (noch) nicht zur Firmware. Orca hat sicherheitshalber sofort einen Stopp gesendet – am Drucker prüfen, dass nichts läuft. Bitte das Add-on-Protokoll schicken, damit das Format angepasst werden kann. **Ersten Druck beaufsichtigen** |
| „Signatur aktiv, aber der öffentliche Schlüssel des Druckers fehlt“ | `device.pem` in den `sign_dir`-Ordner legen oder kurz die Verbindung neu aufbauen |
| „Dateizugriff (FTPS) nicht möglich“ | SD-Karte/USB-Speicher eingesteckt? A1/P1 brauchen eine Speicherkarte zum Drucken |
| „Der Drucker konnte die Datei nicht speichern (553/550)“ | Kein Speicherort: **X1/P1/A1** brauchen eine **MicroSD-Karte**, **H2/P2** einen **USB-Stick** (FAT32/exFAT) – eingesteckt, freier Platz, nicht gesperrt. Danach den Drucker neu starten und erneut senden |

## Technik (für Neugierige)

- MQTT über TLS, Port 8883, Benutzer `bblp`, Passwort = Zugangscode, Themen `device/<Seriennummer>/report` und `…/request`. Orca Mobile bringt dafür einen kleinen eigenen MQTT-Client mit (keine Zusatzbibliothek).
- FTPS mit implizitem TLS, Port 990, gleiche Zugangsdaten. Dateien landen im Hauptordner der Speicherkarte.
- Druckstart mit dem Befehl `project_file` und `Metadata/plate_1.gcode`. X1/P1/A1 bekommen `file:///sdcard/<Datei>`, neuere Modelle (H2, P2 …) `ftp:///<Datei>` (erkannt an der Seriennummer).
- Das geschlossene „Bambu Network Plugin“ wird bewusst nicht verwendet: Es darf laut Lizenz nicht mitgeliefert werden und wird für den LAN-Betrieb nicht gebraucht.
- Optionale Signatur (ohne Entwicklermodus): Die Felder `url`/`param` werden mit dem öffentlichen Schlüssel des Druckers verschlüsselt (RSA PKCS#1 v1.5 → `url_enc`/`param_enc`), der gesamte print-Befehl ohne `header` wird kompakt als JSON mit dem privaten Slicer-Schlüssel signiert (RSA PKCS#1 v1.5 über SHA-256) und der `header` mit `sign_ver`, `sign_alg`, `cert_id`, `payload_len`, `sign_string` angehängt. Schlüssel liefert der Nutzer selbst (`sign_dir`).
- Quellcode: `addon/orca_server_beta/app/bambu.py`, `app/bambu_sign.py` und Klasse `Bambu` in `printers.py`; Tests mit Simulator: `tests/bambu_test.py` und `tests/bambu_sign_test.py`.
