# Orca CAD – eigene Teile bauen

**Orca CAD** ist ein einfacher Baukasten-Editor fürs Handy und Tablet. Du baust Teile aus Grundformen wie Würfel, Zylinder, Text oder Logo, schneidest Löcher hinein, passt Vorlagen mit Schiebereglern an und schickst das fertige Teil mit einem Tipp an Orca Mobile.

Orca CAD ist ein **eigenes, optionales Add-on**. Wer es nicht braucht, installiert es nicht, und Orca Mobile bleibt schlank.

<img src="bilder/cad-wand.jpg" width="200" alt="Logo und Text an einer Wand"> <img src="bilder/cad-ergebnis.jpg" width="200" alt="Ergebnis mit Farben"> <img src="bilder/cad-vorlage.jpg" width="200" alt="Vorlage Schlüsselanhänger">

## Installieren (einmalig)

1. Home Assistant: *Einstellungen → Apps (Add-ons) → App-Store*. Das Repository `https://github.com/bastiglaser/orca-mobile` ist schon da, wenn du Orca Server installiert hast.
2. **Orca CAD** installieren und starten. Der erste Build dauert ein paar Minuten.
3. Fertig. Orca Mobile findet das CAD von selbst. Es erscheint:
   - unter **Vorbereiten → ＋ → 🧱 Bauen (Orca CAD)** (neues Teil) und
   - im **Objektfenster → ▸ Werkzeuge → 🧱 Im CAD bearbeiten** (ein Teil aus dem CAD weiter bearbeiten).

### Orca CAD Beta

Neue CAD-Funktionen kommen zuerst in das Add-on **Orca CAD Beta** (Port 8768, Icon mit orangem β). Es arbeitet mit **Orca Server (Beta)** zusammen: Ist die CAD Beta installiert, öffnet „🧱 Bauen“ in der Orca Beta die CAD Beta, sonst das normale Orca CAD. Die stabile Orca nutzt immer das normale Orca CAD. Beide CAD-Add-ons können gleichzeitig laufen, die Teile werden getrennt gespeichert. Bei einer stabilen Freigabe wandern die Neuerungen ins normale Orca CAD.

