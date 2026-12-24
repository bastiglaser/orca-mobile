# Schnellstart

Vom ersten Einrichten bis zum ersten Druck. Ausführlich steht alles in [Installation](installation.md) und in der [Bedienungsanleitung](bedienung.md).

> ⚠️ **Sicherheit & Haftung**
> - **Erste Komplettdrucke immer beaufsichtigen:** Wer Orca Mobile zum ersten Mal mit einem Drucker nutzt, bleibt beim ganzen Druck anwesend und kann bei Fehlbedienung oder Fehlverhalten den Drucker **sofort von Hand abschalten** (Netzschalter, Stecker oder Steckdose in Reichweite).
> - **Keine Haftung:** Orca Mobile wird ohne Gewähr bereitgestellt. Für Schäden an Drucker, Material, Gegenständen oder Personen, Folgeschäden und Brände übernehmen wir keinerlei Haftung.
> - **Nicht jeder Hersteller gleich:** Orca Mobile unterstützt viele Hersteller und Druckertypen. Wir können nicht garantieren, dass die Bedienung bei jedem Hersteller wie geplant funktioniert. Neue oder ungetestete Druckertypen zuerst mit kurzen Tests und unter Aufsicht ausprobieren. Siehe [Welcher Drucker kann was?](drucker.md)

## 1. Add-on installieren (einmalig)

1. Home Assistant: *Einstellungen → Apps (Add-ons) → App-Store → ⋮ → Repositorys* → `https://github.com/bastiglaser/orca-mobile` hinzufügen.
2. **Orca Server** installieren und starten. Der erste Build dauert 5–10 Minuten (Raspberry Pi: 20–30 Minuten).
3. Öffnen: in der HA-Seitenleiste **„Orca“** oder im Browser `http://<HA-IP>:8765`.

> Die **Beta** („Orca Server (Beta)“) läuft auf Port **8766** und in der Seitenleiste als „Orca Beta“. Für den Alltag die stabile Version nehmen.

## 2. App installieren (optional)

[OrcaMobile.apk](https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest) am Handy laden und installieren. Beim Start die Server-Adresse eintragen, z. B. `http://192.168.1.10:8765`. Von unterwegs: siehe [Fernzugriff](fernzugriff.md).

## 3. Drucker einrichten (einmalig)

Beim ersten Start öffnet sich der Assistent:

1. **Hersteller** wählen.
2. **Modell und Düse** wählen.
3. **Verbindung** wählen (Elegoo mit 🔍 Netzwerksuche, Klipper, OctoPrint, PrusaLink, Bambu Lab (LAN oder Cloud) oder „nur slicen“) → **Verbindung testen** → **Fertig**.

Danach einmal die Platte leer räumen und unter **Aufträge → 📷 Aktuelles Bild als „leere Platte“ speichern** tippen. Dann warnt die App später, wenn noch etwas auf der Platte liegt.

## 4. Erster Druck

| Schritt | Wo | Was tippen |
|---|---|---|
| Modell laden | Vorbereiten | **＋ → 📂 Datei laden** (STL, 3MF, OBJ, STEP) oder in einer anderen App **Teilen → Orca Mobile** |
| Anordnen | Vorbereiten | **▦** (rechts) |
| Qualität wählen | Vorbereiten, unten | **Profil / Max. Qualität / Max. Speed / Stabil**, darunter Stützen und Rand |
| Filament wählen | Vorbereiten → Filamente | Profil in Slot 1 wählen |
| Hinweis beachten | über „Platte slicen“ | Steht dort ein Hinweis (z. B. zu Haftung oder Stützen), löst ihn der Knopf daneben |
| Slicen | Vorbereiten, ganz unten | **Platte slicen** |
| Prüfen | Vorschau | Schieberegler links, Druckzeit und Gewicht ansehen |
| Drucken | Vorschau | **▶ Drucken** → Kamerabild ansehen → Haken „Platte ist leer“ → **▶ Druck starten** |
| Überwachen | Gerät | Kamera, Fortschritt, ⏸ Pause, ■ Stopp |

Ist der Druck fertig, meldet sich Home Assistant („Platte abräumen“). Dasselbe noch einmal: **↻ Nochmal drucken**. Den nächsten Druck startest du unter **Aufträge → ▶ Platte prüfen & nächsten Druck starten**.

## Weiter geht's

- Nicht zufrieden mit dem Ergebnis? **💡 Tipps** in *Vorbereiten* (unter der Schnellwahl) nennen die passende Einstellung zu deinem Problem.
- Neues Filament? Einmal **🧪 Kalibrieren** (Fluss und Pressure Advance), siehe [Kalibrierung](kalibrierung.md).
- Eigene Profile vom PC übernehmen: *Einstellungen → ⇅ PC/Cloud*.
- Etwas nicht gefunden? → [Wo finde ich …?](wo-finde-ich.md)
