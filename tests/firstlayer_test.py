#!/usr/bin/env python3
"""Meldung nach der ersten Schicht und „Nochmal drucken“ (Warteschlange ohne Server). python3 tests/firstlayer_test.py"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

T = Path(tempfile.mkdtemp())
os.environ["MEDIA_DIR"] = str(T / "media")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/orca_server_beta"))
from app.printqueue import PrintQueue  # noqa: E402

job = NS(id="j1", name="Halter", status="fertig", result={"grams": [3.2]})
slicer = NS(jobs={"j1": job})
dev = NS(summary=lambda: {})
printer = NS(active="cc", devices={"cc": dev}, names={"cc": "Centauri"}, get=lambda pid=None: dev)
(T / "options.json").write_text('{"notify_service": "notify.mobile_app_handy"}')
q = PrintQueue(T, printer, slicer, T / "options.json")


def feed(steps):
    """(Zustand, Schicht) nacheinander einspeisen, liefert die Stellen, an denen gemeldet würde."""
    return [i for i, (code, lay) in enumerate(steps) if q._first_layer("cc", {"state_code": code, "layer": lay, "layers": 100})]


assert feed([(0, 132), (1, 132), (16, 132), (13, 0), (13, 1), (13, 2), (13, 3), (13, 50), (9, 100)]) == [5]
print("1) Einmal je Druck, alte Schichtzahl des letzten Drucks zählt nicht: OK")
assert feed([(13, 40), (13, 41), (9, 100)]) == []
print("2) Start des Add-ons mitten im Druck: keine Meldung: OK")
assert feed([(13, 1), (6, 1), (6, 2), (13, 2), (8, 2)]) == [3]
print("3) Pause in der ersten Schicht: Meldung erst beim Weiterdrucken: OK")
assert feed([(13, None), (13, None)]) == [] and feed([(13, 1), (13, 30)]) == []
print("4) Drucker ohne Schichtangabe oder großer Sprung: keine Meldung: OK")

sent = []


async def notify(title, message, image=""):
    sent.append((title, message, image))


async def snap(_pid):
    return b"\xff\xd8bild\xff\xd9"


async def broken(_pid):
    raise RuntimeError("keine Kamera")


async def main():
    q.notify, q.snap = notify, snap
    (T / "media/orca_mobile").mkdir(parents=True)
    own = T / "media/orca_mobile/urlaub.jpg"
    own.write_bytes(b"x")
    await q._first_layer_done("cc", {"filename": "Halter.gcode"})
    img = sent[-1][2]
    assert img.startswith("/media/local/orca_mobile/erste-schicht-cc-") and (T / "media" / img.removeprefix("/media/local/")).read_bytes()[:2] == b"\xff\xd8"
    assert own.exists() and q.state()["first_layer"]["file"] == "Halter.gcode"
    q.first_layer_seen()
    assert q.state()["first_layer"] is None
    q.snap = broken
    await q._first_layer_done("cc", {"filename": "Halter.gcode"})
    assert sent[-1][2] == "" and len(sent) == 2
    (T / "options.json").write_text("{}")
    q.snap = snap
    await q._first_layer_done("cc", {"filename": "Halter.gcode"})
    assert sent.pop()[2] == ""                             # ohne Handy-App kein Bild ablegen
    q.first_layer_on = lambda: False
    q.first_layer_seen()
    await q._first_layer_done("cc", {"filename": "Halter.gcode"})
    assert len(sent) == 2 and q.state()["first_layer"] is None
    print("5) Bild abgelegt, fremde Dateien bleiben, ohne Kamera Meldung ohne Bild, abschaltbar: OK")

    q.log_start(job, "direkt")
    assert q.state()["again"] is None                      # druckt noch
    await q._finished(True, {"filename": "Halter.gcode"}, "cc")
    assert q.state()["again"] == {"job": "j1", "name": "Halter"} and q.stats()["history"][0]["again"]
    slicer.jobs.clear()
    assert q.state()["again"] is None and not q.stats()["history"][0]["again"]
    print("6) Nochmal drucken nur, solange der Slice noch da ist: OK")

    async def ended(ok=True):
        sent.clear()
        await q._finished(ok, {"filename": "Halter.gcode"}, "cc")
        await asyncio.gather(*q._bg)
        return sent[-1]

    await asyncio.gather(*q._bg)                           # Meldung aus 6) abwarten
    light = []

    async def set_light(on):
        light.append(on)

    dev.light_on, dev.set_light, q.light_wait = lambda: False, set_light, 0
    (T / "options.json").write_text("{}")
    q.notify_to = lambda: "notify.mobile_app_pixel"          # Auswahl in der App geht vor
    title, _, img = await ended()
    assert title == "3D-Druck fertig" and img.startswith("/media/local/orca_mobile/druckende-cc-") and light == [True, False]
    q.snap = broken
    assert (await ended(False))[2] == "" and light == [True, False, True, False]   # Licht auch ohne Bild wieder aus
    q.snap, q.done_photo_on = snap, lambda: False
    assert (await ended())[2] == "" and len(light) == 4
    print("7) Foto bei Druckende: Licht kurz an, abschaltbar, ohne Kamera nur Text: OK")


import time as _t  # noqa: E402
now = _t.time()
for s, age, stays in (({"layer": 20, "layers": 100}, 60, True), ({"layer": 3, "layers": 100}, 900, True),
                      ({"layer": 8, "layers": 100}, 900, False), ({"layer": 10, "layers": 20}, 60, False)):
    q.ps("cc")["first_layer"] = {"at": now - age, "file": "x"}
    q._first_layer_old("cc", s, now)
    assert bool(q.ps("cc").get("first_layer")) is stays, (s, age)
print("Unbeantwortete Frage verschwindet später von selbst: OK")
asyncio.run(main())
print("ALLES OK")
