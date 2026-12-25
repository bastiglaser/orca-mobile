# NAS: Dateien laden und speichern

Statt STL-, 3MF-, OBJ- und fertige G-Code-Dateien erst aufs Handy zu holen, kann Orca Mobile sie direkt von deinem NAS (oder einer anderen Netzwerkfreigabe) laden. Umgekehrt speichert es 3MF-Projekte, STL und fertigen G-Code direkt dort. Die Anbindung macht Home Assistant selbst.

## 1. NAS in Home Assistant einbinden (einmalig)

1. In Home Assistant: **Einstellungen → System → Speicher → Netzwerkspeicher hinzufügen**.
2. **Name**: z. B. `3D-Druck` (wird zum Ordnernamen).
3. **Verwendung**: **Medien** oder **Teilen** (beides geht; *Sicherung* nicht).
4. **Protokoll**: **SMB/CIFS** (Windows, Synology, QNAP, FRITZ!Box, Unraid …) oder **NFS**.
5. **Server** (IP oder Name des NAS), **Freigabe** (z. B. `3d`) und bei SMB Benutzer und Passwort eintragen, **Verbinden**.

Tipp: Am NAS einen eigenen Benutzer nur für diese Freigabe anlegen. Darf er nur **lesen**, klappt das Laden, aber nicht das Speichern.

Die Zugangsdaten verwaltet Home Assistant. Orca Mobile bekommt sie nie zu sehen.

## 2. Dateien laden

*Vorbereiten →* **＋ → 🗄️ Vom NAS / Netzwerkspeicher** (bei leerer Platte auch direkt **🗄️ Vom NAS**)

- Oben stehen die Speicherorte **share** und **media**. Darin liegt deine Freigabe, z. B. `media/3D-Druck`.
- Ordner antippen öffnet ihn, **⬆** geht eine Ebene zurück.
- Angezeigt werden nur Ordner und **STL-, 3MF-, OBJ- und G-Code-Dateien**, jeweils mit Größe und Datum.
- **＋** bei einer STL/3MF/OBJ legt sie auf die aktive Platte, genau wie „📂 Datei laden“.
- **＋** bei einem **G-Code** (📄) übernimmt ihn als fertigen Auftrag und öffnet die **Vorschau**. Von dort wie gewohnt **An Drucker senden**, **Senden & Drucken** (mit Rückfrage „Platte leer?“) oder in die **Warteschlange**. Gestartet wird nie von allein.
- Wurde der G-Code laut Datei für einen anderen Drucker erstellt als den gewählten, warnt die App vorher. Nur senden, wenn er wirklich passt.
- Die App merkt sich den zuletzt benutzten Ordner.

## 3. Aufs NAS speichern

| Was | Wo |
|---|---|
| **3MF-Projekt** (für OrcaSlicer am PC) oder **STL** der aktuellen Platte | ＋ → 📁 Projekte & Export → Ziel **🗄️ NAS** → ⬇ 3MF bzw. ⬇ STL |
| **G-Code** eines fertigen Slices | Vorschau → 📄 Datei → **🗄️ Aufs NAS** |

Danach öffnet sich derselbe Dateibrowser: Ordner wählen (oder **📁＋ Neuer Ordner**) und **💾 Hier speichern**. Der Dateiname ist der Projektname bzw. der Plattenname. Gibt es die Datei dort schon, fragt die App, ob sie überschrieben werden soll.

## Gut zu wissen

- **Sicher:** Das Add-on legt auf dem NAS nur neue Dateien und Ordner an und überschreibt nur nach Rückfrage. Löschen kann es dort nichts.
- Es funktioniert überall, wo die App läuft (Handy, Tablet, PC, unterwegs über Nabu Casa oder Tailscale), weil der Server die Datei direkt vom NAS liest. Über das Handy-Netz wird also nichts hoch- oder runtergeladen, auch nicht beim Speichern.
- Dateien über 500 MB werden abgelehnt (Speicher des Servers).
- **„Ordner nicht gefunden“**: Die Freigabe ist gerade getrennt (NAS aus, Passwort geändert). Unter *Einstellungen → System → Speicher* in HA neu verbinden.
- **„Kein Speicher gefunden“**: Add-on nach dem Update einmal neu starten, damit HA die Ordner einhängt.
- Dateien, die du sonst schon in `/share` liegen hast (z. B. über das Samba-Add-on), erscheinen ebenfalls.

## G-Code vom NAS drucken
Fertig geslicte `.gcode`-Dateien erscheinen unter *＋ → 🗄️ Vom NAS* mit 📄. Antippen übernimmt die Datei als Auftrag und öffnet die **Vorschau**. Von dort wie gewohnt **▶ Drucken** (mit Rückfrage „Platte leer?“), **Nur hochladen** oder **＋ Warteschlange**. Es startet nie etwas von selbst. Passt das Druckerprofil im G-Code nicht zum gewählten Drucker, warnt die App vorher.
