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
(T / "spools.json").write_text("kaputt")
assert Spools(T).items == []
print("7) Gespeichert, kaputte Datei bricht den Start nicht: OK\nALLES OK")
