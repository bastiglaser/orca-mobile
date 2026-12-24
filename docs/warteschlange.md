# Warteschlange & Sicherheit

## Grundregel: Es wird nie automatisch gedruckt

Ein Fehldruck auf einer nicht abgeräumten Platte kann Druckkopf, Platte und Teile beschädigen. Deshalb gilt in Orca Mobile ohne Ausnahme:

> **Jeder Druckstart braucht deine Bestätigung „Die Platte ist leer“, nachdem du das Kamerabild gesehen hast.**

Das gilt für:
- **▶ Drucken** in der Vorschau
- den nächsten Auftrag der **Warteschlange**
- **Dateien auf dem Drucker** (Gerät → Dateien → ▶)
- **Testdrucke** der Kalibrierung

Auch der Server lehnt einen Start ohne diese Bestätigung ab. Selbst ein Fehler in der Oberfläche kann also keinen Druck auslösen.

## Ablauf

<img src="bilder/platte-pruefen.jpg" width="260" align="right" alt="Platte prüfen">

1. **Aufträge sammeln**: In der Vorschau **＋ Warteschlange** antippen, oder nach **Alle Platten** alle Platten auf einmal einreihen.
2. **Starten**: Unter *Aufträge* auf **▶ Platte prüfen & nächsten Druck starten** tippen.
3. Die App zeigt das **aktuelle Kamerabild** (mit **↻ Neues Bild** holst du ein frisches).
4. Erst nach dem Haken **„Ich habe geprüft: Die Platte ist leer und sauber“** lässt sich **▶ Druck starten** antippen. Dann wird hochgeladen und gestartet.
5. Wenn der Druck **fertig** oder **abgebrochen** ist:
   - kommt eine **HA-Benachrichtigung**: „Druck fertig – Platte abräumen und in Orca Mobile bestätigen“
   - erscheint in der App ein gelber Hinweis, und der Reiter *Aufträge* zeigt ein **!**
6. Platte abräumen und wieder **▶ Platte prüfen & nächsten Druck starten** tippen. Weiter geht es bei Schritt 3.

## Bildvergleich mit der leeren Platte (optional)

Unter *Aufträge → Meldung & Kamera-Prüfung* speicherst du einmal ein Bild der **leeren** Platte. Danach vergleicht die App vor jedem Start das aktuelle Bild damit:
- „Sieht aus wie die leere Platte (95 % ähnlich)“ in Grün
- „⚠ Unterschied zum Bild der leeren Platte – liegt noch etwas auf der Platte?“ in Rot

Das ist **nur ein Hinweis**, entscheiden tust immer du. Ändern sich Licht oder Kameraposition, speicherst du das Vergleichsbild einfach neu.

## Benachrichtigungen

In der Add-on-Konfiguration unter **Benachrichtigung** einen HA-Dienst eintragen:
- `notify.mobile_app_<dein_handy>`: Push-Nachricht aufs Handy (HA-Companion-App)
- `persistent_notification.create` (Standard): Meldung in HA unter *Benachrichtigungen*

Gemeldet werden: **Druck fertig**, **Druck abgebrochen**, **Druck pausiert** und **erste Schicht fertig** (mit Kamerabild bei `notify.mobile_app_…`, abschaltbar unter *Aufträge → Meldung & Kamera-Prüfung*).

## Warteschlange verwalten

- **▲ ▼**: Reihenfolge ändern
- **✕**: Auftrag entfernen (nicht während er druckt)
- Status: *wartet* → *startet* → *druckt* → *fertig* / *abgebrochen*
- Die Warteschlange bleibt über Neustarts des Add-ons erhalten.
