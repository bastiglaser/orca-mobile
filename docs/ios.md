# Orca Mobile auf iPhone und iPad

Es gibt zwei Wege. **Weg 1 reicht für die meisten** und geht in zwei Minuten.

## Weg 1: Als Web-App auf den Home-Bildschirm (empfohlen)

Kostet nichts, braucht keine Installation und ist immer auf dem Stand des Add-ons.

**Im Heimnetz (oder über Tailscale):**

1. Safari öffnen und `http://<HA-IP>:8765` eingeben (Beta: Port `8766`).
2. Unten auf **Teilen** (Quadrat mit Pfeil) → **Zum Home-Bildschirm** → **Hinzufügen**.
3. Orca liegt jetzt mit eigenem Icon auf dem Home-Bildschirm und startet ohne Safari-Leisten.

**Von unterwegs über Nabu Casa:** Die kostenlose **Home-Assistant-App** aus dem App Store installieren, anmelden und in der Seitenleiste **Orca** öffnen. Das läuft genauso wie am Handy-Browser.

Was mit der Web-App nicht geht: Dateien per **Teilen → Orca Mobile** aus anderen Apps schicken. Stattdessen in Orca auf **＋ → Datei** tippen und die STL/3MF in „Dateien“ auswählen.

## Weg 2: Eigene App (Test)

Die App `ios/` entspricht der Android-App: Server-Adresse und Token, Anmeldung über Home Assistant/Nabu Casa,
**Teilen → Orca Mobile** für STL/3MF/OBJ, Downloads über das Teilen-Menü („In Dateien sichern“).

GitHub baut sie automatisch: [Releases → „Orca Mobile iOS-App“](https://github.com/bastiglaser/orca-mobile/releases/tag/ios-latest), Datei `OrcaMobile.ipa`.

**Wichtig:** Apple lässt Apps nur signiert auf iPhone und iPad. Die IPA von GitHub ist **nicht signiert**. Möglichkeiten:

| Weg | Kosten | Haken |
|---|---|---|
| **Sideloadly** oder **AltStore** am PC/Mac mit der eigenen Apple-ID | kostenlos | App läuft 7 Tage, dann neu signieren (AltStore macht das automatisch im WLAN). Max. 3 solcher Apps pro Gerät. iPhone braucht den **Entwicklermodus** (Einstellungen → Datenschutz & Sicherheit). |
| **Apple-Developer-Konto** → TestFlight | 99 €/Jahr | Läuft 90 Tage pro Build, Updates per TestFlight-App, bis zu 10.000 Tester. Braucht Schlüssel als GitHub-Secrets (nie ins Repo). |
| App Store | 99 €/Jahr | Apple-Prüfung, Datenschutz-Angaben, Support-Adresse. |

**Kein Selbst-Update:** Unter iOS kann sich die App nicht selbst aktualisieren wie die Android-App. Neue Versionen kommen über AltStore, TestFlight oder den App Store.

Sideloadly kurz: Programm am PC/Mac installieren, iPhone per Kabel anschließen, `OrcaMobile.ipa` hineinziehen, Apple-ID eingeben, **Start**. Danach am iPhone unter *Einstellungen → Allgemein → VPN & Geräteverwaltung* der eigenen Apple-ID vertrauen.
