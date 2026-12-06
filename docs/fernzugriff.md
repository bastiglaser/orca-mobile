# Fernzugriff: Orca Mobile von unterwegs

Zu Hause erreichst du Orca Mobile direkt über `http://<HA-IP>:8765` (Beta: `:8766`). Von unterwegs gibt es zwei sichere Wege.

> **Den Port nicht im Router freigeben.** Dafür sind Tailscale und Nabu Casa da.

## Tailscale

1. In Home Assistant das Add-on **Tailscale** installieren und anmelden.
2. Tailscale aufs Handy und im selben Tailnet anmelden.
3. Im Browser oder in der Android-App als Server-Adresse `http://<Tailscale-Name-von-HA>:8765` eintragen (oder `http://100.x.y.z:8765`). Beta: Port 8766.

Mehr ist nicht einzustellen.

## Nabu Casa (Home Assistant Cloud)

- **Browser oder Home-Assistant-App**: einfach die Seitenleiste **„Orca“** (Beta: „Orca Beta“) öffnen.
- **Android-App Orca Mobile** (ab Version 0.1.8):
  1. Im Browser über Nabu Casa die Seitenleiste „Orca“ öffnen und die Adresse kopieren. Sie sieht aus wie `https://xxxx.ui.nabu.casa/1a2b3c4d_orca_server`.
  2. In der App diese Adresse als Server-Adresse eintragen, **Token leer lassen**.
  3. Einmal bei Home Assistant anmelden. Danach öffnet die App Orca direkt im Vollbild.

Die Server-Adresse änderst du später über das **Logo oben links**.

### Anmeldung, Zwei-Faktor und wer darf

- Die App zeigt die **echte Anmeldeseite deines Home Assistant**. Alles, was HA dort kann, funktioniert also auch hier: Benutzername und Passwort sowie die **Zwei-Faktor-Anmeldung** (Code aus einer Authenticator-App oder per Benachrichtigung).
- Die App sieht dein Passwort nicht. Sie merkt sich nur das Anmelde-Token von HA, so wie die Home-Assistant-App auch. „Neu bei Home Assistant anmelden“ (erscheint bei Verbindungsproblemen) oder eine neue Server-Adresse löscht es.
- **Nur Administratoren** von Home Assistant dürfen das Add-on öffnen, wie bei jedem Add-on mit Seitenleiste. Ein normales HA-Benutzerkonto (z. B. für die Familie) bekommt eine Fehlermeldung.
- Leitet dein HA die Anmeldung auf eine **fremde Login-Seite** um (z. B. Authentik oder Keycloak über eine Zusatz-Integration), öffnet sich diese im Browser, und die App kommt nicht weiter. Dann Tailscale nehmen.

## Teilen aus anderen Apps

**Teilen → Orca Mobile** funktioniert auch über Nabu Casa und Tailscale.

## Probleme

| Problem | Lösung |
|---|---|
| App zeigt „Server nicht erreichbar“ | Adresse mit `http://` bzw. `https://` und richtigem Port? Bei Tailscale: Ist das Handy im Tailnet verbunden? |
| Anmeldung über Nabu Casa klappt nicht | App auf mindestens 0.1.8 aktualisieren. Adresse direkt aus der Adresszeile des Browsers kopieren. |
| „Nicht berechtigt“ / Fehler nach der Anmeldung | Mit einem Administrator-Konto von Home Assistant anmelden. Normale Benutzer dürfen Add-ons nicht öffnen. |
| Ein Token ist gesetzt | Der Token gilt nur für den direkten Zugriff über den Port (Tailscale, Heimnetz). Über Nabu Casa bleibt das Feld leer. |
