# Bedienungsanleitung

Die App hat unten fünf Bereiche: **Vorbereiten · Vorschau · Aufträge · Gerät · Einstellungen**. Oben rechts zeigt die Leiste immer den Druckerstatus („Drucker: Druckt 45 %“).

---

## Vorbereiten

<img src="bilder/vorbereiten.jpg" width="260" align="right" alt="Vorbereiten">

Hier stellst du die Druckplatte zusammen und startest das Slicen.

### Modelle laden
- **＋** (rechts oben) öffnet die Dateiauswahl: **STL, 3MF, OBJ**. Du kannst auch mehrere Dateien auf einmal wählen.
- In der Android-App kannst du Dateien aus anderen Apps (Dateien, Browser, Thingiverse, Printables …) über **Teilen → Orca Mobile** direkt übernehmen.
- 3MF-Projekte (auch von ElegooSlicer, OrcaSlicer, Bambu Studio) werden mit allen Objekten, Namen und Farben geladen.

### 3D-Ansicht
| Geste | Wirkung |
|---|---|
| Ein Finger auf ein Objekt | auswählen und auf der Platte verschieben |
| Ein Finger auf freie Fläche | Ansicht drehen |
| Zwei Finger | zoomen und verschieben |
| Tippen auf freie Fläche | Auswahl aufheben |

**Werkzeuge rechts:**

| Knopf | Funktion |
|---|---|
| ＋ | Modell hinzufügen |
| ▦ | **Anordnen**: packt die Teile platzsparend auf die Platte (auch um 90° gedreht) und beachtet die gesperrte Ecke. Was nicht passt, kommt auf die **nächste Platte**. |
| ⬒ / ◈ | Draufsicht / 3D-Ansicht |
| 🧪 | [Kalibrierung](kalibrierung.md) |

### Mehrere Platten
Über der 3D-Ansicht stehen die **Plattenreiter** („Platte 1 · 7 Teile“). Mit **＋** legst du eine neue, leere Platte an. Eine leere Platte entfernt das 🗑-Symbol. Jedes Teil gehört zu genau einer Platte. Unter *Objekt-Einstellungen → Auf Platte* verschiebst du es auf eine andere.

### Objekt bearbeiten
Tippe ein Objekt an, dann öffnet sich das Objekt-Feld:
- **X / Y**: Position in mm, **Skalierung** in %, **Drehen X/Y/Z** in Grad.
- **Größe** mit Warnungen: „außerhalb der Platte“, „Kollision“.
- **Filament**: Wähle, mit welchem Filament-Slot das Teil gedruckt wird (bei Canvas).
- **⟳ 90°** dreht um die Hochachse. **Auf Fläche legen** dreht die größte ebene Fläche nach unten. **🧭 Beste Lage** sucht für dieses eine Teil die Lage mit wenig Überhang und großer Auflage – Achtung: Das kann ein stehendes Teil hinlegen und damit die Oberflächen verändern.
- **Duplizieren**, **🎨 Bemalen** (siehe [Canvas](canvas-mehrfarbig.md)), **Löschen**.
- **Objekt-Einstellungen (nur für dieses Teil)**: Wände, Füllung %, obere Schichten, Füllmuster, Stützen, Rand. Ein leeres Feld bedeutet „wie im Profil“.
- **Schneiden**: Höhe in mm ab Platte eingeben und **✂ Schneiden** antippen. Das Modell wird geteilt und die Schnittflächen werden geschlossen. Auf Wunsch wird das Oberteil umgedreht, damit es mit der flachen Seite unten liegt. Das funktioniert nur bei geschlossenen (wasserdichten) Modellen.

### Schnellwahl
Über den Profilen stehen vier Modi:

| Modus | Basis | Anpassungen |
|---|---|---|
| **Profil** | dein gewähltes Prozessprofil | keine |
| **Max. Qualität** | Elegoo „0.12mm Fine“ | 3 Wände Innen/Außen/Innen, Naht hinten + Schrägnaht, Außenwand 100 mm/s, keine Wandüberquerungen, 15 % Gyroid |
| **Max. Speed** | Elegoo „0.28mm Extra Draft“ | 2 Wände, 10 % Gitter |
| **Stabil** | Elegoo „0.20mm Strength“ | 5 Wände, 40 % Gyroid |

Darunter gibt es: **Stützen** (wie Profil / Aus / Baum überall / Baum nur auf Platte), **Rand** (wie Profil / Aus / Automatisch / Außen 5 mm / Mausohren) und **Glätten**. Unter den Knöpfen steht immer, was gerade gilt. Die Auswahl wird gespeichert.

