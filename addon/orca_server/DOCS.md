# Orca Server

Dieses Add-on betreibt OrcaSlicer (v2.5.3) als Server für die Android-App **Orca Mobile** und für die Weboberfläche in der Seitenleiste.

- Weboberfläche: Seitenleiste „Orca“ oder `http://<HA-IP>:8765`
- **Drucker-IP**: IP-Adresse des Elegoo Centauri Carbon. Sie lässt sich auch in der App unter „Gerät“ setzen, dort gibt es auch eine Suche.
- **Zugangs-Token** (optional): Ist er gesetzt, braucht jeder Zugriff über Port 8765 diesen Token. Den Token in der Android-App beim Einrichten eintragen. Der Zugriff über die HA-Seitenleiste funktioniert immer.

Gespeichert werden Daten (eigene Profile, Modelle, Slice-Ergebnisse) unter `/data`. Sie sind deshalb in HA-Backups enthalten.

Das Add-on nutzt das Host-Netzwerk, damit die Drucker-Suche (UDP-Broadcast) funktioniert.
