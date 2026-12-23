# Arbeitsanleitung für KI-Assistenten (ChatGPT/Codex, Gemini, Claude …)

Orca Mobile ist ein Hobbyprojekt von Basti (Elektrotechniker, kein Entwickler). Antworten und Doku auf **Deutsch, kurz, nachvollziehbar**. Überblick und geprüfte Fakten: [llms.txt](llms.txt), [README](README.md), [docs/technik.md](docs/technik.md).

## Grundregeln

1. **Nur in `addon/orca_server_beta` entwickeln** (Port 8766). Stabil (`addon/orca_server`, Port 8765) wird nie von Hand geändert, nur über die Aktion „Stabile Version freigeben“, und nur wenn Basti es will. Orca CAD: nur `addon/orca_cad_beta`.
2. **Nie automatisch drucken.** Jeder Druckstart braucht die Bestätigung „Platte leer“ (`plate_checked`), der Server lehnt Starts ohne sie ab. Diese Prüfung nicht umgehen, abschwächen oder neue Wege zum Druckstart bauen.
3. **Keine Geheimnisse ins Repo**: keine Passwörter, Tokens, API-Schlüssel, IP-Adressen, Seriennummern, Logs mit Zugangsdaten, keine Facebook-Posts oder fremden Bilder. Exporte (z. B. Einstellungen als Text) enthalten keine Zugangsdaten und müssen das so behalten.
4. **Kleine, gezielte Änderungen.** Erst Ursache finden, dann ändern. Keine großen Refactorings, funktionierende Funktionen nicht ohne Notwendigkeit anfassen.
5. **Oberfläche nicht überladen**: Zuklappbares und Menüs statt neuer Knöpfe. Standardwerte der Schnellvorlagen nicht ändern.
6. **Nichts erfinden**: Testergebnisse nur nennen, wenn sie wirklich gelaufen sind. Was am echten Drucker ungetestet ist, offen sagen.

## Ablauf pro Änderung

1. **Branch + Pull Request, nie direkt auf `main`.** Basti prüft und mergt.
2. **Version erhöhen** in `addon/orca_server_beta/VERSION` (Schema `x.y.z-beta.N`, `x.y.z` = nächste Version nach der stabilen: stabil 0.9.0 → `0.9.1-beta.N`; nach jeder stabilen Freigabe neu anfangen), **nicht** in `config.yaml`. Die CI baut nach dem Merge das Image und setzt erst danach die Version in `config.yaml` (Bot-Commit „Image fertig“) – so zeigt Home Assistant das Update erst, wenn es ladbar ist. Vorher `main` prüfen (Datei VERSION): Parallel-Arbeiten kollidieren bei der Nummer, die nächste freie nehmen.
3. **Changelog** in `addon/orca_server_beta/CHANGELOG.md`: neuer Abschnitt oben, auf Deutsch, was sich für den Nutzer ändert.
4. **Doku** unter `docs/` anpassen. Bei neuen Funktionen oder geändertem Stand auch `llms.txt` und README „Was es nicht kann“ pflegen. Reine Doku-PRs brauchen keine neue Versionsnummer.
5. **Tests**: passende Skripte aus `tests/` lokal ausführen (z. B. `settings_text_test.py`, `keepout_test.py`, `api_test.py`).
6. **CI**: `addon.yml` (baut das Image, echte Orca-CLI, amd64 und aarch64) läuft **nur nach Push auf `main`**, nicht in Pull Requests. Nicht auf PR-Checks warten. Vor dem Merge lässt sie sich für einen Branch über „Actions → HA-Add-on testen (Beta) → Run workflow“ starten.
7. PR-Text: kurz, was geändert wurde, warum, was getestet wurde, was nicht.

## Dateien mit besonderer Vorsicht

- `.github/workflows/*`, `tools/release_stable.py`: Freigabe und Release.
- `addon/*/config.yaml`: Optionen, Ports. Fehler hier verhindern die Installation.
- `addon/orca_server_beta/app/printers.py`, `sdcp.py`, `bambu*.py`: Druckersteuerung. Nur ändern, wenn nötig, und Sicherheitsregel 2 beachten.
- `addon/orca_server_beta/translations/*.yaml`: ungültiges YAML erzeugt Fehler im Supervisor-Protokoll.
