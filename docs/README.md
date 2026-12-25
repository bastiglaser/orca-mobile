# Handbuch Orca Mobile

Hier findest du alles, was Orca Mobile kann, und wo es in der App steckt.

## Wo fange ich an?

| Ich möchte … | Lies … |
|---|---|
| Orca Mobile zum ersten Mal einrichten und drucken | **[Schnellstart](schnellstart.md)** (10 Minuten) |
| eine bestimmte Funktion finden („Wo ist Spiegeln?“) | **[Wo finde ich …?](wo-finde-ich.md)** – alle Funktionen von A bis Z mit Weg |
| wissen, wie ein Druck Schritt für Schritt abläuft | **[Bedienungsanleitung](bedienung.md)** – nach Arbeitsschritten geordnet |
| eine schnelle Antwort auf eine typische Frage | **[Häufige Fragen](faq.md)** |
| wissen, was Orca Mobile **nicht** kann (z. B. Input Shaping, VFA) | **[README → Was es nicht kann](../README.md#-was-es-nicht-kann)** · [Kalibrierung → Nicht enthalten](kalibrierung.md#nicht-enthalten) |
| wissen, was mit meinem Drucker geht (Kamera, Bewegen, Filament auslesen …) | **[Welcher Drucker kann was?](drucker.md)** |
| eine Fehlermeldung verstehen | **[Fehlerbehebung](fehlerbehebung.md)** |
| STL/3MF vom NAS laden oder dort speichern | **[NAS](nas.md)** |
| eigene Teile am Handy bauen (Text, Logo, Vorlagen) | **[Orca CAD](cad.md)** – optionales Add-on |
| Stromverbrauch sehen, Drucker per Steckdose ein-/ausschalten, Rauchmelder-Notabschaltung | **[Energie & Steckdose](energie.md)** |
| Luftfeuchte von Filament- und Trockenboxen sehen (HA-Sensoren) | **[Filament-Feuchte](energie.md#filament-feuchte-sensoren-der-filamentboxen)** |
| einen Bambu-Lab-Drucker im LAN-Modus anbinden | **[Bambu Lab](bambu.md)** (Test) |
| Orca aufs iPhone/iPad holen | **[iPhone und iPad](ios.md)** |
| „Max. Qualität“ oder „Stabil“ für meinen Drucker anpassen | **[Bedienung → Schnellwahl](bedienung.md#schnellwahl)** |

## Die App auf einen Blick

Unten hat die App fünf Reiter. Sie entsprechen der Reihenfolge, in der du arbeitest:

| Reiter | Wofür | Wichtigste Knöpfe |
|---|---|---|
| **▣ Vorbereiten** | Modelle laden, anordnen, bearbeiten, Qualität wählen, slicen | ＋ Hinzufügen · ▦ Anordnen · 🧪 Kalibrieren · **Platte slicen** |
| **≋ Vorschau** | Ergebnis Schicht für Schicht ansehen, drucken | ▶ Drucken · ＋ Warteschlange · G-Code herunterladen |
| **☰ Aufträge** | Warteschlange, Verbrauch, alte Slices, Speicher | ▶ Platte prüfen & nächsten Druck starten |
| **⎙ Gerät** | Drucker überwachen und steuern, Kamera (Vollbild, Zoom), Dateien | ⏸ Pause · ■ Stopp · ⚙ Drucker-Details · ⇄ Drucker wechseln |
| **⚙ Einstellungen** | alle 632 Orca-Einstellungen, eigene Profile | Modus Einfach … Entwickler · 🔍 Suche · 💡 Tipps · ⇅ PC/Cloud |

Oben rechts steht immer der **Druckerstatus**. Ein Tipp darauf wechselt den Drucker oder legt einen neuen an. In der Android-App führt ein Tipp **oben links auf das Logo** zur Server-Adresse.

## „Einfach“ und „Experte“ – was ändert sich?

Der Modus (Einfach / Erweitert / Experte / Entwickler) gilt **nur im Reiter Einstellungen**. Er blendet dort seltene Optionen aus. **Alle anderen Reiter zeigen immer alle Funktionen**, egal welcher Modus eingestellt ist.

- Zum Start steht er auf **Einfach**, mit eigenen Profilen auf **Erweitert**. Deine Wahl bleibt auf dem Gerät gemerkt.
- Die **Suche** findet jede Einstellung, auch wenn der Modus sie gerade ausblendet.
- **＋ … weitere Einstellungen zeigen** am Ende jeder Seite schaltet eine Stufe weiter.

Manche Knöpfe erscheinen nur, wenn sie gerade Sinn ergeben, z. B. „Alle Platten“ erst ab zwei Platten oder „Spülmenge“ erst ab zwei Filamenten. Welche das sind, steht in der Spalte „Sichtbar“ unter [Wo finde ich …?](wo-finde-ich.md).

## Wichtigste Regel: Es wird nie automatisch gedruckt

Vor **jedem** Druckstart zeigt die App das Kamerabild und fragt: **„Ist die Druckplatte leer?“** Erst nach dem Haken **„Ich habe geprüft: Die Platte ist leer und sauber“** geht es weiter. Das gilt auch für die Warteschlange, für Dateien auf dem Drucker und für Kalibrier-Drucke. Der Server lehnt jeden Start ohne diese Bestätigung ab. Mehr dazu: [Warteschlange & Sicherheit](warteschlange.md).

## Alle Kapitel

| Kapitel | Inhalt |
|---|---|
| [Schnellstart](schnellstart.md) | Installieren, Drucker einrichten, erster Druck |
| [Installation & Einrichtung](installation.md) | Add-on, App, Drucker, Benachrichtigungen, Updates |
| [iPhone und iPad](ios.md) | Orca als Web-App auf dem Home-Bildschirm oder als eigene iOS-App |
| [Fernzugriff](fernzugriff.md) | Von unterwegs: Tailscale, Nabu Casa, Android-App |
| [Bedienungsanleitung](bedienung.md) | Alle Arbeitsschritte vom Modell bis zum fertigen Druck |
| [Wo finde ich …?](wo-finde-ich.md) | Funktionsindex A–Z mit Weg in der App |
| [Welcher Drucker kann was?](drucker.md) | Tabelle je Verbindung, was geprüft ist, Besonderheiten einzelner Druckerprofile |
| [Einstellungen & Profile](einstellungen.md) | Profile, Modi, eigene Profile, empfohlene Werte |
| [Canvas & Mehrfarbdruck](canvas-mehrfarbig.md) | Filamente, Bemalen, Spülmengen |
| [Warteschlange & Sicherheit](warteschlange.md) | „Platte ist leer“, Kamera-Prüfung, Benachrichtigungen |
| [Orca CAD](cad.md) | Eigene Teile bauen: Formen, Löcher, Text und Logo an die Wand, Vorlagen, Wechsel mit Orca |
| [Ressourcen](ressourcen.md) | Wie viel RAM, Speicher und Zeit Orca Server, Orca CAD und die App brauchen, welche Hardware reicht |
| [Kalibrierung](kalibrierung.md) | Eigene Umsetzung (nicht das Calibration-Menü von Orca am PC): Temperatur, Fluss, Pressure Advance (nur Klipper), Rückzug, max. Volumenstrom |
| [Häufige Fragen](faq.md) | Kurze Antworten auf typische Fragen |
| [Fehlerbehebung](fehlerbehebung.md) | Fehlermeldungen, Orca-Fehlercodes, typische Probleme |
| [Technik & Entwicklung](technik.md) | Aufbau, API, Tests, eigene Builds |
| [Entstehung](entstehung.md) | Die ursprünglichen Wünsche und wie sie umgesetzt wurden |
