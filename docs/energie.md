# Energie & Steckdose

Orca Mobile kann den Drucker über eine Steckdose aus Home Assistant ein- und ausschalten und zeigt, wie viel Strom er braucht. Du brauchst dafür nur eine schaltbare Steckdose in HA (Zigbee, WLAN, Z-Wave, egal welche Marke). Mit Leistungsmessung (W) und Energiezähler (kWh) gibt es zusätzlich Verlauf, Verbrauch pro Auftrag und eine Prognose.

Gilt ab Orca Server **0.9.0**. Funktioniert nur, wenn Orca als Home-Assistant-Add-on (App) läuft.

## Einrichten

1. **⎙ Gerät** → Bereich **⚡ Energie & Steckdose** aufklappen → **⚙ Einrichten**.
2. Aus den Listen wählen (alles optional):
   - **Steckdose**: der Schalter, z. B. `switch.drucker_steckdose`
   - **Leistung in W**: der Leistungssensor der Steckdose
   - **Energiezähler in kWh**: der Zähler der Steckdose (Wh oder kWh, beides geht)
   - **Strompreis €/kWh**: gilt für alle Drucker
3. **Speichern**. Jeder Drucker hat seine eigene Steckdose.

## Was du dann siehst

| Anzeige | Woher |
|---|---|
| Leistung jetzt, Steckdose an/aus | live aus HA (alle 15 s) |
| Verlauf der letzten 24 h | aus der HA-Historie (Finger auf die Kurve → Uhrzeit und Watt) |
| Ø beim Druck | Mittelwert deiner letzten (bis zu 10) gemessenen Drucke |
| Verbrauch der letzten Aufträge | Zählerstand bei Start und Ende. Ohne Zähler rechnet Orca die Leistungskurve zusammen |
| **☰ Aufträge → Verbrauch** | Summe Strom und Stromkosten, im Verlauf ⚡ kWh pro Druck |
| **≋ Vorschau** | **Strom (Prognose)**: Ø-Leistung × geschätzte Druckzeit, mit Kosten |

Gemessen werden nur Drucke, die Orca gestartet hat (direkt oder aus der Warteschlange). Die Prognose erscheint, sobald mindestens ein Druck gemessen ist.

## Ein- und Ausschalten

- **⏻ Einschalten**: Steckdose an. Orca verbindet sich danach von selbst mit dem Drucker.
- **⭘ Ausschalten**: mit Rückfrage. **Gesperrt, solange der Drucker druckt oder pausiert ist.** Ist die Düse noch heiß oder Orca erreicht den Drucker nicht, fragt Orca extra nach.

## Automatisch ausschalten nach dem Druck

Unter **⚙ Einrichten → Automatisch ausschalten nach dem Druck** einschalten und einstellen:

- **Wartezeit nach Druckende** (Standard 60 min)
- **Erst wenn Düse unter** (Standard 50 °C), damit der Lüfter die Düse noch abkühlen kann

Orca schaltet nur ab, wenn **alles** zutrifft:

1. Ein Druck ist fertig oder abgebrochen (nur nach einem Druck, nicht nach bloßem Einschalten)
2. Die Wartezeit ist vorbei
3. Die Düse ist unter der eingestellten Temperatur
4. Der Drucker ist erreichbar und meldet „bereit“ (nicht druckend, nicht pausiert)
5. In der Warteschlange wartet kein weiterer Auftrag für diesen Drucker

Im Energie-Bereich steht, wann ungefähr abgeschaltet wird. Mit **Diesmal nicht** bleibt der Drucker bis zum nächsten Druck an. Nach dem Abschalten kommt eine HA-Benachrichtigung (wie bei „Druck fertig“).

Gedruckt wird dadurch nie automatisch: Nach dem Einschalten musst du wie immer die leere Platte bestätigen.

## Rauchmelder-Notabschaltung

Die Notabschaltung läuft **in Home Assistant selbst**, nicht in Orca. So greift sie auch, wenn das Add-on gerade nicht läuft, abgestürzt ist oder aktualisiert wird.

1. **⚙ Einrichten → Rauchmelder-Notabschaltung → 🧯 Vorlage in Home Assistant übernehmen** (oder in HA: Einstellungen → Automationen & Szenen → Blueprints → Blueprint importieren, Adresse: `https://github.com/bastiglaser/orca-mobile/blob/main/blueprints/orca_mobile_notabschaltung.yaml`).
2. In HA aus dem Blueprint eine Automation erstellen: **Melder** wählen (Rauch, Hitze, Gas, CO) und **dieselbe Steckdose** wie in Orca. Optional zusätzliche Aktionen, z. B. Handy-Benachrichtigung oder Sirene.
3. Speichern. Orca zeigt im Energie-Bereich **🧯 Rauchmelder-Notabschaltung aktiv**.

Löst ein Melder aus, schaltet HA die Steckdose **sofort** ab, auch mitten im Druck, und legt eine Benachrichtigung „3D-Drucker notabgeschaltet“ an.

Bitte einmal testen: Viele Rauchmelder haben eine Testtaste, die in HA als „Rauch erkannt“ ankommt.

## Gut zu wissen

- Die Steckdose muss die Leistung des Druckers aushalten (Typenschild bzw. Netzteil des Druckers mit der Angabe der Steckdose vergleichen).
- Hartes Abschalten ist für den Drucker nur dann unkritisch, wenn er fertig und abgekühlt ist. Genau deshalb prüft Auto-Aus die Düsentemperatur.
- Orca braucht keine eigene Einstellung in der Add-on-Konfiguration. Die Werte liegen im Add-on (`/data/state.json` und `/data/energy.json`).

## Filament-Feuchte (Sensoren der Filamentboxen)

Unter **⎙ Gerät → 💧 Filament-Feuchte** (direkt unter der Steckdose) zeigt Orca die Luftfeuchte deiner Filament- und Trockenboxen aus Home Assistant. Dafür brauchst du nur einen Feuchtesensor in HA (z. B. Zigbee-Thermometer in der Box).

1. **💧 Filament-Feuchte** aufklappen → **⚙ Einrichten**.
2. Pro Box: **Name**, **Feuchtesensor** und optional einen **Temperatursensor** wählen. **＋ Box hinzufügen** für weitere Boxen.
3. Grenzwerte (Standard: gelb ab 30 % rF, rot ab 45 % rF) bei Bedarf ändern, **Speichern**.

**Wochenverlauf:** Box antippen. Die Kurve zeigt die letzten 7 Tage aus dem Verlauf von Home Assistant, dazu die Grenzen „etwas feucht“ und „zu feucht“. Mit dem Finger über die Kurve fahren zeigt den Wert zu jeder Stunde. Lücken bedeuten: Der Sensor hat nichts gemeldet.

Die Werte aktualisieren sich alle 30 Sekunden. 🟢 trocken, 🟡 etwas feucht, 🔴 zu feucht (Filament trocknen, siehe 🕹 → 🌡 Trocknen). Die Anzeige gilt für alle Drucker gleich und schaltet nichts. Sie ist nur im Home-Assistant-Add-on verfügbar.
