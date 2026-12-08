# Dateien vom NAS laden

Statt STL-, 3MF- und OBJ-Dateien erst aufs Handy zu holen, kann Orca Mobile sie direkt von deinem NAS (oder einer anderen Netzwerkfreigabe) laden. Die Anbindung macht Home Assistant selbst, Orca liest die Dateien nur.

## 1. NAS in Home Assistant einbinden (einmalig)

1. In Home Assistant: **Einstellungen → System → Speicher → Netzwerkspeicher hinzufügen**.
2. **Name**: z. B. `3D-Druck` (wird zum Ordnernamen).
3. **Verwendung**: **Medien** oder **Teilen** (beides geht; *Sicherung* nicht).
4. **Protokoll**: **SMB/CIFS** (Windows, Synology, QNAP, FRITZ!Box, Unraid …) oder **NFS**.
5. **Server** (IP oder Name des NAS), **Freigabe** (z. B. `3d`) und bei SMB Benutzer und Passwort eintragen, **Verbinden**.

Tipp: Am NAS einen eigenen Benutzer anlegen, der die Freigabe nur **lesen** darf.

Die Zugangsdaten verwaltet Home Assistant. Orca Mobile bekommt sie nie zu sehen.

## 2. In der App laden

*Vorbereiten →* **＋ → 🗄️ Vom NAS / Netzwerkspeicher**

- Oben stehen die Speicherorte **share** und **media**. Darin liegt deine Freigabe, z. B. `media/3D-Druck`.
- Ordner antippen öffnet ihn, **⬆** geht eine Ebene zurück.
- Angezeigt werden nur Ordner und **STL-, 3MF- und OBJ-Dateien**, jeweils mit Größe und Datum.
- **＋** bei einer Datei legt sie auf die aktive Platte, genau wie „📂 Datei laden“.
- Die App merkt sich den zuletzt benutzten Ordner.

## Gut zu wissen

- **Nur lesen:** Das Add-on hat auf `/share` und `/media` nur Lesezugriff. Es kann auf dem NAS nichts ändern oder löschen.
- Es funktioniert überall, wo die App läuft (Handy, Tablet, PC, unterwegs über Nabu Casa oder Tailscale), weil der Server die Datei direkt vom NAS liest. Über das Handy-Netz wird also nichts hoch- oder runtergeladen.
- Dateien über 500 MB werden abgelehnt (Speicher des Servers).
- **„Ordner nicht gefunden“**: Die Freigabe ist gerade getrennt (NAS aus, Passwort geändert). Unter *Einstellungen → System → Speicher* in HA neu verbinden.
- **„Kein Speicher gefunden“**: Add-on nach dem Update einmal neu starten, damit HA die Ordner einhängt.
- Dateien, die du sonst schon in `/share` liegen hast (z. B. über das Samba-Add-on), erscheinen ebenfalls.