**Gerade nur in der CAD Beta (0.3.0-beta.4):** das 🔖 Beschriftungsschild, die Werkzeuge zum [Konstruieren](#konstruieren-cad-beta) (Schraublöcher nach Norm, Muster, Spiegeln, Messen, Profil mit Maßen, Drehkörper, Fasen und Rundungen, Druckspiel), das Menü **🛠 Werkzeuge**, die Formen Halbkugel, Stern, Herz, Pfeil, Langloch, Schale und Senkbohrung, der Ordner **📁 Gridfinity** (Box mit allen Optionen, Grundplatte, Bit- und Werkzeughalter), die Höhe per Schieberegler, das Verschieben/Drehen/Abstand beim 📌 Auf Fläche und das erweiterte ⇹ Ausrichten (Druckplatte, Verteilen, Stapeln).

Das funktioniert auch über **Nabu Casa**. Nur wenn Orca CAD auf einem anderen Gerät läuft als Orca Server, trägst du die Adresse in den Add-on-Optionen ein (Orca: *Orca-CAD-Adresse*, CAD: *orca_url*).

## Die Oberfläche auf einen Blick

| Bereich | Wofür |
|---|---|
| **oben links ← Orca** | zurück zu Orca Mobile (fragt, was mit Änderungen passieren soll) |
| **oben ↶ ↷ ☰** | Rückgängig, Wiederholen, Menü (Neues Teil, Meine Teile, STL hinzufügen/herunterladen, Hilfe) |
| **rechts** | ☐ Mehrere auswählen · ◈ Ansicht (schräg/von oben) · ⤢ Alles zeigen · # Raster (1 / 0,5 / 5 / 10 mm / aus) · 👁 Ergebnis |
| **unten** | ＋ Form · 📐 Vorlagen · ✏️ Umriss · ➜ An Orca |
| **Eigenschaften** (erscheint beim Antippen eines Teils) | Körper/Loch, Farbe, Maße, Lage, Drehen, 📌 Auf Fläche (CAD Beta: unter **🛠 Werkzeuge**) |

**Finger:** Ein Finger auf einem Teil verschiebt es, ein Finger auf der freien Fläche dreht die Ansicht, zwei Finger zoomen.

## Ein Teil bauen – Schritt für Schritt

| Schritt | Was tippen |
|---|---|
| Form einfügen | **＋ Form** → z. B. ⬛ Würfel. Neue Formen landen neben den vorhandenen, nicht hinein |
| Maße eingeben | Teil antippen → unten **Breite X / Tiefe Y / Höhe Z** in mm. Die Höhe geht auch mit dem **Schieberegler** darunter, die Unterkante bleibt dabei liegen |
| Loch machen | ＋ Form → **⊘ Bohrung**, oder bei jedem Teil oben **Loch** wählen. Ein Loch schneidet alles weg, was es berührt |
| Verschieben | Teil mit dem Finger ziehen (springt im Raster) oder **X / Y / Höhe über Boden** eintippen |
| Drehen | **⟲ 15° / ⟳ 15° / ⟳ 90°** oder **Drehen X/Y/Z °** eintippen |
| Ausrichten | Ein Teil: **⇹ Ausrichten** setzt es z. B. mittig auf die Druckplatte. Mehrere: **☐ Mehrere** → Teile antippen → **⇹ Ausrichten**, siehe [Ausrichten](#ausrichten-verteilen-stapeln) |
| Gruppieren | **☐ Mehrere** → Teile antippen → **Gruppieren** |
| Prüfen | **👁 Ergebnis** zeigt das fertig verrechnete Teil mit allen Löchern und Farben |
| An Orca schicken | **➜ An Orca** → das Teil liegt auf der Platte in Orca Mobile |

## Formen

| Form | Besonderheit |
|---|---|
| ⬛ Würfel | Ecken rund einstellbar |
| ⬤ Zylinder · ▲ Kegel · ● Kugel | Kegel: Wert „Oben“ 0 = Spitze, 0,5 = Kegelstumpf |
| ◎ Rohr · ⭘ Ring · ◠ Bogen | Wandstärke, Bogen mit Winkel |
| ◺ Keil · △ Pyramide · ⬢ Vieleck | Vieleck mit Anzahl Ecken |
| Aa Text | Text, Schrifthöhe, Dicke, 6 Schriften |
| ⚙️ Zahnrad | Zähne, Modul (Zahngröße), Dicke, Bohrung. Zwei Zahnräder mit gleichem Modul passen zusammen |
| ◓ Halbkugel | flache Seite unten, z. B. für Kuppeln, Füße, Knöpfe |
| ★ Stern · ♥ Herz · ➜ Pfeil | Schilder, Anhänger, Deko. Stern: Anzahl Zacken und wie tief die Zacken gehen; Pfeil: Schaftbreite |
| ⬭ Langloch | Rechteck mit runden Enden. Als **Loch** ideal für verstellbare Schrauben oder Kabeldurchführungen |
| ⊔ Schale | oben offene Box mit Wand und Boden (Wandstärke, runde Ecken) – schneller als Würfel minus Würfel |
| ⌵ Senkbohrung | kommt gleich als Loch: Schraube Ø, Kopf Ø, Länge. Die 90°-Senkung ist oben, für Senkkopfschrauben |
| 🖼️ Bild/Logo | siehe [Bild oder Logo](#bild-oder-logo-als-relief) |
| ✏️ Umriss | mit dem Finger eine geschlossene Form zeichnen, wird hochgezogen |
| 🧊 STL | ☰ → STL hinzufügen, z. B. um in ein vorhandenes Modell ein Loch zu schneiden |

## Text oder Logo an eine Wand

<img src="bilder/cad-flaeche-tippen.jpg" width="260" align="right" alt="Auf Fläche setzen">

So kommt eine Beschriftung oder ein Firmenlogo auf eine **senkrechte Wand**, z. B. an eine Box oder ein Gehäuse:

1. Text oder Logo einfügen und antippen.
2. Unten bei der Lage **📌 Auf Fläche** drücken (CAD Beta: **🛠 Werkzeuge → 📌 Auf Fläche**). Oben steht dann „Tippe jetzt auf die Fläche …“.
3. Auf die Wand tippen. Das Teil stellt sich senkrecht auf diese Stelle, die Schrift steht aufrecht.
4. Feinschliff (die Zeile **📌 Auf Fläche** erscheint unten):
   - **mit dem Finger ziehen**: das Teil gleitet über die Wand und bleibt daran haften (springt im Raster)
   - **⟲ 15° / ⟳ 15° / ⟳ 90°** drehen das Teil auf der Wand, z. B. für schräge Schrift
   - **Abstand mm**: + steht weiter heraus, − sinkt tiefer ein (z. B. tiefere Gravur)
   - **Lösen**: das Teil bewegt sich wieder frei

| Wie soll es aussehen? | Einstellung |
|---|---|
| **erhaben** (steht vor) | **Körper** – sinkt 0,2 mm ein, damit es fest verbunden ist |
| **eingraviert** (vertieft) | **Loch** – das Teil springt von selbst in die Wand, Tiefe = Dicke |
| andersfarbig | **Farbe** 2, 3 oder 4 wählen (siehe [Farben](#farben)) |

Das klappt auf jeder Fläche: Wand, Deckel, schräge Fläche oder auch auf einem STL-Modell, das du hinzugefügt hast. Und mit jedem Teil, nicht nur Text: z. B. einen Zylinder als Griff an eine Seitenwand oder eine Vorlage auf einen Deckel. Ändert man danach **Maße** oder **Körper/Loch**, bleibt das Teil auf der Wand. Wer X/Y/Höhe eintippt oder **Auf Boden** drückt, löst es von der Fläche.

<br clear="right">

## Ausrichten, verteilen, stapeln

**⇹ Ausrichten** öffnet ein Fenster mit Links/Mitte/Rechts, Vorne/Mitte/Hinten und Unten/Mitte/Oben.

| Bezug (oben im Fenster) | Was passiert |
|---|---|
| **Druckplatte** (bei einem Teil immer) | „Mitte X“ + „Mitte Y“ setzt das Teil mittig auf die Platte, „Links“ an den linken Rand, „Unten“ auf den Boden |
| **Gemeinsam** | alle ausgewählten Teile an ihrem gemeinsamen Rahmen, z. B. alle unten bündig |
| **Erstes Teil** | das zuerst angetippte Teil bleibt stehen, die anderen richten sich danach |

Dazu bei mehreren Teilen:
- **↔ Verteilen X / ↕ Verteilen Y** (ab 3 Teilen): die äußeren bleiben, dazwischen werden die Abstände gleich
- **⬆ Stapeln**: die Teile werden mittig aufeinander gesetzt, das unterste bleibt stehen

## Konstruieren (CAD Beta)

Für Halter, Gehäuse und Ersatzteile gibt es in der CAD Beta diese Werkzeuge. Damit es übersichtlich bleibt, liegen sie an wenigen Stellen:

| Was | Wo | Wofür |
|---|---|---|
| 🔩 **Schraubloch M2–M8** | ＋ Form → *Löcher & Schrauben* | Normloch, Art wählbar: **Durchgang**, **Senkkopf**, **Zylinderkopf** (versenkt), **Mutterfalle** (Sechskant oben) oder **Einschmelzmutter**. Größe und Art im Auswahlfeld, die Kopfseite zeigt nach oben |
| ⚙ **Druckspiel** | ☰ Menü | wird auf alle Schraubloch-Durchmesser addiert (Standard 0,2 mm). Passt eine Schraube zu stramm, hier erhöhen – gilt für alle Schraublöcher im Teil |
| ▦ **Muster** | Teil antippen → 🛠 Werkzeuge | **Reihe** (Anzahl, Abstand), **Raster** (X und Y) oder **Kreis** (z. B. Lochkreis: Anzahl, Radius, mitdrehen). Abstand = Mitte zu Mitte |
| ⇋ **Spiegeln** | 🛠 Werkzeuge | links/rechts, vorne/hinten, oben/unten. Mit **Als Kopie** entsteht das Spiegelbild direkt daneben – praktisch für symmetrische Teile |
| 📏 **Messen** | rechts am Rand | zwei Punkte antippen, angezeigt werden Abstand und X/Y/Z. Ecken rasten ein |
| 📐 **Profil hochziehen** | ＋ Form → *Mit Maßen zeichnen* | Umriss als Punktliste eingeben, je Zeile `x ; y` in mm (Komma erlaubt), dann auf eine Höhe ziehen |
| ◍ **Drehkörper** | ＋ Form → *Mit Maßen zeichnen* | Profil (je Zeile `Abstand zur Achse ; Höhe`) wird um die senkrechte Achse gedreht: Knöpfe, Rollen, Flansche, Vasen |
| **Kanten abrunden oder fasen** | Würfel/Zylinder antippen → aufklappen | Rundung oder 45°-Fase an der oberen und unteren Kante |

Die Punktliste von Profil und Drehkörper lässt sich danach im Eigenschaften-Bereich ändern.

**Grenzen:** Das CAD rechnet mit Dreiecksnetzen. Es gibt deshalb keinen STEP-Export, keine Rundung an beliebigen Kanten und keine Skizzen mit Bedingungen wie in Fusion oder FreeCAD. Fürs Drucken reicht es fast immer.

## Bild oder Logo als Relief

<img src="bilder/cad-logo.jpg" width="260" align="right" alt="Bild als Relief">

1. **＋ Form → 🖼️ Bild/Logo** → Bild auswählen (PNG, JPG, WebP, GIF, BMP).
2. Der **Hintergrund fällt weg**: Transparenz oder die Farbe am Bildrand. Das Bild wird auf das Motiv zugeschnitten.
3. Die erkannten Farben werden angezeigt (höchstens 4). Dann wählen:
   - **Mehrfarbig**: Jede Farbe wird ein eigenes Teil mit eigenem Filament (Farbe 1, 2, 3 …). Breite und Dicke gelten für alle Farben zusammen.
   - **Einfarbig**: Das ganze Motiv in einer Farbe.
4. **Breite** (mm) und **Dicke** einstellen, dann z. B. mit **📌 Auf Fläche** an eine Wand setzen.

**Tipps für gute Ergebnisse**

- Am besten eignen sich Logos mit klaren Flächen: ein PNG mit transparentem oder einfarbigem Hintergrund.
- Fotos mit Farbverläufen werden zu groben Flächen, das ist normal.
- Feine Linien unter etwa 0,8 mm druckt die Düse nicht sauber: Logo lieber größer machen.
- Erhabene Logos und Schrift möglichst **oben** oder **senkrecht** anbringen. Nach unten zeigende Details brauchen Stützen.

<br clear="right">

## Farben

Die **Farbe** eines Teils ist die **Filament-Nummer in Orca** (1 = Slot 1 …). Beim Senden kommen mehrere Farben als **Bemalung** in Orca an und werden mit dem Canvas gedruckt, siehe [Canvas & Mehrfarbdruck](canvas-mehrfarbig.md).

- Es sind **immer mindestens 4 Farben** wählbar. Wenn Orca die Filamente schon kennt, zeigen die Knöpfe deren echte Farben.
- Hat Orca weniger Filamente angelegt als du benutzt, erscheint ein gelber Hinweis. Lege die fehlenden in Orca unter **Vorbereiten → Filamente → ＋ Filament** an, sonst druckt Orca alles in Farbe 1.
- Bei einer **Gruppe** behält ◐ die Farben der einzelnen Teile, eine Zahl färbt die ganze Gruppe.
- Überlappen sich zwei Farben, gewinnt die kleinere Nummer.

## Vorlagen

<img src="bilder/cad-vorlagen.jpg" width="260" align="right" alt="Vorlagen">

**📐 Vorlagen** → Vorlage antippen. Danach im Eigenschaften-Bereich mit den **Schiebereglern** anpassen. Jede Änderung baut die Vorlage neu.

| Vorlage | Einstellbar |
|---|---|
| 📦 Box mit Deckel | Länge, Breite, Höhe, Wand, Ecken, Spiel und Rand des Deckels |
| 🏷️ Schild mit Text | Text, Schrifthöhe, Rand, Dicke, Schrift erhaben, Ecken, Aufhängeloch, Schriftfarbe |
| 🔖 Beschriftungsschild *(CAD Beta)* | schlicht, ohne Bohrungen: 1–2 Textzeilen (mittig), Schrifthöhe, Breite/Höhe (0 = passend zum Text), Rand, Dicke, Schrift erhaben, Ecken, Rahmen, Hintergrund- und Schriftfarbe |
| 🪝 Wandhaken | Breite, Höhe, Hakenweite, Dicke, Spitze, Schraubloch |
| 📱 Handyständer | Breite, Neigung, Gerätedicke, Standtiefe, Lehne, Materialstärke |
| ⭕ Distanzhülse | Außen-Ø, Innen-Ø (0 = voll), Höhe |
| 🔌 Kabelclip | Kabel-Ø, Breite, Wand, Schraubloch |
| 🔑 Schlüsselanhänger | Text, Schrifthöhe, Dicke, Öse, Schriftfarbe |
| ☕ Untersetzer | Durchmesser, rund oder eckig, Rand, Initiale, Farbe für Text und Rand |
| 🗃️ Sortierbox mit Fächern | Größe, Fächer in X und Y, Wand, Ecken |
| 🔲 Gridfinity-Box | Raster (42 mm), Höhe (7-mm-Schritte), Fächer, Wand. Passt in normale Gridfinity-Grundplatten. In der CAD Beta im Ordner **📁 Gridfinity**, siehe unten |
| ✏️ Stiftehalter | Durchmesser, Höhe, rund oder Vieleck, Wand, Boden |
| ⚙️ Zahnrad | Zähne, Modul, Dicke, Bohrung |
| 🧵 Kabelkamm | Kabel-Ø, Anzahl, Dicke, Schraublöcher |
| 🎛️ Drehknopf | Durchmesser, Höhe, Riffeln, Achse mit D-Abflachung |
| 🚪 Türstopper | Länge, Breite, Höhe, Griffloch |

### 📁 Gridfinity (CAD Beta)

[Gridfinity](https://gridfinity.xyz/) ist ein offenes Sortiersystem: Boxen im 42-mm-Raster stecken in einer Grundplatte und lassen sich stapeln. In der CAD Beta liegen alle Teile dazu in **📐 Vorlagen → 📁 Gridfinity**:

| Vorlage | Einstellbar |
|---|---|
| 🔲 Gridfinity-Box | Raster X/Y, Höhe (7-mm-Schritte), Fächer in X und Y, Wand. Häkchen für **Stapelrand**, **Magnetlöcher** (6 × 2 mm Magnete), **Schraublöcher** (M3), **Beschriftungslasche** hinten und **Griffmulde** vorne |
| ▦ Gridfinity-Grundplatte | Raster X/Y. Dünn (nur Rahmen, spart Filament) oder mit Boden und Magnetlöchern |
| 🔩 Gridfinity-Bithalter | Box mit Sechskant-Löchern für Bits (Schlüsselweite, z. B. 6,35 mm = 1/4"), Spiel, Lochabstand, Tiefe |
| 🪛 Gridfinity-Werkzeughalter | Box mit runden Löchern für Schraubendreher, Stifte oder Zangen: Loch-Ø, Abstand, Reihen, Tiefe |

Tipps: Eine Grundplatte darf nicht größer als die Druckplatte sein, beim Centauri Carbon (256 mm) also höchstens 6 × 6. Größere Flächen aus mehreren Platten zusammenlegen. Magnete werden in die Löcher gedrückt (bei Bedarf ein Tropfen Kleber).

Eine Vorlage ist eine **Gruppe**. Mit **⊖ Gruppe auflösen** kannst du sie danach frei verändern (dann ohne Schieberegler).

<br clear="right">

## Zwischen Orca und CAD wechseln

<img src="bilder/cad-zurueck.jpg" width="260" align="right" alt="Zurück zu Orca">

- **Neues Teil:** Orca → **＋ → 🧱 Bauen**. Im CAD bauen → **➜ An Orca**. Das Teil liegt auf der Platte und ist ausgewählt.
- **Teil ändern:** Orca → Teil antippen → **▸ Werkzeuge → 🧱 Im CAD bearbeiten**. Nach dem Senden **ersetzt** das neue Teil das alte an derselben Stelle.
- **← Orca** oder die **Zurück-Taste** am Handy fragen:

| Auswahl | Was passiert |
|---|---|
| **➜ An Orca senden und zurück** | Teil wird gesendet, Orca zeigt es |
| **← Zurück, ohne zu senden** | Orca bleibt, wie es war. Im CAD bleibt alles erhalten, auch das Rückgängig |
| **✕ Alle Änderungen verwerfen** | zurück auf den zuletzt gesendeten Stand |
| **Weiter bauen** | bleibt im CAD |

**Rückgängig (↶)** gilt für **alle Änderungen seit dem letzten Senden**, auch wenn du zwischendurch in Orca warst. Mit dem Senden beginnt der Verlauf von vorne.

<br clear="right">

## Meine Teile & Dateien

| Funktion | Weg |
|---|---|
| Teil umbenennen | Name oben in der Mitte antippen |
| Neues Teil | ☰ → Neues Teil |
| Alte Teile öffnen oder löschen | ☰ → Meine Teile. Alles wird automatisch auf dem Server gespeichert |
| STL einfügen | ☰ → STL hinzufügen |
| Als STL herunterladen | ☰ → Als STL herunterladen (z. B. für Orca am PC) |

## Häufige Fragen

**Ich sehe nur eine Farbe.** Das war bis Orca CAD 0.1.x so: Es zeigte nur die Filamente, die Orca kennt. Ab 0.2.0 sind immer 4 Farben wählbar.

**Der Menüpunkt „🧱 Bauen“ fehlt in Orca.** Das Add-on Orca CAD ist nicht installiert oder nicht gestartet. Orca prüft alle 30 Sekunden, ob es da ist.

**Das Teil ist nach dem Senden nicht in Orca.** Orca Mobile muss geöffnet sein. Das Teil wartet sonst und erscheint beim nächsten Öffnen.

**„Es bleibt nichts übrig“.** Ein Loch schneidet das ganze Teil weg. Loch kleiner machen oder auf **Körper** stellen.

**Wie genau ist das?** Die Maße sind auf 0,01 mm genau. Für Passungen etwa 0,2–0,3 mm Spiel einplanen (z. B. Bohrung 5,3 mm für eine 5-mm-Achse).

## Technik

Orca CAD läuft als eigenes Add-on auf Port 8767 (Orca CAD Beta auf 8768), mit FastAPI und [manifold3d](https://github.com/elalish/manifold) für die Booleschen Operationen und Pillow für Bilder. Die Oberfläche nutzt three.js. Gesendet wird von Server zu Server an `/api/cad/inbox` von Orca Server. Mehr in [Technik & Entwicklung](technik.md).
