# Änderungen

## 0.9.3-beta.15
**Behoben: Bambu Lab – Start-, End- und Wechsel-G-Code fehlten** (Issue 171)
- Orca legt diesen G-Code in Vorlagen ab, die nicht mitgelesen wurden. Es kam nur ein kurzer allgemeiner Ersatz in den Druck (ohne Leveling und AMS-Ablauf)
- Betrifft alle Bambu-Drucker und einige Filamentprofile (Bambu, Prusa). Elegoo und Klipper waren nicht betroffen
- **Bambu-Dateien, die vorher gesliced wurden, bitte neu slicen.** Den ersten Druck beaufsichtigen

## 0.9.3-beta.14
**Neu: Foto aufs Handy, wenn der Druck fertig ist**
- Die Meldung „3D-Druck fertig“ (auch „abgebrochen“) bringt jetzt ein Kamerabild mit. Ist das Licht des Druckers aus, geht es für das Foto kurz an
- Einstellen unter *Aufträge → Meldung & Kamera-Prüfung*: Handy auswählen, Foto an/aus, **Test-Meldung mit Foto senden**
- Nötig ist die Home-Assistant-App auf dem Handy (darüber kommt die Meldung an)

## 0.9.3-beta.12
**Behoben (Umgehung): Centauri Carbon pausiert nach dem Nivellieren von selbst**
- Pausiert der Elegoo CC direkt nach dem Start (Schicht 0, innerhalb von 10 Minuten nach dem Start aus Orca Mobile) ohne Grund und ohne Fehlernummer, sendet das Add-on **einmal** „Weiter“. In der Pause-Zeile steht dann „Weiter automatisch gesendet“
- Nur beim Elegoo CC. Jede andere Pause (Filament, Fehler, mitten im Druck, von Hand) bleibt unberührt, und pro Druck gibt es höchstens einen automatischen Versuch. Pausiert er nicht, passiert nichts
**Diagnose**
- Bei jeder Pause steht der komplette Drucker-Status im Protokoll („Pause-Rohdaten“), zur Ursachenanalyse
- Nach dem Slicen prüft das Add-on den G-Code auf Pause-Befehle (M600, M601, M25, PAUSE). Gibt es welche, steht eine Warnung bei den Hinweisen; das Ergebnis steht auch im Protokoll („G-Code-Prüfung …“). So ist klar, ob die Pause aus der Datei kommt oder von der Drucker-Firmware

## 0.9.3-beta.11
**Neu: Eigene Profile aufräumen (Issue 165)**
- *Einstellungen → ⇅ PC/Cloud → 🗂 Eigene Profile aufräumen*: nach Name oder Hersteller suchen, einzelne Profile oder alle Treffer anhaken und auf einmal löschen (mit Rückfrage)
- Behalten und mit Grund genannt wird, was gerade eingestellt ist oder worauf ein anderes eigenes Profil aufbaut
- Nach dem Import (Datei oder Orca Cloud) steht jetzt da, welche Profile bei keinem deiner Drucker erscheinen. **Drucker zuordnen** macht sie sichtbar, auch später über „Eigene Profile aufräumen“
- Prüfdialog vor dem Druck: Ein leerer Kopf wird nicht mehr doppelt gemeldet

## 0.9.3-beta.10
**Fix: „Vom Drucker“ lieferte nach Drucker-Neustart nur eine Spule (Issue 164)**
- Antwortet Klipper beim Hochfahren noch ohne Objektliste, wurde die leere Liste bis zum Add-on-Neustart gemerkt. Jetzt wird eine leere Liste nicht gespeichert und beim nächsten Mal neu abgefragt
- Leere Köpfe (nach „Vom Drucker“) tragen jetzt die Marke „⚠ leer“; vor dem Senden warnt der Prüfdialog, wenn ein Teil dort drucken würde. Marke verschwindet, sobald du Filament oder Farbe änderst

## 0.9.3-beta.9
**Neu: Warnung bei möglicher doppelter Extrusion (Arachne-Fehler)**
- Bekannter Fehler im Wandgenerator Arachne (Orca, Bambu Studio, PrusaSlicer, Cura): einzelne Schichten können Material doppelt auf dieselbe Stelle drucken, meist bei Gittern mit dünnen Stegen
- Nach dem Slicen sucht der Server in jeder Schicht nach fast deckungsgleichen, parallelen Druckbahnen (< 0,1 mm Abstand, ab 30 mm). Bei Treffern erscheint ein Hinweis mit Schichtnummern und Abhilfe (Wandgenerator „Klassisch“, Teil drehen/verschieben)
- Nur eine Warnung: Slice, Vorschau und Druckstart ändern sich nicht. Der eigentliche Fix steckt erst in einem kommenden OrcaSlicer (laut Bericht 2.5.5)

## 0.9.3-beta.12
**Neu: Schalter „Farbabfall sparen“ (Mehrfarbdruck) in der Schnellwahl**
- Das Spülmaterial beim Farbwechsel landet in der Füllung statt im Abfall. Damit es nicht durchscheint, setzt der Schalter mindestens 3 Wände (hat die Vorlage mehr, z. B. „Stabil“ 5, bleibt das) und 1 mm Mindestdicke oben und unten (gilt für jede Schichthöhe)
- Bewusst nicht „ins Teil spülen“: Das druckt die Wände in Spülfarbe und mischt die Farben im sichtbaren Modell. Wirkt laut Orca nur mit eingeschaltetem Reinigungsturm
- Gilt für jede Schnellwahl und für „Profil“, Standardwerte der Vorlagen bleiben unverändert. Bei einfarbigen Drucken ohne Wirkung. Dünne oder kleine Teile haben wenig Füllung: dort bleibt trotzdem Abfall
- Am Centauri Carbon mit Canvas noch ungetestet: Ob der Drucker so spült, zeigt erst ein echter Mehrfarbdruck

## 0.9.3-beta.7
**Diagnose: Pause direkt nach dem Nivellieren (Centauri Carbon)**
- Die Pause-Zeile am Gerät nennt jetzt auch, nach welchem Schritt der Drucker pausiert hat (z. B. „davor: Nivellieren fertig“) und die Fehlernummer, falls er eine meldet. Das gleiche steht im Add-on-Protokoll
- Die App selbst sendet nie von sich aus „Pause“ (nur der Knopf ⏸); die Pause kommt vom Drucker

## 0.9.3-beta.6
**Neu: Warteschlange zeigt die genaue Reihenfolge**
- Wartende Drucke sind von oben nach unten nummeriert (1., 2., 3. …). Oben wird zuerst gedruckt
- Der erste trägt „▶ kommt als nächstes“, der letzte „⏹ kommt zuletzt“; bei mehreren Einträgen steht ein kurzer Hinweis zur Reihenfolge darüber
- Nur Anzeige, am Ablauf und am Druckstart (Bestätigung „Platte leer“) ändert sich nichts. Mit ▲/▼ änderst du die Reihenfolge, die Nummern ziehen mit

## 0.9.3-beta.5
**Behoben: Große Druckplatten am Centauri Carbon (z. B. 248 × 249 mm) ließen sich nicht slicen**
- Die gesperrte Fläche der Platte (beim Centauri vorne rechts) wird jetzt gegen die echte Grundfläche des Teils geprüft, nicht mehr gegen das Rechteck um das Teil. Ein Teil mit abgeschnittener Ecke oder Lücken darf nah heran, solange es die Fläche nicht berührt. Echte Berührung bleibt ein Fehler, Server und Vorab-Check rechnen gleich
- „In die Mitte legen“ verschiebt nur noch, es verkleinert nichts mehr (vorher stillschweigend auf etwa 98 %)
- „Anordnen“: Passt ein einzelnes Teil nur ohne die 5 mm Abstand zum Rand, wird es mittig gelegt. Größe bleibt 100 %, gedreht wird nur, wenn es sonst nicht passt
- Vorab-Check: rote Meldung schon vor dem Slicen, wenn ein Teil die gesperrte Fläche berührt, mit „Verschieben oder drehen“. Ragt nur der Rand (Brim) über Platte oder gesperrte Fläche und Anordnen hilft nicht, kommt „Rand ausschalten“
- Vorab-Check: Ist ein Teil nicht auf 100 %, steht das als kleiner, ausblendbarer Tipp („Größe 97,8 %“) mit „Auf 100 %“
- Von Hand gezeichnete Sperrzonen und ihre Abstände sind unverändert
- Am echten Drucker noch nicht gedruckt. Mit der echten Orca-Version wurde ein 248 × 249-mm-Teil mit abgeschnittener Ecke geslict und im G-Code fährt nichts durch die Sperrfläche

## 0.9.3-beta.4
**Geändert**
- Der Vorab-Check schlägt Stützen jetzt schon ab 60° zur Senkrechten vor (beta.3: ab 70°). Darunter reichen mehr Kühlung und langsameres Tempo
- Stärkere Kühlung an Überhängen schon ab 35° (bisher ab 45°), auch wenn Stützen an sind. Bei feinen Schichten setzt der Lüfter entsprechend früher ein. ABS, ASA, PA und PC behalten ihre Schwelle, sonst reißen die Schichten
- Kommt das Teil anders hingelegt ohne Stützen aus, steht das weiter an erster Stelle

## 0.9.3-beta.3
**Neu: Naht verstecken**
- Die Naht liegt jetzt bei jedem Slice hinten in einer Linie und läuft an Rundungen schräg aus, statt einen Wulst zu bilden. An scharfen Ecken bleibt die normale Naht, dort fällt sie kaum auf
- Abschaltbar unter Vorbereiten mit dem Häkchen „Naht verstecken“. Eigene Naht-Einstellungen und eigene Profile mit eingestellter Naht gehen immer vor
- Behoben: Bei „Max. Qualität“ war die Schrägnaht am Centauri Carbon zwar gewählt, wirkte aber nicht, weil ihre Länge im Profil auf 0 steht

**Besser: Stützen nur noch, wenn es nicht anders geht**
- Überhänge bis 70° zur Senkrechten: Der Vorab-Check bietet zuerst mehr Kühlung und langsameres Tempo an diesen Stellen an. Bei einem Testteil mit 70° rechnet Orca mit 21 statt 38 Minuten und 11 statt 17 g
- Kommt ein Teil anders hingelegt ohne Stützen aus, steht das an erster Stelle. „Baumstützen einschalten“ gibt es daneben weiter
- Sind Stützen an, obwohl das Teil sie nicht braucht, kommt ein Tipp zum Ausschalten
- Schaltet der Vorab-Check Stützen ein, stehen sie nur noch dort, wo es steiler als 70° wird
- Am echten Drucker noch nicht geprüft, die Werte kommen aus der Orca-Anleitung und aus dem Slicen

## 0.9.3-beta.2
**Besser**
- „Netz reparieren“ fragt nach, wenn ein Modell ohne Wandstärke oben offen ist, z. B. eine Vase: offen lassen (Vasenmodus) oder schließen. Von allein wird so eine Öffnung nie geschlossen
- Modelle mit Wandstärke und gewollten Löchern bleiben unangetastet
- Ist der Vasenmodus an, zeigt der Vorab-Check das als Tipp mit „Ausschalten“

## 0.9.3-beta.1
**Neu: Wie ist der Druck geworden?**
- Nach dem Druck reicht ein Tipp: 👍 oder 👎. Die Frage steht in der Zeile „Bitte Platte abräumen“, es kommt keine zusätzliche Meldung
- Bei 👎 das Problem antippen, z. B. Fäden, hat sich gelöst, außen rau. Orca schlägt für den nächsten Slice mit diesem Material eine Änderung vor, z. B. „Düse 235 °C statt 240 °C“
- Hat es geholfen, erinnert Orca später daran, falls der Wert wieder fehlt

**Aufgeräumt** (es fällt nichts weg)
- Vorbereiten: Drucker, Profil und Druckplatte sind eine Zeile, antippen öffnet die Auswahl
- Vorschau: „Genauer ansehen“ (Schichten, Farben, Legende) und „Datei“ (Name, hochladen, laden, NAS, löschen) zum Aufklappen
- Aufträge und Gerät: Listen, Verbrauch und Speicher sind zugeklappt. Was du aufklappst, bleibt auf deinem Gerät offen
- Einstellungen: „Einfach“ zeigt jetzt wirklich das Wichtigste (Schichthöhe, Wände, Füllung …), „＋ weitere Einstellungen zeigen“ holt den Rest

**Weniger Arbeitsspeicher**
- Bambu Lab und Prusa: Druckdateien werden stückweise gesendet. Ein 150 MB großer Druck braucht dabei etwa 17 statt 260 MB

**Besser**
- Der Vorab-Check sagt Bescheid, wenn ein Drucker ohne Wechsler das Filament von Hand gewechselt haben will
- Nach einem Fehldruck weist „Nochmal drucken“ darauf hin, dass der alte Slice den Vorschlag noch nicht enthält
- „Netz reparieren“ schließt jetzt auch größere ebene Löcher, zum Beispiel einen fehlenden Boden oder Deckel
- Die Suche in den Einstellungen findet auch die einfachen Namen wie „Materialfluss“ oder „Düsentemperatur“ und zeigt, in welchem Bereich es steht
- Eigene Änderungen bleiben erhalten: beim Neuladen der App, beim Wechsel von Profil, Schnellwahl und Reiter und beim Druckerwechsel mit mehreren Filamenten
- Druckerwechsel nimmt das gleichartige Druckprofil des neuen Druckers und der eigenen Düse
- Zurück-Taste und Escape schließen das offene Fenster, statt die App zu verlassen
- Vorab-Check nennt Löcher im Modell, unverträgliche Filamente und Schichthöhen, die nicht zum Reinigungsturm passen
- Abgebrochene Drucke zählen bei Verbrauch und Kosten nur mit dem gedruckten Anteil
- Slices löschen fragt vorher nach

**Behoben**
- Die Liste „Geslicte Dateien“ blieb leer (auch in der stabilen 0.9.2)
- Slicen brach mit Code 238 ab, wenn PETG oder ASA auf Platz 1 und PLA auf Platz 2 lag
- Ein sehr früh abgebrochener Druck blieb auf „druckt“ stehen
- Vorschau: Volumenstrom wurde etwas zu hoch angezeigt, die Länge zählte nur das erste Filament, eine Schicht zu viel
- Höhenbereiche mit eigener Schichthöhe und Baumstützen ließen sich nicht slicen

## 0.9.2-beta.17
- Gleicher Stand wie die stabile Version 0.9.2

## 0.9.2
**Wichtig: Bitte aktualisieren.** Diese Version schließt mehrere Sicherheitslücken.

**Neu**
- **Vorab-Check:** Orca vermisst das Teil vor dem Slicen (Überhänge, Brücken, dünne Wände, Haftung, Lage) und behebt Probleme per Tipp
- **Das gilt für diesen Slice:** eine Karte zeigt Profil, Schnellwahl und eigene Änderungen mit altem und neuem Wert
- **🎯 Empfehlung** passend zu Bauteil und Material, auf Wunsch für „draußen oder warm“ und „muss genau passen“
- **🧵 Spulen:** Restmenge je Rolle, Verbrauch wird nach jedem Druck abgezogen, Warnung, wenn das Filament nicht reicht
- **💧 Filament-Feuchte** mit Verlauf der letzten 7 Tage
- **Startkarte** auf der leeren Platte und **↻ Nochmal drucken**
- **Meldung nach der ersten Schicht** mit Kamerabild, **Zeitraffer** direkt nach dem Druck speichern (Elegoo), Bett langsam abkühlen bei ABS, ASA, PA und PC
- **Kopf bewegen am Centauri Carbon:** Referenzfahrt für Z (🏠Z), Pfeile folgen dem Bett

**Besser**
- **OrcaSlicer 2.5.4.** 1197 von 1201 Druckerprofilen laufen mit den Standardprofilen durch
- **Max. Qualität** druckt Rundungen automatisch feiner, **Max. Speed** lässt Reserve gegen Unterextrusion
- **Prusa, OctoPrint, Bambu Lab:** fehlende Profile, Start- und Fertig-Erkennung, Übertragung und Vorschau korrigiert
- Fehler beim Slicen im Klartext mit einem Knopf zur Lösung
- Zweimal schnell „Drucken“ startet nur einen Druck
- Projekte mit ähnlichen Namen überschreiben sich nicht mehr
- Stromausfall, voller Speicher und beschädigte Dateien legen Orca nicht mehr lahm. Senden braucht weniger Arbeitsspeicher

**Sicherheit**
- Der Zugangs-Token ließ sich im Heimnetz umgehen, behoben
- Präparierte Dateien aus dem Internet und fremde Webseiten können in der Oberfläche nichts mehr auslösen
- OrcaSlicer und alle Pakete haben feste, geprüfte Versionen
- Android-App: Nach einem Handy-Wechsel einmal neu bei Home Assistant anmelden

**Am echten Drucker noch nicht bestätigt:** Erste-Schicht-Meldung, Zeitraffer, langsames Abkühlen, Verbrauch bei Start am Drucker. OctoPrint und PrusaLink sind weiter nur simuliert geprüft. Rückmeldungen willkommen.

## 0.9.2-beta.16

Fünf weitere Suchrunden nach Fehlern und Schwachstellen, danach ein Belastungstest.

