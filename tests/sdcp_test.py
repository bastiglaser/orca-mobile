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
9) Nach Stopp hängt der Drucker (Basti 12.12.): „Bereit“, aber Maschine meldet noch „Druckt“ → Hinweis + Stopp
   bleibt möglich; „Wird gestoppt“ über 90 s → Hinweis; normal „Bereit“ → kein Hinweis.
11) Pausengrund: wird beim Pausieren geholt, bleibt nach dem Weiterdrucken stehen, zählt mit, neuer Auftrag löscht ihn.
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
    httpx.get("http://127.0.0.1:3030/mock/mode?move=reject")
    try:
        await e.move("Z", 10.0)
        raise AssertionError("Ablehnung nicht gemeldet")
    except RuntimeError as ex:
        assert "Step: Code 2; Distance: Code 2" in str(ex) and "Z+10" in str(ex) and "Position X" in str(ex), ex
    httpx.get("http://127.0.0.1:3030/mock/mode?move=reject3")
    try:
        await e.move("X", 1.0)
        raise AssertionError("Ablehnung nicht gemeldet")
    except RuntimeError as ex:
        assert "Step: Code 3" in str(ex) and "🏠 Z" in str(ex), ex
    httpx.get("http://127.0.0.1:3030/mock/mode?move=step")
    await e.home("XY")
    assert e.xyz()[:2] == [0.0, 0.0] and e.xyz()[2] != 0, e.xyz()
    await e.home("Z")
    assert e.xyz() == [0.0, 0.0, 0.0], e.xyz()
    print(f"8) Bewegen und Referenzfahrt X/Y/Z: OK ({e.xyz()})")

    # 9) Temperaturen
    await e.set_temps({"nozzle": 0, "bed": 100, "chamber": 45})   # Raum wird beim CC (keine Heizung) ignoriert
    assert e.status["TempTargetHotbed"] == 100 and e.status["TempTargetNozzle"] == 0, e.status
    httpx.get("http://127.0.0.1:3030/mock/mode?temps=ignore")
    try:
        await e.set_temps({"bed": 90})
        raise AssertionError("keine Meldung, obwohl der Drucker nichts übernommen hat")
    except RuntimeError as ex:
        assert "alten Zielwert" in str(ex), ex
    httpx.get("http://127.0.0.1:3030/mock/mode?temps=ok")
    print("9) Temperaturen setzen und prüfen: OK")
    e.close()
    stuck_test()
    await paused_upload_test()
    await auto_resume_test()
    await pause_reason_test()


async def auto_resume_test():
    mock = "http://127.0.0.1:3030/mock"
    q = sdcp.Printer()
    q.set_ip("127.0.0.1")
    assert await q.wait_connected(10)

    async def state(code, layer=None):
        httpx.get(f"{mock}/status?code={code}&reason=0" + (f"&layer={layer}" if layer is not None else ""))
        await q.command(sdcp.CMD_STATUS, {})
        await asyncio.sleep(0.2)
        return q.summary()

    httpx.get(f"{mock}/start?file=Auto.gcode")
    await state(18, 0)
    q._started_at = time.time()
    s = await state(6, 0)               # Pause in Schicht 0 direkt nach „Druck startet“, ohne Grund → einmal Weiter
    await asyncio.sleep(8)
    s = await state(13)
    assert s["state"] == "Druckt" and s["pause"]["auto_resumed"], s["pause"]
    await state(6, 0)                    # zweite Pause desselben Auftrags: nicht noch einmal
    await asyncio.sleep(8)
    assert (await state(6, 0))["state"] == "Pausiert"
    httpx.get(f"{mock}/start?file=Hand.gcode")   # Pause mitten im Druck (Schicht 5): nie automatisch
    await state(13, 5)
    await state(6, 5)
    await asyncio.sleep(8)
    assert (await state(6, 5))["state"] == "Pausiert"
    for prev, foreign in ((1, False), (18, True)):   # nach Referenzfahrt (echter PAUSE-Befehl) bzw. fremder Pause-Befehl: nie
        httpx.get(f"{mock}/start?file=Fremd{prev}.gcode")
        await state(prev, 0)
        q._started_at, q._pause_cmd_at = time.time(), 0.0
        if foreign:
            q._handle('{"Data": {"Cmd": 129, "Data": {"Ack": 0}, "RequestID": "fremd"}}')
            assert q._pause_cmd_at > 0
        await state(6, 0)
        await asyncio.sleep(8)
        s = await state(6, 0)
        assert s["state"] == "Pausiert" and not s["pause"]["auto_resumed"], (prev, s["pause"])
    httpx.get(f"{mock}/status?code=0&layer=5")
    q.set_ip(None)
    print("13) Pause direkt nach Start: einmal automatisch Weiter, nie bei echtem oder fremdem PAUSE-Befehl: OK")


