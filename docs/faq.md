# Häufige Fragen

## Bedienung

**Ich finde eine Funktion nicht.**
Schau in [Wo finde ich …?](wo-finde-ich.md). Viele Funktionen für ein einzelnes Teil stecken im **Objektfenster** (Teil antippen) in den zuklappbaren Bereichen ▸ Größe & Spiegeln, ▸ Schneiden, ▸ Für Fortgeschrittene usw.

**Was ändert „Einfach“ oder „Experte“?**
Nur, wie viele Optionen im Reiter *Einstellungen* zu sehen sind. Vorbereiten, Vorschau, Aufträge und Gerät zeigen immer alles. Die Suche in den Einstellungen findet jede Option, auch im Modus „Einfach“.

**Ich habe eine Einstellung geändert, aber nichts passiert.**
Öffne in *Vorbereiten* die Karte **Das gilt für diesen Slice**. Sie zeigt jeden Wert, der wirklich gilt, und woher er kommt. Tippst du nach deiner Änderung eine Schnellwahl (*Max. Qualität*, *Max. Speed*, *Stabil*) an, ersetzt sie dieselben Werte; **Zurückholen** stellt sie wieder her. Nach einer Änderung immer neu slicen.

**Warum dauert „Max. Qualität“ bei runden Teilen länger?**
Die App druckt Rundungen und flache Schrägen dort mit feineren Schichten (bis zum Minimum des Druckers, meist 0,08 mm), damit keine Treppen zu sehen sind. Abschalten: Teil antippen → *Für Fortgeschrittene → Schichthöhe & Höhenbereiche* → **immer gleich hoch**. Bei mehreren Teilen mit mehreren Filamenten bleibt es von selbst aus, weil sich sonst die Zahl der Filamentwechsel etwa verdoppelt.

**Muss ich nach einer Änderung „Speichern“ tippen?**
Nein. Geänderte Werte (mit •) gelten sofort beim nächsten Slicen. Speichern brauchst du nur, um sie dauerhaft als eigenes Profil zu behalten.

**Warum ist der Knopf „Alle Platten“ (oder „Spülmenge“) nicht da?**
Manche Knöpfe erscheinen erst, wenn sie Sinn ergeben: „Alle Platten“ ab zwei Platten, „Spülmenge“ und die Filamentwahl pro Teil ab zwei Filamenten, 🗑 bei den Platten nur für eine leere Platte.

**Wie drucke ich mehrfarbig?**
*Vorbereiten → Filamente → ＋ Filament* (bis 4), dann Teil antippen und Filament wählen oder **🎨 Malen**. Siehe [Canvas & Mehrfarbdruck](canvas-mehrfarbig.md).

**Wie präge ich Text in ein Teil?**
*＋ → ⬚ Form oder Text → Aa*, Text auf das Teil schieben, Teil antippen → *▸ Für Fortgeschrittene → Werkzeuge → Boolesch → − Abziehen*.

**Welche Einstellung hilft gegen Fäden, Warping, schlechte Überhänge …?**
**💡 Tipps** unter der Schnellwahl. Die Kachel nennt die Einstellungen, und „Prozess ›“ springt direkt hin.

## Drucken und Sicherheit

**Warum muss ich jedes Mal „Platte ist leer“ bestätigen?**
Startet ein Druck auf einer belegten Platte, können Druckkopf, Platte und Teile kaputtgehen. Deshalb startet Orca Mobile **nie** automatisch, auch nicht aus der Warteschlange. Der Server lehnt jeden Start ohne die Bestätigung ab. Siehe [Warteschlange & Sicherheit](warteschlange.md).

**Mein Drucker hat keine Kamera. Kann ich trotzdem drucken?**
Ja. Das Fenster „Ist die Druckplatte leer?“ kommt trotzdem und zeigt „Kein Kamerabild – bitte direkt am Drucker prüfen“. Du schaust selbst nach und setzt den Haken.

**Kann die App erkennen, ob die Platte leer ist?**
Nur als Hinweis: Hast du unter *Aufträge → Meldung & Kamera-Prüfung* ein Bild der leeren Platte gespeichert, vergleicht die App das aktuelle Bild damit. Die Entscheidung triffst immer du.

**Wie drucke ich mehrere Teile nacheinander?**
In der Vorschau jeweils **＋ Warteschlange**, oder nach **Alle Platten** alle einreihen. Nach jedem Druck: Platte abräumen → *Aufträge → ▶ Platte prüfen & nächsten Druck starten*.

**Wie heißt die Datei am Drucker?**
So, wie im Feld **Name am Drucker** steht. Leer ergibt einen automatischen Namen wie `Halter_PLA_1h23m`. Umbenennen geht auch später mit ✏️.

**Mein Drucker wird nicht direkt unterstützt.**
Beim Einrichten „nur slicen“ wählen und in der Vorschau unter **📄 Datei → G-Code herunterladen**. Was mit welchem Drucker geht, steht unter [Welcher Drucker kann was?](drucker.md).

**Muss ich die Spulen anlegen?**
Nein. Ohne angelegte Spule druckst du wie bisher, es fehlt nur der Hinweis „Filament reicht nicht“. Meldet dein Drucker die Restmenge selbst (z. B. Bambu AMS oder Spoolman), kommt der Hinweis auch ohne.

## Kalibrierung

