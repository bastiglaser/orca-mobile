#!/usr/bin/env python3
"""Kopf bewegen (Tasten beim Kamerabild): Prüfung der Schritte, Klipper/Moonraker gegen tests/mock_moonraker.py.
Optional mit --server URL zusätzlich die Server-Endpunkte (Sperre während Druck, Z-Schutz, nur eine Bewegung
gleichzeitig) – dafür muss der Server den Mock unter 127.0.0.1 erreichen (lokal, nicht im Docker-CI)."""
import asyncio
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app import printers  # noqa: E402

# 1) Nur feste Schritte, nur X/Y/Z
assert printers.check_move("x", -10) == ("X", -10.0)
for bad in (("A", 1), ("X", 5), ("Z", 100), ("Y", "viel")):
    try:
        printers.check_move(*bad)
        raise AssertionError(f"angenommen: {bad}")
    except ValueError:
        pass
assert printers.gcode_move("Z", -0.1) == "G91\nG1 Z-0.1 F300\nG90"
assert printers.parse_coord("1,2.5,3") == [1.0, 2.5, 3.0] and printers.parse_coord("") is None
print("1) Schritte/G-Code: OK")


async def klipper():
    m = printers.Moonraker({"host": "127.0.0.1"})
    try:
        await m.poll()
        z0 = printers.parse_coord(m.summary()["coord"])
        await m.move("X", 10.0)
        await m.move("Z", -0.1)
        await m.poll()
        z1 = printers.parse_coord(m.summary()["coord"])
        assert z1[0] == round(z0[0] + 10, 3) and z1[2] == round(z0[2] - 0.1, 3), (z0, z1)
        httpx.post("http://127.0.0.1:7125/mock/unhome")
        try:
            await m.move("X", 1.0)
            raise AssertionError("Bewegen ohne Referenz angenommen")
        except RuntimeError as ex:
            assert "referenziert" in str(ex), ex
        await m.home("XY")
        await m.move("X", 1.0)
        await m.poll()
        assert m.summary()["coord"] is None  # Z nicht referenziert → keine Position anzeigen
        print("2) Klipper: Bewegen, Meldung ohne Referenz, Referenzfahrt X/Y: OK")
    finally:
        m.close()


def server(url: str):
    c = httpx.Client(base_url=url, timeout=60)
    st = c.get("/api/state").json()
    plist = [p for p in st["printers"] if p.get("id") != "move-test"]
    plist.append({"id": "move-test", "name": "Move Test", "type": "moonraker", "host": "127.0.0.1", "vendor": "Voron",
                  "machine": "Voron 2.4 350 0.4 nozzle"})
    c.put("/api/state", json={"printers": plist, "active_printer": "move-test"}).raise_for_status()
    for _ in range(20):
        if c.get("/api/printer/status").json().get("connected"):
            break
        time.sleep(0.5)
    c.post("/api/printer/home", json={"axes": "XYZ"}).raise_for_status()  # nach Schritt 2 ist Z nicht referenziert
    time.sleep(3.5)
    s = c.get("/api/printer/status").json()
    assert s["caps"].get("move") and s["coord"], s
    r = c.post("/api/printer/move", json={"axis": "X", "dist": 5})
    assert r.status_code == 400 and "0,1 / 1 / 10" in r.text, r.text
    r = c.post("/api/printer/move", json={"axis": "Y", "dist": 1})
    assert r.status_code == 200, r.text
    # Z-Schutz: Z ist 0 nach der Referenzfahrt → Z runter wird abgelehnt
    r = c.post("/api/printer/move", json={"axis": "Z", "dist": -1})
    assert r.status_code == 400 and "zu nah am Bett" in r.text, r.text
    # Während eines Drucks gesperrt
    httpx.post("http://127.0.0.1:7125/server/files/upload", files={"file": ("x.gcode", b"G28\n")}, data={"root": "gcodes"})
    httpx.post("http://127.0.0.1:7125/printer/print/start", params={"filename": "x.gcode"}).raise_for_status()
    time.sleep(3.5)
    r = c.post("/api/printer/move", json={"axis": "X", "dist": 1})
    assert r.status_code == 409 and "kein Druck" in r.text, r.text
    print("3) Server: nur feste Schritte, Z-Schutz, Sperre während Druck: OK")
    c.put("/api/state", json={"printers": [p for p in plist if p["id"] != "move-test"]})


sim = subprocess.Popen([sys.executable, str(ROOT / "tests/mock_moonraker.py")])
try:
    time.sleep(2.5)
    asyncio.run(klipper())
    if "--server" in sys.argv:
        server(sys.argv[sys.argv.index("--server") + 1])
finally:
    sim.terminate()
