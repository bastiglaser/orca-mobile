#!/usr/bin/env python3
"""Trocknen/Vorheizen: Ausschalten klappt auch nach Neustart, bei Verbindungsabbruch und Fehlern. Kaltes Bett heizt nie von selbst wieder.
python3 tests/heatoff_test.py (ohne Drucker und Docker)"""
import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/orca_server_beta"))
from app import main as m  # noqa: E402

m.OFF_RETRY_S, m.OFF_WARN_S = .05, .2
MSG = "CC: PLA ist fertig getrocknet (5 h bei 50 °C Bett). Bett ist aus."


class Dev:
    def __init__(self, **s):
        self.s, self.sent, self.fail = {"connected": True, "state_code": 0, "current_status": [0], "bed_target": 50} | s, [], 0

    def summary(self):
        return self.s

    async def set_temps(self, t):
        if self.fail:
            self.fail -= 1
            raise RuntimeError("kurz weg")
        self.sent.append(t)
        self.s["bed_target"] = t.get("bed")


async def main():
    said = []

    async def notify(title, text, *_):
        said.append((title, text))
    m.queue.notify = notify

    async def run(dev, sec=.05, **k):
        said.clear()
        await asyncio.wait_for(m._preheat_timer("cc", dev, sec, MSG, 50, **k), 10)
    off = {"nozzle": 0, "bed": 0, "chamber": 0}

    d = Dev(); await run(d)
    assert d.sent == [off] and said == [("Filament trocken", MSG)], (d.sent, said)
    print("1) Zeit um: Heizung aus, eine Meldung: OK")
    d = Dev(); d.fail = 2; await run(d)
    assert d.sent == [off] and len(said) == 1
    print("2) Befehl schlägt fehl: neuer Versuch: OK")
    d = Dev(connected=False)
    asyncio.get_running_loop().call_later(.6, lambda: d.s.update(connected=True))
    await run(d)
    assert [x[0] for x in said] == ["Bitte Heizung prüfen", "Filament trocken"] and d.sent == [off], said
    print("3) Drucker nicht erreichbar: warnt einmal, schaltet später aus: OK")
    d = Dev(state_code=13); await run(d)
    assert not d.sent and "bleibt an" in said[0][1] and "Bett ist aus" not in said[0][1]
    print("4) Druck läuft: Heizung bleibt, Meldung stimmt: OK")
    d = Dev(); await run(d, 1.5, restored=True)
    assert d.sent == [{"bed": 50}, off], d.sent
    print("5) Nach Neustart: Bett-Ziel sofort erneuert, dann aus: OK")
    d = Dev(bed_target=0); await run(d, 1.5, restored=True)
    assert not d.sent and said[0][0] == "Trocknen unterbrochen"
    print("6) Bett nach Neustart kalt: heizt nicht von selbst: OK")
    # Gespeicherte, inzwischen abgelaufene Zeit: gleich ausschalten
    d = Dev(); m.printer.devices["cc"] = d
    old = m.printer.get; m.printer.get = lambda pid=None: d
    m.PREHEAT_FILE.write_text(m.json.dumps({"cc": {"name": "Trocknen", "kind": "dry", "until": time.time() - 99, "bed": 50, "msg": MSG}, "x": 3}))
    real = asyncio.sleep
    said.clear(); m._restore_preheat()
    m._preheat["cc"]["task"].cancel(); await real(.01)
    assert (await m._heat_off("cc", None, True)) and d.sent == [off]
    m.printer.get = old
    print("7) Zeit während des Neustarts abgelaufen: OK\nALLES OK")
asyncio.run(main())
