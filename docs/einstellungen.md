# Einstellungen & Profile

## Profiltypen

| Typ | Enthält | Beispiel |
|---|---|---|
| **Prozess** | wie gedruckt wird: Schichthöhe, Wände, Füllung, Geschwindigkeit, Stützen, Rand … | „0.20mm Standard @Elegoo CC 0.4 nozzle“ |
| **Filament** | Materialeigenschaften: Temperaturen, Fluss, Pressure Advance, Kühlung, Kosten … | „Elegoo PLA @ECC“ |
| **Drucker** | Maschine: Bauraum, Start-/End-G-Code, Bewegungsgrenzen, Extruder, Rückzug, Z-Hop | „Elegoo Centauri Carbon 0.4 nozzle“ |

Die **Systemprofile** kommen direkt von Elegoo und OrcaSlicer (Version 2.5.4) und sind schreibgeschützt. Angezeigt werden nur Profile, die zum gewählten Drucker passen. Eigene Druckerprofile übernehmen dabei die Zuordnung ihres Elternprofils.

## Eigene Profile – wie in OrcaSlicer

1. Ein Systemprofil als Basis wählen.
2. Werte ändern. Geänderte Optionen bekommen einen **•**. Sie gelten **sofort beim nächsten Slicen**, auch ohne Speichern.
3. **Speichern** → Namen vergeben (z. B. „Beste Qualität CC“).
4. Das eigene Profil speichert nur die **Abweichungen** und erbt alles andere vom Elternprofil (`inherits`). Kommt mit einem Update ein besseres Elegoo-Profil, profitieren auch deine eigenen Profile davon.
5. Optionen, die vom Elternprofil abweichen, erscheinen **orange**. **↺** setzt sie zurück.

Das zuletzt gewählte Profil merkt sich der Server. Es ist auf jedem Gerät und auch in der HA-Seitenleiste vorausgewählt.

## Modi (Einfach bis Entwickler)

Der Modus steht in *Einstellungen* rechts neben der Suche. Er wirkt **nur in diesem Reiter** und blendet dort seltene Optionen aus. Vorbereiten, Vorschau, Aufträge und Gerät zeigen immer alle Funktionen.

| Modus | zeigt |
|---|---|
| Einfach | das Wichtigste: Schichthöhe, Wände, Füllung, Tempo, Stützen, Rand, Temperaturen |
| Erweitert | fast alles für den Alltag |
| Experte | alle Optionen für Fortgeschrittene |
| Entwickler | wirklich jede Option |

Die **Suche** findet Optionen unabhängig vom Modus, nach deutschem Namen, internem Schlüssel oder Text im Hilfetext. Am Ende jeder Seite holt **＋ … weitere Einstellungen zeigen** die nächste Stufe dazu.

**Eine Einstellung zu einem Problem finden:** 💡 neben der Suche (oder *Vorbereiten → 💡 Tipps*) öffnen, Kachel wählen, dann „Prozess ›“ oder „Filament ›“. Die Einstellungen zeigen dann nur die passenden Optionen, unabhängig vom Modus. Ein Seitenwechsel, die Suche oder „Alle Einstellungen“ heben den Filter auf.

## Woher kommen die Einstellungen?

Seiten, Gruppen, Reihenfolge, Typen, Grenzwerte, Auswahllisten und die deutschen Texte werden mit `tools/extract_settings.py` direkt aus dem OrcaSlicer-Quellcode erzeugt (`PrintConfig.cpp`, `Tab.cpp`, `PublishSettings.cpp`, deutsche Übersetzung). Dadurch entspricht die App genau der Orca-Version des Servers.

Ein paar Besonderheiten:
- **Optionen, die das Profil nicht setzt**, zeigen den Orca-Standardwert.
- **Filament › Überschreiben der Einstellungen**: Ein leeres Feld (Anzeige „Drucker-Wert“) bedeutet, dass der Wert aus dem Druckerprofil gilt. Nur ausfüllen, wenn das Filament abweichen soll, z. B. Rückzug für PETG.
- **Vektor-Optionen** (pro Extruder) werden für den ersten Extruder bearbeitet. Der Centauri Carbon hat eine Düse.

## Empfohlene Werte für schöne Oberflächen

| Seite › Gruppe | Option | Wert |
|---|---|---|
| Stärke › Wände | Wandschleifen | 3 |
| Qualität › Wände und Oberflächen | Anordnung der Wände | Innen/Außen/Innen |
| Qualität › Wände und Oberflächen | Vermeiden von Wandüberquerungen | an |
| Qualität › Wände und Oberflächen | Nur eine Wand auf den oberen Flächen | an |
| Qualität › Naht | Nahtposition / Schrägnaht | Ausgerichtet hinten / Kontur |
| Qualität › Glätten | Glättungsmethode | Oberste Oberfläche (nur bei großen Deckflächen) |
| Stärke › Obere/Untere Schichten | Muster der Oberfläche | Monotonisch |
| Geschwindigkeit | Außenwand | 100–150 mm/s |
| Drucker › Extruder | Z-Hop | 0,4 mm |

Die Schnellwahl **„Max. Qualität“** setzt die meisten davon automatisch.

## Druckreihenfolge „Objekt für Objekt“

Ist unter *Prozess › Sonstiges › Druckreihenfolge* „Nach Objekt“ eingestellt, zeigt *Vorbereiten* die **Abstandsbereiche**:
- Um jedes Teil liegt ein Bereich mit dem halben Freiraum-Radius des Druckkopfs (Centauri Carbon: 65 mm). Überschneiden sich zwei Bereiche, kollidiert der Kopf mit dem anderen Teil. Normal sind die Bereiche orange, bei Kollision rot.
- Eine halbtransparente Ebene markiert die Höhe der X-Achse (36 mm). Nur **ein** Teil darf höher sein, weil es zuletzt gedruckt wird.
- **Anordnen** hält in diesem Modus automatisch genug Abstand.

<img src="bilder/kollision.jpg" width="260" alt="Kollisionsanzeige">
