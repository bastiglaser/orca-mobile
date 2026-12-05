# Wie Orca Mobile entstanden ist

Orca Mobile wurde Schritt für Schritt nach den Wünschen eines Elegoo-Centauri-Carbon-Nutzers gebaut, mit Unterstützung von Claude (Anthropic). Hier stehen die ursprünglichen Wünsche und wie sie umgesetzt wurden.

| # | Wunsch | Umsetzung |
|---|---|---|
| 1 | Ein mobiler Android-Slicer für den Centauri Carbon: Modelle über die IP-Adresse hochladen und den Druck starten, wie in OrcaSlicer. | SDCP-Anbindung (Upload, Start, Status, Kamera, Suche im Netz) |
| 2 | Eine Android-App auf Basis von OrcaSlicer mit allen Funktionen, für Android 17. | Hybrid: Die echte OrcaSlicer-CLI läuft als Home-Assistant-Add-on, das Handy bedient sie. So entstehen dieselben Ergebnisse wie am PC. |
| 3 | Der Server soll auf dem HA OS der Firma (Intel NUC) laufen, mit allen Einstellungen und Ansichten wie in Orca, für das Handy optimiert. APK über GitHub Actions. | Alle ~630 Orca-Optionen werden aus dem Orca-Quellcode erzeugt (Seiten, Gruppen, deutsche Texte, Modi). Die Oberfläche ist für Touch gebaut. APK per CI. |
| 4 | Ein Erklärvideo zu allen Einstellungen, mit der Stimme „Thorsten“. | 13-minütiges Video, vertont mit der Piper-Stimme Thorsten (Branch `video-tts`) |
| 5 | Die Prozessliste war bei eigenem Druckerprofil leer. | Kompatibilität über die Vererbungskette des Profils |
| 6 | Fehlermeldung „Code 193“ verständlich machen. | Übersetzung aller CLI-Fehlercodes ins Deutsche |
| 7 | Kollisionsbereiche in der Vorschau sehen. | Abstandsbereiche und Höhenebene bei „Objekt für Objekt“ |
| 8 | Geslicte Dateien speichern, wenn der Drucker offline ist. | G-Code-Download, Auftragsliste, späteres Senden |
| 9 | Viele Teile mit schöner Oberfläche auf mehrere Drucke verteilen. | Anzahl/Kopien, Anordnen auf mehrere Platten, „Alle Platten slicen“ |
| 10 | 3 Wände, Innen/Außen/Innen, Glätten usw. immer voreingestellt. | Eigene Profile mit Vererbung, Standardauswahl auf dem Server |
| 11 | Schnellwahl wie „Max. Qualität“ oder „Max. Speed“, auch mit Stützen: nur Filament wählen und slicen. | Schnellwahl mit 6 Modi + Stützen/Rand-Schalter |
| 12 | **Sicherheit:** Bei Warteschlange oder „alles drucken“ immer selbst auf „Weiter“ drücken, wenn die Platte laut Kamera leer ist. Kein Fehldruck! | Kein automatischer Start, nirgends. Jeder Start nur nach Kamerabild + Bestätigung, auch serverseitig erzwungen. Optionaler Bildvergleich und HA-Benachrichtigung bei Druckende. |
| 13 | Dazu passend: Warteschlange, mehrere Platten, Kalibrierung, Objekt-Einstellungen, Schneiden, Statistik. | Alles umgesetzt, siehe [Warteschlange](warteschlange.md) und [Kalibrierung](kalibrierung.md) |
| 14 | Einstellungen und Komfortfunktionen für das Elegoo-Canvas-System. | Bis zu 4 Filament-Slots, Farben, Filament pro Objekt, Spülmatrix, Verbrauch je Filament |
| 15 | Bemalen in der App. | Pinsel, Fläche füllen, Radierer, feinere Unterteilung. Bemalte 3MF bleiben erhalten. |
| 16 | Ausführliche Dokumentation, öffentlich für andere. | Dieses Verzeichnis 🙂 |
| 17 | Neues Erklärvideo zu den neuen Funktionen. | 7-minütiges Video, Branch `videos` |
| 18 | Schnellwahl soll sichtbar sein. | Anzeige im Prozessfeld, in Vorschau, Aufträgen und Warteschlange |
| 19 | Slice-Fortschritt und Warnungen (z. B. fehlende Stützen) anzeigen. | Orca meldet beides über `--pipe`, übersetzt mit Orcas eigenen deutschen Texten |
| 20 | Auf Dauer Arbeitsspeicher und Festplatte schonen. | Orca nur beim Slicen, Modell-Cache, Zwischendateien löschen, automatisches Aufräumen |
| 21 | Version für den Raspberry Pi (ARM) und andere Drucker als Elegoo. | aarch64-Build, alle Orca-Hersteller, Einrichtungsassistent, Klipper/OctoPrint/PrusaLink |
| 22 | Drucker in der HA-Konfiguration auswählen, auch mehrere. | Liste „Drucker“ in der Konfiguration, Druckerwechsel in der App, Warteschlange je Drucker |

Getestet wurde mit Mock-Drucker und echter OrcaSlicer-CLI in GitHub Actions. Einige druckerseitige Funktionen (Kamera, Erkennung des Druckendes, Canvas-Slotreihenfolge, `SET_PRESSURE_ADVANCE`) sind auf echter Hardware noch wenig erprobt. Rückmeldungen sind als Issues willkommen.