**Drucken**
- Zweimal schnell „Drucken“ startet sicher nur einen Druck. Solange der Drucker anläuft, sind Bewegen, Vorheizen und Trocknen gesperrt.
- Beginnt am Drucker ein anderer Druck, während deine Datei noch hochlädt, wird nicht mehr dazwischen gestartet.
- Die Bestätigung „Platte ist leer“ gilt nur noch als eindeutiges Ja.
- Die Reihenfolge in der Warteschlange lässt sich auch mit mehreren Druckern richtig ändern.
- Schickt ein Drucker unsinnige Werte, bleiben Status und Anzeige trotzdem benutzbar.

**Dateien und Projekte**
- Projekte mit ähnlichen Namen („Teil Ä“ und „Teil Ö“) überschreiben sich nicht mehr, ebenso neu angelegte Drucker.
- Beschädigte Modelle, Profile, Projekte und G-Codes führen zu einer verständlichen Meldung statt zu einem Fehler.
- Bei vollem Speicher oder Stromausfall bleiben keine halben Dateien mehr liegen.

**Sicherheit**
- Texte aus fremden Dateien und Druckern werden an weiteren Stellen der Oberfläche unschädlich gemacht.

## 0.9.2-beta.15
Zweite Runde der Sicherheits- und Stabilitätsprüfung.

- **Stabiler**: Eine einzelne unsinnige Einstellung konnte den Start des Add-ons dauerhaft verhindern. Sie wird jetzt abgelehnt, oder es gilt der Standardwert
- **Weniger Speicher beim Senden**: Große G-Codes gehen bei Elegoo, Klipper und OctoPrint stückweise zum Drucker, statt ganz in den Arbeitsspeicher geladen zu werden (hilft auf dem Raspberry Pi)
- **Temperatur und Tempo**: Werte weit außerhalb des Üblichen werden nicht mehr an den Drucker geschickt
- **Fremdsoftware geprüft**: OrcaSlicer wird beim Bauen per Prüfsumme kontrolliert, alle Pakete haben feste, geprüfte Versionen
- **Android-App**: Andere Apps können Orca nicht mehr dazu bringen, eigene App-Dateien zu verschicken. Die HA-Anmeldung landet nicht mehr in der Google-Sicherung (nach einem Handy-Wechsel einmal neu anmelden)

## 0.9.2-beta.14
Sicherheits- und Stabilitätsprüfung des ganzen Systems. Bitte aktualisieren.

**Sicherheit**
- **Zugangs-Token**: ließ sich im Heimnetz umgehen, behoben. Mit gesetztem Token geht jetzt auch die HA-Seitenleiste zuverlässig ohne Token
- **Modelle und Profile aus dem Internet**: Ein präparierter Name konnte in der Oberfläche Programmcode ausführen, behoben. Zusätzlich führt der Browser nur noch Orcas eigene Skripte aus
- **Fremde Webseiten** können im Browser keine Befehle mehr an Orca schicken
- Präparierte oder kaputte 3MF/OBJ-Dateien werden mit klarer Meldung abgelehnt, statt den Server zu blockieren
- Der Token steht nicht mehr im Add-on-Protokoll

**Stabilität**
- **Stromausfall**: Eine beschädigte Datei verhinderte den Start des Add-ons. Jetzt startet es immer, wichtige Daten kommen aus einer automatischen Sicherung zurück
- **Doppelt getippt** oder zwei Geräte gleichzeitig: Es startet nur noch ein Druck. Wer beim Hochladen den Drucker wechselt, startet nicht mehr den falschen
- **Hängt OrcaSlicer**, wird es nach 30 Minuten wirklich beendet und belegt keinen Speicher mehr
- **Speicher voll**: verständliche Meldung statt hängender Aufträge, Reste abgebrochener Slices werden gelöscht
- **Neustart während eines Drucks**: Der Auftrag bleibt nicht mehr für immer auf „druckt“ stehen
- **Behoben**: Filamentprofile mit eigenen Nachbearbeitungs-Skripten brachten OrcaSlicer zum Absturz (Code 139)

## 0.9.2-beta.13
Der Vorab-Check schaut sich jetzt das Teil selbst an, damit Fehldrucke und mehrfaches Slicen gar nicht erst entstehen.
- **Teil wird vor dem Slicen vermessen**: schwebende Bereiche, Überstände, zu lange Brücken (Grenze je Material), Wände schmaler als die Düse, Schwerpunkt neben der Standfläche, kleine Füße. Jeder Hinweis hat eine Lösung per Tipp
- **Stützen nur dort, wo sie nötig sind**, und möglichst nur ab der Druckplatte
- **✨ Alle beheben** und auf Wunsch „Vorschläge vor dem Slicen automatisch übernehmen“. Ist noch etwas Rotes offen, fragt „Platte slicen“ einmal nach
- **✏️ Wichtigste Werte** direkt im Vorab-Check ändern, ohne Umweg über die Einstellungen
- **🎯 Empfehlung** mit zwei freiwilligen Haken: „draußen oder warm“ und „muss genau passen“
- **Max. Qualität**: automatisch feinere Schichten an Rundungen und flachen Schrägen, am Teil abschaltbar
- **Max. Speed**: höchstens 80 % des Materialflusses aus dem Filamentprofil, als Reserve gegen Unterextrusion
- **Behoben**: Variable Schichthöhe zusammen mit Baumstützen brach mit „Einstellungen passen nicht zusammen“ ab
- **Behoben**: Die Vorlagen nehmen bei anderen Düsen als 0,4 mm das Profil der eigenen Düse mit passender Schichthöhe. Vorher brach z. B. „Max. Speed“ mit 0,2-mm-Düse ab
- **Behoben**: Baumstützen mit Düsen ab 0,8 mm brachen ab

## 0.9.2-beta.12
- **Kopf bewegen beim Centauri Carbon: Z-Pfeile folgen dem Bett.** Z↑ fährt das Bett hoch, Z↓ runter (vorher umgekehrt, weil der Drucker den Z-Wert zählt). Mindestabstand 0,2 mm bleibt als Schutz

## 0.9.2-beta.11
- **Kopf bewegen: neue Taste „🏠Z“ für die Z-Referenzfahrt.** Der Centauri Carbon verfährt die Z-Achse (und lehnt es sonst mit Code 3 ab) erst nach der Z-Referenzfahrt; „🏠“ fährt bewusst nur X/Y. Die neue Taste fährt die Höhe an, mit Sicherheitsabfrage, weil dabei die Düse auf ein Teil auf der Platte aufsetzen könnte (wohin der CC dafür fährt, ist nicht dokumentiert – Platte vorher frei räumen)
- Meldung bei Code 3 sagt jetzt: „erst 🏠 (X/Y), dann 🏠 Z tippen“
- **Am echten CC noch zu bestätigen:** ob nach „🏠Z“ auch Z↑/Z↓ gehen

## 0.9.2-beta.10
- **Bambu-Drucker: Vorschau zeigt jetzt Schichten, Druckzeit und Gramm.** Der G-Code von Bambu-Druckern hat einen anderen Kopf (`; CHANGE_LAYER`, `; FEATURE`, `total estimated time`), den die Vorschau bisher nicht las: sie zeigte 1 Schicht, keine Zeit und keine Gramm, obwohl der G-Code in Ordnung war. Schichtregler, Druckbahn-Typen und Zeit stimmen jetzt auch bei Bambu
- Kleinigkeiten aus den Testläufen: ungültige IP beim Verbindungstest meldet jetzt deutsch „IP-Adresse ungültig“, und der G-Code-Abruf eines fehlgeschlagenen Slices gibt „Zu diesem Auftrag gibt es keinen G-Code“ (404) statt eines Serverfehlers

## 0.9.2-beta.9
- **OrcaSlicer 2.5.4 statt 2.5.3** (Fehlerkorrekturen der Orca-Entwickler: weitere Filamente übernehmen nicht mehr Einstellungen des ersten, Gitter- und Baumstützen, Löcher neben inneren Brückenschichten, Profile für Prusa, Qidi, Sovol und Snapmaker U1). Geprüft: Würfel mit allen 1201 Druckerprofilen mit der echten 2.5.4-CLI (1197 ok, vorher 1196), Vergleich 2.5.3 gegen 2.5.4 auf fünf Druckern mit gleichem Filament und gleicher Schichtzahl, alle Druckertypen simuliert, drei Test-Agenten (Einsteiger, Profi, Fehlbedienung) ohne Absturz und ohne Druck ohne Bestätigung. Versionsanzeige in den Einstellungen zeigt jetzt 2.5.4

## 0.9.2-beta.8
Alle Druckertypen simuliert und jede Funktion durchgespielt, alle 1201 Druckerprofile mit der echten Orca gesliced. Vorher liefen 1093 durch, jetzt 1196. Ein Simulator ersetzt keinen echten Drucker.
- **Slicen**: Lücken in Herstellerprofilen werden ausgeglichen (u. a. Anycubic, Wanhao, Raise3D, Dremel, Cubicon, Delta-Drucker)
- **Prusa MK4S, CORE One, CORE One L**: Prozessprofile erscheinen jetzt, vorher war die Liste leer
- **Sperrflächen der Platte** werden genau beachtet, auch als Rahmen oder Streifen (Anycubic Kobra 3 und Kobra 3 Max, Qidi X-Plus 4). Vorher galt dort fast die ganze Platte als gesperrt
- **OctoPrint**: Start, Fortsetzen und Fertig werden richtig erkannt (vorher teils „Abgebrochen“), Dateinamen mit Leerzeichen starten
- **PrusaLink**: Der Speicher wird selbst erkannt (USB-Stick oder Raspberry Pi), die Datei wird nur einmal übertragen
- **Bambu Lab im LAN**: Die Übertragung wird sauber beendet, vorher konnte das Ende der Datei verloren gehen. Bricht sie trotzdem ab, versucht Orca es einmal neu
- **Sicherer**: Ein Start während eines laufenden Drucks wird abgelehnt, „Platte ist leer“ wird schon vor dem Hochladen geprüft
- Verbindungsfehler im Klartext (nicht erreichbar, Zugang abgelehnt, Datei fehlt)
- **Handbuch** überarbeitet, neu: „Welcher Drucker kann was?“

## 0.9.2-beta.7
- **Kopf bewegen am Centauri Carbon: Ablehnung jetzt mit allen Angaben.** Lehnt der Drucker das Bewegen ab (Basti, CC1, Z-Achse, „Code 2“), nennt die Meldung jetzt Achse und Weg, den Antwortcode beider Befehlsformate (Step/Distance) und die gemeldete Kopfposition, dazu die möglichen Gründe (außerhalb des Fahrbereichs, nicht referenziert, Befehl dieser Firmware unbekannt). Ein Foto der Meldung reicht dann zur Eingrenzung. Das Verhalten selbst ist unverändert: Der Drucker bewegt sich bei Ablehnung nicht

## 0.9.2-beta.6
- **Spulenwechsel mit einem Tipp** (Gerät → 🧵 Spulen): „Neue Rolle (1 kg) eingelegt“ oder „In den Drucker einlegen“, 10 Sekunden lang rückgängig zu machen. Bei jeder Spule steht „eingelegt seit …“, das Datum lässt sich ändern
- **Am Drucker gestartete Drucke zählen mit** (Elegoo): Nach dem Druck liest Orca den Verbrauch aus der Datei auf dem Drucker, zieht ihn von der Spule ab und zeigt den Druck im Verlauf. Am echten Drucker noch nicht bestätigt
- **Hohe, schmale Teile**: Der Vorab-Check schlägt „Hinlegen“ vor, wenn das Teil liegend sicherer steht
- „Beste Lage“ behält deine Drehung und rechnet einzeln gestreckte oder gespiegelte Teile richtig
- X und Y zeigen immer die Mitte des Teils, und „Drehen Z“ dreht immer auf dem Bett, auch wenn das Teil gekippt ist. „Auto-Ausrichten“ heißt jetzt „Platzsparend drehen“, weil es genau das tut
- **Trocknen und Vorheizen schalten zuverlässiger ab**: Ist der Drucker beim Ablauf der Zeit nicht erreichbar, warnt Orca und schaltet das Bett aus, sobald er wieder antwortet. Nach einem Neustart des Add-ons läuft die Zeit weiter, ein kaltes Bett heizt nicht von selbst wieder auf

## 0.9.2-beta.5
- **Zeitraffer direkt nach dem Druck** (Elegoo): Unter „Gerät“ erscheint „🎬 Zeitraffer speichern“, sobald der Drucker das Video fertig hat. Vom Handy aus lässt es sich dann teilen
- „Stabil“ in Alltagssprache beschrieben, Felder rutschen am Handy nicht mehr unter die Knopfleiste

## 0.9.2-beta.4
- **Neu: 🧵 Spulen** (Reiter Gerät). Einmal anlegen, danach zieht Orca nach jedem Druck den Verbrauch ab, bei Abbruch anteilig. Vor dem Druckstart kommt ein Hinweis, wenn das Filament nicht reicht
- **Neu: 💧 Wochenverlauf der Filament-Feuchte.** Box antippen, dann erscheint die Kurve der letzten 7 Tage aus Home Assistant mit deinen Grenzwerten
- **Startkarte auf der leeren Platte**: laufender Druck mit Endzeit, fast leere Spule, zu feuchte Box oder „nochmal drucken“. Höchstens zwei Zeilen, jede führt per Tipp zur Stelle
- „Bitte Platte abräumen“ lässt sich abhaken. Vor jedem Druck wird weiter gefragt
- Frühere Drucke zeigen bei Abbruch den ungefähren Verbrauch statt der vollen Menge

## 0.9.2-beta.3
- **Neu: Meldung nach der ersten Schicht** mit Kamerabild (Bild in der Home-Assistant-App bei `notify.mobile_app_…`). Unter „Gerät“ geht dazu die Kamera an, mit „Passt“ ist die Frage erledigt. Einmal je Druck, abschaltbar unter Aufträge → Meldung & Kamera-Prüfung. Am echten Drucker noch nicht bestätigt
- **Neu: ↻ Nochmal drucken** nach dem Druck und im Verlauf. Gestartet wird wie immer erst nach „Platte ist leer“
- **Fehler beim Slicen im Klartext** mit einem Knopf zur Lösung, z. B. „Anordnen und neu slicen“. Orca-Einzelheiten sind zugeklappt

## 0.9.2-beta.2
- **Neu: Das gilt für diesen Slice.** Eine Karte beim Vorbereiten zeigt Profil, Schnellwahl, eigene Änderungen und Werte einzelner Teile mit altem und neuem Wert und ↺. Oranger Punkt am Reiter Einstellungen bei ungespeicherten Änderungen. Die Vorschau zeigt, womit gesliced wurde
- **Neu: Vorab-Check** vor dem Slicen (Haftung und Rand, Lage, Stützen, Temperaturen, Druckplatte, Schichthöhe, Material) mit „Beheben“. Vor dem Druckstart zusätzlich: Passt und reicht das eingelegte Filament? Es wird nie etwas ungefragt geändert
- **Neu: Materialtipps und 🎯 Empfehlung passend zum Bauteil** für Wände, Füllung, Deckschichten und Rand (Richtwerte, läuft ohne Internet)
- **Neu: Bett langsam abkühlen** bei ABS, ASA, PA und PC (aus, 15–60 min), gegen Verzug. Am echten Drucker noch nicht bestätigt
- Bedienung: „Platte slicen“ und „Drucken“ bleiben immer sichtbar, Werkzeuge sind beschriftet, geänderte Platte meldet „neu slicen“, fehlender Drucker wird vor der Platten-Abfrage gemeldet, Teile neben der Platte lösen eine Rückfrage aus. Am Handy öffnet sich das Teil-Fenster erst beim Antippen
- Einstellungen zeigen bei aktiver Schnellwahl die Werte, die wirklich gelten, und lehnen ungültige Eingaben ab. Zurück auf „Profil“ behält eigene Änderungen (vorher gingen sie verloren)
- Hinweise ohne Meldungsflut: Über „Platte slicen“ steht immer nur der wichtigste, mit Lösungsknopf. Weitere sind zugeklappt
- Vorab-Check erkennt auch Teile, die ineinander stehen, auf einer Kante stehen oder zu groß für die Platte sind (Anordnen, Hinlegen, Verkleinern). Empfehlungen lassen sich an derselben Stelle zurücknehmen
- Am PC stehen die Einstellungen jetzt neben dem Modell. Speichern bei aktiver Schnellwahl übernimmt Vorlage und eigene Werte in das neue Profil
- Behoben: Ein angeklicktes Teil konnte am PC an der Maus hängen bleiben. Die Eingabetaste in Textfeldern brach ab statt zu bestätigen
- Behoben: Drehen und „Beste Lage“ schoben Teile von der Platte, neue Teile landeten in der Ecke, Anordnen setzt die Gruppe jetzt in die Mitte, 🧪 war am Handy bei leerer Platte verdeckt

## 0.9.2-beta.1
- Gleicher Stand wie die stabile Version 0.9.1, nur die Nummer ist neu

## 0.9.1
- **Neu: 💧 Filament-Feuchte.** Im Reiter Gerät zeigt Orca unter ⚡ Energie & Steckdose die Luftfeuchte (und optional die Temperatur) deiner Filament- und Trockenboxen aus Home Assistant. Einrichten über ⚙ Einrichten: Feuchtesensor aus HA wählen, Namen vergeben, beliebig viele Boxen. Grün/gelb/rot nach einstellbaren Grenzen (Standard: gelb ab 30 %, rot ab 45 % rF). Nur im Home-Assistant-Add-on, nur Anzeige