**Ist die Kalibrierung das Calibration-Menü von OrcaSlicer?**
Nein, eine eigene Umsetzung mit fünf Tests (Temperatur, Fluss, Pressure Advance, Rückzug, max. Volumenstrom). Der Wert wird per Tipp ins Filamentprofil übernommen. Siehe [Kalibrierung](kalibrierung.md).

**Gibt es Input Shaping, VFA, Cornering oder einen Toleranztest?**
Nein. Dafür Orca am PC nutzen.

**Geht der Pressure-Advance-Test bei jedem Drucker?**
Nur mit Klipper-Firmware (Centauri Carbon, Klipper/Moonraker). Bei Marlin, Prusa und Bambu wirkt er nicht.

## Profile

**Kann ich meine Profile vom PC nutzen?**
Ja: *Einstellungen → ⇅ PC/Cloud*. Entweder als Datei (Preset-Bundle, ZIP, JSON, 3MF) oder über Orca Cloud.

**Kann ich meine Einstellungen mit einer KI (Claude, Gemini, ChatGPT) besprechen?**
Ja: *Einstellungen → ⇅ PC/Cloud → 📝 Als Text*. Text kopieren, in den KI-Chat einfügen; die Antwort der KI dort wieder einfügen → Prüfen → Übernehmen. Ungültige Werte werden nicht übernommen.

**Ist Orca Cloud sicher?**
Die Funktion ist inoffiziell und nutzt denselben Weg wie OrcaSlicer am PC. Gespeichert wird nur ein Anmelde-Token auf deinem Home-Assistant-Rechner, nicht das Passwort. In der Cloud wird nie etwas gelöscht.

## Zugriff

**Wie nutze ich Orca Mobile von unterwegs?**
Über Tailscale oder Nabu Casa, siehe [Fernzugriff](fernzugriff.md). Den Port nicht im Router freigeben. Über Nabu Casa meldest du dich mit deinem HA-Konto an, auch mit Zwei-Faktor. Es muss ein Administrator-Konto sein.

**Muss ich die Android-App neu installieren?**
Nur noch ein letztes Mal, wenn deine App älter ist als die zu Orca Server 0.8.3. Danach meldet sich die App selbst, wenn es eine neue Version gibt: **⬇ Laden** tippen, dann auf die Download-Benachrichtigung und **Installieren**. Neue Funktionen kommen meist sowieso mit dem Add-on-Update, ohne App-Update. Siehe [Updates](installation.md#updates).

**Google Play Protect warnt „Schädliche App blockiert“. Ist die App gefährlich?**
Nein. Play Protect warnt oft bei Apps, die nicht aus dem Play Store kommen. Orca Mobile ist quelloffen und wird von GitHub aus diesem Repository gebaut. Tippe auf **„Trotzdem installieren“**. Ab App 0.1.15 fragt die App keine Installier-Berechtigung mehr ab, das war ein häufiger Auslöser der Warnung.

**Wo ändere ich die Server-Adresse in der App?**
Logo oben links antippen.

**Spoolman: Orca zeigt Farbe und Typ, aber keinen Hersteller und kein Restgewicht (Snapmaker U1)?**
Die Spule wurde vermutlich über **HelixScreen** zugewiesen. HelixScreen überträgt nur Farbe und Typ, die Spoolman-Spule je Kopf (`filament_spool_id`) bleibt leer. Weise die Spule stattdessen mit `SET_SPOOL_ID LANE=E0 SPOOL_ID=…` (E0 = Kopf 1, E1 = Kopf 2 …) oder im Filament Manager der Extended Firmware zu, dann **⇩ Vom Drucker** erneut tippen. Danke an Stefan für den Hinweis.

**Stabil oder Beta?**
Für den Alltag „Orca Server“ (Port 8765). Die Beta (Port 8766) bekommt Neues zuerst und kann Fehler haben. Beide können parallel laufen.

**Gehen meine Daten bei einem Update verloren?**
Nein. Profile, Modelle, Aufträge und Projekte liegen unter `/data` und sind in HA-Backups enthalten.

**Kann ich „Max. Qualität“, „Max. Speed“ oder „Stabil“ für meinen Drucker anpassen?**
Ja. Vorlage wählen → **✎ Diese Vorlage für meinen Drucker anpassen** → Werte ändern → **Speichern**. Gilt nur für dieses Druckerprofil, die Standardwerte bleiben erhalten. **Standard** setzt zurück.

**Mein eigenes Filamentprofil fehlt bei einem Drucker.**
Eigene Profile erscheinen nur bei den Druckern, denen sie in OrcaSlicer zugeordnet sind (Profil bearbeiten → Reiter „Abhängigkeiten“). Dort den Drucker hinzufügen oder die Zuordnung entfernen, dann neu übernehmen.

**Nach einem Update zeigt die Android-App noch die alte Oberfläche.**
Einmal Android-Einstellungen → Apps → Orca Mobile → Speicher → **Cache leeren** (nicht „Daten löschen“). Ab 0.8.4 prüft die App bei jedem Öffnen selbst auf eine neue Oberfläche.

**Können auch normale HA-Benutzer (ohne Admin) Orca öffnen?**
Ja, über die Seitenleiste und die Android-App. Dann kann aber auch jeder HA-Benutzer slicen und drucken, immer nur nach „Platte ist leer“.
