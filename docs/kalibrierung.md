# Kalibrierung

<img src="bilder/kalibrierung.jpg" width="260" align="right" alt="Kalibrierung">

Unter *Vorbereiten* → **🧪**. Getestet wird immer das **aktuell gewählte Filament** (Slot 1) mit deinem Drucker- und Prozessprofil.

> **Eigene Umsetzung, nicht das Calibration-Menü des Desktop-OrcaSlicer.** Orca Mobile baut die Testmodelle selbst (`addon/orca_server_beta/app/calib.py`), slict sie mit der OrcaSlicer-CLI und schreibt die Testwerte danach in den G-Code (z. B. `M104` je Temperatur-Segment, `SET_PRESSURE_ADVANCE` je Millimeter, skalierte Extrusion beim Fluss). Die Werte musst du **nicht** von Hand eintragen: Ein Tipp übernimmt sie ins Filamentprofil.

## Ablauf

1. Test wählen. Die App zeigt eine Kurzerklärung und die Testparameter (leer lassen = Standard). Mit **Testmodell erzeugen** baut sie das Modell und slict es; die Testwerte werden direkt in den G-Code geschrieben.
2. **▶ Drucken** (mit Kamera-Prüfung), **＋ Warteschlange** oder **Vorschau**.
3. Das Testteil ansehen und die Frage der App beantworten (bestes Segment, Plättchen oder Höhe).
4. **✔ Wert ins Filamentprofil übernehmen**:
   - Bei einem Systemprofil legt die App ein eigenes Profil **„… (kalibriert)“** an und wählt es gleich aus.
   - Bei einem eigenen Profil wird der Wert dort gespeichert; vorher legt die App einmalig die Sicherung **„… (vor Kalibrierung)“** an.
   - Vor jedem Speichern zeigt die App „Alt → Neu“ und fragt nach. Ohne deine Bestätigung ändert sich nichts.

> Eine automatische Auswertung gibt es nicht: Das beste Segment, Plättchen oder die Höhe liest du selbst am gedruckten Teil ab.

## Die Tests

| Test | Testteil | Was wird verändert | Was du auswählst | Gespeichert als |
|---|---|---|---|---|
| **Temperatur** | Turm aus Segmenten (8 mm je Segment) | Düsentemperatur je Segment, vom oberen zum unteren Ende des Temperaturbereichs des Filaments in 5-°C-Schritten | sauberstes Segment (glatte Wände, wenig Fäden) | `nozzle_temperature` |
| **Fluss** | 7 Plättchen (−15 % … +15 %), 2 Reihen | Extrusionsmenge je Plättchen | Plättchen mit der glattesten Oberseite ohne Rillen oder Lücken | `filament_flow_ratio` (neuer Wert = alter Wert × Faktor) |
| **Pressure Advance** ⚠ nur Klipper-Firmware | hohler Turm 50 × 50 × 40 mm | PA steigt jeden Millimeter von 0,000 auf 0,080 (Befehl `SET_PRESSURE_ADVANCE`) | Höhe (mm) mit den saubersten Ecken | `pressure_advance` (+ PA wird aktiviert) |
| **Rückzug** | zwei Säulen 60 mm auseinander | Rückzugslänge alle 4 mm von 0,2 mm um je 0,2 mm steigend | unterster Abschnitt ohne Fäden | `filament_retraction_length` (Filament-Überschreibung) |
| **Max. Fluss** | Vase 30 × 30 × 50 mm im Spiralmodus | Volumenstrom steigt von 5 auf 30 mm³/s, je Millimeter +0,5 | Höhe messen, ab der die Wand rau/löchrig wird | `filament_max_volumetric_speed` |

## Welcher Test bei welchem Drucker?

| Test | Centauri Carbon (SDCP) | Klipper/Moonraker | OctoPrint (Marlin), PrusaLink, Bambu Lab |
|---|---|---|---|
| Temperatur, Fluss, Max. Fluss | ✔ | ✔ | ✔ (Standard-G-Code: `M104`, Extrusion, Vorschub) |
| Rückzug | ✔ | ✔ | ✔, außer bei Firmware-Rückzug (`G10`/`G11`): Dann ändert der Test nichts |
| Pressure Advance | ✔ | ✔ | ✘ – die Firmware kennt `SET_PRESSURE_ADVANCE` nicht (Marlin nutzt `M900`, Prusa `M572`). Der Turm wird ohne PA-Änderung gedruckt. Dafür Orca am PC nutzen |

Die App prüft den Druckertyp dabei nicht. Wähle den PA-Test also nur bei Klipper-Firmware.

## Nicht enthalten

Orca Mobile hat **nur die fünf Tests oben**. Es gibt **kein** Input Shaping / Resonanzmessung, **keinen** VFA-Test, **kein** Cornering (Jerk/Junction Deviation), **keinen** Toleranztest und **keine** Bettnivellierung oder Z-Offset-Einstellung. Dafür Orca am PC oder die Kalibrierung am Drucker selbst nutzen.

## Empfohlene Reihenfolge

1. **Temperatur**
2. **Fluss**
3. **Pressure Advance**
4. **Rückzug** (nur bei Fäden)
5. **Max. Fluss** (wenn du schnell drucken willst)

Jeder Test baut auf den vorherigen auf. Nach dem Übernehmen eines Wertes ist das neue Profil gewählt, der nächste Test nutzt also schon den verbesserten Wert.

## Hinweise

- Beim Max.-Fluss-Test rechnet der Server für jede Linie den Vorschub so um, dass genau der Volumenstrom der jeweiligen Höhe entsteht. Nimm für den Alltag etwa 10 % weniger als den gemessenen Wert. Grenzen der Druckerfirmware (max. Geschwindigkeit/Beschleunigung) können den Test oben begrenzen.
- Der Pressure-Advance-Test nutzt den Klipper-Befehl `SET_PRESSURE_ADVANCE`, den die Centauri-Carbon-Firmware und Klipper verstehen (siehe Tabelle oben).
- Die Fluss-Plättchen werden über die Objektnamen im G-Code erkannt. Die Option „Objekte beschriften“ wird dafür automatisch eingeschaltet.
- Stimmen die Bereiche nicht für dein Filament (z. B. TPU), passe die Temperaturgrenzen vorher im Filamentprofil an (*Filament › Drucktemperatur*, empfohlener Bereich).