## 0.9.1-beta.2
- **Neu: 💧 Filament-Feuchte.** Im Reiter Gerät zeigt Orca unter ⚡ Energie & Steckdose die Luftfeuchte (und optional die Temperatur) deiner Filament- und Trockenboxen aus Home Assistant. Einrichten über ⚙ Einrichten: Feuchtesensor aus HA wählen, Namen vergeben, beliebig viele Boxen. Grün/gelb/rot nach einstellbaren Grenzen (Standard: gelb ab 30 %, rot ab 45 % rF). Nur im Home-Assistant-Add-on, nur Anzeige

## 0.9.1-beta.1
- Gleicher Stand wie die stabile Version 0.9.0, nur die Nummer ist neu. Ab jetzt zählen die Betas von der stabilen Version aus weiter

## 0.9.0
**Einmalig zu tun (Android-App):** Bitte die App auf die neueste Version bringen, sonst fehlen Speicherdialog und Kamera-Neustart. Meldet sich das Update nicht oder lädt es nicht: einmal **OrcaMobile.apk** von der [Release-Seite](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest) laden und über die alte App installieren. Einstellungen bleiben erhalten.

**Neu**
- **Einfacheres Update:** Home Assistant lädt ein fertiges Image, statt das Add-on selbst zu bauen
- **STEP-Dateien** (.step/.stp) direkt laden
- **Rückgängig ↶ / Wiederholen ↷** beim Vorbereiten, Vorderseite der Platte markiert, Werkzeugleiste mit ☰ einklappbar
- **Fertigen Slice neu bearbeiten** (↩️ unter Aufträge → Geslicte Dateien), für Slices ab dieser Version
- **Sperrzone 🚧:** ein fertiges Teil darf auf der Platte liegen bleiben
- **Einstellungen als Text** für eine KI exportieren und Vorschläge geprüft übernehmen (Einstellungen → ⇅ PC/Cloud → 📝 Als Text)
- **🕹 beim Kamerabild:** Kopf bewegen, Temperaturen setzen, ASA/ABS vorheizen, Filament auf dem Heizbett trocknen
- **⚡ Energie & Steckdose:** Verbrauch je Auftrag, Drucker ein- und ausschalten, automatisch aus nach dem Druck, Vorlage für eine Notabschaltung per Rauchmelder
- **Kalibrierung** mit Erklärung, eigenen Testwerten und Sicherung vor dem Übernehmen
- **Elegoo Centauri Carbon:** Canvas-Fächer auslesen (⇩ Vom Drucker), Vorschaubild auf dem Display, Grund einer Pause anzeigen, Auftragsbild auch bei Start am Display
- **Bambu Lab (experimentell):** Anmeldung und Live-Status über das Bambu-Konto, `.gcode.3mf` herunterladen oder aufs NAS legen

**Verbessert**
- Oberfläche am PC deutlich flüssiger, Vorbereiten und Vorschau schneller
- Kamerabild ohne Rückstand über VPN und Nabu Casa, mehrere Geräte gleichzeitig, startet nach App-Wechsel von selbst wieder
- Schnellvorlagen beim Centauri Carbon deutlich langsamer und damit zuverlässiger
- Gleichmäßiger Fortschrittsbalken beim Slicen, keine Hänger mehr bei schlechter Verbindung
- Teile per Finger zuverlässiger auswählen und verschieben
- Android-App: alle Downloads über den Speicherdialog, auch über Nabu Casa und VPN

**Behoben**
- Slicen brach bei manchen Druckerprofilen mit „Code 238 / -18“ ab
- Eigene Prozess-Änderungen gingen bei aktiver Schnellwahl verloren
- Nach „Stopp“ sah es aus, als liefe der Druck noch
- Upload zu einem pausierten Elegoo ergab „500 Internal Server Error“, jetzt steht der Grund da
- Fehler in den Übersetzungsdateien im Supervisor-Protokoll

**Noch nicht am echten Drucker bestätigt:** Trocknen über 1 Stunde hinaus (beim ersten Mal das Bett kontrollieren), Druckstart über die Bambu-Cloud. Gedruckt wird weiterhin nie automatisch.

## 0.8.4-beta.97
- **Fix: Kamerabild kam nach dem Zurückholen der App nicht wieder.** Ursache (seit beta.95): Schlugen die Bildanfragen im Hintergrund fehl, schaltete sich die Kamera ganz aus und startete beim Zurückkommen nicht mehr. Jetzt startet sie immer von selbst neu, solange du sie nicht ausgeschaltet hast
- **Robuster beim Zurückkommen:** Die Kamera wartet nicht mehr erst auf den Drucker, hängende Anfragen werden nach 5 s neu gestellt, und solange das Netz (z. B. VPN) noch fehlt, versucht Orca es eine Minute weiter. Lädt die App nach längerer Pause neu, läuft die Kamera beim Öffnen von „Gerät“ wieder
- Mit simulierter Kamera im Browser nachgestellt, in der echten Android-App ungetestet

## 0.8.4-beta.96
- **Elegoo: Pausengrund wird angezeigt.** Pausiert der Drucker, steht der gemeldete Grund (z. B. „Filament verklemmt/verstopft“) in der Geräteansicht und im Kamera-Vollbild. Druckt er von selbst weiter, bleibt die Info bis zum nächsten Auftrag stehen, mit Anzahl, Uhrzeit und Schicht der letzten Pause. Nennt der Drucker keinen Grund, steht das da
- **Fix: „Nivelliert“ mitten im Druck war falsch beschriftet.** Die Zustände 18 bis 21 heißen laut Elegoos eigenem Code „Druck startet“, „Nivellieren fertig“, „Aufheizen fertig“ und „Referenzfahrt fertig“. Auch „Wird fortgesetzt“, „Fehler“ und die Filament-Zustände haben jetzt Klartext statt „Status 12“
- Gegen den simulierten Drucker getestet, am echten CC ungetestet. Ob der CC bei jeder Pause einen Grund meldet, ist offen

## 0.8.4-beta.95
- **Oberfläche am PC deutlich flüssiger.** Ursachen: Die 3D-Ansicht zeichnete ununterbrochen dasselbe Bild (60-mal pro Sekunde, auch ohne Änderung), beim Verschieben eines Teils wurde bei jeder Mausbewegung das ganze Modell neu durchgerechnet, und beim Öffnen der Seite wurde immer schon die letzte Vorschau geladen. Jetzt: gezeichnet wird nur bei Änderungen, Verschieben und Auswählen rechnen den Umriss nicht mehr neu, die Vorschau lädt erst beim Öffnen des Reiters und mehrere Teile laden gleichzeitig. 3D-Daten werden auf dem Server schneller gepackt (gleiche Größe)
- **Speicher der Grafikkarte wird wieder freigegeben.** Bisher blieb bei jedem Wechsel des Slices die alte Vorschau im Grafikspeicher
- **Fix: Vorschau „Farbe nach Filament“ brach bei großen Slices ab** (Fehler „Maximum call stack size exceeded“)
- **Schneller vor und nach dem Slicen.** Vorbereiten der Teile rund 3-mal so schnell (Zwischendatei wird nur noch leicht gepackt), G-Code-Auswertung für die Vorschau rund 2,5-mal so schnell. Das eigentliche Slicen in OrcaSlicer dauert gleich lang, am G-Code ändert sich nichts
- **Vorschau öffnet in App und Browser schneller.** Die Linien werden jetzt klein gepackt übertragen, im Test ein Bruchteil der Datenmenge (wichtig unterwegs, über VPN und Nabu Casa). Ältere Slices werden beim ersten Öffnen umgepackt
- **Kamerabild ohne Rückstand, auch über VPN und Nabu Casa.** Ursache: Der Server schickte jedes Bild der Reihe nach; bei langsamer Leitung staute sich alles und das Video hinkte immer weiter hinterher (im Test bei 4 Mbit/s nach 20 s über 16 s, jetzt 0,2 s). Jetzt zählt immer nur das neueste Bild, und reicht die Leitung nicht, kommen kleinere Bilder
- **Mehrere Geräte gleichzeitig an der Kamera.** PC und Handy teilen sich einen Strom zum Drucker, bisher warf das zweite Gerät das erste hinaus. Auch das Kontrollbild „Platte leer?“ unterbricht das Live-Bild nicht mehr. Hängt die Kamera, wird das Bild abgedunkelt und Orca verbindet von selbst neu
- Die Android-App zeigt dieselbe Oberfläche und bekommt alles mit dem Add-on-Update, ein App-Update ist nicht nötig
- Gemessen im Test-Browser ohne Grafikkarte; an einem echten PC und Handy noch ungetestet

## 0.8.4-beta.94
- **Elegoo: Upload zu einem pausierten Drucker gibt jetzt eine klare Meldung statt „500 Internal Server Error“.** Der CC lehnt Uploads ab, solange ein Auftrag pausiert ist oder gestoppt wird. Orca prüft das jetzt vorher (nichts wird hochgeladen, nichts gedruckt) und nennt, wenn bekannt, den Pause-Grund. Lehnt der Drucker den Upload sonst mit HTTP-Fehler ab, steht ein Hinweis auf laufenden Auftrag/vollen Speicher da. Ungetestet am echten CC

## 0.8.4-beta.93
- **Teile auf der Platte zuverlässiger antippen und verschieben (Touch).** Ursachen: Der Finger-Zähler blieb nach abgebrochenen Berührungen hängen (dann wurde nichts mehr ausgewählt), jeder Finger konnte das Teil bewegen (Sprünge beim Zoomen), und die Berührungsebene lag auf der Platte statt auf der Oberfläche des Teils. Jetzt: nur der Finger, der das Teil angefasst hat, bewegt es; erst ab ca. 8 px Fingerweg (Tippen verschiebt nichts); das Teil bleibt mit dem Mittelpunkt auf der Platte. Ungetestet am echten Handy
- **Schließen-Kreuz im Objektmenü nicht mehr von der Werkzeug-Seitenleiste verdeckt.** Auf schmalen Handy-Bildschirmen war die Leiste (＋, Raster, ↶ ↷ …) länger als die Platte und ragte über das Objektmenü. Jetzt bricht sie bei wenig Platz in eine zweite Spalte nach links um, und das Menü liegt immer über der Leiste. Neu: Knopf ☰ ganz oben in der Leiste klappt sie ein (nur ☰ bleibt sichtbar); die Wahl wird gemerkt. Am echten Handy ungetestet

## 0.8.4-beta.92
- **Trocknen: Bett-Ziel wird alle 30 Minuten erneuert.** Der Drucker hat die Bettheizung nach rund 1 Stunde von selbst abgeschaltet (Leerlauf-Schutz). Jetzt sendet Orca während des Trocknens alle 30 min das Ziel erneut, solange kein Druck läuft (Protokoll: „Bett-Ziel … erneuert“). Am echten CC ungetestet, ob das die Abschaltung verhindert

## 0.8.4-beta.91
- **Trocknen/Vorheizen übersteht einen Neustart des Add-ons (z. B. Update).** Bisher ging der Timer dabei verloren: Das Bett blieb ewig an, ohne Banner, Countdown und Abschaltung. Jetzt merkt sich Orca das Trocknen (Datei preheat.json im Add-on-Speicher) und nimmt es nach dem Start wieder auf, mit der Restzeit. Lief die Zeit während des Neustarts ab, wird das Bett kurz nach dem Verbinden ausgeschaltet und die Meldung „Filament trocken“ gesendet. Am echten Drucker ungetestet

## 0.8.4-beta.90
- **Fertigen Slice neu bearbeiten (↩️ unter „Aufträge“ → Geslicte Dateien).** Holt die Platte genau so zurück, wie sie beim Slicen war: dieselben Teile mit Lage, Objekt-Einstellungen, Profile, Schnellwahl, Filamente und ungespeicherte Änderungen. Dann Einstellungen oder Platte ändern und neu slicen. Der Name wird vorgeschlagen mit hochgezählter Nummer („Halter“ → „Halter 1“); wer den alten Namen eintippt, behält ihn (der alte Slice bleibt in der Liste, nichts wird überschrieben). Die aktuelle Platte wird vorher automatisch als Projekt „Vor Neubearbeitung …“ gesichert. Gedruckt wird nichts, Start weiter nur mit „Platte leer“. Gilt für Slices ab dieser Version (ältere haben keine gespeicherte Platte); Sperrzonen werden nicht mit zurückgeholt. Am echten Server mit der App ungetestet (nur Server-Logik geprüft)
## 0.8.4-beta.89
- **Slice-Balken gleichmäßiger, kein „Hängen bei 96 %“ mehr.** Ursache: Nach Orca (bis 95 %) wertet der Server den G-Code für die Vorschau aus (und fügt ein Vorschaubild ein) – bei großen Platten dauert das Minuten, der Balken stand dabei still. Jetzt zählt diese Phase von 96 auf 99 % nach Dateifortschritt („Vorschau wird erstellt (37 %)“). Und: Zwischen den groben Orca-Meldungen zählt der Balken alle 4 s um 1 % weiter (höchstens 4 % über dem letzten echten Wert, nie über 94 %), damit man sieht, dass etwas läuft. Am echten Server mit großer Platte ungetestet
## 0.8.4-beta.88
- **App hängt nicht mehr bei schlechter Verbindung (VPN).** Ursache: Abfragen an den Server hatten kein Zeitlimit. Blieb eine Antwort aus (Verbindung „halb tot“), wartete die App ewig – auch die Slice-Fortschrittsabfrage, die Warteschlange und die Druckerabfrage stapelten sich. Jetzt: Zeitlimit 20 s (lesen) / 60 s (schreiben), Uploads und Druckerübertragung ohne Limit. Beim Slicen wird nach einem Zeitlimit einfach neu abgefragt (der Server slict weiter, bis 15 Min). Warteschlange und Druckerstatus fragen nicht mehr doppelt, solange die letzte Antwort fehlt. Läuft das Abschicken des Slice-Befehls selbst ins Limit, gibt es einen Hinweis statt automatischer Wiederholung (kein doppeltes Slicen). Am echten schwachen Netz ungetestet
## 0.8.4-beta.87
- **Trocknen und Vorheizen pausieren das Steckdosen-Auto-Aus.** Sonst hätte Orca den Drucker mitten im Trocknen stromlos schalten können (Drucker ist dabei „bereit“, Düse kalt, ohne Leistungssensor greift nur Wartezeit + Düse). Solange Trocknen/Vorheizen läuft, schaltet Auto-Aus nicht ab, die Energie-Karte zeigt „Trocknen/Vorheizen läuft“, und auch das Ausschalten von Hand ist gesperrt (erst unter 🕹 → Temperatur „Alles aus“). Danach gilt Auto-Aus wieder wie vorher. Am echten Drucker ungetestet

## 0.8.4-beta.86
- **Trocknen-Knopf tat nichts (Hauptursache).** Der Klick wurde in der App nie an die Geräte-Steuerung weitergereicht (nur Knöpfe mit „heat-…“ wurden erkannt, der neue hieß „dry-go“). Jetzt öffnet er die Rückfrage und startet das Trocknen. Zusätzlich vorsorglich: Trocknen schickt nur das Bett, und beim Elegoo CC wird jede Zieltemperatur als eigener Befehl gesendet (auch ASA/ABS-Vorheizen und „Alles aus“). Am echten CC ungetestet

## 0.8.4-beta.85
- **Trocknen: klare Rückmeldung.** Solange getrocknet wird, steht im Gerät-Reiter über dem Status ein Banner „🧺 Trocknet: Rest h:mm · Bett Ist / Soll“, auch bei geschlossenem 🕹-Fenster. Scheitert der Start, bleibt die Fehlermeldung rot unter dem Trocknen-Knopf stehen (nicht nur als kurzer Hinweis). Meldet der CC ein bestätigtes Setzen, aber den alten Zielwert, zeigt der Fehler jetzt die gemeldeten Werte und steht im Add-on-Protokoll. Am echten CC weiter ungetestet

## 0.8.4-beta.84
- **Filament trocknen auf dem Heizbett** (🕹 → 🌡 Temperatur & Vorheizen → 🧺 Filament trocknen): Material wählen (PLA 50 °C/5 h, PETG 65/6, TPU 55/6, ABS/ASA 80/5, PA 80/8, PC 80/6; Bett 40–100 °C und 1–12 h frei einstellbar). Nur das Bett heizt, die Düse bleibt kalt; die Spule liegt unter einem Deckel/einer Box auf dem Bett. Der Rest-Countdown steht im Heizbereich. Nach Ablauf geht das Bett aus und Orca meldet „Filament trocken“ über den eingestellten Benachrichtigungsdienst (sonst HA-Mitteilung). Nur ohne laufenden Druck, ein Druck startet dadurch nie; von Hand ändern oder „Alles aus“ bricht das Trocknen ab. Läuft im Add-on: bei Neustart des Add-ons während des Trocknens bleibt das Bett an, aber ohne Timer und Meldung. Am echten Drucker ungetestet

## 0.8.4-beta.83
- **Schnellvorlagen beim Elegoo Centauri Carbon deutlich langsamer (Fehldrucke, vor allem mit Canvas, weil zu schnell).** Die Herstellerprofile fahren dort Wände 160 mm/s, Innenwand/Füllung 200 mm/s, Solid 250 mm/s, Beschleunigung 10000 mm/s², Leerfahrt 500 mm/s. Neu nur für CC-Druckerprofile (alle Düsen): **Max. Qualität** Außenwand 60, Innenwand 100, Füllung/Solid 120, Deckfläche 60, Brücke 40, 1. Schicht 30, Leerfahrt 250 mm/s, Beschleunigung 3000 (Außenwand 2000, Leerfahrt 5000). **Stabil** Außenwand 80, Innenwand 120, Füllung 150, gleiche Beschleunigungen. **Max. Speed** bleibt die schnellste, aber gebremst: Außenwand 120, Innenwand 150, Füllung 180, Beschleunigung 5000 (Außenwand 3000, Leerfahrt 8000). Andere Drucker und eigene ✎-Anpassungen bleiben unverändert (eigene Werte gewinnen weiter). Am echten CC ungetestet

