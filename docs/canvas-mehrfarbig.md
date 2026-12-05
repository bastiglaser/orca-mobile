# Canvas & Mehrfarbdruck

Der Centauri Carbon kann mit dem **Elegoo Canvas** bis zu 4 Filamente nutzen. Das Elegoo-Druckerprofil ist dafür schon vorbereitet: Der Filamentwechsel läuft über `M6211`, gespült wird in die Abwurfrinne, ein Reinigungsturm ist nicht nötig.

## Filament-Slots

Unter *Vorbereiten → Filamente*:
1. Slot 1 ist dein Hauptfilament.
2. Mit **＋ Slot (Canvas)** fügst du bis zu 4 Slots hinzu.
3. Für jeden Slot wählst du **Farbe** (Farbfeld) und **Filamentprofil**. Die Farbe dient der Anzeige und der Berechnung der Spülmenge.
4. **Spülmenge (Farbwechsel)**: Wenig / Normal / Viel / Sehr viel. Die Spülmengen zwischen allen Farben berechnet die App aus den Farben, wie Orca: Von dunkel nach hell braucht es deutlich mehr. Der Regler skaliert alle Werte.

> **Wichtig:** Die Slot-Nummern entsprechen den Kanälen am Canvas (Slot 1 = Kanal 1 …). Lege die Spulen in derselben Reihenfolge ein.

## Filament pro Objekt

Objekt antippen → unter **Filament** den Slot wählen. Das Objekt wird in der 3D-Ansicht in der Slot-Farbe angezeigt.

## Bemalen

<img src="bilder/bemalen.jpg" width="260" align="right" alt="Bemalen">

Objekt antippen → **🎨 Bemalen**. Die übrigen Bereiche werden ausgeblendet, damit die 3D-Ansicht groß ist.

| Werkzeug | Funktion |
|---|---|
| **1 2 3 4** | Farbe (Slot) wählen |
| 🖌 **Pinsel** | mit einem Finger über das Modell streichen, die Größe stellst du mit dem Regler ein (1–30 mm) |
| 🪣 **Fläche füllen** | füllt eine zusammenhängende Fläche mit ähnlicher Ausrichtung (wie „Intelligentes Füllen“ in Orca), ideal für einzelne Seiten oder Ebenen |
| ⌫ **Radierer** | Bemalung entfernen (zurück zur Objekt-Farbe) |
| ▦ **feiner** | Modell feiner unterteilen, damit sich auch kleine Bereiche sauber bemalen lassen |
| ✕ / ✔ **Fertig** | verwerfen / speichern |

- Mit **zwei Fingern** drehst und zoomst du die Ansicht während des Malens.
- **Grobe Modelle** (z. B. ein Würfel aus 12 Dreiecken) lassen sich nur dreiecksweise bemalen. Tippe dann zuerst auf **▦ feiner**.
- Die Bemalung wird im Modell gespeichert und gilt für alle Kopien dieses Modells auf der Platte.
- **Bemalte 3MF-Dateien** (z. B. von MakerWorld, Printables, Bambu Studio oder OrcaSlicer) behalten ihre Farben. Auch fein bemalte Bereiche bleiben beim Slicen exakt erhalten.

## Vorschau & Verbrauch

- In der Vorschau zeigt die Ansicht **Filament** jede Farbe in ihrer Slot-Farbe.
- Unter den Kennzahlen stehen **Gramm je Filament** und die **Kosten**.
- Unter *Aufträge → Verbrauch* siehst du den Gesamtverbrauch je Filament.

## Tipps

- Für viele Farbwechsel eher größere Schichthöhen wählen: Pro Schicht wird höchstens einmal je Farbe gewechselt.
- Kleine bemalte Details kosten viel Spülmaterial. Wo es passt, lieber ganze Objekte in einer Farbe drucken.
- Spülmenge zu gering (Farben „bluten“ ineinander)? Dann auf **Viel** stellen. Bei hellen Farben nach dunklen ist das am häufigsten nötig.
- Die Canvas-Einstellungen des Druckers (Lade-/Entladezeiten, Wechsel-G-Code) findest du unter *Einstellungen → Drucker → Multimaterial* und *Maschinen G-Code*.
