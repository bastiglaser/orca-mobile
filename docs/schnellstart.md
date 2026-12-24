# Schnellstart

Vom ersten Einrichten bis zum ersten Druck. Ausführlich steht alles in [Installation](installation.md) und in der [Bedienungsanleitung](bedienung.md).

> 💡 **Gut zu wissen**
> - **Bei den ersten Tests am besten dabeibleiben:** Wenn du Orca Mobile zum ersten Mal mit deinem Drucker nutzt, schau beim ganzen Druck zu und halte den Netzschalter, Stecker oder die Steckdose griffbereit. So kannst du bei einer Fehlbedienung ganz entspannt von Hand abschalten.
> - **Ein Hobbyprojekt, ohne Gewähr:** Orca Mobile wird kostenlos und ohne Gewähr bereitgestellt. Für Schäden können wir leider keine Haftung übernehmen. Die Nutzung geschieht auf eigene Verantwortung.
> - **Viele Hersteller, unterschiedlich getestet:** Orca Mobile spricht sehr viele Druckertypen an. Wir geben unser Bestes, können aber nicht für jeden Hersteller garantieren, dass alles genau wie geplant läuft. Probier neue Drucker am besten erst mit einem kleinen Testdruck. **Und gib uns gern kurz Rückmeldung, ob es geklappt hat** (auch wenn alles lief): Dann können wir deinen Druckertyp in der Doku als am echten Gerät bestätigt abhaken. Was bei welchem Drucker geht, steht unter [Welcher Drucker kann was?](drucker.md)
> - **Verbesserungsvorschläge sind willkommen:** Wenn dir etwas auffällt oder du eine Idee hast, schick uns gern deine Vorschläge, zum Beispiel als [Issue auf GitHub](https://github.com/bastiglaser/orca-mobile/issues). Danke!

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