## 0.8.4-beta.82
- **Temperatur nachjustieren im 🕹-Fenster (🌡 Temperatur & Vorheizen):** je Düse und Bett Tasten −5, +5 und Aus (Basis ist die aktuelle Zieltemperatur, Grenzen wie bisher: Düse ≤ 300 °C, Bett ≤ 110 °C). Beim Einschalten (Setzen oder +5 aus „aus“) fragt Orca vorher nach. Nur ohne laufenden Druck, ein Druck startet dadurch nie. Gilt für alle Druckertypen mit Heiz-Unterstützung (Elegoo, Klipper, OctoPrint); sonst bleibt der Bereich ausgeblendet. - **Popup per Antippen:** Tippt man im Gerät-Fenster auf Düse oder Bett, öffnet sich ein Fenster mit Ist- und Soll-Temperatur (live) und Eingabefeld mit Setzen und Aus. Gleiche Grenzen und Rückfrage beim Einschalten. Funktioniert auch während des Drucks (Düse/Bett live nachjustieren, falls der Slice falsche Werte hatte; mit Rückfrage, gilt bis zum nächsten Filamentwechsel-Befehl im G-Code oder Druckende). Die ±5-Knöpfe im 🕹-Fenster bleiben im Druck gesperrt. Nicht bei Mehrkopf-Druckern (Düse). Am echten Drucker ungetestet

## 0.8.4-beta.81
- **Vorbereiten: Rückgängig ↶ und Wiederholen ↷** (Tasten rechts im 3D-Bild, am PC Strg+Z / Strg+Y). Gilt für alles auf der Platte: Drehen, Flachlegen, Verschieben, Skalieren, Anordnen, Teil hinzufügen/löschen, Platte leeren, Teil-Einstellungen. Bis zu 60 Schritte, gelten bis zum Neuladen der Seite. Schnell aufeinanderfolgende Änderungen (z. B. Regler ziehen) zählen als ein Schritt. Farbbemalung ist nicht enthalten
- **Plattenvorderseite im 3D-Bild markiert:** orange Linie an der Vorderkante und Schriftzug „▲ VORNE ▲“ davor, unabhängig von einer Beschriftung der Platte

## 0.8.4-beta.80
- **Auto-Aus: Grund statt „wartet, bis die Düse unter … °C ist“.** Schaltet die Steckdose nach der Wartezeit nicht ab, zeigt das Gerät-Fenster jetzt den echten Grund (Auftrag wartet, Düse heiß, Drucker nicht bereit oder HA-Fehler). Ein Fehler beim Verbrauchsbuchen oder beim Schalten blockiert Auto-Aus nicht mehr still, sondern wird protokolliert und angezeigt.

## 0.8.4-beta.79
- **Steckdosen-Auto-Aus nur bei Standby-Leistung.** Ist ein Leistungssensor gewählt, schaltet Orca nur ab, wenn die Leistung die ganze Wartezeit durchgehend unter der Standby-Schwelle bleibt (einstellbar, Standard 10 W; darüber startet die Zeit neu, unbekannter Wert zählt als „nicht im Standby“). Bei WLAN-Abbruch des Druckers (Status getrennt) entscheidet allein dieses Kriterium (nur wenn zuvor ein Druck lief und Auto-Aus scharf ist), so wird bei WLAN-Problemen nie mitten im Druck abgeschaltet. Ohne Leistungssensor verhält sich alles wie bisher (bei getrenntem Drucker nie abschalten). Im Simulationstest geprüft, an echter Steckdose ungetestet

## 0.8.4-beta.78
- **Fix: Kamera im Browser zeigte nur ein kaputtes Bild („Bildstrom kam an, der Browser kann ihn nicht anzeigen“).** Orca schneidet jetzt die JPEG-Bilder aus dem Druckerstrom und gibt sie in sauberer multipart-Rahmung (feste Grenze, Länge je Bild) weiter, statt die Rahmung des Druckers durchzureichen. Mit echtem Chromium gegen einen Mock-Strom mit fremder Rahmung geprüft, am echten Drucker ungetestet
- **Notbehelf:** Kann der Browser den Strom trotzdem nicht anzeigen, schaltet die Kamera selbst auf Einzelbilder um (neuester Frame eines einzigen Stroms zum Drucker, im Test mit dem Mock-Drucker ca. 5 Bilder/s, also so schnell wie die Quelle), statt schwarz zu bleiben

## 0.8.4-beta.77
- **Kamera im Browser: Grund bei „Kamera getrennt“ sichtbar (Diagnose).** Meldet der Browser einen Kamerafehler, ohne dass das Add-on einen Fehler kannte, prüft die Seite die Kameraanfrage selbst und zeigt den echten Grund an (z. B. „HTTP 401“, „HTTP 404“, „unerwarteter Inhalt“, „Netzwerkfehler“). Unerwartete Fehler im Add-on werden ebenfalls gemeldet statt verschwiegen. Dient dazu, die Ursache des weiter getrennten Browser-Kamerabilds zu finden, die Anzeige im Browser selbst ist unverändert
## 0.8.4-beta.76
- **Fix: Kamera im Browser meldete sofort „Kamera getrennt“ (seit beta.71).** Das Zwischen-Zurücksetzen des Bildes löste im Browser einen Scheinfehler aus; außerdem verband jeder Fokuswechsel die Kamera neu. Beides entfernt, App-Resume bleibt

## 0.8.4-beta.75
- **Knopf „⏻ Drucker einschalten“ im Geräte-Fenster.** Ist für den Drucker eine Steckdose eingerichtet (⚡ Energie & Steckdose), der Drucker getrennt und die Steckdose aus, erscheint oben im Geräte-Fenster ein Knopf, der die Steckdose über Home Assistant einschaltet – auch aus der Ferne. Orca verbindet sich nach ca. 25 s neu. Es wird nur Strom geschaltet, nie ein Druck gestartet. Mit echter Steckdose ungetestet

## 0.8.4-beta.74
- **Kalibrierung: Erklärung und Testparameter je Test.** Beim Antippen eines Tests (🧪) erscheint zuerst eine Kurzerklärung und die einstellbaren Werte (z. B. Temperatur Start/Ende/Schritt, PA-Bereich, Rückzug-Schritt, Volumenstrom-Bereich; leer = Standard). Erst „Testmodell erzeugen“ slict. Der Server prüft die Grenzen (Fehler 400 bei unsinnigen Werten)
- **Übernehmen mit Bestätigung und Sicherung:** Vor dem Speichern zeigt die App „Alt → Neu“ und das Zielprofil und fragt nach. Bei eigenen Profilen wird einmalig eine Sicherung „… (vor Kalibrierung)“ angelegt, Systemprofile bleiben unverändert (wie bisher Kopie „… (kalibriert)“)
- Automatische Auswertung ist nicht möglich: Das Ergebnis (bestes Segment/Plättchen/Höhe) muss der Mensch am gedruckten Teil ablesen. Am echten Drucker ungetestet

## 0.8.4-beta.73
- **Fix Android-App-Update: Datei hieß „OrcaMobile.apk (1)“ und ließ sich nicht installieren**, wenn noch eine alte OrcaMobile.apk im Download-Ordner lag (Android hängt dann „ (1)“ hinter die Endung). Die App schlägt jetzt einen eindeutigen Namen mit Datum vor, z. B. `OrcaMobile-20261215-0815.apk`. Braucht die neue App-Version. Ist die Datei schon falsch benannt: im Dateimanager auf `OrcaMobile.apk` umbenennen (Endung „.apk“ ans Ende) und antippen. Am echten Handy ungetestet

## 0.8.4-beta.72
- **Fix: Kein Vorschaubild auf dem Display des Centauri Carbon.** Die Orca-CLI läuft ohne Bildschirm und schreibt oft kein Vorschaubild in den G-Code (obwohl das Druckerprofil 320×320 und 160×160 verlangt). Der CC liest sein Display-Bild aber aus diesem G-Code-Block. Jetzt fügt der Server nach dem Slicen selbst Vorschaubilder (PNG, 320×320 + 160×160, Orca-Format) in den G-Code ein, falls keine vorhanden sind. Vorhandene Orca-Bilder bleiben unangetastet. Am echten CC ungetestet

## 0.8.4-beta.71
- **Fix: Kamerabild blieb schwarz, wenn man die App im Kamera-Vollbild in den Hintergrund schob und zurückkam.** Die Android-WebView meldet den Wechsel oft nicht als „Seite verdeckt“, der Kamerastrom war dann tot, aber nichts startete ihn neu. Jetzt sendet die App beim Zurückkommen ein Signal („orca-resume“), die Kamera wird frisch verbunden (Vollbild bleibt offen). Zusätzlich Neustart bei Fokus-Rückkehr und sauberes Abbrechen des alten Stroms
- **Braucht die neue Android-App** (Selbstupdate) **und** das Add-on; ohne App-Update greift nur der Fokus-Teil. Am echten Handy ungetestet

## 0.8.4-beta.70
- **Bambu (LAN, FTP-Upload): Regression aus beta.67 zurückgenommen.** Seit beta.67 lud Orca beim Senden an den Drucker bevorzugt Orcas echte `.gcode.3mf` statt der schlanken Eigenverpackung hoch – bei René kam danach aber gar nichts mehr am Drucker an (App zeigte „erfolgreich gesendet“, SD-Karte blieb leer), obwohl der direkte SD-Karten-Weg vorher nachweislich funktioniert hatte (0.8.7/beta.28: Datei kam an, Druck startete, auch wenn er danach wegen der Signatur-Ablehnung gestoppt wurde)
- Untersuchung (Git-Historie) zeigt: Die FTP/FTPS-Mechanik selbst (Port, Login, Speichermethode) ist seit beta.28 unverändert – einzige Änderung war der Wechsel auf die größere, echte `.gcode.3mf` in beta.67, und genau dieser neue Zweig wurde von keinem Test abgedeckt
- Der Live-Druckweg (▶ Drucken / Nur hochladen) nutzt jetzt wieder die schlanke Eigenverpackung wie vor beta.67. Die echte `.gcode.3mf` bleibt unverändert für „Aufs NAS“ und den Download-Knopf verfügbar – dort ist sie unkritisch, weil kein Live-Upload zum Drucker stattfindet
- **Noch nicht am echten Drucker bestätigt** – das ist eine begründete Vermutung aus dem Vergleich der Codestände, kein abschließend bewiesener Fix. René testet erneut „Nur hochladen“ (ohne Start)

## 0.8.4-beta.69
- **Neu: Temperaturen und ASA/ABS-Vorheizen im 🕹-Fenster beim Kamerabild** (zugeklappt unter „🌡 Temperatur & Vorheizen“). Düse, Bett (und Raum, wo der Drucker eine Bauraumheizung hat, z. B. Klipper mit `heater_generic chamber`) von Hand setzen, „Alles aus“, dazu die aktuellen Zielwerte als Platzhalter. Für Elegoo CC, Klipper und OctoPrint
- **ASA/ABS vorheizen:** ein Knopf heizt das Bett auf 100 °C (Düse bleibt kalt, kein Nachtropfen), damit sich der geschlossene Bauraum aufwärmt – der CC hat keine eigene Bauraumheizung. Zeit 10–60 min wählbar, live Anzeige von Restzeit, Bett- und Raumtemperatur; ab 40 °C Raum meldet die App „warm genug“. Nach Ablauf schaltet der Server die Heizung selbst ab, **wenn bis dahin kein Druck läuft** (läuft einer, bleibt die Heizung unberührt)
- **Beim Druckstart mit ASA/ABS-Filament** bietet der Prüfdialog „Platte leer?“ denselben Vorheiz-Knopf an. Gestartet wird weiterhin nur nach deiner Bestätigung – Heizen startet nie einen Druck
- Sicherheit: nur auf Tipp, nie während eines Drucks (dort weiter ⚙ Drucker-Details → Steuerung), Grenzen Düse 300 / Bett 110 / Raum 60 °C prüft der Server
- **Centauri Carbon: Zieltemperatur-Befehl korrigiert.** Die Oberfläche schickte bisher `TargetTempNozzle/Hotbed`, der Drucker kennt aber `TempTargetNozzle/Hotbed` (wie in seinem Status und in der HA-Integration). Orca setzt die Werte jetzt so und prüft am Status, ob der Drucker sie übernommen hat – sonst klare Meldung. **Am echten CC noch zu bestätigen**

## 0.8.4-beta.68
- **Android-App: „⬇ Laden“ beim App-Update nutzt jetzt auch den Speicherdialog** statt des Android-Downloadmanagers (der scheiterte über Nabu Casa/VPN, siehe beta.65 – das Update war dabei vergessen worden). Speicherort wählen, danach „OrcaMobile.apk“ antippen und installieren. Braucht einmalig die neue App-Version (Direktlink aus dem GitHub-Release, falls das alte Update nicht lädt)

## 0.8.4-beta.67
- **Bambu (LAN, FTP-Upload): Der Server lädt jetzt Orcas echte `.gcode.3mf` auf die microSD** statt der schlanken Eigenverpackung – der X1C kann so die Vorschau zeigen. „Nur hochladen“ (ohne Start) braucht weder Signatur noch Entwicklermodus; gestartet wird dann am Drucker-Display. Druckstart per Orca bleibt wie bisher mit „Platte leer“-Bestätigung. Am echten X1C ungetestet (Renés SD ist laut Basti repariert)

## 0.8.4-beta.66
- **Bambu-Drucker: „🗄️ Aufs NAS“ speichert jetzt eine echte `.gcode.3mf`** (Basti, für René: Datei per NAS auf die microSD, Drucker zeigt Vorschau – ohne Bambu Studio/PC). Orca 2.5.3 erzeugt sie selbst (`--export-3mf`): enthält G-Code samt Prüfsumme, Vorschaubilder, Druck- und Filament-Einstellungen. Keine bloße Umbenennung. Neu auch: `api/jobs/<id>/gcode3mf` zum Herunterladen
- Alle anderen Drucker unverändert: dort bleibt es bei `.gcode`. Die Auswahl richtet sich nach dem Drucker, es gibt keinen neuen Knopf. Bei Kalibrier-Slices (G-Code wird nachträglich geändert) bleibt es bei `.gcode`
- Bei Bambu lädt der Knopf unter der Vorschau jetzt ebenfalls die `.gcode.3mf` („.gcode.3mf laden“); in der Android-App läuft das über den Speicherdialog aus beta.65 (keine neue App-Version nötig)
- **Am echten X1C noch ungetestet** (Datei erscheint auf microSD mit Vorschau?). Gedruckt wird dadurch nichts; „Platte leer“ bleibt Pflicht

## 0.8.4-beta.65
- **Android-App: alle Downloads über den Speicherdialog** (G-Code laden, 3MF/STL/ZIP-Export, Zeitraffer-Video). Bisher übergab die App die Adresse an den Android-Downloadmanager, der die Home-Assistant-Anmeldung nicht kennt und über Nabu Casa/VPN scheiterte. Jetzt wählst du den Speicherort, die App lädt die Datei selbst mit derselben Anmeldung wie die Oberfläche (große G-Codes werden direkt in die Datei geschrieben, nicht im Arbeitsspeicher gehalten). Fehlgeschlagene Downloads hinterlassen keine halbe Datei
- **Braucht ein App-Update** (neue Version der Android-App aus dem GitHub-Release; die App meldet sie selbst). Das Add-on selbst ist unverändert. Ohne Speicherdialog (selten) fällt die App auf den alten Weg zurück

## 0.8.4-beta.64
- Nur Doku/Kommentare, keine Funktionsänderung: Bambu-Handbuch beschreibt nur noch den offiziellen Weg über die Konto-Integration „Bambu Open Network" (die bisherige Erwähnung von Extraktions-Repos aus Bambus geschlossener Software wurde entfernt). Code-Kommentare zur Browser-Kompatibilität der Bambu-Cloud-Anbindung neutraler formuliert

## 0.8.4-beta.63
- **Schnelleres Update: Home Assistant lädt jetzt ein fertiges Image (GHCR) statt das Add-on lokal zu bauen** (Basti). Das Image wird automatisch nach den Tests für amd64 und aarch64 gebaut. Es bleibt alles wie vorher, nur der Update-Weg ist ein anderer
- Falls ein Update einmal „Image nicht gefunden“ meldet: kurz warten (Image wird nach dem Release noch gebaut) und neu versuchen

## 0.8.4-beta.62
- **Behoben: „💾 Als Datei“ (Text für die KI) scheiterte in der Android-App mit „Fehler bei Download“** (Basti). Der Android-Download-Manager lud die Datei als eigener System-Dienst neu vom Server und kam z. B. über Nabu Casa oder VPN nicht durch
- Jetzt öffnet die App den Android-Speicherdialog und schreibt den schon fertigen Text direkt (UTF-8, Name `Orca-…txt`), ganz ohne Netzwerk. **Braucht die neue App-Version** (Selbst-Update der App); mit der alten App und im Browser bleibt der normale Download
- Sonst nichts geändert: alle anderen Downloads (3MF, STL, Profile) laufen wie bisher

