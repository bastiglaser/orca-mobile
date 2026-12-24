# Änderungen

## 0.3.1
- **Sicherheit**: Der Zugangs-Token ließ sich im Heimnetz umgehen. Behoben. Wer einen Token nutzt, sollte aktualisieren
- **Sicherheit**: Fremde Webseiten können im Browser keine Änderungen mehr auslösen
- **Stabiler**: Ein Stromausfall oder ein beschädigter Entwurf gefährdet die anderen Entwürfe nicht mehr
- Alle verwendeten Pakete haben feste, geprüfte Versionen

## 0.3.1-beta.1
- **Stabiler**: Ein beschädigter Entwurf versteckt nicht mehr die ganze Entwurfsliste
- **Sicherheit**: Sind die Add-on-Einstellungen kurz nicht lesbar, gilt der Zugangs-Token weiter
- Alle verwendeten Pakete haben feste, geprüfte Versionen

## 0.3.0-beta.7
- **Sicherheit**: Der Zugangs-Token ließ sich im Heimnetz umgehen. Behoben. Wer einen Token nutzt, sollte aktualisieren
- **Sicherheit**: Fremde Webseiten können im Browser keine Änderungen mehr auslösen
- **Stabiler**: Ein Stromausfall beim Speichern kann einen Entwurf nicht mehr beschädigen

