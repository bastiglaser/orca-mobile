#!/usr/bin/env python3
"""Spulen: Restmenge, ein Fach je Spule, Abzug nach dem Druck (auch anteilig). python3 tests/spools_test.py"""
import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/orca_server_beta"))
from app.printqueue import PrintQueue  # noqa: E402
from app.spools import Spools  # noqa: E402

T = Path(tempfile.mkdtemp())
sp = Spools(T)
a = sp.put({"name": "PLA schwarz", "type": "pla", "left": 500, "in": {"printer": "cc", "slot": 0}})
b = sp.put({"name": "PLA weiß", "left": "80", "color": "kaputt", "in": {"printer": "cc", "slot": 0}})
assert a["in"] is None and b["in"] == {"printer": "cc", "slot": 0} and a["type"] == "PLA" and b["color"] == "#808080"
sp.put({"in": {"printer": "cc", "slot": 0}}, a["id"])
sp.put({"in": {"printer": "cc", "slot": 1}}, b["id"])
print("1) Je Fach nur eine Spule: OK")
for bad in ({}, {"name": " "}):
    try:
        sp.put(bad)
        raise SystemExit("leere Spule angenommen")
    except ValueError:
        pass
assert sp.put({"left": "nan"}, a["id"])["left"] == 500 and sp.put({"left": -5}, b["id"])["left"] == 0
sp.put({"left": 80}, b["id"])
print("2) Unsinnige Eingaben: OK")

job = NS(id="j1", name="Teil", status="fertig", result={"grams": [100, 30]})
dev = NS(summary=lambda: {})
hub = NS(active="cc", devices={"cc": dev}, names={}, get=lambda pid=None: dev)
q = PrintQueue(T, hub, NS(jobs={"j1": job}), T / "o.json")
q.spools = sp


async def quiet(*_a, **_k):
    pass
q.notify = quiet


async def main():
    q.log_start(job, "direkt", "cc")
    sp.put({"in": None}, a["id"])          # nach dem Start gewechselt: Abzug bleibt bei der alten Spule
    await q._finished(True, {}, "cc")
    assert (sp.get(a["id"])["left"], sp.get(b["id"])["left"]) == (400, 50)
    print("3) Fertiger Druck: voller Abzug, auch nach Spulenwechsel: OK")
    sp.put({"in": {"printer": "cc", "slot": 0}}, a["id"])
    q.log_start(job, "direkt", "cc")
    q._done["cc"] = q.part_done({"layer": 5, "layers": 20})
    await q._finished(False, {"layer": 0, "layers": 20}, "cc")
    assert (sp.get(a["id"])["left"], sp.get(b["id"])["left"]) == (375, 42.5) and q.history[-1]["part"] == .25
    print("4) Abgebrochen nach 5 von 20 Schichten: ein Viertel: OK")
    q.log_start(job, "direkt", "cc")
    await q._finished(False, {}, "cc")
    assert sp.get(a["id"])["left"] == 375
    print("5) Vor der ersten Schicht gestoppt: kein Abzug: OK")
    q.log_start(job, "direkt", "cc"); await q._finished(True, {}, "cc")
    q.log_start(job, "direkt", "cc"); await q._finished(True, {}, "cc")
    assert sp.get(b["id"])["left"] == 0
    print("6) Nie unter 0: OK")
asyncio.run(main())
assert Spools(T).get(a["id"])["left"] == 175

import time  # noqa: E402
x = sp.put({"name": "Neu", "in": {"printer": "p2", "slot": 0}})
assert x["since"] == time.strftime("%Y-%m-%d")
sp.put({"since": "2026-12-01"}, x["id"])
sp.put({"left": 700, "since": "quatsch"}, x["id"])
assert x["since"] == "2026-12-01"
y = sp.put({"name": "Andere", "in": {"printer": "p2", "slot": 0}, "since": "2026-12-20"})
assert x["in"] is None and x["since"] is None and y["since"] == "2026-12-20"
print("7) Eingelegt seit: OK")


async def display():
    """Am Drucker gestartet: Verbrauch aus der Datei, richtige Spule, Anteil bei Abbruch; Orca-Aufträge nie doppelt."""
    seen = []

    async def grams(fn):
        seen.append(fn)
        return [40.0] if "Fremd" in fn else None
    dev.file_grams = grams
    real = q._from_display
    q._from_display = lambda *z: real(*z, waits=(0,))

    async def end(ok, fn):
        await q._finished(ok, {"filename": fn}, "cc")
        await asyncio.gather(*q._bg)
    n = len(q.history)
    sp.put({"left": 500, "in": {"printer": "cc", "slot": 0}}, a["id"])
    q._on["cc"] = {"at": 5e9, "spools": sp.ids("cc")}
    sp.put({"in": None}, a["id"])            # während des Drucks gewechselt: zählt trotzdem auf die alte
    await end(True, "/local/Fremd.gcode")
    assert sp.get(a["id"])["left"] == 460 and len(q.history) == n + 1 and q.history[-1]["name"] == "Fremd"
    assert q.again("cc") is None and q.again("cc", True)["job"] == "j1"
    q._done["cc"] = .5
    await end(False, "Fremd.gcode")
    assert sp.get(a["id"])["left"] == 440
    await end(True, "Unlesbar.gcode")
    assert len(q.history) == n + 2 and len(seen) == 3
    q.log_start(job, "direkt", "cc", "Teil.gcode")
    await end(True, "/local/Teil.gcode")
    assert len(seen) == 3 and q.history[-1]["result"] == "fertig" or any(h["file"] == "Teil.gcode" and h["result"] == "fertig" for h in q.history if h.get("file"))
    # Ende des Orca-Drucks verpasst, danach Start am Display: nur der Display-Druck zählt
    q.log_start(job, "direkt", "cc", "Teil.gcode")
    q._on["cc"] = {"at": 6e9, "spools": {"0": a["id"]}}
    await end(True, "Fremd.gcode")
    assert sp.get(a["id"])["left"] == 400 and [h for h in q.history if h.get("file") == "Teil.gcode"][-1]["result"] == "Ende nicht gesehen"
    del dev.file_grams
    q.log_start(job, "direkt", "cc", "Teil.gcode")
    await end(True, "anderer Name")          # andere Drucker: wie bisher ohne Namensvergleich
    assert not [h for h in q.history if h["result"] == "druckt"]
    print("8) Start am Display: OK")
asyncio.run(display())
(T / "spools.json").write_text("kaputt")
assert Spools(T).items == []
print("9) Gespeichert, kaputte Datei bricht den Start nicht: OK\nALLES OK")