### Filamente, Drucker, Prozess, Platte
- **Filamente**: Slot 1 ist dein Hauptfilament. Mit **＋ Slot (Canvas)** legst du bis zu 4 Slots an, jeweils mit eigener Farbe. Siehe [Canvas](canvas-mehrfarbig.md).
- **Drucker**: Druckerprofil (z. B. „Elegoo Centauri Carbon 0.4 nozzle“).
- **Prozess**: dein Prozessprofil. Ist ein Schnellwahl-Modus aktiv, ist das Feld ausgegraut.
- **Druckplatte**: Plattentyp, z. B. „Texturierte PEI-Platte“. Danach richtet sich die Betttemperatur.
- **⚙ Prozess / ⚙ Filament** springen direkt in die Einstellungen.
- **🧭 Auto-Ausrichten** dreht alle Teile der Platte **nur um die Hochachse**, bis sie am wenigsten Grundfläche brauchen (schräge Teile werden gerade gestellt), und ordnet sie danach an – mit 5 mm Abstand zum Rand für Brim/Skirt; was nicht passt, kommt auf die nächste Platte. **Ob ein Teil steht oder liegt, bleibt unverändert** – die Oberflächen sehen also so aus, wie du es gewählt hast. Beim Slicen dreht Orca nichts mehr nachträglich.

### Slicen
- **Platte slicen** slict die aktive Platte, nur die Teile, die ganz auf der Platte liegen. Danach wechselt die App in die Vorschau.
- **Alle Platten** (bei mehreren Platten) slict alles nacheinander und bietet an, alle Platten in die Warteschlange zu legen.
- Fehler erscheinen auf Deutsch mit Lösungsvorschlag, siehe [Fehlerbehebung](fehlerbehebung.md).

---

## Vorschau

<img src="bilder/vorschau-schichten.jpg" width="240" align="right" alt="Vorschau">

- Oben wählst du den **Slice** aus der Liste. Alle Slices bleiben gespeichert, auch nach einem Neustart.
- **Schieberegler links**: oberste angezeigte Schicht. **„Unterste Schicht“**: Untergrenze.
- **Ansicht**: **Linientyp** (Außenwand, Füllung, Stützen … in Orca-Farben), **Filament** (Farben der Slots) oder **Höhe**.
- In der **Legende** blendest du einzelne Gruppen ein und aus.
- **Kennzahlen**: Druckzeit, Filament (g), Länge, Schichten, Höhe, Dateigröße, Verbrauch je Filament und Kosten. Die Kosten kommen aus dem Filamentprofil („Filamentkosten“ in €/kg).

**Knöpfe:**

| Knopf | Funktion |
|---|---|
| ▶ **Drucken** | Kamera-Prüfung → hochladen → starten |
| **Nur hochladen** | Datei auf den Drucker übertragen, ohne zu starten |
| **＋ Warteschlange** | für später einreihen |
| **G-Code laden** | Datei aufs Handy (z. B. für einen USB-Stick) |

Mit **Bett nivellieren** und **Zeitraffer** steuerst du, was der Drucker beim Start macht.

---

## Aufträge

<img src="bilder/warteschlange.jpg" width="240" align="right" alt="Aufträge">

- **Warteschlange**: Aufträge mit Status (wartet / druckt / fertig / abgebrochen). Mit ▲▼ änderst du die Reihenfolge, mit ✕ entfernst du einen Auftrag.
- **▶ Platte prüfen & nächsten Druck starten**: zeigt das Kamerabild. Erst nach dem Haken „Platte ist leer“ startet der nächste Auftrag. **Ohne diese Bestätigung startet nie etwas.** Siehe [Warteschlange & Sicherheit](warteschlange.md).
- Ist ein Druck fertig, erscheint oben ein gelber Hinweis „Platte abräumen“. Am Reiter „Aufträge“ zeigt ein Abzeichen, dass etwas auf dich wartet.
- **Verbrauch**: Filament (kg), Kosten (€), Anzahl Drucke, Verbrauch je Filament, Verlauf.
- **Kamera-Prüfung**: Bild der leeren Platte als Vergleich speichern.

---

## Gerät

<img src="bilder/geraet.jpg" width="240" align="right" alt="Gerät">

