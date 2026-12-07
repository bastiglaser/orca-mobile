#!/usr/bin/env python3
"""Eingelegte Filamente vom Klipper-Drucker (Issue 22): Auslesen (Snapmaker U1, Happy Hare, AFC, Spoolman),
Temperaturen aller Köpfe und Zuordnung zum Orca-Profil. Läuft ohne Orca, braucht httpx, fastapi, uvicorn, node."""
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app import printers  # noqa: E402

# Happy Hare: Werkzeug 0 → Gate 2, Werkzeug 1 → Gate 0
slots, src = printers.parse_filaments({"mmu": {"gate_material": ["PETG", "", "PLA"], "gate_color": ["ff0000", "", "Blue"],
                                               "gate_spool_id": [3, -1, -1], "ttg_map": [2, 0]}})
print("Happy Hare:", src, slots)
assert src == "Happy Hare" and [s["type"] for s in slots] == ["PLA", "PETG"] and slots[1]["spool_id"] == 3
assert slots[0]["color"] is None and slots[1]["color"] == "#ff0000"

# AFC: Bahnen mit Zuordnung T0/T1
slots, src = printers.parse_filaments({"AFC_stepper lane1": {"map": "T1", "material": "ASA", "color": "#112233", "spool_id": "5"},
                                       "AFC_stepper lane2": {"map": "T0", "material": "PLA", "color": "#ffffff", "weight": 800}})
print("AFC:", src, slots)
assert src == "AFC" and {s["index"]: s["type"] for s in slots} == {1: "ASA", 0: "PLA"}

assert printers.spool_ids_from_macros({"gcode_macro T0": {"spool_id": "12"}, "gcode_macro T2": {"spool_id": 0}}) == {0: 12}
assert printers._hex(2150852300) == "#3366cc" and printers._hex("3366CC80") == "#3366cc" and printers._hex("rot") is None

# Simulierter Snapmaker U1 mit Spoolman-Spule in Kopf 2
PORT = 7135
sim = subprocess.Popen([sys.executable, str(ROOT / "tests/mock_moonraker.py")], env={**os.environ, "MOCK_U1": "1", "MOCK_PORT": str(PORT)})
try:
    time.sleep(2.5)

    async def run():
        m = printers.Moonraker({"host": f"127.0.0.1:{PORT}"})
        try:
            await m.poll()
            s = m.summary()
            f = await m.filaments()
        finally:
            m.close()
        return s, f
    s, f = asyncio.run(run())
finally:
    sim.terminate()
print("Köpfe:", s["nozzles"])
print("Filamente:", json.dumps(f, ensure_ascii=False))
assert len(s["nozzles"]) == 4 and s["nozzles"][0]["target"] == 215
assert f["source"] == "Snapmaker + Spoolman" and [x["index"] for x in f["slots"]] == [0, 1, 3]
assert f["slots"][1]["vendor"] == "Polymaker" and f["slots"][1]["remaining_g"] == 612 and f["slots"][1]["color"] == "#d02020"

# Zuordnung zum Orca-Profil (dieselbe Funktion wie in der Oberfläche)
names = ["Generic PLA @Snapmaker U1", "Generic PLA Silk @Snapmaker U1", "Generic PLA-CF @Snapmaker U1", "Generic PETG @Snapmaker U1",
         "Polymaker PETG @System", "Snapmaker PLA Silk @Snapmaker U1"]
js = f"""import('{(ROOT / 'addon/orca_server_beta/app/static/filmatch.js').as_uri()}').then(({{matchPreset}}) =>
  console.log(JSON.stringify({json.dumps(f['slots'] + [{'type': 'PLA', 'sub': 'CF'}, {'type': 'PA'}])}.map(s => matchPreset(s, {json.dumps(names)})))))"""
got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
print("Profile:", got)
assert got == ["Generic PLA @Snapmaker U1", "Polymaker PETG @System", "Snapmaker PLA Silk @Snapmaker U1", "Generic PLA-CF @Snapmaker U1", None], got
print("OK – Filamente vom Drucker")
