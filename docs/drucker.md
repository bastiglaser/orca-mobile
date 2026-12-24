# Welcher Drucker kann was?

**Slicen** geht mit jedem Drucker, den OrcaSlicer kennt. Was die App darüber hinaus kann, hängt davon ab, was der Drucker über das Netz anbietet. Alles rund ums Vorbereiten, Slicen und die Vorschau ist bei allen gleich.

| Funktion | Elegoo Centauri Carbon | Klipper / Moonraker | OctoPrint | PrusaLink | Bambu Lab im LAN | Bambu-Cloud | nur slicen |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Slicen, Vorschau, G-Code laden | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Senden, starten, Warteschlange (immer erst nach „Platte ist leer“) | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | – |
| Nur hochladen, Dateien am Drucker | ✔ | ✔ | ✔ | ✔ | ✔ | – | – |
| Status, Fortschritt, Temperaturen, Pause, Weiter, Stopp | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | – |
| Spulen: Verbrauch nach dem Druck abziehen | ✔ ¹ | ✔ | ✔ | ✔ | ✔ | ✔ | – |
| Schichtanzeige, Meldung nach der ersten Schicht | ✔ | ✔ ² | – | – | ✔ | ✔ | – |
| Kamera | ✔ | ✔ | ✔ | – | – | – | – |
| Kopf bewegen, Vorheizen, Filament trocknen | ✔ | ✔ | ✔ | – | – | – | – |
| Eingelegte Filamente auslesen | ✔ Canvas | ✔ ³ | – | – | ✔ AMS | ✔ AMS | – |
| Licht | ✔ | – | – | – | ✔ | ✔ | – |
| Druckverlauf vom Drucker | ✔ | ✔ | – | – | – | – | – |
| Bett nivellieren, Zeitraffer beim Start wählen | ✔ | – | – | – | ✔ | ✔ | – |
| Zeitraffer-Video speichern | ✔ | – | – | – | – | – | – |
| Netzwerksuche beim Einrichten | ✔ | – | – | – | – | – | – |

¹ Auch bei Drucken, die am Drucker-Display gestartet wurden (nicht von USB).
² Wenn der Slicer-Code die Schichten an Klipper meldet (`SET_PRINT_STATS_INFO`).
³ Snapmaker U1, Happy Hare, AFC oder Spoolman.

Der Druckstart über die Bambu-Cloud und Bambu im LAN haben eigene Voraussetzungen, siehe [Bambu Lab](bambu.md).

## Was ist geprüft?

| Verbindung | Am echten Drucker | Simulator |
|---|---|---|
| Elegoo Centauri Carbon | ✔ im Alltag. Einzelne neue Funktionen sind im Changelog als „noch nicht bestätigt“ markiert | ✔ alle Funktionen |
| Klipper / Moonraker | ✔ Verbindung und Druck von einem Nutzer bestätigt | ✔ alle Funktionen, auch als Snapmaker U1 mit vier Köpfen |
| OctoPrint | noch nicht | ✔ alle Funktionen |
| PrusaLink | noch nicht | ✔ alle Funktionen, als MK4 und als MK3 mit Raspberry Pi |
| Bambu Lab im LAN | noch kein bestätigter Druck | ✔ alle Funktionen |
| Bambu-Cloud | Status bestätigt, Druckstart noch nicht | ✔ alle Funktionen |

Ein Simulator verhält sich so, wie es die Schnittstelle des Herstellers beschreibt. Er ersetzt keinen echten Drucker: Bleib beim ersten Druck dabei. **Hast du einen Drucker getestet, der oben noch „nicht bestätigt“ ist?** Schreib uns kurz als [Issue](https://github.com/bastiglaser/orca-mobile/issues), ob Verbindung, Druckstart und Status geklappt haben (Druckermodell und Hersteller dazu). Sobald ein Druck am echten Gerät gelaufen ist, haken wir ihn hier als bestätigt ab. Bis dahin steht hier nur, was wirklich am echten Drucker bestätigt ist.

## Slicen: alle 1201 Druckerprofile geprüft

Jedes Druckerprofil aus OrcaSlicer 2.5.3 (Modell und Düse) wurde einmal mit einem Testwürfel und den Standardprofilen des Herstellers gesliced. 1196 laufen durch. Bei fünf passt das Standardprofil des Herstellers nicht:

| Drucker | Grund | Lösung |
|---|---|---|
| Snapmaker U1 mit gemischten Düsen (0.4+0.6) | Das voreingestellte Filament ist für die voreingestellte Platte nicht freigegeben | Unter **Druckplatte** die glatte Hochtemperatur-Platte oder ein anderes Filament wählen |
| Qidi Q2, Q2C mit 0,2-mm-Düse | Die Standard-Schichthöhe (0,25 mm) ist größer als die Düse | Anderen **Prozess** mit kleinerer Schichthöhe wählen |
| LONGER LK10, LK10 Plus mit 0,2-mm-Düse | Die Linienbreite im Profil ist zu klein | In *Einstellungen → Prozess* die Linienbreiten auf mindestens 0,2 mm stellen |

Rund 100 weitere Profile haben kleine Lücken, an denen Orca sonst abbricht (Anycubic, Wanhao, Raise3D, Dremel, Cubicon, Delta-Drucker und andere). Ab 0.9.2-beta.8 gleicht Orca Mobile sie beim Slicen selbst aus. Wird dabei eine Einstellung geändert, steht das nach dem Slicen bei den Warnungen.