async def pause_reason_test():
    mock = "http://127.0.0.1:3030/mock"
    q = sdcp.Printer()
    q.set_ip("127.0.0.1")
    assert await q.wait_connected(10)

    async def state(code, reason=None):
        httpx.get(f"{mock}/status?code={code}" + (f"&reason={reason}" if reason is not None else ""))
        await q.command(sdcp.CMD_STATUS, {})
        await asyncio.sleep(0.2)
        return q.summary()

    httpx.get(f"{mock}/start?file=Pause.gcode")
    assert (await state(13))["pause"] is None
    await state(5)
    s = await state(6, 6)                              # 5 → 6 ist dieselbe Pause
    await asyncio.sleep(3.5)
    s = q.summary()
    assert s["pause"]["count"] == 1 and s["pause"]["layer"] == 5, s["pause"]
    assert "verklemmt" in s["pause"]["reason"], s["pause"]
    assert (await state(12))["state"] == "Wird fortgesetzt"
    for code in (18, 19, 20, 21):
        assert (await state(code))["state"] != "Nivelliert", code
    s = await state(13)
    assert s["state"] == "Druckt" and "verklemmt" in s["pause"]["reason"], s   # bleibt nach dem Weiterdrucken stehen
    await state(6, 0)
    await asyncio.sleep(8)
    s = await state(13)
    assert s["pause"]["count"] == 2 and s["pause"]["reason"] == "", s["pause"]  # kein Grund → leer, kein alter Grund
    httpx.get(f"{mock}/start?file=Neu.gcode")
    assert (await state(13))["pause"] is None
    httpx.get(f"{mock}/status?code=0")
    q.set_ip(None)
    print("11) Pausengrund merken, zählen, bei neuem Auftrag löschen: OK")


async def paused_upload_test():
    q = sdcp.Printer()
    q.connected, q._last_rx = True, time.time()
    q.status = {"CurrentStatus": [0], "PrintInfo": {"Status": 6, "TaskId": "t1"}}

    async def reason(task_id=None):
        return "Filament leer"
    q.task_reason = reason
    f = Path(tempfile.mkdtemp()) / "t.gcode"
    f.write_bytes(b"G28\n")
    try:
        await q.upload(f, "t.gcode")
    except RuntimeError as ex:
        assert "pausiert" in str(ex) and "Filament leer" in str(ex) and "500" not in str(ex), ex
    else:
        raise AssertionError("Upload bei Pausiert hätte abbrechen müssen")
    print("10) Upload bei Pausiert: klare Meldung statt 500: OK")


async def grams_test():
    """12) Verbrauch aus der Datei am Drucker (Start am Display): nur im Ruhezustand, auch mit Leerzeichen im Namen."""
    p = sdcp.Printer()
    p.set_ip("127.0.0.1")
    assert await p.wait_connected(10)
    httpx.get("http://127.0.0.1:3030/mock/status?code=0")
    f = Path(tempfile.mkdtemp()) / "t.gcode"
    end = b"; filament used [mm] = 1.0, 2.0\n; filament used [g] = 12.50, 3.25\n; total filament used [g] = 15.75\n" + b"; x = 1\n" * 3000
    for name, body, want in (("Mein Teil (2).gcode", b"G1 X1\n" * 200000 + end, [12.5, 3.25]), ("kurz.gcode", end[:140], [12.5, 3.25]), ("ohne.gcode", b"G28\n", None)):
        f.write_bytes(body)
        await p.upload(f, name)
        assert await p.file_grams(f"/local/{name}") == want, name
    assert await p.file_grams("/usb/x.gcode") is None
    httpx.get("http://127.0.0.1:3030/mock/status?code=13")
    try:
        await p.file_grams("kurz.gcode")
        raise AssertionError("Datei während des Drucks erhalten")
    except httpx.HTTPStatusError:
        pass
    httpx.get("http://127.0.0.1:3030/mock/status?code=0")
    p.set_ip(None)
    print("12) Verbrauch aus der Datei am Drucker: OK")


def stuck_test():
    q = sdcp.Printer()
    old = {"CurrentLayer": 125, "TotalLayer": 253, "Filename": "x.gcode"}
    q.status = {"CurrentStatus": [0], "PrintInfo": {"Status": 0, **old}}
    s = q.summary()
    assert not s["hint"] and not s["machine_busy"], s
    q.status = {"CurrentStatus": [1], "PrintInfo": {"Status": 0, **old}}
    assert not q.summary()["hint"]                    # kurz nach dem Stopp: noch kein Hinweis
    q._stuck_since -= 30
    s = q.summary()
    assert "Display" in s["hint"] and s["machine_busy"], s
    q.status = {"CurrentStatus": [1], "PrintInfo": {"Status": 7, **old}}
    assert not q.summary()["hint"]
    q._stopping_since -= 100
    assert "Stoppt seit" in q.summary()["hint"]
    print("9) Hängender Stopp: Hinweis + Stopp-Knopf bleibt: OK")


asyncio.run(main())
asyncio.run(grams_test())