## 0.8.4-beta.61
- **Behoben: Sperrzone meldete „Es würde in Sperrzone gedruckt“, obwohl alles frei war** (Basti, runde Teile). Orca fasst runde Linien zu Bögen zusammen (G2/G3, beim Centauri Carbon an). Die Prüfung hat dafür die Zone um den ganzen Bogenradius vergrößert – bei fast geraden Bögen oft über 100 mm, also Fehlalarm weit weg von der Zone
- Bögen werden jetzt in kurze Stücke (≤ 1 mm) zerlegt und genau geprüft. Echte Verstöße werden weiter erkannt (neuer Test)

## 0.8.4-beta.60
- **Behoben: Änderungen aus dem KI-Text kamen beim Slicen nicht an, wenn eine Schnellwahl aktiv war** (Basti, z. B. „Stabil“ + Glätten). Filament-Werte gingen, Prozess-Werte wurden still verworfen – im neuen Slice stand wieder der alte Stand
- Jetzt gilt **die letzte Auswahl**: Änderungen (KI-Import oder von Hand) nach der Schnellwahl gelten obendrauf. Tippst du danach wieder auf eine Schnellwahl (z. B. „Max. Qualität“), ersetzt sie deine Änderungen an genau ihren Werten (Meldung „… eigene Änderung(en) daran ersetzt“); andere Änderungen bleiben
- **Behoben: „💾 Als Datei“ beim Text für die KI kam am Handy nicht im Download-Ordner an** (Basti). Android startete den Download der `.md`-Datei, verwarf ihn aber still
- Die Datei heißt jetzt `….txt` (normaler Text, Inhalt unverändert) – das kennt jedes Handy und jede KI. Beim Einlesen gehen `.md` und `.txt` weiter
- Kleinigkeit: „Als Datei“ ohne vorher erstellten Text sagt jetzt, was zu tun ist

## 0.8.4-beta.59
- **Behoben: Update brach beim Bauen ab** („failed to build … git clone … exit code 128“). Beim Installieren lädt Home Assistant die Drucker-Profile von GitHub; ein kurzer Aussetzer von GitHub oder der Internetverbindung ließ bisher das ganze Update scheitern
- Die Profile werden jetzt mit bis zu 8 Versuchen auf drei Wegen geladen (git mit Filter, git ohne Filter, Quellcode-Archiv), mit Pausen dazwischen. Klappt gar nichts, steht im Protokoll ein klarer Hinweis (Internet/DNS des HA-Hosts prüfen)
- Sonst keine Änderung an der App

## 0.8.4-beta.58
- **Einstellungen als Text jetzt mit Teilen und aus dem fertigen Slice.** Ziel: Platte einmal slicen, ansehen, dann mit einer KI besprechen, welches Teil was braucht
- **📝 in der Vorschau** (neben ✏️): exportiert genau die Werte, mit denen der G-Code entstanden ist (so wie Orca sie bekommen hat), dazu Druckzeit, Gewicht, Schichten und Warnungen. Im Fenster „📝 Als Text“ wählbar: „Aktuelle Platte“ oder „Slice in der Vorschau“
- **Teile auf der Platte** im Text: Größe, Volumen, Auflagefläche (Warnung bei sehr kleiner Auflage), Überhänge flacher als 45°, Filament, eigene Einstellungen je Teil, Modifier, Höhenbereiche, Bemalung
- **Feld „Wofür sind die Teile?“** (optional, bleibt gespeichert) – kommt oben in den Text, damit die KI den Zweck kennt
- **Import je Teil:** `[teil 2]` in der KI-Antwort setzt Prozess-Einstellungen nur für Teil 2 (als Objekt-Einstellung). Nicht vorhandene Teile und Nicht-Prozess-Werte werden mit Grund abgelehnt
- Werte, die die App selbst setzt (Druckplatte, Slot-Farbe, Spülmengen), und das Beispiel im KI-Hinweis werden beim Import nicht als Änderung gelesen
- Slices aus älteren Versionen haben keine gespeicherten Werte – dann einmal neu slicen

## 0.8.4-beta.57
- **Behoben: Nach „Stopp“ sah es aus, als liefe der Druck noch** (Basti am Centauri Carbon). Der CC behält nach dem Abbruch Schicht und Datei des alten Auftrags, die App zeigte darum „Bereit“ mit „Schicht 125 / 253“ und alle Druckknöpfe
- Schicht, Datei und Fortschritt stehen nur noch da, solange gedruckt wird (bei Gestoppt/Fertig mit Vermerk, bei „Bereit“ gar nicht)
- Knöpfe passend zum Zustand: ⏸ Pause nur beim Drucken, ▶ Weiter nur wenn pausiert, ■ Stopp solange etwas läuft
- Hängt der Drucker wirklich (Zustand „Bereit/Gestoppt“, aber der Drucker meldet weiter „Druckt“, oder „Wird gestoppt“ länger als 1 Minute), zeigt die App das rot mit Tipp (am Display bestätigen, sonst aus/ein) und ■ Stopp bleibt da, um den Stopp erneut zu senden

## 0.8.4-beta.56
- **Neu: Slice-Einstellungen als Text – zum Besprechen mit einer KI (Claude, Gemini, ChatGPT).** Einstellungen → ⇅ PC/Cloud → 📝 Als Text
- Export: Drucker, Prozess, Filamente, ungespeicherte Änderungen und Schnellwahl – genau das, was gerade gesliced würde. Oben die Abweichungen vom Systemprofil als Tabelle (deutscher Name, Orca-Schlüssel, Wert, Systemwert), unten alle Werte als `schluessel = wert`. 📋 Kopieren oder 💾 Als Datei (.md, ab beta.60 .txt). Zugangsdaten (Drucker-Adresse, API-Schlüssel, Passwörter) sind nie dabei
- Import: Antwort der KI oder Datei einfügen → Prüfen. Gelesen werden nur echte Orca-Einstellungen; Werte werden gegen Typ, Min/Max und Auswahlliste geprüft (vgl. Orca-Abbruch -18), Fließtext der KI wird ignoriert. Vorher siehst du jede Änderung alt → neu und kannst einzelne abwählen
- Übernommen wird als ungespeicherte Änderung (gilt sofort fürs Slicen); Systemprofile werden nie überschrieben, „Speichern“ legt wie gewohnt ein eigenes Profil an
- Getestet: Export → Import ergibt bei allen 73 Elegoo-Druckerprofilen keine Abweichung

## 0.8.4-beta.55
- **Neu: Sperrzone – ein fertiges Teil darf auf der Platte liegen bleiben.** ＋ → 🚧 Sperrzone, Rechteck um das zur Seite geschobene Teil ziehen, Höhe eintragen. Orca legt dort keine Teile hin, druckt dort keinen Rand und leitet die Leerfahrten außen herum (+5 mm Abstand). Gilt je Platte, Kachel zeigt 🚧
- Technik: Die Zone geht als „Kollisionsvolumen“ (`bed_exclude_volumes`, neu in OrcaSlicer 2.5) an Orca. Zusätzlich prüft der Server den fertigen G-Code selbst – Orca selbst warnt nur und druckt bei unmöglicher Umleitung einfach durch. Fährt etwas durch die Zone (Startcode/Spüllinie, Zone teilt die Platte), wird **nicht gedruckt** und die App nennt Zeile und Grund
- Auto-Nivellierung wird bei Sperrzone für diesen Druck immer ausgeschaltet (auch über die Warteschlange); die Abfrage „Platte leer?“ fragt dann „frei bis auf die Sperrzone?“
- ▦ Anordnen hält die Zone frei, Teile in der Zone werden rot
- Nicht umleitbar (steht nicht im G-Code): Referenzfahrt, Düsenreinigung, Filamentwechsel – beim ersten Mal zuschauen

## 0.8.4-beta.54
- **Neu: Kopf bewegen direkt beim Kamerabild (🕹).** Unten rechts im Kamerabild, auch im Vollbild als Einblendung. Schrittweite 0,1 / 1 / 10 mm, Tasten X− X+ Y+ Y− Z↑ Z↓ und 🏠 Referenzfahrt X/Y. Zweck: fertige Teile (z. B. PLA) per Kamera beobachten und mit dem Kopf vorsichtig von der Platte schieben, ohne zum Drucker zu gehen
- Sicherheit (prüft der Server, nicht nur die App): nur wenn kein Druck läuft (auch nicht pausiert), nur die festen Schritte, langsam (20 mm/s, Z 5 mm/s), immer nur eine Bewegung gleichzeitig (Doppeltipp fährt nicht doppelt), Z nie unter 0,2 mm. Die Referenzfahrt fährt bewusst nur X/Y – eine Z-Referenzfahrt würde die Düse in der Bettmitte aufs Bett fahren, wo noch Teile liegen
- Für **Elegoo Centauri Carbon**, **Klipper/Moonraker** und **OctoPrint**. Kopfposition wird angezeigt (CC, Klipper)
- **Centauri Carbon: noch am echten Drucker zu bestätigen.** Die Referenzfahrt (SDCP-Befehl 402) nutzt auch die HA-Integration für den CC. Für das Bewegen (Befehl 401) ist das Datenformat nicht öffentlich dokumentiert – Orca prüft darum an der gemeldeten Kopfposition, ob sich wirklich etwas bewegt hat, und schreibt Antwort und Position ins Add-on-Protokoll („SDCP Bewegen …“). Bewegt sich nichts, kommt eine klare Meldung statt Stillschweigen

## 0.8.4-beta.53
- **Neu: STEP-Dateien (.step/.stp) laden** – direkt aus dem CAD-Programm (Fusion, FreeCAD, Onshape, SolidWorks …), ohne vorher STL zu exportieren. Geht über ＋ → 📂 Datei laden, Teilen → Orca Mobile und 🗄 Vom NAS
- Umgewandelt wird mit OpenCASCADE (dieselbe CAD-Bibliothek, die OrcaSlicer für STEP nutzt) in einem eigenen Prozess: eine kaputte Datei kann den Server nicht abstürzen lassen und der Arbeitsspeicher ist danach sofort wieder frei (Raspberry Pi)
- Genauigkeit 0,05 mm (weit unter Düse und Schichthöhe). Alle Körper einer STEP-Datei bleiben ein Objekt, so wie sie im CAD zueinander liegen
- Kaputte oder leere STEP-Dateien ergeben eine verständliche Meldung statt eines Fehlers
- Wunsch aus dem simon42-Forum

## 0.8.4-beta.52
- **Bambu-Cloud-Druckstart jetzt über Bambus Druck-Schnittstelle (REST).** Statt den Druckbefehl selbst per Cloud-MQTT zu senden (das lehnt der Drucker als unsigniert ab), meldet Orca den Druck jetzt über `POST /v1/iot-service/api/user/print` an Bambus Server an – **so macht es auch Bambu Handy**. Bambus Server signiert den Befehl selbst und schickt ihn an den Drucker. Kein Entwicklermodus, keine eigene Signatur
- Die komplette Server-Antwort wird ins Add-on-Protokoll geschrieben – falls Bambu noch ein zusätzliches Feld erwartet, lässt sich der Befehl damit gezielt nachbessern
- Scheitert der Druckstart, läuft kein Rohdruck los (ein abgelehnter REST-Aufruf startet nichts) und der Grund steht im Klartext in der App
- **Noch am echten Drucker zu bestätigen** (René testet). Slicen, Hochladen und Live-Status laufen unverändert