- **Verbindung**: IP-Adresse, *Verbinden*, *Suchen* (findet Drucker im Netzwerk).
- **Kamera**: Livebild ein/aus.
- **Status**: Zustand, Datei, Fortschritt, Schicht, Restzeit, Temperaturen von Düse, Bett und Bauraum.
- **⏸ Pause / ▶ Weiter / ■ Stopp / 💡 Licht**.
- **Steuerung (experimentell)**: Geschwindigkeitsstufe (Leise/Normal/Sport/Ludicrous), Zieltemperaturen, Lüfter.
- **Dateien auf dem Drucker**: ▶ drucken (mit Kamera-Prüfung), 🗑 löschen.

---

## Einstellungen

<img src="bilder/einstellungen.jpg" width="240" align="right" alt="Einstellungen">

Alle Einstellungen aus OrcaSlicer, ausführlich erklärt in [Einstellungen & Profile](einstellungen.md).

- Oben wählst du den Profiltyp: **Prozess / Filament / Drucker**. Darunter das **Profil**.
- **Suche** über alle Seiten, **Modus** von Einfach bis Entwickler.
- **Seiten-Reiter** und aufklappbare **Gruppen**.
- **ⓘ** zeigt den Orca-Hilfetext. Der graue Text unter dem Namen ist der interne Schlüssel.
- **•** steht für eine ungespeicherte Änderung (gilt schon beim Slicen), **orange** für eine Abweichung vom Elternprofil, **↺** setzt zurück.
- Unten: **Verwerfen**, **Speichern** (Systemprofile werden als eigenes Profil gespeichert), **Löschen** (nur eigene Profile).

### Größe, Spiegeln und Werkzeuge (Objektfenster)

| Bereich | Funktion |
|---|---|
| **Größe & Spiegeln** | Maße X/Y/Z in mm. Mit 🔒 gleichmäßig wird proportional skaliert, ohne Sperre jede Achse einzeln. **⇋ Spiegeln** an X, Y oder Z, **↺ 100 %** setzt zurück. |
| **In Teile trennen** | Ein Modell aus mehreren getrennten Stücken wird zu einzelnen Objekten (Bemalung bleibt). |
| **Netz prüfen & reparieren** | Zeigt Dreiecke, offene Kanten und Volumen; repariert doppelte/kaputte Dreiecke und schließt kleine Fehler. |
| **Vereinfachen** | Weniger Dreiecke bei gleicher Form (Toleranz 0,02 / 0,05 / 0,2 mm) – für sehr große Scans/Modelle. |
| **Boolesch** | Mit einem zweiten Teil derselben Platte: **∪ Vereinigen**, **− Abziehen**, **∩ Schnittmenge**. „Zweites Teil oben“ prägt z. B. einen Text in die Oberseite ein bzw. setzt ihn obendrauf. |

### Form & Text hinzufügen (⬚ in der Werkzeugleiste)

Würfel, Zylinder, Kugel, Kegel, Rohr, Torus, Scheibe mit Maßen in mm – oder **Text** (mehrzeilig, Schrifthöhe, Dicke, sechs Schriften). Text lässt sich danach per **− Abziehen** einprägen, per **∪ Vereinigen** aufsetzen oder in einer zweiten Farbe drucken.

### Vorschau: Farbe nach … und Bewegung für Bewegung

- **Farbe nach**: Linientyp, Filament, Höhe – oder wie in Orca nach **Geschwindigkeit**, **Volumenstrom** (mm³/s), **Linienbreite**, **Schichthöhe**, **Lüfter**, **Temperatur** und **Schichtzeit**. Bei Zahlenwerten zeigt eine Farbskala von blau (wenig) bis rot (viel) den Bereich.
- **Bewegung**: geht die oberste sichtbare Schicht Linie für Linie durch. Ein weißer Punkt zeigt die Düse, darunter stehen Linientyp, Geschwindigkeit, Breite, Volumenstrom, Lüfter und Temperatur an dieser Stelle.
- Ältere Slices (vor Version 0.6) zeigen nur Linientyp, Filament und Höhe – einfach neu slicen.

### Schichthöhe, Höhenbereiche und Modifier (Objektfenster)

| Bereich | Funktion |
|---|---|
| **Variable Schichthöhe** | automatisch fein / ausgewogen / schnell: dünne Schichten an flachen Schrägen und Rundungen, dicke an senkrechten Wänden (wie „Adaptiv“ in Orca) |
| **Höhenbereiche** | ab einer Höhe andere Einstellungen, z. B. oben feinere Schichten (Schichthöhe, Füllung, Wände) |
| **Modifier** | Quader, Zylinder oder Kugel als unsichtbarer Bereich mit eigenen Einstellungen (Füllung, Muster, Wände, obere Schichten) – erscheint orange in der 3D-Ansicht |

### Projekte & Export (＋ → Projekte & Export)

