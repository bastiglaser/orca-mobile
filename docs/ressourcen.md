# Ressourcen: Was braucht welche App?

Diese Seite zeigt, wie viel Arbeitsspeicher (RAM), Speicherplatz und Rechenzeit die einzelnen Teile von Orca Mobile brauchen. Gemessen wurde am 06.12.2026 auf einem x86-PC mit 4 Kernen und OrcaSlicer 2.5.3. Wo „geschätzt“ steht, wurde nicht gemessen.

## Auf einen Blick

| App | Läuft auf | RAM im Leerlauf | RAM beim Arbeiten | Speicherplatz |
|---|---|---|---|---|
| **Orca Server** (stabil, Port 8765) | Home Assistant | ca. 80 MB | 1–2,5 GB beim Slicen (siehe unten) | ca. 2 GB Image + Daten |
| **Orca Server (Beta)** (Port 8766) | Home Assistant | wie stabil | wie stabil | wie stabil, zusätzlich |
| **Orca CAD** (optional, Port 8767) | Home Assistant | ca. 65 MB | ca. 130 MB (große Teile, Logos) | ca. 350 MB Image (geschätzt) + Entwürfe |
| **Orca CAD Beta** (optional, Port 8768) | Home Assistant | wie Orca CAD | wie Orca CAD | wie Orca CAD, zusätzlich |
| **Android-App** | Handy | – | wie ein Browser-Tab | unter 1 MB |

**Faustregel:** Für Orca Server sollten **beim Slicen 2–4 GB RAM frei** sein. Orca CAD fällt daneben kaum ins Gewicht. Stabil und Beta zusammen brauchen nur doppelten Speicherplatz, aber nicht doppelten RAM, solange nicht beide gleichzeitig slicen.

## Orca Server im Detail

Den meisten Speicher braucht das **Slicen**, also die OrcaSlicer-CLI. Der Server selbst ist klein.

| Platte | Dreiecke | RAM-Spitze gesamt | Dauer (x86, 4 Kerne) |
|---|---|---|---|
| normale volle Platte | wenige 100 000 | ca. 1,3 GB | ca. 24 s |
| volle, bunt bemalte Platte | 2,6 Mio. | ca. 1,85 GB | ca. 58 s |
| extrem (sehr feine Modelle) | 5,2 Mio. | ca. 2,3 GB | ca. 95 s |

> ⚠ **Füllmuster Gyroid bei großen, massiven Teilen:** OrcaSlicer 2.5.3 erzeugt dabei Millionen winziger Linien. Ein Klotz von 70 × 205 × 150 mm brauchte mit 20 % Gyroid 4,5 GB, mit 40 % **über 13 GB**. Mit Kubisch waren es 0,3 GB. Deshalb nutzt die Schnellwahl **„Stabil“** Kubisch, und schlägt ein Slice mit Gyroid wegen Speichermangel fehl, versucht Orca Mobile es automatisch mit Kubisch.

**Speicherplatz**

- Add-on-Image: ca. 1,7–2 GB (mit OrcaSlicer und allen Profilen). Der erste Build braucht kurzzeitig etwas mehr, rechne mit **2,5 GB frei**.
- Daten: ca. 60 MB pro Slice (G-Code, Vorschau). Alte Slices löscht das Add-on automatisch nach **14 Tagen** (Option `keep_days`). Modelle, Profile und Projekte sind meist nur wenige MB.

## Orca CAD im Detail

| Situation | RAM |
|---|---|
| Leerlauf | ca. 65 MB |
| alle 15 Vorlagen in Maximalgröße auf einmal verrechnet (1,3 s) | Spitze ca. 130 MB |
| großes Foto als Logo (6000 × 4000 Pixel) | Spitze ca. 120 MB. Das Bild wird gleich verkleinert |

Speicherplatz: Image ca. 350 MB (geschätzt: Python, manifold3d, numpy, Pillow, Schriften). Entwürfe und Logos brauchen nur wenige KB bis MB.

## Android-App

Die App ist nur ein Rahmen um die Oberfläche des Add-ons (WebView). Sie ist kleiner als 1 MB und braucht so viel Speicher wie ein Browser-Tab mit der Orca-Oberfläche. Gerechnet wird immer auf dem Home-Assistant-Gerät, nie am Handy. Darum läuft sie auch auf älteren Handys (ab Android 8).

## Welche Hardware reicht?

| Gerät | Orca Server | Orca CAD |
|---|---|---|
| Mini-PC / NUC / VM (x86) mit 8 GB und mehr | ✓ empfohlen | ✓ |
| Raspberry Pi 5 / Pi 4 mit 8 GB (64-Bit-HA-OS) | ✓ Slicen grob **4–6 × langsamer** (geschätzt) | ✓ |
| Raspberry Pi 4 mit 4 GB | ✓ für normale Platten, große bunte Platten können knapp werden | ✓ |
| HA Green / Yellow (2 GB), Pi 3 und kleiner, 32-Bit | ✗ nicht unterstützt | ✗ |

Home Assistant selbst und andere Add-ons brauchen auch RAM. Unter *Einstellungen → System → Hardware* siehst du, wie viel gerade frei ist.

## Wenn der Speicher nicht reicht

- Fehlermeldung „Zu wenig Arbeitsspeicher“ (Code −14) oder ein abgebrochenes Slicen: siehe [Fehlerbehebung](fehlerbehebung.md).
- Weniger Teile pro Platte slicen, also mehrere Platten nutzen.
- Bei großen massiven Teilen **Kubisch** statt Gyroid nehmen.
- Fein aufgelöste Modelle (Millionen Dreiecke) vorher vereinfachen.
- Die Beta nur installieren, wenn du sie testest.
