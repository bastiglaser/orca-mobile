# Bedienungsanleitung

Diese Anleitung folgt dem Weg vom Modell bis zum fertigen Druck. Jede Funktion steht dort, wo du sie im Ablauf brauchst. Suchst du eine bestimmte Funktion, geht es mit **[Wo finde ich …?](wo-finde-ich.md)** schneller.

**Der Ablauf in Kürze:**
1. [Modelle laden](#1-modelle-laden)
2. [Auf der Platte anordnen](#2-auf-der-platte-anordnen)
3. [Ein Teil bearbeiten](#3-ein-teil-bearbeiten-objektfenster)
4. [Qualität und Filament wählen](#4-qualität-filament-und-profile-wählen)
5. [Slicen](#5-slicen)
6. [Vorschau prüfen](#6-vorschau-prüfen)
7. [Drucken](#7-drucken)
8. [Aufträge und Warteschlange](#8-aufträge)
9. [Drucker überwachen](#9-gerät-drucker-überwachen-und-steuern)
10. [Einstellungen und Profile](#10-einstellungen)
11. [Projekte speichern und exportieren](#11-projekte-speichern-und-exportieren)
12. [Drucker verwalten](#12-drucker-verwalten)

---

## Bildschirmaufbau

| Bereich | Inhalt |
|---|---|
| **Oben links** | Logo. In der Android-App: Tipp darauf ändert die Server-Adresse. |
| **Oben rechts** | Druckerstatus, z. B. „Drucker: Druckt 45 %“. Tipp darauf: Drucker wechseln oder hinzufügen. |
| **Mitte** | 3D-Ansicht (Vorbereiten, Vorschau) oder Listen |
| **Darunter** | Bedienfeld des Reiters. Bereiche mit ▸ lassen sich aufklappen. |
| **Unten** | Reiter **Vorbereiten · Vorschau · Aufträge · Gerät · Einstellungen**. Ein Abzeichen an „Aufträge“ zeigt, dass etwas auf dich wartet. |

> **Einfach / Experte** gilt nur im Reiter *Einstellungen*. Alle anderen Reiter zeigen immer alle Funktionen.

---

## 1. Modelle laden

<img src="bilder/vorbereiten.jpg" width="260" align="right" alt="Vorbereiten">

*Vorbereiten →* **＋** (Werkzeugleiste rechts) öffnet das Menü **Hinzufügen**:

| Eintrag | Funktion |
|---|---|
| **📂 Datei laden** | STL, 3MF, OBJ oder STEP (.step/.stp aus dem CAD-Programm), auch mehrere auf einmal |
| **🗄️ Vom NAS / Netzwerkspeicher** | STL, 3MF, OBJ, STEP und fertigen G-Code (📄, öffnet direkt die Vorschau) vom NAS laden. Speichern aufs NAS: Projekte & Export bzw. Vorschau, siehe [NAS](nas.md) |
| **⬚ Form oder Text** | Würfel, Zylinder, Kugel, Kegel, Rohr, Torus, Scheibe mit Maßen in mm, oder **Text** (mehrzeilig, Schrifthöhe, Dicke, sechs Schriften) |
| **📁 Projekte & Export** | gespeicherte Projekte öffnen, siehe [Kapitel 11](#11-projekte-speichern-und-exportieren) |

- **Aus anderen Apps** (Dateien, Browser, Printables, Thingiverse …): **Teilen → Orca Mobile**. Nur in der Android-App.
- **Leere Platte**: Ist die Platte leer, erscheint die Karte „Was möchtest du drucken?“ mit **📂 Datei laden**, **🗄️ Vom NAS** und **⬚ Form/Text** (und **🧱 Neu bauen (CAD)**, wenn Orca CAD installiert ist). Darunter stehen höchstens zwei Zeilen, die gerade wichtig sind: laufender Druck mit Endzeit, fast leere Spule, zu feuchte Filamentbox oder „nochmal drucken“. Ein Tipp führt zur Stelle.
- **3MF-Projekte** von OrcaSlicer, ElegooSlicer oder Bambu Studio kommen mit allen Teilen, Namen, Farben und Bemalung.

---

## 2. Auf der Platte anordnen

### 3D-Ansicht bedienen
| Geste | Wirkung |
|---|---|
| Ein Finger auf ein Teil | auswählen und verschieben |
| Ein Finger auf freie Fläche | Ansicht drehen |
| Zwei Finger | zoomen und verschieben |
| Tippen auf freie Fläche | Auswahl aufheben |

### Werkzeugleiste rechts
Mit **☰** klappst du die Leiste ein und aus. Auf schmalen Bildschirmen bricht sie in mehrere Spalten um. Die **Vorderseite** der Platte ist markiert, damit du weißt, wo vorne ist.

| Knopf | Funktion |
|---|---|
| **＋** | Hinzufügen (siehe oben) |
| **▦** | **Ordnen**: verteilt die Teile platzsparend in der Mitte der Platte, auch um 90° gedreht. Was nicht passt, kommt auf die nächste Platte. |
| **↶ / ↷** | Rückgängig / Wiederholen (Verschieben, Drehen, Löschen usw.) |
| **⬒ / ◈** | Draufsicht / 3D-Ansicht |
| **🧪** | [Kalibrierung](kalibrierung.md) |

### Mehrere Platten
Oben links über der 3D-Ansicht stehen kleine Kacheln: „Platte 1 · 7 Teile“. Tippen wechselt die Platte, **＋** legt eine neue an, **🗑** entfernt eine leere Platte (nur sichtbar, wenn die aktive Platte leer ist und es mehrere gibt). Ein Teil verschiebst du im Objektfenster unter *Objekt-Einstellungen → Auf Platte* auf eine andere Platte.

### Platzsparend drehen
*Vorbereiten →* **⟳ Platzsparend drehen** (unter den Profilen) dreht alle Teile der Platte **nur um die Hochachse**, bis sie wenig Grundfläche brauchen, und ordnet sie dann an. Ob ein Teil steht oder liegt, bleibt gleich. Die Oberflächen sehen also aus wie gewählt.

### Rot markierte Fläche
Manche Drucker haben eine Sperrfläche: eine Ecke (Centauri Carbon: vorne rechts), einen Streifen oder einen schmalen Rand rundherum. Dort darf kein Teil liegen. **▦ Anordnen** beachtet sie automatisch.

### 🚧 Sperrzone (Teil liegt noch auf der Platte)
Du hast ein fertiges Teil nur zur Seite geschoben und willst daneben weiterdrucken? *＋ →* **🚧 Sperrzone**, dann in der Draufsicht mit dem Finger ein Rechteck **großzügig** um das liegende Teil ziehen und die **Höhe** des Teils eintragen. **✔ Fertig.**

- Orca legt dort **keine Teile** hin, druckt dort **keinen Rand** und leitet **Leerfahrten außen herum** (zusätzlich 5 mm Abstand, gestrichelt). Oberhalb der eingetragenen Höhe darf der Kopf drüber fahren.
- **▦ Anordnen** hält die Zone frei. Teile, die hineinragen, werden rot.
- Die **Auto-Nivellierung** wird für diesen Druck automatisch ausgeschaltet (sie tastet die ganze Platte ab).
- Nach dem Slicen prüft der Server den G-Code selbst. Fährt eine Bewegung trotzdem durch die Zone (z. B. die Spüllinie des Startcodes oder die Zone teilt die Platte), wird **nicht gedruckt** und die App sagt, warum.
- Nicht im G-Code und deshalb nicht umleitbar: Bewegungen, die der Drucker selbst macht (Referenzfahrt, Düsenreinigung, Filamentwechsel). Beim ersten Druck mit Sperrzone zuschauen.
- Die Zone gilt je Platte (Kachel zeigt 🚧). Antippen im Sperrzonen-Modus löscht eine Zone, **🗑 Alle** löscht alle dieser Platte.

### Druckreihenfolge „Objekt für Objekt“
Steht in den Prozess-Einstellungen *Sonstiges → Druckreihenfolge* auf „Nach Objekt“, zeigt die 3D-Ansicht Abstandsbereiche um jedes Teil (rot = Kollision) und die Höhe der X-Achse. Details: [Einstellungen](einstellungen.md#druckreihenfolge-objekt-für-objekt).

---

## 3. Ein Teil bearbeiten (Objektfenster)

Ein Teil antippen öffnet das **Objektfenster**. Oben steht immer:

- **X / Y** (Position in mm), **Skalierung %**, **Drehen X/Y/Z** in Grad
- Größe und Warnungen („außerhalb der Platte“, „Kollision“)
- **Filament**: mit welchem Slot das Teil gedruckt wird (ab zwei Filamenten interessant)
- Knöpfe: **⟳ 90°** · **Auf flache Seite legen** · **🧭 Beste Lage** · **Duplizieren** · **🎨 Malen** · **Löschen**

> **🧭 Beste Lage** sucht die Lage mit wenig Überhang und viel Auflage. Achtung: Das kann ein stehendes Teil hinlegen.

Darunter liegen **zuklappbare Bereiche** (▸ antippen):

| Bereich | Was drin ist |
|---|---|
| **Größe & Spiegeln** | Maße X/Y/Z in mm, 🔒 gleichmäßig (proportional) oder jede Achse einzeln, **⇋ Spiegeln** X/Y/Z, **↺ 100 %** |
| **Einstellungen nur für dieses Teil** | Wände, Füllung %, obere Schichten, Füllmuster, Stützen, Rand. Leer = wie im Profil. Außerdem **Auf Platte**. |
| **Schneiden** | Höhe in mm eingeben → **✂ Schneiden**. Mit „Oberteil umdrehen“ liegt die Schnittfläche unten. Nur für geschlossene Modelle. |
| **Für Fortgeschrittene → Werkzeuge** | **⧉ In Teile trennen** (getrennte Stücke werden einzelne Teile) · **🔧 Netz prüfen & reparieren** · **📉 Vereinfachen** (leicht/mittel/stark) · **Boolesch** mit einem zweiten Teil: ∪ Vereinigen, − Abziehen, ∩ Schnittmenge; Lage des zweiten Teils oben/wie platziert/unten, Haken „behalten“ |
| **Für Fortgeschrittene → Schichthöhe & Höhenbereiche** | **Variable Schichthöhe** (automatisch bei Max. Qualität / immer gleich hoch / fein / ausgewogen / schnell) und **＋ Höhenbereich**: ab einer Höhe andere Schichthöhe, Füllung oder Wände |
| **Für Fortgeschrittene → Modifier** | **＋ Modifier**: unsichtbarer Quader, Zylinder oder Kugel mit eigenen Einstellungen, z. B. dichtere Füllung an einer Schraubstelle. Erscheint orange. |

**Text einprägen:** Text über *＋ → Form oder Text* anlegen, auf das Teil schieben, dann *Werkzeuge → Boolesch → − Abziehen* (eingeprägt) oder *∪ Vereinigen* (aufgesetzt). Oder den Text in einer zweiten Farbe drucken.

### Bemalen (Mehrfarbig, Stützen, Naht)
**🎨 Malen** im Objektfenster öffnet die Malleiste. Oben wählst du die Ebene **🎨 Farbe**, **🛟 Stützen** oder **🧵 Naht**, darunter Pinsel 🖌, Füllen 🪣, Radierer ⌫, Pinselgröße und **▦ feiner**. **✔ Fertig** speichert, **✕** verwirft. Mit Stift (Tablet) erscheint zusätzlich „✏️ Druck“. Alles Weitere: [Canvas & Mehrfarbdruck](canvas-mehrfarbig.md).

---

## 4. Qualität, Filament und Profile wählen

Alles im unteren Bedienfeld von *Vorbereiten*, von oben nach unten:

### Schnellwahl
| Knopf | Basis | Anpassungen |
|---|---|---|
| **Profil** | dein gewähltes Prozessprofil | keine |
| **Max. Qualität** | „0.12mm Fine“ des Herstellers | 3 Wände Innen/Außen/Innen, Naht hinten, Außenwand langsam, 15 % Gyroid. Teile mit Rundungen und flachen Schrägen bekommen dort automatisch feinere Schichten (ab Beta 0.9.2) |
| **Max. Speed** | „0.28mm Extra Draft“ | 2 Wände, 10 % Gitter. Das Tempo bleibt bei höchstens 80 % des Materialflusses, den das Filamentprofil nennt, als Reserve gegen Unterextrusion (ab Beta 0.9.2) |
| **Stabil** | „0.20mm Strength“ | 5 Wände, 40 % Kubisch |

Beim **Elegoo Centauri Carbon** sind alle drei Vorlagen zusätzlich gebremst (Außenwand 60 / 120 / 80 mm/s für Qualität / Speed / Stabil, Beschleunigung 3000–5000 statt 10000), weil die Herstellerprofile mit 160–250 mm/s besonders mit Canvas zu Fehldrucken führten.

Darunter: **Stützen** (wie Profil / Aus / Baum überall / Baum nur auf Platte), **Rand (Brim)** (wie Profil / Aus / Automatisch / Außen 5 mm / Mausohren) und **Glätten**. Darunter steht, was gerade gilt.

**Farbabfall sparen** (ab Beta 0.9.3-beta.8, nur Mehrfarbdruck): Spülmaterial geht in die Füllung statt in den Abfall; dafür mindestens 3 Wände und 1 mm oben/unten, damit nichts durchscheint. Bei kleinen oder dünnen Teilen bleibt trotzdem Abfall, am Canvas-Drucker noch ungetestet.

**Naht verstecken** (ab Beta 0.9.3, von Haus aus an): Die Naht liegt hinten in einer Linie und läuft an Rundungen schräg aus, statt einen Wulst zu bilden. Eigene Naht-Einstellungen und eigene Profile mit eingestellter Naht gehen vor.

> **Wichtig:** Ist nicht „Profil“ gewählt, bestimmt die Schnellwahl das Prozessprofil. Das Feld „Prozess“ ist dann grau. Einzelne Werte, die du in *Einstellungen → Prozess* änderst, gelten trotzdem, denn die letzte Änderung gewinnt. Was gerade gilt, zeigt immer die Karte [Das gilt für diesen Slice](#das-gilt-für-diesen-slice).

**Vorlage für den eigenen Drucker anpassen:** Ist eine Vorlage gewählt, erscheint darunter **✎ Diese Vorlage für meinen Drucker anpassen** (alternativ *Einstellungen → Prozess*, in der Profilauswahl unten „⚡ Schnellvorlagen anpassen“). Dort alle Orca-Einstellungen der Vorlage ändern, z. B. Geschwindigkeit, Wände, Füllung, und **Speichern**. Die eigenen Werte gelten nur für dieses Druckerprofil und kommen beim Slicen obendrauf. **Standard** löscht sie wieder, dann gilt die Vorlage wie ausgeliefert. Angepasste Vorlagen tragen ein ✎, im Auftrag steht „(angepasst)“.

### 💡 Tipps
**💡 Tipps: Welche Einstellung für welches Ergebnis?** (unter der Schnellwahl, auch als 💡 in *Einstellungen*) öffnet 13 Kacheln: Schönere Oberfläche, Stabiler, Schneller, Weniger Material, Haftet nicht, Fäden, Überhänge, Stützen gehen schwer ab, Löcher in der Oberseite, Maße passen nicht, Naht sichtbar, Mehrfarbig: weniger Abfall, Vase. Jede Kachel nennt die Stellschrauben mit Richtung und Richtwert.
- **Prozess ›** / **Filament ›** öffnet genau diese Einstellungen (gefiltert). **Alle Einstellungen** hebt den Filter auf.
- **Test ›** öffnet den passenden Kalibriertest.

### Filamente
- **Slot 1** ist dein Hauptfilament: Farbfeld und Filamentprofil.
- **＋ Filament** legt bis zu 4 Slots an (Canvas). **✕** entfernt einen Slot.
- **⇩ Vom Drucker** (ab 0.8.4, Klipper/Moonraker): übernimmt, was im Drucker steckt (Snapmaker U1, Happy Hare, AFC oder Spoolman). Filament 1 = Kopf/Kanal 1 usw. Orca wählt das passende Filamentprofil (eigener Hersteller, sonst Generic des Typs bzw. Grundtyps, z. B. PLA+ → Generic PLA) und übernimmt die Farbe. Danach kannst du alles wie gewohnt ändern.
  - **Spoolman beim Snapmaker U1:** Orca liest die Spule je Kopf aus `print_task_config` → `filament_spool_id`. Weise die Spule mit `SET_SPOOL_ID LANE=E0 SPOOL_ID=…` oder im Filament Manager der Extended Firmware zu. Über **HelixScreen** zugewiesene Spulen sieht Orca nicht (HelixScreen überträgt nur Farbe und Typ), dann fehlen Hersteller und Restgewicht.
- **Spülmenge (Farbwechsel)** erscheint ab zwei Filamenten.

### Drucker, Profil und Druckplatte
Zugeklappt siehst du in einer Zeile, was gilt. Antippen öffnet die Auswahl. Bereiche mit ▾ bleiben auf deinem Gerät so, wie du sie verlässt: Wer etwas oft braucht, klappt es einmal auf.

- **Drucker**: Druckerprofil, z. B. „Elegoo Centauri Carbon 0.4 nozzle“.
- **Prozess**: dein Prozessprofil (grau, wenn eine Schnellwahl aktiv ist).
- **Druckplatte**: Plattentyp, z. B. „Texturierte PEI-Platte“. Danach richtet sich die Betttemperatur.
- **⚙ Prozess bearbeiten / ⚙ Filament bearbeiten** springen direkt in die Einstellungen.
- Eine Zeile „Ungespeicherte Änderungen: …“ zeigt, dass geänderte Einstellungen beim Slicen schon gelten.

---

### Das gilt für diesen Slice
Die Karte über **Platte slicen** fasst zusammen, womit gerade gesliced wird: Profil, Schnellwahl, eigene Änderungen und Werte einzelner Teile. Antippen zeigt jede Abweichung mit altem und neuem Wert und woher sie kommt, **↺** nimmt sie zurück. Ein oranger Punkt am Reiter *Einstellungen* heißt: Dort gibt es ungespeicherte Änderungen, sie gelten schon.

**Was gewinnt?** Werte eines Teils vor eigenen Änderungen, eigene Änderungen vor der Schnellwahl, Schnellwahl vor dem Profil. Tippst du eine neue Schnellwahl an, ersetzt sie eigene Änderungen an denselben Werten. **Zurückholen** in der Karte oder die Rückkehr zu „Profil“ stellt sie wieder her.

### Vorab-Check
Vermisst jedes Teil in seiner Lage, noch bevor gesliced wird, und vergleicht es mit Material und Einstellungen. 🔴 geht sehr wahrscheinlich schief, 🟡 Hinweis, 🔵 Tipp.

| Geprüft wird | Lösung per Tipp |
|---|---|
| Frei schwebende Bereiche, weite Überstände, zu lange Brücken (Grenze je Material, z. B. PLA 30 mm, PETG 15 mm) | Anders hinlegen, wenn das Teil dann ohne Stützen auskommt. Sonst Baumstützen, nur an den betroffenen Teilen und möglichst nur ab der Druckplatte |
| Schräge Überhänge von 35 bis unter 60° zur Senkrechten (ab Beta 0.9.3) | Mehr Kühlung an diesen Stellen, über 45° auch langsameres Tempo, statt Stützen |
| Stützen an, obwohl nichts sie braucht | Ausschalten, spart Zeit und Material |
| Schwerpunkt neben der Standfläche, Teil auf Kante oder Spitze, hoch und schmal | Hinlegen |
| Kleine Auflage, einzelne kleine Füße, Material mit Verzug | Rand |
| Wände schmaler als die Düse. Der Wandgenerator „Klassisch“ lässt sie ohne Warnung weg | Dünne Wände mitdrucken |
| Zu dünne Deckfläche, Temperaturen, Druckplatte, Schichthöhe, Lage auf der Platte | je nach Hinweis |

**✨ Alle beheben** löst alles nacheinander und prüft nach jedem Schritt neu. Verkleinert wird ein Teil dabei nie. **Nicht mehr zeigen** blendet einen Hinweis aus.

Beim Tippen auf **Platte slicen** fragt die App nur nach, wenn noch etwas Rotes offen ist: *Beheben und slicen* oder *So slicen*. Mit dem Haken **Vorschläge vor dem Slicen automatisch übernehmen** passiert das Beheben ohne Rückfrage. Ohne diesen Haken ändert der Check nichts von selbst. Bei offenen (fehlerhaften) und sehr großen Netzen kann er Überhänge nicht genau messen und sagt das unter *Am Teil gemessen*. Offene Hinweise stehen vor dem Druckstart noch einmal da, zusammen mit dem Vergleich, ob das eingelegte Filament passt und reicht (wenn der Drucker das meldet).

- **🎯 Empfehlung passend zum Bauteil**: *Deko*, *Alltag* oder *Belastet* wählen. Orca Mobile berechnet aus Größe, Auflage und Material passende Wände, Füllung, Deckschichten und Rand. Zwei freiwillige Haken verfeinern das: **☀️ draußen oder warm** warnt bei PLA und nennt besseres Material, **📐 muss genau passen** stellt auf eine genaue, langsame Außenwand um. **Übernehmen** setzt die Werte. Das sind Richtwerte, kein Ersatz für einen Testdruck bei sicherheitswichtigen Teilen.
- **✏️ Wichtigste Werte ändern**: Schichthöhe, Wände, Füllung, Deck- und Bodenschichten, Tempo der Außenwand, Naht, Düse, Druckbett und Lüfter direkt hier einstellen, ohne den Reiter *Einstellungen*. Ein leeres Feld bringt den vorherigen Wert zurück.
- **🔍 Am Teil gemessen**: Größe, Auflage, größter Überstand, längste Brücke, dünnste Wand und Gleichgewicht.
- **📦 Material: Das ist zu beachten**: Bett, Umgebung im Drucker, Vorheizen, Trocknen und typische Fallen für PLA, PETG, ABS, ASA, TPU, PA, PC und PVA.
- **Bett langsam abkühlen** (dort bei ABS, ASA, PA, PC): Nach dem Druck sinkt das Bett in 5-°C-Schritten über 15 bis 60 Minuten auf 40 °C und geht dann aus. Das mindert Verzug. Die Schritte stehen im G-Code und laufen im Drucker, auch wenn der Server ausfällt. So lange meldet der Drucker „druckt“, die Druckzeit verlängert sich entsprechend. ⚠ **Noch nicht am echten Drucker bestätigt:** beim ersten Mal dabeibleiben.

---

## 5. Slicen

- **Name am Drucker**: so heißt die Datei später am Drucker, je Platte. Leer lassen ergibt einen Namen wie `Halter_PLA_1h23m` (bei mehreren Platten mit `P2`, `P3` …). Umlaute werden umgeschrieben (ü → ue).
- **Platte slicen**: slict die aktive Platte, nur Teile, die ganz auf der Platte liegen. Danach geht es automatisch in die Vorschau.
- Änderst du danach etwas, steht dort und in der Vorschau **„neu slicen“**.
- **Alle Platten** (erst ab zwei Platten): slict alle nacheinander und bietet an, alle in die Warteschlange zu legen.
- **Warnungen** (z. B. „schwebende Bereiche – Stützen einschalten“) erscheinen auf Deutsch unter dem Knopf. Fehler mit Lösung: [Fehlerbehebung](fehlerbehebung.md).

---

## 6. Vorschau prüfen

<img src="bilder/vorschau-schichten.jpg" width="240" align="right" alt="Vorschau">

- **Slice wählen**: Liste oben. Alle Slices bleiben gespeichert. Darunter steht der Dateiname am Drucker.
- **Womit gesliced wurde**: Profil, Änderungen und offene Hinweise dieses Slice.
- **Kennzahlen**: Druckzeit, Filament (g), Länge, Schichten, Höhe, Dateigröße, Verbrauch je Filament, Kosten (aus „Filamentkosten“ im Filamentprofil).
- **Schieberegler links**: oberste Schicht.

Unter **🔍 Genauer ansehen**:
- **Unterste Schicht**: Untergrenze.
- **Bewegung**: geht die oberste Schicht Linie für Linie durch. Ein weißer Punkt zeigt die Düse, darunter stehen Linientyp, Geschwindigkeit, Breite, Volumenstrom, Lüfter und Temperatur.
- **Farbe nach**: Linientyp, Filament, Höhe, Geschwindigkeit, Volumenstrom, Linienbreite, Schichthöhe, Lüfter, Temperatur, Schichtzeit. Bei Zahlenwerten zeigt eine Skala blau (wenig) bis rot (viel).
- **Legende**: einzelne Linientypen ein- und ausblenden.

Unter **📄 Datei**: **✏️ Name** benennt um, **Nur hochladen**, **G-Code herunterladen**, **🗄️ Aufs NAS**, **📝 Als Text** (für eine KI) und **🗑 Löschen**.

**⬒ / ◈** im Bild: Draufsicht / 3D.

---

## 7. Drucken

Unten in der *Vorschau*:

| Knopf | Funktion |
|---|---|
| **▶ Drucken** | Kamera-Prüfung → hochladen → starten |
| 📄 Datei → **Nur hochladen** | Datei auf den Drucker, ohne Start |
| **＋ Warteschlange** | für später einreihen |
| 📄 Datei → **G-Code herunterladen** | Datei aufs Handy, z. B. für USB-Stick oder „nur slicen“-Drucker |
| ☐ **Bett nivellieren**, ☐ **Zeitraffer** | was der Drucker beim Start macht |

<img src="bilder/platte-pruefen.jpg" width="240" align="right" alt="Platte prüfen">

### „Ist die Druckplatte leer?“
Vor **jedem** Start öffnet sich dieses Fenster mit dem aktuellen Kamerabild (**↻ Neues Bild** holt ein frisches). Hast du ein Bild der leeren Platte gespeichert, steht darunter, ob das aktuelle Bild ähnlich aussieht. Das ist nur ein Hinweis. **▶ Druck starten** wird erst aktiv, wenn du den Haken setzt: **„Ich habe geprüft: Die Platte ist leer und sauber.“**

Ohne diesen Haken startet nie ein Druck, auch nicht aus der Warteschlange. Der Server prüft das zusätzlich. Mehr: [Warteschlange & Sicherheit](warteschlange.md).

---

## 8. Aufträge

<img src="bilder/warteschlange.jpg" width="240" align="right" alt="Aufträge">

| Bereich | Funktion |
|---|---|
| **Warteschlange** | Aufträge mit Status (wartet / druckt / fertig / abgebrochen). ▲▼ Reihenfolge, ✕ entfernen, ↻ aktualisieren. **▶ Platte prüfen & nächsten Druck starten** startet den nächsten (mit Kamera-Prüfung). Ein gelber Hinweis „🧹 Platte abräumen“ erscheint, wenn ein Druck fertig ist. Darunter: **↻ Nochmal drucken** (öffnet den Slice, danach wie „Drucken“ mit Platten-Prüfung). |
| **Geslicte Dateien** | alle Slices. Antippen öffnet die Vorschau, ↩️ holt Platte und Einstellungen zum Neu-Bearbeiten zurück (nur Slices ab 0.9.0; Name wird hochgezählt, die aktuelle Platte vorher als Projekt gesichert), ✏️ umbenennen, 🗑 löschen. „Alle Slices löschen“ lässt die Warteschlange in Ruhe. |
| **Frühere Drucke** | Verlauf mit Bewertung 👍/👎 und **↻ Nochmal**. Hier auch „Verlauf und Verbrauch leeren“. |
| **Verbrauch** | Filament (kg), Kosten, Anzahl Drucke, je Filament. |
| **Meldung & Kamera-Prüfung** | **📷 Aktuelles Bild als „leere Platte“ speichern** – Vergleichsbild für die Prüfung vor dem Start |
| **Speicher** | Belegung; **🧹 Alte Aufträge aufräumen**, „Alles außer Warteschlange löschen“ |

### Wie ist der Druck geworden? 👍 👎
Nach dem Druck steht in der Zeile „🧹 Platte abräumen“ die Frage **Wie ist er geworden?** Antworten ist freiwillig.

- **👍 Gut**: fertig.
- **👎 Nicht gut**: Problem antippen (Fäden, hat sich gelöst, außen rau, Löcher, bricht, Stützen gehen schwer ab, Oberseite hat Löcher, unten zu breit). Orca nennt dir eine Änderung mit Zahlen, z. B. „Düse 235 °C statt 240 °C“, und was sonst hilft, z. B. Filament trocknen.
- **Beim nächsten Slice** mit demselben Material steht die Änderung über „Platte slicen“ als Knopf bereit. Geändert wird nur, wenn du tippst (oder „Vorschläge automatisch übernehmen“ eingeschaltet hast).
- War der nächste Druck 👍, merkt sich Orca, was geholfen hat, und erinnert dich im Vorab-Check, falls der Wert wieder fehlt. Für immer: in den Einstellungen als eigenes Profil speichern.

Gefragt wird bei Drucken, die du aus Orca gestartet hast. Bewerten geht auch später unter **Frühere Drucke** (letzter Druck). Die Vorschläge sind Richtwerte in kleinen Schritten.

---

## 9. Gerät: Drucker überwachen und steuern

<img src="bilder/geraet.jpg" width="240" align="right" alt="Gerät">

- **Kopf**: Druckername, Verbindungsstatus. Unter **Drucker wechseln, Verbindung, neuer Drucker** (aufklappen): **⇄ Drucker wechseln**, **✎ Verbindung** (Adresse, Zugangsdaten), **＋ Drucker**.
- **📷 Kamera an**: Livebild (wenn der Drucker eine Kamera hat).
- **Status**: Zustand, Datei, Fortschritt, Schicht, Restzeit, Temperaturen Düse/Bett/Bauraum.
- **Kamera-Vollbild**: **⛶** oben rechts im Kamerabild. **✕**, Doppeltipp oder Esc beendet es. Im Vollbild stehen unten links Zustand, Fortschritt, Schicht, Restzeit, „Fertig ca. … Uhr“, Temperaturen, Tempo und Lüfter (Tippen klappt die Einblendung zusammen).
- **Kamera zoomen**: mit zwei Fingern bis 6×, mit einem Finger verschieben, am PC mit dem Mausrad. **🔍 2.5× · ↺** oder Doppeltipp setzt zurück.
- **Kopf bewegen (🕹)**: unten rechts im Kamerabild (auch im Vollbild). Schrittweite **0,1 / 1 / 10 mm**, Tasten **X− X+ Y+ Y− Z↑ Z↓** und **🏠** (Referenzfahrt nur X/Y, Z bleibt). Gedacht, um fertige Teile (z. B. PLA) per Kamera mit dem Kopf von der Platte zu schieben. Sicherheit: nur wenn kein Druck läuft (auch nicht pausiert), langsam (20 mm/s, Z 5 mm/s), immer nur eine Bewegung, Z nie unter 0,2 mm. Für Elegoo CC, Klipper und OctoPrint. Lehnt der Drucker eine Bewegung ab, nennt die Meldung den Grund und die Kopfposition.
- **Temperatur & Vorheizen** (im selben 🕹-Fenster, zugeklappt): Düse/Bett/Raum von Hand setzen, „Alles aus“. **🔥 ASA/ABS vorheizen** heizt das Bett auf 100 °C (Düse kalt), damit sich der geschlossene Bauraum aufwärmt (ab ca. 40 °C starten); Zeit 10–60 min, danach schaltet der Server die Heizung von selbst ab, wenn kein Druck läuft. Bei ASA/ABS-Aufträgen erscheint der Knopf auch im „Platte leer?“-Dialog. Nur ohne laufenden Druck; währenddessen unter ⚙ Drucker-Details → Steuerung. Der Druck startet nie von allein.
- **🧺 Filament trocknen** (im 🌡-Bereich des 🕹-Fensters): Material wählen (PLA 50 °C/5 h, PETG 65/6, TPU 55/6, ABS/ASA 80/5, PA 80/8, PC 80/6; Bett 40–100 °C, 1–12 h frei einstellbar). Nur das Bett heizt, die Düse bleibt kalt; die Spule liegt unter einem Deckel oder in einer Box auf dem Bett. Der Rest-Countdown steht im Heizbereich, am Ende geht das Bett aus und Orca meldet „Filament trocken“ über deinen Benachrichtigungsdienst. Nur ohne laufenden Druck; „Alles aus“ bricht ab. Der Timer läuft im Add-on und nach einem Neustart weiter. War das Bett danach aus (z. B. Stromausfall), bleibt es aus und du bekommst eine Meldung. Ist der Drucker am Ende nicht erreichbar, warnt Orca und schaltet das Bett aus, sobald er wieder antwortet. ⚠ **Noch nicht über 1 Stunde am echten Drucker bestätigt:** beim ersten Mal das Bett kontrollieren.
- **Foto bei Druckende**: Die Meldung „Druck fertig“ oder „abgebrochen“ kommt mit Kamerabild aufs Handy. Voraussetzung ist die Home-Assistant-App auf dem Handy. Unter Aufträge → Meldung & Kamera-Prüfung das Handy auswählen und mit „Test-Meldung mit Foto senden“ prüfen. Unterwegs lädt das Foto nur, wenn das Handy Home Assistant erreicht (Nabu Casa oder VPN).
- **Erste Schicht**: Ist sie fertig, kommt einmal je Druck eine Meldung über Home Assistant, bei `notify.mobile_app_…` mit Kamerabild. Unter „Gerät“ geht dazu die Kamera an: „✓ Passt“ antippen oder den Druck wie immer mit „■ Stopp“ beenden. Ausschalten: Aufträge → Meldung & Kamera-Prüfung.
- **Auftragsbild**: Unten links im Kamerabild zeigt ein kleines Bild, wie das gesliced Teil fertig aussehen soll (Tippen = größer). Bei Aufträgen aus Orca das farbige Orca-Bild; beim Elegoo CC auch bei Drucken, die direkt am Drucker-Display gestartet wurden (dann das Vorschaubild, das in der Druckdatei steckt).
- **⏸ Pause · ▶ Weiter · ■ Stopp · 💡 Licht** (Licht nur, wenn der Drucker es kann). Pause und Stopp fragen nach („⏸ Ja, pausieren“ / „■ Ja, Druck stoppen“ oder „Nein, weiterdrucken“), damit ein Fehltipp nichts anhält. Beim Elegoo CC steht nach einer Pause der gemeldete **Grund** dabei, auch wenn der Drucker schon weiterdruckt (Anzahl, Uhrzeit, Schicht).
- **Temperatur ändern**: auf **Düse** oder **Bett** tippen, geht auch während des Drucks (mit Rückfrage; Centauri Carbon, Klipper, OctoPrint).
- **⚙ Drucker-Details**: Fenster mit allem, was der Drucker meldet, je nach Typ: Status, Temperaturen, Lüfter, Werkzeugkopf, Geräteinfo, **Druckverlauf** (mit Vorschaubild und Fehlergrund, beim CC auch 🎬 Zeitraffer-Download) und **Alle Rohdaten vom Drucker** (zugeklappt, mit Suche). Beim Elegoo CC zusätzlich Zeitraffer an/aus, Vorheizen überspringen, Filamentvorschub stoppen und Drucker umbenennen.
- **⚙ Drucker-Details → Steuerung**: Geschwindigkeit (Leise / Normal / Sport / Ludicrous), Zieltemperaturen, Lüfter (je nach Drucker). **Übernehmen** schickt die Werte.
- **🎬 Zeitraffer speichern** erscheint nach dem Druck (Elegoo), wenn er mit ☐ Zeitraffer gestartet wurde und das Video am Drucker fertig ist. Ältere Videos: ⚙ Drucker-Details → Verlauf.
- **🧵 Spulen**: Jede Spule einmal anlegen (Name, Gramm, eingelegt oder im Regal). Nach jedem Druck wird der Verbrauch von der eingelegten Spule abgezogen, bei Abbruch nach gedruckten Schichten geschätzt. Bei Elegoo zählen auch Drucke, die du am Drucker startest (von USB nicht), sonst nur Drucke aus Orca. Spule gewechselt? **Neue Rolle (1 kg) eingelegt** oder **In den Drucker einlegen** tippen; „eingelegt seit“ wird dabei gesetzt. Reicht der Rest nicht, steht es vor dem Druckstart im Prüffenster, mit dem Knopf „Rest auf der Spule berichtigen“.
- **✓ Platte ist leer** hakt nach dem Druck nur die Erinnerung ab. Vor dem nächsten Start fragt Orca trotzdem.
- **📁 Dateien auf dem Drucker** (aufklappen): ▶ drucken (mit Kamera-Prüfung), 🗑 löschen, ↻ neu laden.

Welche dieser Funktionen dein Drucker unterstützt, steht unter [Welcher Drucker kann was?](drucker.md). Was nicht geht, blendet die App aus. Läuft schon ein Druck, lehnt der Server einen zweiten Start ab.

---

## 10. Einstellungen

<img src="bilder/einstellungen.jpg" width="240" align="right" alt="Einstellungen">

Alle Orca-Einstellungen. Ausführlich: [Einstellungen & Profile](einstellungen.md).

- Oben: **Prozess / Filament / Drucker**, darunter das **Profil** und **⇅ PC/Cloud**.
- **🔍 Suche** über alle Seiten (findet auch ausgeblendete Optionen), **💡** Tipps, **Modus**: Einfach / Erweitert / Experte / Entwickler. **＋ … weitere Einstellungen zeigen** am Ende der Seite schaltet eine Stufe weiter.
- **Seiten-Reiter** und aufklappbare **Gruppen**. **ⓘ** zeigt den Orca-Hilfetext.
- **•** = ungespeicherte Änderung (gilt schon beim Slicen), **orange** = weicht vom Elternprofil ab, **↺** = zurücksetzen.
- Unten: **Verwerfen**, **Speichern** (aus einem Systemprofil wird ein eigenes Profil), **Löschen** (nur eigene Profile).
- Eigene Profile erscheinen nur bei den Druckern, denen sie in OrcaSlicer zugeordnet sind (Reiter „Abhängigkeiten“). Profile ohne Zuordnung gibt es bei allen Druckern.
- **⚡ Schnellvorlagen anpassen** (Prozess, unten in der Profilauswahl): Max. Qualität, Max. Speed und Stabil für dieses Druckerprofil verfeinern. **Speichern** merkt nur deine Abweichungen, **Standard** löscht sie. Siehe [Schnellwahl](#schnellwahl).

### ⇅ PC/Cloud: eigene Profile übernehmen (auch als Text für KI)
- **📦 Datei übernehmen**: `.orca_printer`, `.orca_filament`, ZIP, JSON oder ein Orca-Projekt (3MF). In OrcaSlicer am PC: *Datei › Exportieren › Preset-Bundle exportieren*. Danach **Jetzt auswählen** stellt alles ein.
- **Hinweis nach dem Import**: Profile ohne passenden Drucker erscheinen in keiner Liste. Die App nennt sie, **Drucker zuordnen** macht sie bei einem deiner Drucker sichtbar.
- **🗂 Eigene Profile aufräumen**: nach Name oder Hersteller suchen, einzeln oder „Alle Treffer“ anhaken, dann löschen oder einem Drucker zuordnen. Eingestellte Profile und solche, auf denen ein anderes aufbaut, bleiben erhalten.
- **Zurück zum PC**: „alle eigenen Profile als ZIP“, in Orca über *Datei › Importieren › Konfigurationen importieren*.
- **☁️ Orca Cloud (Beta, inoffiziell)**: mit E-Mail und Passwort anmelden, oder mit Google/Apple/GitHub: Der Browser zeigt danach „localhost – nicht erreichbar“, das ist richtig. Adresse kopieren und einfügen → **Anmeldung abschließen**. Dann **☁ → Handy** (holen) oder **Handy → ☁** (hochladen). In der Cloud wird nie etwas gelöscht oder ein neuerer Stand überschrieben.
- **📝 Als Text (für KI)**: Einstellungen und Teile als Text, um sie mit Claude, Gemini oder ChatGPT zu besprechen. Ohne Zugangsdaten.
  - **Quelle**: „Aktuelle Platte“ (so würde jetzt gesliced) oder der **Slice in der Vorschau** (genau die Werte, mit denen der G-Code entstanden ist, plus Druckzeit, Gewicht, Warnungen). Aus der Vorschau direkt über **📝** neben ✏️.
  - **Wofür sind die Teile?** (optional): z. B. „Teil 1: Wandhalter, muss 3 kg tragen. Teil 2: Deko“. Steht dann oben im Text.
  - Im Text: Auswahl, Teile auf der Platte (Größe, Volumen, Auflagefläche, Überhänge, Einstellungen je Teil, Modifier, Höhenbereiche), Abweichungen vom Systemprofil und alle Werte. **📋 Kopieren** oder **💾 Als Datei** und in den KI-Chat einfügen.
  - **Zurück**: Antwort der KI (oder Datei) einfügen → **Prüfen**. Gelesen werden nur Zeilen `schluessel = wert` mit echten Orca-Einstellungen; `[process]` gilt für die ganze Platte, `[teil 2]` nur für Teil 2. Werte außerhalb der Grenzen, unbekannte Auswahlwerte und Zugangsdaten werden aufgelistet, aber nicht übernommen. Jede Änderung (alt → neu) lässt sich einzeln abwählen.
  - **Übernehmen**: Profilwerte als ungespeicherte Änderung (gilt sofort fürs Slicen, dauerhaft über **Speichern** als eigenes Profil – Systemprofile bleiben unangetastet), Teilwerte direkt als Objekt-Einstellung des Teils. Dann neu slicen und in der Vorschau prüfen.

---

## 11. Projekte speichern und exportieren

*Vorbereiten → ＋ → 📁 Projekte & Export*:
- **💾 Speichern**: alle Platten mit Teilen, Bemalung, Objekt-Einstellungen, Modifiern, Filamenten und Profilen. Liegt auf dem Server, also auf jedem Gerät verfügbar. **Öffnen** / 🗑 in der Liste.
- **⬇ 3MF für OrcaSlicer am PC**: aktuelle Platte als Orca-Projekt mit allen Profilen.
- **⬇ STL**: die Teile der aktuellen Platte, wie sie liegen.

---

## 12. Drucker verwalten

Tipp auf den **Druckerstatus oben rechts** (oder *Gerät → ⇄ Drucker wechseln*) öffnet die Druckerliste:
- **Wählen** wechselt den Drucker. Jeder Drucker hat eigene Profile, Filamente und Warteschlange.
- **✎** ändert die Verbindung, **🗑** entfernt den Drucker (Drucker aus der HA-Konfiguration nur dort).
- **＋ Drucker hinzufügen** startet den Assistenten: Hersteller → Modell/Düse → Verbindung (🔍 Im Netzwerk suchen, Verbindung testen).

Mehr: [Installation → Drucker einrichten](installation.md#3-drucker-einrichten).
