#!/usr/bin/env python3
"""Temperaturen und ASA/ABS-Vorheizen (🕹-Fenster): Prüfung der Werte, Klipper gegen tests/mock_moonraker.py.
Mit --server URL zusätzlich die Endpunkte: Sperre während Druck, Vorheizen mit Selbst-Abschaltung, nie Autostart.
Der Server muss den Mock unter 127.0.0.1 erreichen (lokal, nicht im Docker-CI)."""
import asyncio
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app import printers  # noqa: E402

assert printers.check_temps({"bed": "100", "nozzle": 0}) == {"nozzle": 0, "bed": 100}
for bad in ({}, {"bed": 150}, {"nozzle": -5}, {"chamber": 99}, {"bed": "heiss"}):
    try:
        printers.check_temps(bad)
        raise AssertionError(f"angenommen: {bad}")
    except ValueError:
        pass
print("1) Temperaturgrenzen: OK")


async def klipper():
    m = printers.Moonraker({"host": "127.0.0.1"})
    try:
        await m.poll()
        await m.set_temps({"nozzle": 0, "bed": 100, "chamber": 45})   # Raum ohne Heizung in Klipper: ignoriert
        await m.poll()
        assert m.data["bed_target"] == 100 and m.data["nozzle_target"] == 0, m.data
        assert m.summary()["caps"]["chamber_heat"] is False
        print("2) Klipper: Bett/Düse setzen: OK")
    finally:
        m.close()


def server(url: str):
    c = httpx.Client(base_url=url, timeout=60)
    st = c.get("/api/state").json()
    plist = [p for p in st["printers"] if p.get("id") != "heat-test"]
    plist.append({"id": "heat-test", "name": "Heat Test", "type": "moonraker", "host": "127.0.0.1", "vendor": "Voron",
                  "machine": "Voron 2.4 350 0.4 nozzle"})
    c.put("/api/state", json={"printers": plist, "active_printer": "heat-test"}).raise_for_status()
    for _ in range(20):
        if c.get("/api/printer/status").json().get("connected"):
            break
        time.sleep(0.5)
    assert c.get("/api/printer/status").json()["caps"].get("heat")
    r = c.post("/api/printer/temps", json={"bed": 150})
    assert r.status_code == 400 and "0 … 110" in r.text, r.text
    r = c.post("/api/printer/preheat", json={"minutes": 7})
    assert r.status_code == 400 and "Erlaubt" in r.text, r.text
    r = c.post("/api/printer/preheat", json={"preset": "asa_abs", "minutes": 10})
    assert r.status_code == 200 and r.json()["bed"] == 100, r.text
    time.sleep(3.5)
    s = c.get("/api/printer/status").json()
    assert s["bed_target"] == 100 and s["nozzle_target"] == 0 and s["preheat"]["name"] == "ASA/ABS", s
    # Von Hand ändern beendet das Vorheizen (kein Abschalten mehr durch den Timer)
    assert c.post("/api/printer/temps", json={"bed": 60}).status_code == 200
    time.sleep(3.5)
    assert c.get("/api/printer/status").json()["preheat"] is None
    c.post("/api/printer/preheat/off").raise_for_status()
    time.sleep(3.5)
    assert c.get("/api/printer/status").json()["bed_target"] == 0
    # Filament trocknen: Grenzen, Bett heizt, Düse kalt, Eintrag kind=dry, Handänderung beendet es
    assert c.post("/api/printer/dry", json={"bed": 150, "hours": 5}).status_code == 400
    assert c.post("/api/printer/dry", json={"bed": 50, "hours": 20}).status_code == 400
    assert c.post("/api/printer/dry", json={"bed": "x", "hours": 5}).status_code == 400
    r = c.post("/api/printer/dry", json={"bed": 55, "hours": 5, "label": "PLA"})
    assert r.status_code == 200 and r.json()["minutes"] == 300, r.text
    time.sleep(3.5)
    s = c.get("/api/printer/status").json()
    assert s["bed_target"] == 55 and s["nozzle_target"] == 0 and s["preheat"]["kind"] == "dry", s
    c.post("/api/printer/preheat/off").raise_for_status()
    time.sleep(3.5)
    assert c.get("/api/printer/status").json()["bed_target"] == 0
    # Während eines Drucks gesperrt, und Heizen startet nie einen Druck
    httpx.post("http://127.0.0.1:7125/server/files/upload", files={"file": ("x.gcode", b"G28\n")}, data={"root": "gcodes"})
    httpx.post("http://127.0.0.1:7125/printer/print/start", params={"filename": "x.gcode"}).raise_for_status()
    time.sleep(3.5)
    r = c.post("/api/printer/preheat", json={"minutes": 10})
    assert r.status_code == 409 and "Drucker-Details" in r.text, r.text
    assert c.post("/api/printer/dry", json={"bed": 50, "hours": 5}).status_code == 409
    # Nachjustieren im Druck nur mit live=true, nur Düse/Bett
    assert c.post("/api/printer/temps", json={"nozzle": 210}).status_code == 409
    r = c.post("/api/printer/temps", json={"nozzle": 210, "live": True}); assert r.status_code == 200, r.text
    assert c.post("/api/printer/temps", json={"chamber": 40, "live": True}).status_code == 400
    assert c.post("/api/printer/temps", json={"nozzle": 400, "live": True}).status_code == 400
    print("3) Server: Grenzen, Vorheizen, Handänderung, Aus, Sperre während Druck: OK")
    c.put("/api/state", json={"printers": [p for p in plist if p["id"] != "heat-test"]})


sim = subprocess.Popen([sys.executable, str(ROOT / "tests/mock_moonraker.py")])
try:
    time.sleep(2.5)
    asyncio.run(klipper())
    if "--server" in sys.argv:
        server(sys.argv[sys.argv.index("--server") + 1])
finally:
    sim.terminate()