## 0.8.4-beta.51
- **Sicherheit (Bambu-Cloud): bei abgelehntem Druckbefehl sofort Stopp.** Der X1C lehnt einen direkt über die Cloud gesendeten Druckbefehl ab (am Display „Die Überprüfung des MQTT-Befehls ist fehlgeschlagen"). Wie beim LAN-Weg sendet Orca jetzt sofort einen STOPP an den Drucker, damit kein unbeaufsichtigter Rohdruck losläuft, und meldet den Grund im Klartext
- **Behoben: Druck-Fehler waren in der App unsichtbar.** Scheiterte der Druckstart, kam nur „502 Bad Gateway" ins Protokoll, in der App aber keine Meldung (Home Assistant reicht den Grund bei 502 nicht durch). Jetzt wird der Klartext-Grund in der App angezeigt
- Hinweis: Der Cloud-Druckstart ist damit noch nicht gelöst – der direkte Weg (Befehl selbst über die Cloud-MQTT senden) wird vom Drucker als unsigniert abgelehnt. Slicen, Hochladen und Live-Status funktionieren weiter. Der richtige Weg (Druckauftrag erst als Cloud-Aufgabe anlegen, damit Bambus Server den Befehl signiert) ist der nächste Schritt

## 0.8.4-beta.50
- **Behoben (Bambu-Cloud): der Zugangs-Token wurde beim Speichern verworfen.** Beim Speichern eines Cloud-Druckers hat das Setup das Token-Feld geleert, weil die Cloud-Ansicht kein Passwort-Feld hat (das Token kommt ja aus der Anmeldung). Dadurch stand nach dem Speichern „Kein Zugang gespeichert" und der Drucker blieb „getrennt" – der eigentliche Grund, warum die Cloud-Verbindung bisher nie zustande kam. Jetzt bleibt der Token beim Speichern erhalten
- Nach dem Update bitte einmal „Verbindung → Anderes Konto / neu anmelden", anmelden, Drucker wählen, speichern – danach sollte der Cloud-Drucker verbinden

## 0.8.4-beta.49
- **Bambu-Cloud: klare Meldung, was wirklich fehlt.** Statt immer nur „Bitte am Bambu-Konto anmelden" sagt die App (Fehlerzeile und Drucker-Details → Status) jetzt konkret: „Kein Drucker gewählt", „Kein Zugang gespeichert – bitte erneut anmelden" oder „Benutzer-ID fehlt". So sieht man sofort, ob z. B. nur der gespeicherte Zugangs-Token fehlt
- Hinweis dabei: Beim **Umbenennen oder Neu-Anlegen** eines Cloud-Druckers muss man sich einmal neu am Bambu-Konto anmelden, damit der Token wieder hinterlegt ist

## 0.8.4-beta.48
- **Bambu-Cloud: Benutzer-ID zuverlässiger ermitteln.** Manche Konten liefern einen Token, aus dem sich die Benutzer-ID nicht direkt lesen lässt. Orca fragt sie jetzt zusätzlich über einen zweiten Konto-Endpunkt (`/my/profile`) ab und akzeptiert mehr Feldnamen
- **Klarer Grund sichtbar:** Lässt sich die Benutzer-ID trotzdem nicht ermitteln, zeigt die App jetzt den konkreten Grund direkt in der Fehlerzeile und unter „Drucker-Details → Status" (z. B. HTTP-Code oder welche Felder die Cloud geliefert hat) – statt nur „Bitte am Bambu-Konto anmelden". So lässt sich die Ursache ohne Protokoll-Suche erkennen

## 0.8.4-beta.47
- **Bambu-Cloud schonender bei Fehlversuchen:** Wenn sich der Cloud-Drucker nicht verbinden kann, versucht Orca es jetzt höchstens alle 5 Minuten erneut (statt jede Minute), und die Benutzer-ID wird höchstens alle 15 Minuten neu abgefragt. So wird Bambus Cloud nicht mit Anfragen überhäuft und stuft den Zugriff nicht fälschlich als Bot ein (verhindert eine mögliche Sperre)

## 0.8.4-beta.46
- **Behoben (Bambu-Cloud): der Cloud-Drucker blieb „getrennt" mit der Meldung „Bitte am Bambu-Konto anmelden", obwohl angemeldet.** Dem gespeicherten Drucker fehlte die Benutzer-ID (uid) für den Cloud-MQTT-Login – beim Anmelden ließ sie sich nicht aus dem Token lesen. Orca ermittelt die uid jetzt beim Verbinden selbst aus dem Token bzw. den Konto-Einstellungen. Das heilt auch bestehende Drucker, ohne neu anzumelden
- Bleibt die uid unauffindbar, steht der Grund jetzt klar im Add-on-Protokoll (Zeile „Bambu-Cloud uid: …")

## 0.8.4-beta.45
- **Behoben (Bambu-Cloud): der Cloud-Drucker blieb dauerhaft „getrennt".** Die Status-Verbindung (Cloud-MQTT) wurde gar nicht erst gestartet. Jetzt verbindet sich der Cloud-Drucker und zeigt Live-Status – Voraussetzung für den Druckstart
- **Weniger verwirrend:** Beim Bearbeiten eines gespeicherten Cloud-Druckers steht jetzt „Gespeicherter Drucker: …" statt der Warnung „kein Drucker im Konto"
- Verbindungsmeldungen (verbunden / getrennt mit Grund) stehen jetzt im Add-on-Protokoll – hilft bei der Fehlersuche

## 0.8.4-beta.44
- **Neu: Auftragsbild auch bei Drucken, die am Centauri Carbon selbst gestartet wurden.** Bisher erschien das kleine Bild unten links im Kamerabild nur bei Aufträgen aus Orca. Jetzt holt Orca es sonst direkt vom Drucker: laufender Auftrag (TaskId) → Auftragsdetails (SDCP-Befehl 321) → Vorschaubild aus der Druckdatei. Das Bild läuft über das Add-on, klappt also auch per Fernzugriff
- Aufträge aus Orca zeigen weiter das farbige Orca-Bild. Liefert der Drucker kein Bild (z. B. Datei ohne Vorschau), bleibt es einfach weg – kein Fehler
- Noch ungetestet am echten Drucker (Simulator-Test grün)
- **Behoben: Fehler „Can't read YAML file … translations/de.yaml / en.yaml“ im Supervisor-Protokoll.** Ein Doppelpunkt im Hilfetext zur Option „Drucker“ machte die Übersetzungsdateien ungültig (seit beta.17). Folge war nur, dass die Optionen im Add-on-Konfigurationsfenster ohne Namen/Beschreibung erschienen. Die CI prüft diese Dateien jetzt

## 0.8.4-beta.43
- **Neu (Bambu-Cloud): Druckstart ohne Entwicklermodus.** Der G-Code wird als schlanke .3mf in dein Bambu-Konto (Cloud) geladen und der Druck über Bambus Cloud gestartet – die Cloud signiert den Befehl selbst, der Drucker bleibt im normalen Cloud-Modus (Companion-App läuft weiter). AMS-Zuordnung Filament 1 → Fach 1 usw. wie im LAN-Modus
- **„Nie automatisch drucken" bleibt:** der Druck startet erst, nachdem du bestätigt hast, dass die Platte leer ist
- Noch **experimentell / am echten Drucker ungetestet** – Rückmeldungen willkommen

## 0.8.4-beta.42
- **Behoben (Bambu-Cloud): „Speichern" meldete „bitte oben einen Drucker wählen", obwohl einer gewählt war.** Beim Speichern wurde die Drucker-Auswahl versehentlich wieder geleert (es gibt beim Cloud-Konto kein Seriennummer-Eingabefeld). Jetzt bleibt der gewählte Drucker erhalten und das Speichern klappt

## 0.8.4-beta.41
- **Behoben (Bambu-Cloud, Nachbesserung zu beta.39): Geräteliste wurde weiter mit „HTTP 403" blockiert.** Ursache: wir haben neben der Browser-Tarnung noch unsere eigenen Kennungs-Header (u. a. User-Agent) mitgeschickt – die haben die Tarnung überschrieben, und Cloudflare hat uns wieder als Bot erkannt. Jetzt wird bei der Geräteabfrage **nur** der Anmelde-Token mitgeschickt, alle Browser-Header liefert die Tarnung (genau wie die HA-Bambu-Integration)
- Bei einem 403 steht der Antwort-Auszug jetzt im Add-on-Protokoll (zeigt, ob es Cloudflare oder die Bambu-API ist); ein echter Cloudflare-Block wird klar benannt

## 0.8.4-beta.39
- **Behoben (Bambu-Cloud): die Drucker des Kontos werden jetzt gefunden.** Bambus Cloud hatte die Geräteabfrage mit „HTTP 403" abgewiesen, weil sie unseren Client nicht als Browser erkannte. Der Cloud-Zugriff gibt sich jetzt – wie die bekannte Home-Assistant-Bambu-Integration – als echter Browser aus und kommt durch. Betrifft nur das eigene Konto und die eigenen Drucker
- Technik: HTTP-Aufrufe laufen über `curl_cffi` (Browser-Tarnung) in einem Hintergrund-Thread; neue Abhängigkeit im Add-on

## 0.8.4-beta.38
- **Neu: Canvas-Fächer am Centauri Carbon auslesen.** Orca fragt den Drucker (SDCP-Befehl 324), welches Filament in welchem Canvas-Fach steckt: Hersteller, Typ, Name (z. B. „ELEGOO PLA Matte“), Farbe und Temperaturbereich – so wie es der Drucker per RFID-Etikett erkennt bzw. am Display eingestellt wurde
- **Knopf „⇩ Vom Drucker“** bei den Filamenten funktioniert jetzt auch beim Centauri Carbon: Fach 1–4 wird Filament 1–4, mit passender Farbe und passendem Orca-Profil (z. B. „Elegoo PLA Matte @ECC“). Leere Fächer werden gemeldet. Nur auf Knopfdruck, es wird nichts ungefragt umgestellt
- **Drucker-Details:** neuer Abschnitt „Canvas“ mit allen Fächern, dem aktiven Fach und „Automatisch nachfüllen“; Rohdaten unter „Alle Rohdaten → canvas“
- Ohne Canvas oder mit älterer Firmware kommt eine klare Meldung. Noch ungetestet am echten Drucker (Feldformat aus der CC1-Firmware 1.4.49)

## 0.8.4-beta.37
- **Bambu-Cloud: Diagnose, wenn kein Drucker im Konto gefunden wird.** Wenn die Geräteliste leer bleibt, steht jetzt im Add-on-Protokoll genau, was die Bambu-Cloud zurückgegeben hat (HTTP-Status, Antwort-Schlüssel, Auszug). So lässt sich erkennen, ob der Token abgelaufen ist, die Cloud blockt oder das Konto wirklich keine Drucker meldet
- **Der Grund wird auch in der App angezeigt:** Bei leerer Liste steht jetzt (falls vorhanden) die Ursache direkt unter dem Hinweis, statt dass der Fehler unsichtbar verschluckt wird
- **Robusteres Auslesen der Geräteliste:** auch abweichende Antwort-Formen der Cloud werden erkannt

## 0.8.4-beta.36
- **Behoben (Bambu-Cloud-Login): die Drucker-Auswahl erscheint jetzt zuverlässig.** Nach dem Anmelden werden **alle** Drucker des Kontos als anklickbare Liste (Name + Seriennummer, online/offline) angezeigt. Vorher konnte die Liste fehlen, wenn die Benutzer-ID nicht gelesen wurde – jetzt hängt die Anzeige am Login, nicht an der ID
- **Behoben: beim Umstellen eines bestehenden Druckers auf Cloud war scheinbar schon ein Drucker „gewählt".** Es wird keine alte Seriennummer mehr vorbelegt – man wählt bewusst aus der Kontoliste
- **Behoben: Es kam zuerst keine Code-Mail.** Der Code wird beim Anmelden jetzt genau einmal angefordert; der Knopf „Code erneut senden" bleibt als Reserve
- **Behoben: Fehlermeldungen (z. B. „bitte Drucker wählen") waren hinter dem Fenster versteckt.** Sie erscheinen jetzt sichtbar im Anmelde-Dialog

## 0.8.4-beta.35
- **Behoben (Bambu-Cloud-Login): es kamen zwei Code-Mails.** Die Anmeldung fordert den Code jetzt nur noch einmal an (der Login löst die E-Mail bereits selbst aus). Neuer Knopf **„Code erneut senden"**, falls keine Mail ankommt
- **Behoben: nach Code-Eingabe sprang es trotz erfolgreicher Anmeldung zurück zu E-Mail/Passwort.** Ursache war die Benutzer-ID-Erkennung aus dem Token – sie klappt jetzt zuverlässig (auch bei anders kodierten Tokens). Die Anmeldung bleibt nun bestehen und man kann den Drucker wählen
- Doppelte Klicks während der Anmeldung werden ignoriert (keine Mehrfach-Anfragen mehr)

## 0.8.4-beta.34
- **Behoben: Slicen brach bei manchen Druckern mit „Code 238 / -18 – Invalid parameter value(s) included in the 3mf file“ ab** (Issue #57). Einige mitgelieferte Herstellerprofile enthalten Werte außerhalb des erlaubten Bereichs, die die Orca-Oberfläche durchgehen lässt, die Orca-CLI aber ablehnt. Betroffen waren u. a. **Anycubic Kobra 3 V2, Kobra 3 Max V2, Kobra S1 Max, Kobra X, Creality K2, Snapmaker U1 (0.4+0.6) und SeeMeCNC BOSSdelta 500**. Orca setzt solche Werte jetzt vor dem Slicen in den erlaubten Bereich und zeigt bei sichtbaren Einstellungen einen Hinweis. Getestet: Würfel mit allen ~1200 Druckerprofilen von OrcaSlicer 2.5.3 – kein Abbruch -18 mehr
- **Besser:** Tritt der Fehler trotzdem auf (z. B. durch einen selbst eingetragenen Wert), nennt die Meldung jetzt die betroffene Einstellung
- Behoben: Profile des Herstellers BenFab (Datei mit BOM-Zeichen) brachen das Laden der Prozessprofile ab

## 0.8.4-beta.33
- **Neu: ⚡ Energie & Steckdose** (im Reiter ⎙ Gerät, zuklappbar). Eine Steckdose aus Home Assistant (Zigbee/WLAN) je Drucker auswählen, dazu optional Leistungssensor (W) und Energiezähler (kWh). Dann zeigt Orca Leistung und Verlauf der letzten 24 h, den Verbrauch pro Auftrag (kWh und €) und die mittlere Leistung beim Druck
- **Neu: Drucker per App ein- und ausschalten.** Ausschalten ist gesperrt, solange gedruckt wird oder pausiert ist; bei heißer Düse oder nicht erreichbarem Drucker fragt Orca nach
- **Neu: Automatisch ausschalten nach dem Druck** (einstellbar): erst wenn der Druck vorbei ist, die Wartezeit (Standard 60 min) abgelaufen ist und die Düse unter 50 °C liegt. Wartet noch ein Auftrag in der Warteschlange, bleibt der Drucker an. „Diesmal nicht“ setzt es einmal aus
- **Neu: Strom-Prognose** in der Vorschau (Ø-Leistung der letzten Drucke × Druckzeit) und Strom/Stromkosten unter ☰ Aufträge → Verbrauch
- **Neu: Rauchmelder-Notabschaltung als Home-Assistant-Blueprint** (`blueprints/orca_mobile_notabschaltung.yaml`). Läuft in HA selbst und greift deshalb auch ohne Add-on. Orca zeigt an, ob sie für die Steckdose aktiv ist. Anleitung: docs/energie.md

## 0.8.4-beta.32
- **Neu (Bambu, Druck ohne Entwicklermodus – anderer Weg): Anmeldung per Bambu-Konto (Cloud).** Statt den Druckbefehl selbst zu signieren (was die aktuelle Firmware ablehnt), geht Orca jetzt den Weg, den auch Bambu Handy nutzt: Anmeldung am **Bambu-Konto**, der Drucker bleibt im **normalen Cloud-Modus** – **kein Entwicklermodus**, die Companion-App läuft weiter. Im Druckersetup gibt es dafür die Verbindung **„Bambu Lab über Cloud-Konto"**: E-Mail + Passwort, bei Bedarf ein **Code per E-Mail**, dann den eigenen Drucker aus dem Konto wählen. Der Zugangs-Token wird lokal wie ein Passwort gespeichert
- In diesem Schritt funktionieren **Anmeldung und Live-Status** über die Cloud. Der **Cloud-Druckstart** (Datei in die Cloud laden + starten) folgt im nächsten Update – dann signiert Bambus Cloud den Befehl selbst, das Signatur-Problem entfällt
- Nur eigenes Konto/eigener Drucker; die inoffizielle Cloud-Schnittstelle ist eine Grauzone (im Handbuch vermerkt). Kein geschlossenes Bambu-Plugin – alles eigener, offener Code

## 0.8.4-beta.31
- **Neu: Zeitstempel im Add-on-Protokoll.** Jede Zeile im Log beginnt jetzt mit der Uhrzeit (`HH:MM:SS`), auch die Zugriffszeilen (`GET /api/…`). So lässt sich leichter sehen, was zu einem Druckversuch gehört (Wunsch von Tester René)
- **Behoben: „502 Bad Gateway" bei der Plattenprüfung an Druckern ohne Kamera (z. B. Bambu).** Die automatische Plattenprüfung braucht ein Kamerabild; Bambu wird noch nicht per Kamera unterstützt. Statt eines Fehlers steht jetzt der Hinweis, die leere Platte bitte direkt am Drucker zu prüfen. (Hinweis: Das `502` beim *Senden* kam von der noch abgelehnten Signatur – siehe beta.29; das volle Log von René wird ausgewertet, sobald es da ist.)

## 0.8.8
- **Sicherheit (Bambu, Drucken ohne Entwicklermodus): kein unbeabsichtigter Druck mehr bei abgelehnter Signatur.** Lehnt der Drucker den signierten Druckbefehl ab („mqtt message verify failed"), startete manche Firmware trotzdem einen Rohdruck – ohne Bettnivellierung, ohne Flusskalibrierung, ohne Filament aus dem AMS. Orca sendet jetzt bei einer Ablehnung sofort einen **Stopp** an den Drucker und meldet klar, dass **nicht** gedruckt wurde und man am Drucker prüfen soll. **Bitte den ersten Druck weiter beaufsichtigen** und im Zweifel den Knopf am Drucker drücken
- Das Signaturformat ist noch in Arbeit (die Ablehnung „verify failed" heißt, der Drucker akzeptiert die Signatur noch nicht). Mit dem Add-on-Protokoll eines echten Drucks lässt sich das genaue Format anpassen
- **Behoben: Bambu-Signatur blieb trotz eingetragenem Ordner inaktiv.** Der Pfad `sign_dir` wurde intern beim Aufbau der Druckerverbindung erneut verworfen – darum erschien auch die 🔐-Statuszeile nicht. Jetzt wird er durchgereicht; die Zeile zeigt den Zustand korrekt an
- **Besser: verständliche Meldung, wenn der Bambu-Drucker die Datei nicht speichern kann (FTP-Fehler 553/550).** Statt „553 Could not create file" steht jetzt der Grund da: beim X1/P1/A1 fehlt meist eine **MicroSD-Karte** (bei H2/P2 ein USB-Stick) mit freiem Platz, nicht gesperrt und richtig formatiert. Danach den Drucker neu starten und erneut senden
- **Neu: Signatur-Status beim Bambu-Drucker gut sichtbar.** Im Drucker-Fenster steht jetzt direkt unter der Verbindung eine Zeile **🔐 Signatur** (grün: aktiv, Druckerschlüssel vorhanden) bzw. **⚠️ Signatur** (gelb: etwas fehlt – z. B. welche `.pem`-Datei im Ordner fehlt). Man sieht also sofort, ob die Zertifikate gefunden wurden, statt nur „verbunden"
- **Neu: Standardordner für die Schlüssel.** Das Add-on legt beim Start `/share/orca_mobile/bambu` an (mit einer Lies-mich). Man kopiert die `.pem`-Dateien einfach dort hinein; im App-Druckersetup gibt es dafür den Knopf **„Standardordner verwenden"**. Das umgeht die Verwirrung mit den unterschiedlichen HA-Pfaden (Vorschlag von Tester René)
- **Behoben: Bambu-Signatur (Drucken ohne Entwicklermodus) wurde ignoriert, wenn der Drucker über die Add-on-Konfiguration angelegt war.** Der Pfad `sign_dir` wurde beim Einlesen der Konfig-Drucker verworfen und kam nie beim Signatur-Modul an. Jetzt wird er übernommen
- **Neu: `sign_dir` lässt sich jetzt direkt in der App einrichten.** Beim Bambu-Drucker gibt es unter „Drucken ohne Entwicklermodus (optional)" ein Feld für den Signatur-Ordner – man muss also nicht mehr die Konfig von Hand bearbeiten. Der Hinweis nennt die Pflicht-Dateien und dass der Ordner unter `/share` oder `/media` liegen muss (nicht `/config`, das sieht das Add-on nicht)
- **Behoben: Text, Logos und CAD-Formen schlugen bei Neuinstallation fehl** („module 'manifold3d' has no attribute 'FillRule'“). Die Geometrie-Bibliothek manifold3d ist am 09.12. in Version 4 mit geänderter Schnittstelle erschienen. Orca nutzt jetzt fest Version 3.x
- **Neu (optional, experimentell): Bambu drucken OHNE Entwicklermodus.** Neuere Bambu-Firmware nimmt Druckaufträge sonst nur im „Nur LAN“-/Entwicklermodus an – der macht aber die Bambu-Cloud und die Companion-App (Bambu Handy) unbrauchbar. Mit diesem Modul signiert Orca den Druckbefehl, sodass die Cloud/App weiter läuft. Es ist nur aktiv, wenn man es gezielt einrichtet; für alle anderen ändert sich nichts
- Einrichtung: beim Bambu-Drucker in der Add-on-Konfiguration `sign_dir` auf einen Ordner setzen (z. B. `/share/orca/bambu`) und dort die eigenen Schlüsseldateien `slicer_key.pem` + `slicer_cert.pem` ablegen. Diese stammen aus Bambus eigener Software und werden aus Lizenzgründen **nicht mitgeliefert**. Anleitung und Details: docs/bambu.md
- Automatisch gedruckt wird wie immer nie – der Start muss bestätigt werden. In den Drucker-Details zeigt eine Zeile „Signatur (Secure-Firmware)“, ob das Modul aktiv ist und den Druckerschlüssel kennt
- **Behoben: Licht am Centauri Carbon schaltet nicht (Firmware 1.4.x).** Der Drucker hat den Befehl quittiert, aber nicht geschaltet, und Orca hat das als Erfolg gewertet. Jetzt wird das Licht im Format gesendet, das mit Firmware 1.4.49 geht (1/0 statt true/false), danach prüft Orca am gemeldeten Zustand, ob es wirklich geschaltet hat. Klappt es nicht, kommt eine Meldung mit Grund statt stiller Nichtreaktion
- **Behoben: Kamera bleibt schwarz.** Orca versucht die Kamera jetzt zuerst direkt (Port 3031, wie die Drucker-Webseite), erst danach per Kamera-Befehl. Kommt kein Bild, gibt es eine Meldung mit Grund (z. B. „alle Kamera-Plätze am Drucker sind belegt“ oder „Kamera liefert kein Bild“) statt eines schwarzen Felds
- Antwortet der Drucker auf den Kamera-Befehl mit „belegt“, nimmt Orca nicht mehr still eine Ersatz-Adresse
- Log: Bricht die App eine Kamera-Anfrage ab (z. B. beim Neu-Öffnen), steht kein langer Fehlertext „No response returned“ mehr im Protokoll
- **Neu: Schnellvorlagen für den eigenen Drucker anpassen.** „Max. Qualität“, „Max. Speed“ und „Stabil“ lassen sich jetzt pro Druckerprofil verfeinern (z. B. Geschwindigkeit, Wände, Füllung, Temperaturen im Prozess). Weg: in *Vorbereiten* die Vorlage wählen → **✎ Diese Vorlage für meinen Drucker anpassen**, oder *Einstellungen → Prozess* → Profilauswahl → „⚡ Schnellvorlagen anpassen“. Ändern, **Speichern**, fertig
- Die ausgelieferten Standardwerte bleiben unverändert. Eigene Werte kommen beim Slicen obendrauf und gelten nur für das jeweilige Druckerprofil. **Standard** löscht sie wieder (mit Rückfrage)
- Angepasste Vorlagen tragen ein ✎, der Hinweis in *Vorbereiten* zeigt „✎ n eigene Werte für diesen Drucker“, im Auftrag steht „(angepasst)“
- **Neu: G-Code vom NAS laden.** Unter *＋ → 🗄️ Vom NAS* erscheinen jetzt auch fertige `.gcode`-Dateien (📄). Antippen übernimmt sie als Auftrag und öffnet die Vorschau. Von dort wie gewohnt senden, mit Rückfrage „Platte leer?“ drucken oder in die Warteschlange stellen. Nie automatischer Start
- Passt das Druckerprofil im G-Code nicht zum gewählten Drucker, warnt die App vorher
- „🗄️ Vom NAS“ gibt es jetzt auch direkt im Fenster „Diese Platte ist leer“. Das Fenster ist kompakter (zweispaltig), der doppelte Hinweis „Tippe auf ＋ …“ darunter entfällt
- **Behoben: Android-App zu klein.** Seit der iPhone-Anpassung (beta.14) gab es oben und unten doppelte Ränder (App und Webseite haben beide Platz für Status- und Navigationsleiste gelassen). Jetzt nur noch einmal, die 3D-Ansicht wird dadurch größer. Zusätzlich darf das Einstellungsfeld unten etwas weniger Höhe belegen (46 statt 52 % des Bildschirms)
- **Behoben: Fußzeile über den Knöpfen.** Der Hinweis „Orca Mobile – inoffiziell … Quellcode · Anleitung“ im Reiter *Gerät* lag teils mitten über Pause/Weiter/Stopp/Licht. Er hing fest am unteren Bildrand statt unter dem Inhalt. Jetzt steht er ganz unten nach „Dateien auf dem Drucker“, und die Links sind antippbar
Verbesserungen an **⇩ Vom Drucker** nach dem Test von stefanhintermayr am echten Snapmaker U1 ([Issue 22](https://github.com/bastiglaser/orca-mobile/issues/22)):
- **Behoben: Profil eines fremden Herstellers gewählt.** „3D-Fuel PLA+“ bekam „PolyTerra PLA+“ (Polymaker). Reihenfolge jetzt: Profil des eigenen Herstellers → Generic des Typs → Generic des Grundtyps (PLA+ → Generic PLA) → nur zur Not ein anderer Hersteller. Das Fenster zeigt jetzt auch, welches Profil gewählt wurde
- **Spoolman-Spule je Kopf beim U1:** Die Extended Firmware speichert sie in `print_task_config` → `filament_spool_id` (gesetzt mit `SET_SPOOL_ID`). Orca liest das jetzt aus und holt Hersteller, Farbe und Restgewicht der Spule aus Spoolman
- U1 ohne RFID-Etikett: `print_task_config` ist die Quelle, Platzhalter wie „NONE“ aus `filament_detect` werden ignoriert, leere Köpfe (`filament_exist`) übersprungen
- **Neu (Test): Bambu-Lab-Drucker im LAN-Modus** (X1, P1, A1, H2, P2 …) – Idee aus der Facebook-Gruppe. Noch **nicht am echten Drucker getestet**, nur mit Simulator. Rückmeldungen erwünscht
  - Einrichten im Assistenten: Hersteller BBL → Modell → Verbindung „Bambu Lab im LAN-Modus“ mit IP, Seriennummer und Zugangscode. Am Drucker „Nur LAN“ und bei neuer Firmware „Entwicklermodus“ einschalten
  - Senden per FTPS (G-Code wird wie bei Bambu Studio in eine .gcode.3mf verpackt), Starten/Pause/Weiter/Stopp/Licht und Status per MQTT, AMS-Fächer in den Drucker-Details und bei „Filamente vom Drucker“, Dateien auf der Speicherkarte ansehen/drucken/löschen. Kamera noch nicht
  - AMS-Zuordnung: Filament 1 = Fach 1, Filament 2 = Fach 2 …
  - Ohne Bambu-Cloud und ohne das geschlossene „Bambu Network Plugin“. Auch hier: nie automatisch drucken
  - Anleitung: Handbuch → Bambu Lab (docs/bambu.md)
- **🗄️ NAS: Dateien laden und speichern** (Idee aus der Community). Das NAS bindet Home Assistant selbst ein (*Einstellungen → System → Speicher → Netzwerkspeicher*, SMB oder NFS), Zugangsdaten bleiben in HA. Anleitung: docs/nas.md
  - **Laden:** *＋ → Vom NAS / Netzwerkspeicher* zeigt `/share` und `/media` mit allen STL-, 3MF- und OBJ-Dateien. Antippen legt die Datei auf die Platte
  - **Speichern:** 3MF-Projekt oder STL über *Projekte & Export → Ziel 🗄️ NAS*, G-Code über *Vorschau → 🗄️ Aufs NAS*. Ordner wählen oder neu anlegen, „Hier speichern“. Vorhandene Dateien werden nur nach Rückfrage überschrieben, gelöscht wird auf dem NAS nichts
- Nach dem Update das Add-on einmal neu starten, damit HA die Ordner einhängt
- **Eigene Profile nur beim passenden Drucker:** Eigene Filament- und Prozessprofile erscheinen jetzt nur noch bei den Druckern, denen sie in OrcaSlicer (Reiter „Abhängigkeiten“) zugeordnet sind, auch wenn die Zuordnung von einer eigenen Vorlage geerbt ist. Vorher tauchten sie bei allen Druckern auf. Profile ohne Zuordnung bleiben bei allen Druckern sichtbar. Danke an paeppi88 für den Fix (PR 38)
- **Auftragsbild im Kamerabild zuverlässiger:** Wird ein Auftrag aus der Warteschlange (oder direkt) gestartet, erscheint das kleine Vorschaubild unten links jetzt schon beim Aufheizen/Nivellieren. Vorher fehlte es oft, weil der Drucker in dieser Phase noch keinen (oder den alten) Dateinamen meldet. Kommt kein Bild, fragt die Geräteansicht alle 10 s erneut nach, statt aufzugeben
- **iPhone/iPad:** Orca lässt sich in Safari über „Teilen → Zum Home-Bildschirm“ als eigene App ablegen – jetzt mit richtigem Icon, ohne Safari-Leisten und ohne dass Knöpfe unter der Notch oder der Home-Leiste verschwinden
- Neue iOS-App (Test, noch unsigniert) im Repo: siehe Anleitung docs/ios.md
- **Plattenname in den Platten-Reitern:** Oben steht unter „Platte 1“, „Platte 2“ … jetzt der Name, den die Platte am Drucker bekommt, und darunter weiterhin die Anzahl der Teile. Beim Tippen ändert sich der Name sofort mit
- **Feld „🏷 Name am Drucker“ besser sichtbar:** eigener Rahmen, größere Schrift und kurze Erklärung. Solange kein Name eingetragen ist, ist der Rahmen orange, damit man ihn nicht übersieht. Leer lassen geht weiterhin (dann automatischer Name)
- **Kamera zoomen:** mit zwei Fingern ins Kamerabild zoomen (bis 6×), mit einem Finger das gezoomte Bild verschieben. Geht in der Geräteanzeige und im Vollbild, am PC mit dem Mausrad. Oben erscheint „🔍 2.5× · ↺“, Tippen darauf oder Doppeltipp ins Bild setzt den Zoom zurück (Doppeltipp ohne Zoom schaltet wie bisher das Vollbild)
- **⚙ Drucker-Details für alle Druckertypen:** Das Fenster zeigt jetzt bei jedem Drucker alles, was er über seine Schnittstelle meldet. Die Abschnitte liefert der Server je Druckertyp, das Fenster baut sie automatisch auf. Neue Werte erscheinen so ohne Umbau der Oberfläche
  - **Klipper/Moonraker:** Klipper- und Moonraker-Version, alle Temperaturen und Lüfter, Werkzeugkopf (Position, referenzierte Achsen, max. Geschwindigkeit/Beschleunigung, Tempo- und Flussfaktor, Pressure Advance, Z-Versatz), Filamentsensoren, Bett-Mesh, System (Rechner, CPU, RAM). Dazu der **Druckverlauf** mit Vorschaubild, Dauer, Schichten und Filamentverbrauch
  - **OctoPrint:** Version, Verbindung, alle Temperaturen, Druckerprofil (Bauraum, Düse, Köpfe), Zustand, Auftrag
  - **PrusaLink:** Name, Seriennummer, Düse, Firmware, Lüfterdrehzahlen, Fluss, Position, Speicher
  - **Elegoo:** wie bisher, Geräteinfo und Bauteile kommen jetzt auch vom Server
- **Alle Rohdaten vom Drucker** (zugeklappt, mit Suche): jeder einzelne Wert, den der Drucker liefert, z. B. „fan“ oder „temp“ eingeben
- „Steuerung“ erscheint nur noch bei Druckern, die sich steuern lassen (nicht bei PrusaLink)
- **⚙ Drucker-Details** (Elegoo Centauri Carbon): neuer Knopf in der Geräteanzeige, öffnet ein Fenster mit allem, was der Drucker hergibt. Die Geräteanzeige selbst bleibt aufgeräumt
  - **Status:** Druckerzustand, Temperaturen mit Zielwerten, Tempo, Lüfter, Z-Versatz, Position, Fehlercode
  - **Steuerung:** Temperaturen, Lüfter, Tempo (wie bisher), dazu **Zeitraffer an/aus**, **Vorheizen überspringen**, **Filamentvorschub stoppen** und **Drucker umbenennen** (alles mit Rückfrage, wo es den Druck betrifft)
  - **Druckverlauf:** letzte Drucke mit Vorschaubild, Dauer, Schichten und Ergebnis. Bei Fehlern steht der Grund dabei (z. B. „Filament leer“). Zeitraffer-Videos lassen sich mit 🎬 herunterladen
  - **Geräteinfo:** Modell, Firmware, IP/MAC, Bauraum, Kamera, USB, Speicher, Zustand der Motoren und Sensoren
- **Benachrichtigung in Home Assistant nennt den Grund**, wenn der Drucker pausiert oder abbricht
- Hinweis: Der CC hat keine Bauraumheizung, und der Canvas meldet seine Farben nicht live, beides fehlt deshalb
- **Rückfrage bei Pause und Stopp** in der Geräteanzeige, damit ein versehentlicher Tipp (z. B. neben 💡 Licht) den Druck nicht anhält. Die Knöpfe sagen klar, was passiert: „⏸ Ja, pausieren“ / „■ Ja, Druck stoppen“ (rot) oder „Nein, weiterdrucken“. Vorher hießen beim Stopp beide Knöpfe ähnlich („Abbrechen“ und „Abbrechen des Drucks“)
- **Bild des laufenden Auftrags in der Geräteübersicht:** Unten links im Kamerabild erscheint klein, wie das gesliced Objekt fertig aussehen soll. So vergleichst du direkt mit dem Live-Bild. Tippen macht es größer bzw. wieder klein, im Vollbild steht es oben links. Das Bild zeichnet Orca selbst aus den Druckbahnen (in den Filamentfarben), es klappt also bei jedem Drucker. Es erscheint nur bei Aufträgen, die aus Orca gesendet wurden (nicht bei Dateien, die schon auf dem Drucker lagen)
- **Eingelegte Filamente vom Klipper-Drucker übernehmen** ([Issue 22](https://github.com/bastiglaser/orca-mobile/issues/22), danke stefanhintermayr): Unter „Filamente“ gibt es bei Klipper/Moonraker-Druckern den Knopf **⇩ Vom Drucker**. Er liest, was in welchem Kopf bzw. Kanal steckt, und stellt Farbe und passendes Filamentprofil ein (Hersteller und Typ, sonst das Generic-Profil des Typs). Filament 1 = Kopf 1 (T0) usw., leere Köpfe werden grau angezeigt. Ein Fenster zeigt, was übernommen wurde (mit Restgewicht aus Spoolman). Danach lässt sich alles wie gewohnt ändern. Nur auf Knopfdruck, es wird nichts ungefragt umgestellt
  - Quellen: Snapmaker U1 (Extended Firmware: `filament_detect`/`print_task_config`), Happy Hare, AFC und Spoolman (Spule je Kopf aus `gcode_macro T0`…`T3` → `spool_id`, sonst die aktive Spule)
- **Temperaturen aller Köpfe** bei Klipper-Druckern mit mehreren Extrudern (z. B. Snapmaker U1, IDEX): Gerät-Ansicht und Kamera-Vollbild zeigen jede Düse einzeln
- **Seitenleiste auch für normale Home-Assistant-Benutzer** (nicht nur Admins), z. B. am Wandtablet mit eigenem Benutzer ([Issue 21](https://github.com/bastiglaser/orca-mobile/issues/21), danke paeppi88). Hinweis: Damit kann jeder HA-Benutzer slicen und Drucke starten (immer nur nach der Bestätigung „Platte ist leer“)
- **Android-App mit Nicht-Admin-Benutzer über Nabu Casa/Fernzugriff:** Die Anmeldung der App nutzt den Weg, den Home Assistant auch normalen Benutzern erlaubt. Klappt es trotzdem nicht (z. B. altes Home Assistant), sagt die App jetzt klar, woran es liegt, statt einer Fehlermeldung von HA. Die neue App kommt wie gewohnt als „Neue Version verfügbar“
- **Behoben: Nach einem Update zeigte die Android-App weiter die alte Oberfläche** (z. B. fehlte ⛶ für das Kamera-Vollbild, und die Fixes aus beta.2 bis beta.4 griffen nicht). Das Handy hatte die Oberfläche zwischengespeichert und nicht neu geprüft. Jetzt prüft es bei jedem Öffnen, ob es eine neuere gibt (kostet kaum Datenvolumen). Einmalig nötig: Android-Einstellungen → Apps → Orca Mobile → Speicher → **Cache leeren** (nicht „Daten löschen“)
- **Kamera nach Display-Aus in der Android-App:** Ging das Handy in Standby, hing die Kamera beim Entsperren, bis die App neu gestartet wurde. Zusätzlich zur Erkennung aus beta.2 merkt Orca jetzt auch an der Lücke in der Uhr, dass das Gerät geschlafen hat, und verbindet Drucker und Kamera beim Aufwachen selbst neu. Läuft die Kamera beim Zurückkommen noch, wird sie ebenfalls frisch gestartet
- **Kamera im Vollbild:** Bei laufender Kamera (Gerät → 📷 Kamera an) erscheint oben rechts **⛶**. Ein Tipp zeigt das Kamerabild über den ganzen Bildschirm, **✕** (oder Doppeltipp aufs Bild, am PC auch Esc) beendet es. Im Browser schaltet Orca dabei auch echtes Vollbild und, wenn das Handy es erlaubt, Querformat ein. In der Android-App füllt das Bild den Bildschirm, für Querformat das Handy drehen (Auto-Drehen an)
- **Alle Infos zum laufenden Druck im Kamera-Vollbild:** unten links Zustand, Fortschritt, Dateiname, Schicht, Restzeit, voraussichtliches Ende (Uhrzeit), Temperaturen, Tempo und Lüfter. Tippen auf die Einblendung klappt sie auf eine Zeile zusammen
- Geräteanzeige: zusätzliche Zeile mit „Fertig ca. … Uhr“, Tempo und Lüftern während eines Drucks
- **Behoben: Elegoo meldete beim ersten Senden „Datei nicht gefunden“.** Der Centauri Carbon prüft eine Datei nach dem Hochladen noch kurz. Orca wartet jetzt, bis die Datei in der Dateiliste des Druckers auftaucht, und versucht den Start bei „Datei nicht gefunden“ bis zu dreimal nach kurzer Pause. Die Bestätigung „Platte ist leer“ bleibt Pflicht, es startet nie etwas von selbst
- **Behoben: Licht und Kamera reagierten nach einem Netzwechsel nicht mehr** (z. B. Weboberfläche in der Firma offen gelassen, zuhause über VPN weiter). Bis zum Neustart ging dann nichts:
  - Die Verbindung zum Drucker wird überwacht: Kommt 30 s lang keine Antwort, verbindet Orca neu. Antwortet der Drucker auf einen Befehl (Licht, Kamera, Pause …) nicht, wird sofort neu verbunden und der Befehl einmal wiederholt (nie beim Druckstart)
  - Kamera: Der Drucker liefert nur wenige Videoströme gleichzeitig. Ein verschwundener Browser hielt seinen Platz bisher fest. Jetzt gewinnt der neueste Zuschauer, alte Ströme werden beendet. Kommt 20 s kein Bild, endet der Strom
  - Weboberfläche: Kamera geht im Hintergrund aus und beim Zurückkommen oder wenn das Netz wieder da ist von selbst neu an. Dabei wird die Verbindung zum Drucker geprüft
  - Hinweis: Schauen zwei Geräte gleichzeitig die Kamera an, bleibt beim älteren das letzte Bild stehen. „📷 Kamera an“ holt sie zurück
- Arbeitet mit dem neuen Add-on **Orca CAD Beta** (Port 8768) zusammen: Ist es installiert, öffnet „🧱 Bauen“ die CAD Beta, sonst wie bisher das normale Orca CAD. Die stabile Orca nutzt immer das normale Orca CAD
- **Behoben: 🔍 Drucker im Netzwerk suchen** brach im Add-on mit „Interner Fehler“ ab (die Suche nutzte eine Funktion, die der schnelle Server-Unterbau uvloop nicht kennt). Elegoo-Drucker werden wieder gefunden
- Versionsnummer korrigiert: beta.14 war doppelt vergeben (Anordnen und App-Update). Diese Version enthält beides
- App-Update ohne Play-Protect-Warnung: Die Android-App (ab 0.1.15) darf selbst keine Apps mehr installieren. Diese Berechtigung lässt Google vor einer „schädlichen App“ warnen. Ein Update lädt sie jetzt in „Downloads“ (**⬇ Laden**), installiert wird mit einem Tipp auf die Benachrichtigung
- **Anordnen hält bei Baumstützen genug Abstand:** Baumstützen wachsen nicht nur gerade nach unten, sondern wandern zur Seite. Standen hohe Teile mit Überhang dicht beieinander, brach das Slicen mit „G-code conflicts detected“ ab. Teile mit Überhang bekommen beim Anordnen jetzt zusätzlich etwa 20 % ihrer Höhe Abstand (mit echtem Orca 2.5.3 nachgemessen, z. B. 150 mm hoch → 30 mm), Teile ohne Überhang oder ohne Baumstützen bleiben eng wie bisher. Was nicht mehr passt, kommt auf die nächste Platte
- Verständlichere Fehlermeldung bei diesem Konflikt
- ⚠ **Android-App einmal neu installieren** ([OrcaMobile.apk](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest)). Das ist das letzte Mal von Hand: Ab dieser App kommt jedes App-Update über das Add-on. Beim Öffnen erscheint dann „Neue Version verfügbar“
- Neu: Das Add-on lädt die neueste App selbst (`/api/app/latest`, `/api/app/apk`). Das klappt auch über Nabu Casa
- Behoben: Mit der neuen Android-App war oben (und im CAD unten) doppelt Platz. Den Abstand zu Status- und Navigationsleiste macht jetzt nur noch die App
- **Platten löschen**: 🗑 neben den Platten-Reitern löscht die aktuelle Platte samt Teilen (mit Rückfrage). Gibt es nur eine Platte, werden ihre Teile entfernt
- **Leere Platte**: In der Mitte stehen jetzt direkt **📂 Datei laden**, **🧱 Neu bauen (Orca CAD)** und **⬚ Form oder Text**
- Behoben: Eine neu angelegte, noch leere Platte verschwand nach dem Wechsel ins CAD. Orca merkt sich jetzt die aktive Platte, und das gebaute Teil landet auf der richtigen Platte
- „🧱 Bauen“ erscheint auch, wenn Orca CAD erst nach Orca gestartet wurde (wird beim Öffnen von ＋ neu geprüft)
- **Behoben: die obere Leiste lag am Handy unter der Statusleiste** (Uhrzeit, Akku). Gilt für Orca und Orca CAD; dazu auch die Android-App neu installieren (Rahmen um Status- und Navigationsleiste)
- Orca CAD 0.2.0: Text und Logos an senkrechte Wände setzen, Bilder als Relief, 4 Farben immer wählbar, 9 neue Vorlagen
- Orca CAD: **↶ Rückgängig** für ein Teil gibt es im CAD selbst, bis zum letzten Senden – auch nach einem Wechsel zu Orca (Orca CAD 0.1.1). Das kurze 8-Sekunden-Rückgängig in Orca entfällt
- **Verknüpfung mit dem neuen, optionalen Add-on „Orca CAD“** (einfacher Baukasten-Editor fürs Handy): Ist es installiert, gibt es unter **＋ → 🧱 Bauen (Orca CAD)** und bei einem Teil unter **Werkzeuge → 🧱 Im CAD bearbeiten** den Sprung dorthin – auch über Nabu Casa. „An Orca senden“ legt das fertige Teil direkt auf die Platte (mehrere Farben als Bemalung), ein bearbeitetes Teil ersetzt das alte an derselben Stelle. Ohne Orca CAD ändert sich nichts
- Neue Option **Orca-CAD-Adresse** (nur nötig, wenn Orca CAD auf einem anderen Gerät läuft)
- **Behoben: Slicen mit Profilen aus der Orca Cloud brach ab** („Orca-CLI fehlgeschlagen (Code 237)“, „post_process is not supported under CLI“). Post-Processing-Einträge werden auf dem Server geleert, echte Skripte melden einen Hinweis. Beim 3MF-Export für den PC bleiben sie erhalten. Danke an paeppi88 für den Fix!
Fasst alle Änderungen seit 0.8.3-beta.3 zusammen.
- **Behoben: „Orca wurde beim Slicen beendet“ bei großen Teilen mit Gyroid-Füllung.** OrcaSlicer 2.5.3 erzeugt bei Gyroid zig Millionen Mini-Linien. Eine Platte mit großen Gehäuseteilen brauchte so über 13 GB Arbeitsspeicher, mit „Kubisch“ sind es 0,75 GB
  - Schnellwahl „Stabil“ nutzt jetzt 40 % **Kubisch** statt Gyroid
  - Bricht Orca mit Gyroid trotzdem ab (z. B. Gyroid im eigenen Profil), wird einmal automatisch mit „Kubisch“ neu gesliced, mit Hinweis in der Vorschau
- **Anordnen repariert:** Gekippte Teile (z. B. nach „Auf Fläche legen“, „Beste Lage“ oder liegend importiert) wurden beim Anordnen um die falsche Achse gedreht – sie kippten auf eine andere Seite, überlappten sich und ragten über die Platte; dadurch wurde auch zu wenig auf weitere Platten verteilt. Jetzt wird immer um die senkrechte Achse der Platte gedreht, und Überzähliges kommt zuverlässig auf die nächste Platte
- Gleicher Fehler beim Knopf „⟳ 90°“ behoben
- **Neues Icon und Logo** im modernen dunklen Look (Düse über geschichtetem Würfel, Beta mit orangem β), passend zu Orca CAD und der Android-App
- **Handbuch** übersichtlich neu geordnet
- **Weniger Arbeitsspeicher beim Slicen** (wichtig für Raspberry Pi): Der Server baut die Datei für Orca jetzt blockweise statt komplett im RAM und liest den G-Code für die 3D-Vorschau speichersparend ein. Server-Spitze bei einer vollen, bunten Platte (16 Modelle, 2,6 Mio. Dreiecke) 0,92 → 0,47 GB, bei 5,2 Mio. Dreiecken 1,8 → 0,58 GB. Ergebnis und Vorschau bleiben identisch
- **Fernzugriff** dokumentiert: über Tailscale (`http://<Tailscale-Name>:8766`) und über Nabu Casa/HA-Link (Seitenleiste „Orca Beta“, auch in der HA-App)
- Android-App kann sich jetzt auch über die Home-Assistant-Adresse (Nabu Casa) verbinden: einmal bei HA anmelden, „Teilen an Orca Mobile“ funktioniert auch dort

## 0.8.2
- Platten als kleine Kacheln oben links über der 3D-Ansicht – auf dem Tablet im Querformat keine breite Spalte mehr, das Bild bleibt groß
- Plattenänderungen gehen nicht mehr verloren, wenn die App direkt danach neu geladen, geschlossen oder in den Hintergrund geschickt wird; fehlgeschlagenes Speichern (WLAN weg) wird wiederholt

## 0.8.1
- **Name am Drucker**: eigener Name je Platte vor dem Slicen, Umbenennen fertiger Slices (Vorschau und Aufträge). Ohne eigenen Namen ein sprechender wie in Orca: `Modell_PLA_1h23m`
- Druckerfreundliche Dateinamen (Umlaute umgeschrieben, Sonderzeichen ersetzt, max. 80 Zeichen)

## 0.8.0
- **Eigene Orca-Profile übernehmen**: Preset-Bundle (`.orca_printer`/`.orca_filament`), ZIP, JSON oder Orca-Projekt (3MF) importieren; fehlende Hersteller werden automatisch geladen; „Jetzt auswählen“. Export aller eigenen Profile als ZIP für Orca am PC
- **Orca Cloud (Beta, inoffiziell)**: Anmelden (E-Mail/Passwort oder Google/Apple/GitHub), Profile holen und hochladen – ohne Löschen, mit Schutz vor dem Überschreiben neuerer Cloud-Stände
- **💡 Hilfe-Tipps**: 13 Ziele/Probleme mit Richtwerten, Sprung direkt zu den passenden Einstellungen
- Belastungs- und Fehlbedienungstests (Server und Oberfläche); dabei behoben:
  - Teile nah am linken/vorderen Plattenrand wurden von Orca verworfen („Nichts zu slicen“) – betraf u. a. „Anordnen“
  - Nach einem internen Fehler scheiterte die nächste Anfrage mit „Failed to fetch“
  - Verständliche Meldungen: Teil zu groß / ragt über den Rand / liegt in der Sperrfläche / Teile überlappen (statt Fehlercode)
  - Leere/kaputte Dateien, falsche Einstellungs-Daten, unbekannte Filamentnummer werden sauber abgefangen
  - Sicherheit: Projektnamen und Modell-IDs können keine Dateien außerhalb ihres Ordners mehr ansprechen
  - Kurzer Netzaussetzer beim Abschicken eines Slices wird automatisch wiederholt

## 0.7.1
- Neuer Kalibriertest **Max. Fluss** (Volumenstrom-Vase): ermittelt, wie viel mm³/s dein Hotend schafft, und übernimmt den Wert ins Filamentprofil

## 0.7.0
- **Variable Schichthöhe** (automatisch fein/ausgewogen/schnell), **Höhenbereiche** und **Modifier** (Quader/Zylinder/Kugel mit
  eigenen Einstellungen, in 3D sichtbar) – im Orca-Format, mit echter OrcaSlicer-CLI nachgeprüft
- **Projekte** speichern/öffnen (alle Platten, Bemalung, Einstellungen), **3MF für OrcaSlicer am PC** (mit Profilen) und **STL exportieren**

## 0.6.0
- **Vorschau wie in Orca**: „Farbe nach“ Geschwindigkeit, Volumenstrom, Linienbreite, Schichthöhe, Lüfter, Temperatur, Schichtzeit
  (mit Farbskala) – zusätzlich zu Linientyp/Filament/Höhe
- **Bewegungsregler**: oberste Schicht Linie für Linie, mit Düsenmarke und Werten an dieser Stelle
- ＋ öffnet ein kleines Menü (Datei laden / Form & Text), damit die Werkzeugleiste das Objektfenster nicht verdeckt

## 0.5.0
- **Objekt-Werkzeuge** wie in Orca: Spiegeln, Größe X/Y/Z einzeln (mm), In Teile trennen, Boolesche Operationen
  (Vereinigen/Abziehen/Schnittmenge, zweites Teil oben/unten ausrichten), Netz prüfen & reparieren, Vereinfachen
- **Grundformen** (Würfel, Zylinder, Kugel, Kegel, Rohr, Torus, Scheibe) und **Text** (mehrzeilig, 6 Schriften) hinzufügen
- Netzinfo im Objektfenster: Dreiecke, geschlossen/offene Kanten, Volumen

## 0.4.0
- **Stützen und Naht malen** wie in Orca: erzwingen/blockieren; sind Stützen aus, gibt es automatisch „manuelle“ Stützen nur an den
  gemalten Stellen; wird aus 3MF übernommen und ins 3MF für Orca geschrieben
- **Stift-Unterstützung** (Tablet): nur der Stift malt, Finger drehen/zoomen (Handballen wird ignoriert), Druck = Pinselgröße,
  Stifttaste/Radierer-Ende radiert, Vorschaukreis beim Schweben, lückenlose Linien (alle Stiftpunkte)

## 0.3.4
- Slices löschen: 🗑 in der Vorschau, neue Liste „Geslicte Dateien“ unter *Aufträge* (einzeln oder alle);
  Aufträge in der Warteschlange sind geschützt
- „Verlauf und Verbrauch leeren“ unter *Aufträge → Verbrauch → Verlauf*

## 0.3.3
- Slicen bricht nicht mehr mit „Failed to fetch“ ab, wenn die Verbindung kurz weg ist (Display aus, App im Hintergrund,
  WLAN-Wechsel) – die App verbindet neu, der Server slict weiter
- Verständliche Meldung, wenn Orca wegen zu wenig Arbeitsspeicher beendet wird oder der Server nicht erreichbar ist

## 0.3.2
- **Auto-Ausrichten** neu: dreht die Teile nur um die Hochachse auf kleinste Grundfläche (Lage stehend/liegend bleibt,
  damit die Oberflächen gleich aussehen) und ordnet danach an – sichtbar vor dem Slicen. „Beste Lage“ (nach Überhang/
  Auflage, kann hinlegen) gibt es gezielt pro Teil im Objektfenster. Behebt „Ein Objekt ragt über den Rand der Druckplatte“, das entstand,
  weil Orca die Teile beim Slicen nachträglich gedreht hat
- Anordnen hält 5 mm Abstand zum Plattenrand (Brim/Skirt)
- Gedrehte Teile werden exakt vermessen (vorher zu groß → verschenkter Platz beim Anordnen)

## 0.3.0
- **Raspberry Pi**: läuft jetzt auch auf aarch64 (Pi 4/5, 64-Bit-HA-OS, mind. 4 GB RAM)
- **Alle Drucker, die OrcaSlicer kennt** (70+ Hersteller): Einrichtungsassistent beim ersten Start
- **Mehrere Drucker**: in der App oder in der Add-on-Konfiguration („Drucker“); Wechsel oben über den Druckernamen;
  jeder Drucker mit eigenen Profilen, eigener Warteschlange und Plattenprüfung
- **Neue Verbindungen**: Klipper/Moonraker, OctoPrint, PrusaLink, „nur slicen“ (z. B. Bambu Lab) – zusätzlich zu Elegoo SDCP
- Bestehende Installationen: der bisherige Centauri Carbon wird automatisch als Drucker übernommen

## 0.2.5
- Slice-Fortschritt: Balken mit Prozent und aktuellem Arbeitsschritt (deutsch, wie in Orca), auch im Slice-Knopf
- Slice-Warnungen (z. B. schwebende Bereiche / fehlende Stützen) werden angezeigt: nach dem Slicen, in der Vorschau und in der Warteschlange
- Genauere Fehlermeldungen aus der Orca-Ergebnisdatei
- Ressourcen schonen: Modelle nur bei Bedarf im Arbeitsspeicher, Zwischendateien werden nach dem Slicen gelöscht,
  alte Aufträge/unbenutzte Modelle automatisch aufgeräumt (Option „Aufträge aufbewahren“, Standard 14 Tage),
  Orca läuft mit niedriger CPU-/IO-Priorität, Speicheranzeige + „Aufräumen“ unter *Aufträge*

## 0.2.4
- Schnellwahl sichtbar: Prozessfeld zeigt „⚡ Max. Qualität (…)“, Vorschau, Auftragsliste und Warteschlange zeigen den Modus
- Einstellungen › Prozess: Hinweis, wenn eine Schnellwahl aktiv ist (Profiländerungen gelten dann nicht)

## 0.2.3
- Bemalen: Farben werden im Malmodus unverfälscht angezeigt (keine Auswahl-Tönung)

## 0.2.2
- Ausführliche Dokumentation, Links zu Quellcode und Anleitung unter *Gerät*

## 0.2.1
- Bemalen in der App: Pinsel, Fläche füllen, Radierer, feiner unterteilen
- Schneiden-Knopf repariert

## 0.2.0
- Warteschlange mit Freigabe: kein automatischer Start, Kamera-Prüfung, Bildvergleich, HA-Benachrichtigung
- Mehrere Platten, „Alle Platten slicen“
- Canvas: bis zu 4 Filament-Slots, Filament pro Objekt, Spülmengen, Verbrauch je Filament
- Kalibrierung: Temperatur, Fluss, Pressure Advance, Rückzug
- Objekt-Einstellungen, Schneiden, Statistik

## 0.1.7
- Schnellwahl: Max. Qualität / Max. Speed / Stabil, Stützen, Rand, Glätten

## 0.1.6
- Anordnen mit Drehung, Überzählige neben die Platte; 3MF-Objektnamen

## 0.1.5
- Abstandsbereiche bei „Objekt für Objekt“; deutsche Fehlermeldungen der Orca-CLI

## 0.1.4
- Prozessliste bei eigenen Druckerprofilen repariert

## 0.1.3
- Rückzug/Z-Hop, Filament-Überschreibungen, Standardwerte

## 0.1.2
- Basis-Image fest auf Ubuntu 24.04

## 0.1.0
- Erste Version: OrcaSlicer-Server, Einstellungen, Vorschau, Drucker-Anbindung