## 0.3.0
- **Behoben: Text, Logos und CAD-Formen schlugen bei Neuinstallation fehl** („module 'manifold3d' has no attribute 'FillRule'“). Die Geometrie-Bibliothek manifold3d ist am 09.12. in Version 4 mit geänderter Schnittstelle erschienen. Orca nutzt jetzt fest Version 3.x
- **Seitenleiste auch für normale Home-Assistant-Benutzer** (nicht nur Admins), z. B. am Wandtablet mit eigenem Benutzer ([Issue 21](https://github.com/bastiglaser/orca-mobile/issues/21), danke paeppi88). Hinweis: Damit kann jeder HA-Benutzer slicen und Drucke starten (immer nur nach der Bestätigung „Platte ist leer“)
- **🔖 Beschriftungsschild** (Vorlagen): schlichtes Schild mit Hintergrund und erhabenem Text, ohne Bohrungen. Eine oder zwei Zeilen (mittig), Größe passend zum Text oder fest, wahlweise mit Rahmen, Hintergrund- und Schriftfarbe frei wählbar
- **Konstruieren**:
  - **🔩 Schraubloch M2–M8** nach Norm: Durchgang, Senkkopf, Zylinderkopf, Mutterfalle oder Einschmelzmutter
  - **⚙ Druckspiel** im Menü (gilt für alle Schraublöcher)
  - **▦ Muster**: Reihe, Raster oder Kreis (Lochkreis)
  - **⇋ Spiegeln**, auch als Kopie
  - **📏 Messen**: zwei Punkte antippen, Ecken rasten ein
  - **📐 Profil mit Maßen** (Punkte eintippen und hochziehen) und **◍ Drehkörper**
  - **Kanten abrunden oder fasen** bei Würfel und Zylinder
- **Übersichtlicher**: Auf Fläche, Ausrichten, Muster und Spiegeln liegen gesammelt unter **🛠 Werkzeuge**. ＋ Form ist nach Gruppen sortiert, die Kanten-Einstellungen sind eingeklappt
- **📁 Gridfinity** als eigener Ordner unter 📐 Vorlagen, mit dem kompletten Satz:
  - **Gridfinity-Box** jetzt mit Häkchen für Stapelrand, Magnetlöcher (6 × 2 mm), Schraublöcher (M3), Beschriftungslasche und Griffmulde, Fächer in X **und** Y
  - **Gridfinity-Grundplatte**: dünn (nur Rahmen) oder mit Boden und Magnetlöchern
  - **Gridfinity-Bithalter** (Sechskant-Löcher, z. B. 1/4"-Bits) und **Gridfinity-Werkzeughalter** (runde Löcher für Schraubendreher, Stifte)
- Vorlagen können jetzt Häkchen haben, und bei Anzahlen steht kein „mm“ mehr
- **7 neue Formen**: Halbkugel, Stern, Herz, Pfeil, Langloch, Schale (oben offene Box) und Senkbohrung (für Senkkopfschrauben, kommt gleich als Loch)
- **Höhe per Schieberegler** unter den Maßen. Die Unterkante bleibt dabei liegen, ↶ macht den ganzen Zug rückgängig
- **📌 Auf Fläche flexibler**: angepinnte Teile mit dem Finger über die Wand schieben, mit ⟲/⟳ auf der Wand drehen, **Abstand** einstellen (heraus/tiefer) und **Lösen**. Klappt jetzt mit jedem Teil und jeder Vorlage in der richtigen Dicke
- **⇹ Ausrichten flexibler**: ein einzelnes Teil an der Druckplatte ausrichten (z. B. mittig). Bei mehreren wählbar: am gemeinsamen Rahmen, am ersten Teil oder an der Platte. Neu: **Verteilen** (gleiche Abstände) und **Stapeln**

## 0.3.0-beta.6
- **Behoben: Text, Logos und CAD-Formen schlugen bei Neuinstallation fehl** („module 'manifold3d' has no attribute 'FillRule'“). Die Geometrie-Bibliothek manifold3d ist am 09.12. in Version 4 mit geänderter Schnittstelle erschienen. Orca nutzt jetzt fest Version 3.x

## 0.3.0-beta.5
- **Seitenleiste auch für normale Home-Assistant-Benutzer** (nicht nur Admins), z. B. am Wandtablet mit eigenem Benutzer ([Issue 21](https://github.com/bastiglaser/orca-mobile/issues/21), danke paeppi88). Hinweis: Damit kann jeder HA-Benutzer slicen und Drucke starten (immer nur nach der Bestätigung „Platte ist leer“)

## 0.3.0-beta.4
- **🔖 Beschriftungsschild** (Vorlagen): schlichtes Schild mit Hintergrund und erhabenem Text, ohne Bohrungen. Eine oder zwei Zeilen (mittig), Größe passend zum Text oder fest, wahlweise mit Rahmen, Hintergrund- und Schriftfarbe frei wählbar

## 0.3.0-beta.3
- **Konstruieren**:
  - **🔩 Schraubloch M2–M8** nach Norm: Durchgang, Senkkopf, Zylinderkopf, Mutterfalle oder Einschmelzmutter
  - **⚙ Druckspiel** im Menü (gilt für alle Schraublöcher)
  - **▦ Muster**: Reihe, Raster oder Kreis (Lochkreis)
  - **⇋ Spiegeln**, auch als Kopie
  - **📏 Messen**: zwei Punkte antippen, Ecken rasten ein
  - **📐 Profil mit Maßen** (Punkte eintippen und hochziehen) und **◍ Drehkörper**
  - **Kanten abrunden oder fasen** bei Würfel und Zylinder
- **Übersichtlicher**: Auf Fläche, Ausrichten, Muster und Spiegeln liegen gesammelt unter **🛠 Werkzeuge**. ＋ Form ist nach Gruppen sortiert, die Kanten-Einstellungen sind eingeklappt

## 0.3.0-beta.2
- **📁 Gridfinity** als eigener Ordner unter 📐 Vorlagen, mit dem kompletten Satz:
  - **Gridfinity-Box** jetzt mit Häkchen für Stapelrand, Magnetlöcher (6 × 2 mm), Schraublöcher (M3), Beschriftungslasche und Griffmulde, Fächer in X **und** Y
  - **Gridfinity-Grundplatte**: dünn (nur Rahmen) oder mit Boden und Magnetlöchern
  - **Gridfinity-Bithalter** (Sechskant-Löcher, z. B. 1/4"-Bits) und **Gridfinity-Werkzeughalter** (runde Löcher für Schraubendreher, Stifte)
- Vorlagen können jetzt Häkchen haben, und bei Anzahlen steht kein „mm“ mehr

## 0.3.0-beta.1
- Erste **Orca CAD Beta** (eigenes Add-on, Port 8768): Neues wird hier zuerst getestet, das normale Orca CAD bleibt unverändert. Orca Server Beta nimmt automatisch die CAD Beta, wenn sie installiert ist
- **7 neue Formen**: Halbkugel, Stern, Herz, Pfeil, Langloch, Schale (oben offene Box) und Senkbohrung (für Senkkopfschrauben, kommt gleich als Loch)
- **Höhe per Schieberegler** unter den Maßen. Die Unterkante bleibt dabei liegen, ↶ macht den ganzen Zug rückgängig
- **📌 Auf Fläche flexibler**: angepinnte Teile mit dem Finger über die Wand schieben, mit ⟲/⟳ auf der Wand drehen, **Abstand** einstellen (heraus/tiefer) und **Lösen**. Klappt jetzt mit jedem Teil und jeder Vorlage in der richtigen Dicke
- **⇹ Ausrichten flexibler**: ein einzelnes Teil an der Druckplatte ausrichten (z. B. mittig). Bei mehreren wählbar: am gemeinsamen Rahmen, am ersten Teil oder an der Platte. Neu: **Verteilen** (gleiche Abstände) und **Stapeln**

## 0.2.1
- Behoben: Mit der neuen Android-App war oben (und im CAD unten) doppelt Platz. Den Abstand zu Status- und Navigationsleiste macht jetzt nur noch die App
- **Handbuch** mit Bildern ([docs/cad.md](https://github.com/bastiglaser/orca-mobile/blob/main/docs/cad.md)), Link in der Hilfe
- Behoben: Bei langen Namen (z. B. „Schlüsselanhänger“) rutschten am Handy die Knöpfe Körper/Loch in eine zweite Zeile

## 0.2.0
- **📌 Auf Fläche setzen**: Text, Logo oder jede andere Form antippen, 📌 drücken, dann auf eine Wand tippen – das Teil steht senkrecht darauf (erhaben). Mit **Loch** wird es eingraviert
- **🖼️ Bild/Logo** (unter ＋ Form): PNG/JPG hochladen, der Hintergrund fällt weg. Einfarbig oder **mehrfarbig** (bis 4 Farben, jede Farbe ein eigenes Filament)
- **Farben**: es sind immer mindestens 4 Farben wählbar. Hat Orca weniger Filamente angelegt, erscheint ein Hinweis, dort eins anzulegen
- **9 neue Vorlagen**: Schlüsselanhänger, Untersetzer, Sortierbox mit Fächern, Gridfinity-Box, Stiftehalter, Zahnrad, Kabelkamm, Drehknopf (mit D-Achse), Türstopper
- Neue Formen: Zahnrad, Gridfinity
- Obere Leiste liegt am Handy nicht mehr unter der Statusleiste

## 0.1.1
- **↶ Rückgängig bis zum letzten Senden**, auch wenn du zwischendurch in Orca warst: der Verlauf wird mit dem Teil gespeichert. Nach „An Orca senden“ beginnt er von vorne
- „Verwerfen“ beim Zurückgehen setzt auf den zuletzt gesendeten Stand zurück

## 0.1.0
- Erste Version: einfacher Baukasten-Editor fürs Handy und Tablet
  - 13 Formen (Würfel mit runden Ecken, Zylinder, Kegel, Kugel, Rohr, Ring, Keil, Pyramide, Vieleck, Bogen, Text, eigener Umriss, STL-Modell) und „Bohrung“
  - Jede Form ist **Körper** oder **Loch**; Löcher werden abgezogen. Gruppieren, Auflösen, Ausrichten, Duplizieren, Rückgängig/Wiederholen
  - Mit dem Finger verschieben (Raster 0,5/1/5/10 mm), Maße in mm eintippen, **Umriss mit dem Finger zeichnen** und hochziehen
  - **Vorlagen mit Schiebereglern**: Box mit Deckel, Schild mit Text, Wandhaken, Handyständer, Distanzhülse, Kabelclip – bleiben danach veränderbar
  - Farben = Filamente aus Orca (mehrfarbige Teile kommen bemalt in Orca an)
  - **An Orca senden**: das fertige Teil liegt direkt auf der Platte in Orca Server (Beta oder stabil). „Im CAD bearbeiten“ aus Orca heraus
  - **Hin und her mit Orca**: „← Orca“ (oder die Zurück-Taste am Handy) fragt bei Änderungen: senden, ohne Senden zurück (Entwurf bleibt), verwerfen oder weiter bauen
  - Teile werden auf dem Server gespeichert („Meine Teile“), Export als STL