- **Projekt speichern/öffnen**: alle Platten mit Teilen, Bemalung, Objekt-Einstellungen, Modifiern, Filamenten und Profilen – auf dem Server, also auf jedem Gerät verfügbar. Modelle aus gespeicherten Projekten werden beim Aufräumen nicht gelöscht.
- **3MF für OrcaSlicer am PC**: die aktuelle Platte als Orca-Projekt mit Drucker-, Prozess- und Filamentprofilen – direkt am PC weiterbearbeiten.
- **STL**: die Teile der aktuellen Platte so, wie sie liegen.

### 💡 Hilfe-Tipps: Welche Einstellung für welches Ergebnis?

In *Vorbereiten* unter der Schnellwahl (oder 💡 in *Einstellungen*) öffnen sich Kacheln für Ziele und Probleme, zum Beispiel *Schönere Oberfläche*, *Stabiler*, *Schneller*, *Haftet nicht*, *Fäden*, *Überhänge*, *Stützen gehen schwer ab*, *Maße passen nicht*, *Naht sichtbar*, *Mehrfarbig: weniger Abfall*. Jede Kachel nennt die Stellschrauben mit Richtwerten. „Prozess ›“ bzw. „Filament ›“ öffnet genau diese Einstellungen (gefiltert), „Test ›“ den passenden Kalibriertest. „Alle Einstellungen“ hebt den Filter auf.

Hinweis: Änderungen am Prozessprofil wirken nur, wenn die Schnellwahl auf *Profil* steht.

### ⇅ Eigene Profile vom PC und aus Orca Cloud

*Einstellungen → ⇅ PC/Cloud*:

- **Datei übernehmen**: In OrcaSlicer am PC *Datei › Exportieren › Preset-Bundle exportieren* → „Drucker-Konfigurationsbündel (.orca_printer)“. Die Datei aufs Handy schicken und wählen. Auch möglich: `.orca_filament`, ZIP (z. B. der gezippte Orca-Ordner `user`), einzelne JSON-Profile oder ein Orca-Projekt (3MF; übernommen werden die dort geänderten Profile). Fehlt das Basisprofil, weil der Drucker von einem anderen Hersteller ist, lädt der Server diesen Hersteller automatisch dazu. „Jetzt auswählen“ stellt Drucker, Prozess und Filamente gleich ein.
- **Zurück zum PC**: „alle eigenen Profile als ZIP“ – in OrcaSlicer über *Datei › Importieren › Konfigurationen importieren*.
- **Orca Cloud (Beta)**: Mit dem Orca-Cloud-Konto anmelden (E-Mail + Passwort). Bei Google-, Apple- oder GitHub-Konten öffnet sich der Browser; nach der Anmeldung zeigt er „localhost – nicht erreichbar“. Dann die Adresse aus der Adresszeile kopieren und in der App einfügen.
  - **☁ → Handy** holt alle eigenen Profile (gleichnamige Profile in Orca Mobile werden aktualisiert).
  - **Handy → ☁** lädt neue oder in Orca Mobile geänderte Profile hoch. Es wird nie etwas in der Cloud gelöscht. Wurde ein Profil inzwischen am PC geändert, wird es nicht überschrieben – erst „☁ → Handy“.
  - Orca Cloud hat keine offizielle Schnittstelle für andere Programme. Orca Mobile nutzt denselben Weg wie OrcaSlicer am PC; ändert Orca daran etwas, kann der Abgleich ausfallen – der Datei-Import funktioniert immer. Die Anmeldung (Token, kein Passwort) liegt nur auf deinem Home-Assistant-Rechner (`/data/orca_cloud.json`).

### Name am Drucker

Über dem Knopf *Platte slicen* steht das Feld **Name am Drucker**, und zwar je Platte. So erscheint die Datei später in der Dateiliste des Druckers. Bleibt es leer, vergibt der Server einen sprechenden Namen wie OrcaSlicer: `Modell_Filamenttyp_Druckzeit`, z. B. `Halter_PLA_1h23m` oder `Benchy_PETG+PLA_2farbig_2h05m`. Bei mehreren Platten kommt `P2`, `P3` … dazu.

Fertige Slices lassen sich umbenennen: ✏️ in der *Vorschau* oder in *Aufträge → Geslicte Dateien*. Darunter steht, wie die Datei am Drucker heißt. Umlaute werden dabei umgeschrieben (ü → ue), Sonderzeichen ersetzt, damit jeder Drucker die Datei annimmt. Der Name gilt auch für Aufträge, die schon in der Warteschlange stehen.
