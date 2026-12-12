#!/usr/bin/env python3
"""Test der Elegoo-Anbindung (SDCP) gegen tests/mock_printer.py (muss laufen, Port 3030).

1) Upload und sofortiger Start: der Mock lässt die Datei wie der echte CC erst nach ~1,5 s zu.
   Früher kam beim ersten Senden „Datei nicht gefunden“.
2) Hängende Verbindung (Mock antwortet nicht mehr): Watchdog/Neuversuch bauen neu auf, das Licht geht wieder.
4) Firmware 1.4.x: Licht wird nur mit 1/0 geschaltet, true/false quittiert der Drucker ohne zu schalten.
5) Kamera-Befehl meldet „alle Plätze belegt“ → klare Fehlermeldung statt stiller Ersatz-Adresse.
6) Canvas (Befehl 324): Fächer mit Typ, Hersteller, Farbe; leeres Fach fällt weg; ohne Canvas klare Meldung.
7) Druck am Display gestartet: Vorschaubild kommt über TaskId → Auftragsdetails (321) → Thumbnail-URL.
8) Kopf bewegen (401) und Referenzfahrt (402): Position ändert sich; anderes Datenformat wird nach Ablehnung
   probiert; quittiert ohne Bewegung → klare Meldung.
"""
import asyncio
import sys
import tempfile
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon" / "orca_server_beta"))
from app import sdcp  # noqa: E402


async def main():
    p = sdcp.Printer()
    p.set_ip("127.0.0.1")
    assert await p.wait_connected(10), "keine Verbindung zum Mock"
    f = Path(tempfile.mkdtemp()) / "t.gcode"
    f.write_bytes(b"G28\n" * 50000)
    name = f"race_{int(time.time())}.gcode"
    await p.upload(f, name)
    await p.start_print(name, False, False)          # darf nicht mehr „Datei nicht gefunden“ melden
    print("1) Start direkt nach Upload: OK")

    # 2) Verbindung hängt (Drucker antwortet auf der alten Verbindung nicht mehr) → Befehl baut neu auf
    old = p._ws
    httpx.get("http://127.0.0.1:3030/mock/freeze?on=1")
    t0 = time.time()
    r = await p.command(sdcp.CMD_CONTROL, {"LightStatus": {"SecondLight": True}}, timeout=3)
    assert (r or {}).get("Ack") == 0 and p._ws is not old, r
    print(f"2) Licht trotz hängender Verbindung: OK ({time.time() - t0:.1f} s, neu verbunden)")

    # 3) Verbindung hängt, ohne dass jemand etwas schickt → Watchdog verbindet nach ≤ 40 s selbst neu
    old = p._ws
    httpx.get("http://127.0.0.1:3030/mock/freeze?on=1")
    t0 = time.time()
    while p._ws is old or not p.connected:
        assert time.time() - t0 < 60, "Watchdog hat nicht neu verbunden"
        await asyncio.sleep(1)
    print(f"3) Watchdog erkennt tote Verbindung und verbindet neu: OK ({time.time() - t0:.0f} s)")

    # 4) Licht wie bei Firmware 1.4.49: nur 1/0 schaltet, und der Zustand wird geprüft
    httpx.get("http://127.0.0.1:3030/mock/mode?light=int")
    for on in (False, True, False):
        await p.set_light(on)
        assert p.light_on() is on, p.status.get("LightStatus")
    print("4) Licht schaltet und wird geprüft (Firmware 1.4.x): OK")

    # 5) Kamera-Plätze belegt
    httpx.get("http://127.0.0.1:3030/mock/mode?video=full")
    try:
        await p.video_url()
        raise AssertionError("kein Fehler bei belegter Kamera")
    except RuntimeError as ex:
        assert "belegt" in str(ex), ex
        print(f"5) Kamera belegt → Meldung „{ex}“: OK")
    httpx.get("http://127.0.0.1:3030/mock/mode?video=ok")
    p.set_ip(None)

    # 6) Canvas-Fächer über die Elegoo-Klasse (wie /api/printer/filaments)
    from app.printers import Elegoo  # noqa: E402
    e = Elegoo({"host": "127.0.0.1"})
    assert await e.wait_connected(10)
    r = await e.filaments()
    got = [(x["index"], x["vendor"], x["type"], x["sub"], x["color"]) for x in r["slots"]]
    assert r["source"] == "Canvas" and got == [(0, "ELEGOO", "PLA", "Basic", "#2850df"), (1, "ELEGOO", "PLA", "Matte", "#ffffff"),
                                               (3, "Generic", "PETG", "", "#202020")], got
    det = await e.details()
    can = next(s for s in det["sections"] if s["title"] == "Canvas")
    assert ["Aktives Fach", 2] in can["rows"], can
    httpx.get("http://127.0.0.1:3030/mock/mode?canvas=off")
    try:
        await e.filaments()
        raise AssertionError("kein Fehler ohne Canvas")
    except RuntimeError as ex:
        assert "Canvas" in str(ex), ex
    httpx.get("http://127.0.0.1:3030/mock/mode?canvas=on")
    print(f"6) Canvas: {got} → OK")

    # 7) Am Display gestartet → Bild vom Drucker; ohne Bild-URL → None (kein Fehler)
    tid = httpx.get("http://127.0.0.1:3030/mock/start?file=Display.gcode").json()["task"]
    await e.command(sdcp.CMD_STATUS, wait=False)
    for _ in range(30):
        if (e.status.get("PrintInfo") or {}).get("TaskId") == tid:
            break
        await asyncio.sleep(0.2)
    t = await e.current_thumb()
    assert t and t[0] == tid and t[1][:2] == b"\xff\xd8" and t[2] == "image/jpeg", t and t[0]
    tid2 = httpx.get("http://127.0.0.1:3030/mock/start?file=Ohne.gcode&thumb=0").json()["task"]
    await e.command(sdcp.CMD_STATUS, wait=False)
    for _ in range(30):
        if (e.status.get("PrintInfo") or {}).get("TaskId") == tid2:
            break
        await asyncio.sleep(0.2)
    assert await e.current_thumb() is None
    print(f"7) Vorschaubild bei Start am Display ({tid}): OK")

    # 8) Bewegen/Referenzfahrt (Druck aus dem Schritt davor erst stoppen)
    await e.command(sdcp.CMD_STOP)
    await e.command(sdcp.CMD_STATUS, wait=False)
    await asyncio.sleep(0.5)
    x0 = e.xyz()
    await e.move("X", 10.0)
    assert e.xyz()[0] == round(x0[0] + 10, 3), (x0, e.xyz())
    await e.move("Z", -0.1)
    httpx.get("http://127.0.0.1:3030/mock/mode?move=distance")
    await e.move("Y", 1.0)                           # erstes Format abgelehnt → zweites gilt
    assert e.xyz()[1] == round(x0[1] + 1, 3), e.xyz()
    httpx.get("http://127.0.0.1:3030/mock/mode?move=ignore")
    try:
        await e.move("X", 1.0)
        raise AssertionError("keine Meldung, obwohl sich nichts bewegt hat")
    except RuntimeError as ex:
        assert "keine neue Position" in str(ex), ex
    httpx.get("http://127.0.0.1:3030/mock/mode?move=step")
    await e.home("XY")
    assert e.xyz()[:2] == [0.0, 0.0] and e.xyz()[2] != 0, e.xyz()
    print(f"8) Bewegen und Referenzfahrt X/Y: OK ({e.xyz()})")
    e.close()


asyncio.run(main())
