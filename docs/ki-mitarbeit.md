# ChatGPT (oder andere KI) am Repo mitarbeiten lassen

Die Regeln für die KI stehen in [AGENTS.md](../AGENTS.md). Hier steht, wie du ihr Zugriff gibst.

## Weg 1: GitHub-Verbindung in ChatGPT (einfach)

1. In ChatGPT: **Einstellungen → Apps/Connectors → GitHub** verbinden.
2. Bei GitHub nur das Repository `bastiglaser/orca-mobile` freigeben, nicht „alle Repositories“.
3. Der Chat kann dann lesen. Schreiben (Branch, Pull Request) hängt vom ChatGPT-Tarif und der Funktion ab (z. B. Codex).

## Weg 2: eigener Token (feine Rechte)

1. GitHub → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. **Repository access: Only select repositories → orca-mobile.**
3. Rechte: **Contents: Read and write**, **Pull requests: Read and write**. Sonst nichts (kein Actions, Secrets, Administration).
4. Kurze Laufzeit wählen (z. B. 30 Tage).
5. Token nur in das Werkzeug eintragen, das ihn braucht. **Nie in einen Chat, ein Issue oder eine Datei im Repo schreiben.**

## Wichtig

- Die KI arbeitet **nur über Branch und Pull Request**. Gemergt wird von dir. Zusätzlich kannst du auf `main` unter **Settings → Branches** einen Schutz einrichten („Require a pull request before merging“).
- Wenn ein Token in falsche Hände geraten ist: bei GitHub sofort löschen (Revoke).
