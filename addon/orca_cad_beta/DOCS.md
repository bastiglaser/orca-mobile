> **Neu und optional**: Orca CAD ist ein eigenes Add-on. Wer kein CAD braucht, installiert es einfach nicht – Orca Server bleibt unverändert schlank.

# Orca CAD

> **Beta-Version** zum Ausprobieren neuer CAD-Funktionen (Port 8768). Sie arbeitet mit **Orca Server Beta** zusammen, die stabile Orca nutzt weiter das normale Orca CAD. Beide CAD-Add-ons können gleichzeitig installiert sein, die Teile werden getrennt gespeichert.

Ein **einfacher Baukasten-Editor** fürs Handy und Tablet, gedacht für Einsteiger: Teile aus Grundformen zusammenstecken, Löcher hineinmachen, Text aufsetzen – und das fertige Teil mit einem Tipp an **Orca Server** schicken. Dort liegt es direkt auf der Druckplatte.

## Zugriff

- HA-Seitenleiste **„Orca CAD Beta“** (auch über Nabu Casa / HA-App)
- Aus Orca Mobile: **＋ → 🧱 Bauen (Orca CAD)** oder bei einem Teil **Werkzeuge → 🧱 Im CAD bearbeiten**. Der Eintrag erscheint nur, wenn dieses Add-on läuft.
- Browser: `http://<HA-IP>:8768`

## Bedienung in 5 Schritten

1. **＋ Form** antippen (z. B. Würfel). Die Form erscheint auf der Arbeitsfläche.
2. Mit dem **Finger verschieben** – sie rastet im Raster ein (**#** schaltet 0,5/1/5/10 mm/aus). Ansicht drehen: Finger auf freie Fläche, zoomen: zwei Finger.
3. Unten **Maße in mm** eintippen. **Körper/Loch** umschalten – Löcher werden abgezogen. **Farbe** = Filament in Orca (4 Farben sind immer wählbar – fehlende Filamente in Orca unter „Filamente“ anlegen).

**Text oder Logo an eine Wand:** Teil auswählen → **📌 Auf Fläche** → auf die Wand tippen. Es steht dann senkrecht darauf; mit **Loch** wird es eingraviert. Logos/Bilder fügst du unter **＋ Form → 🖼️ Bild/Logo** ein (PNG mit transparentem oder einfarbigem Hintergrund klappt am besten; mehrfarbig = je Farbe ein Filament).
4. Mehrere Teile: **☐ Mehrere** → Teile antippen → **⊕ Gruppieren** (ein Loch schneidet dann nur seine Gruppe). **⇹ Ausrichten** richtet Kanten bündig aus.
5. **👁 Ergebnis** zeigt das fertige Teil, **➜ An Orca** legt es auf die Platte. **↶ Rückgängig** geht bis zum letzten Senden zurück, auch nach einem Abstecher in Orca. Nach dem Senden beginnt es von vorne.

**Zurück ohne Senden:** „← Orca“ oben links oder die Zurück-Taste am Handy. Hast du etwas geändert, fragt Orca CAD: senden, ohne Senden zurück (Entwurf bleibt unter „Meine Teile“), alle Änderungen seit dem letzten Senden verwerfen oder weiter bauen.

Weitere Werkzeuge: **📐 Vorlagen** (Box mit Deckel, Schild, Wandhaken, Handyständer, Distanzhülse, Kabelclip, Schlüsselanhänger, Untersetzer, Sortierbox, Gridfinity-Box, Stiftehalter, Zahnrad, Kabelkamm, Drehknopf, Türstopper – mit Schiebereglern), **✏️ Umriss** (Form mit dem Finger zeichnen, wird hochgezogen), **☰ → STL hinzufügen** (z. B. um in ein vorhandenes Modell ein Loch zu machen), **☰ → Als STL herunterladen**, **☰ → Meine Teile**.

## Verknüpfung mit Orca Server

- Beide Add-ons laufen im Host-Netz und finden sich automatisch (Orca Server Beta auf 8766, stabil auf 8765, Orca CAD auf 8767, Orca CAD Beta auf 8768).
- „An Orca senden“ schickt das verrechnete Teil direkt an den Orca Server; mehrere Farben kommen als Bemalung an.
- Laufen die Add-ons auf verschiedenen Geräten: hier **Orca-Adresse** eintragen (und ggf. **Orca-Token**), in Orca Server die **Orca-CAD-Adresse**.

## Konfiguration

| Option | Bedeutung |
|---|---|
| **Zugangs-Token** | optional, schützt Port 8768 (Seitenleiste geht immer) |
| **Orca-Adresse** | nur bei Orca Server auf einem anderen Gerät |
| **Orca-Token** | nur wenn dieser Orca Server einen Token verlangt |

## Sicherheit

Orca CAD druckt nie. Gedruckt wird nur in Orca Mobile, wie immer mit Bestätigung „Platte ist leer“.

## Ressourcen

Im Leerlauf etwa 60–80 MB RAM, kein OrcaSlicer im Image. Läuft auf amd64 und aarch64 (Raspberry Pi 4/5).

Ausführliches Handbuch mit Bildern: https://github.com/bastiglaser/orca-mobile/blob/main/docs/cad.md
