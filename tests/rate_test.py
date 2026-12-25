#!/usr/bin/env python3
"""„Wie ist der Druck geworden?“: Bewertung am Verlauf, Werte des Drucks, je Material die letzte. python3 tests/rate_test.py"""
import asyncio
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
T = Path(tempfile.mkdtemp())
os.environ["MEDIA_DIR"] = str(T / "media")
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app.printqueue import PROBLEMS, PrintQueue, flow_peak  # noqa: E402


def job(jid, kind="PETG", temp="240", two=False, grams=(3.2,), **proc):
    f = T / "jobs" / jid
    f.mkdir(parents=True)
    fil = {"filament_type": [kind], "nozzle_temperature": [temp], "nozzle_temperature_range_low": ["220"], "nozzle_temperature_range_high": ["260"],
           "textured_plate_temp": ["70"], "filament_max_volumetric_speed": ["10"]}
    fils = [{**fil, "filament_type": ["PLA"]}, fil] if two else [fil]
    (f / "settings.json.gz").write_bytes(gzip.compress(json.dumps({"sel": {"bed_type": "Textured PEI Plate", "filaments": [{"name": "X"}, {"name": kind}] if two else [{"name": kind}]}, "values": {
        "filaments": fils, "process": {"brim_type": "no_brim", "outer_wall_speed": "100", **proc}}}).encode()))
    return NS(id=jid, name="Teil " + jid, status="fertig", result={"grams": list(grams)})


assert flow_peak({"layer_height": "0.12", "outer_wall_speed": "60", "outer_wall_line_width": "0.42", "inner_wall_speed": "100", "inner_wall_line_width": "0.45", "internal_solid_infill_speed": "120",
                  "internal_solid_infill_line_width": "105%", "top_surface_speed": "60", "sparse_infill_density": "15%", "sparse_infill_speed": "120", "sparse_infill_line_width": "0.45"}, 0.4) == 6.1
assert flow_peak({"outer_wall_speed": "nil", "layer_height": "0.2"}, 0.4) is None and flow_peak({}, 0.4) is None

jobs = {j.id: j for j in (job("a"), job("b", temp="235"), job("c", two=True, grams=(1, 9)), job("d", "PLA", "210"))}
slicer = NS(jobs=jobs, jobs_dir=T / "jobs")
dev = NS(summary=lambda: {})
printer = NS(active="cc", devices={"cc": dev, "x": dev}, names={}, get=lambda pid=None: dev)
new = lambda: PrintQueue(T, printer, slicer, T / "options.json")  # noqa: E731
q = new()


def printed(jid, ok=True, pid="cc"):
    q.log_start(jobs[jid], "test", pid)
    assert q.state(pid)["rate"] is None, "während des Drucks wird nicht gefragt"
    asyncio.run(q._finished(ok, {"filename": ""}, pid))
    return q.state(pid)["rate"]


r = printed("a")
assert r["name"] == "Teil a" and r["result"] == "fertig" and r["rating"] is None
q.rate(None, r["id"], False)
assert q.rated() == [], "ohne Problem kein Vorschlag"
q.rate(None, r["id"], False, "faeden")
x = q.rated()
assert q.state()["again"]["bad"]["problem"] == "faeden", "„Nochmal drucken“ kennt den Fehldruck"
assert len(x) == 1 and x[0]["filament"] == "PETG" and x[0]["problem"] == "faeden" and x[0]["used"]["nozzle_temperature"] == "240" and x[0]["used"]["bed"] == "70", x
q = new()
assert q.rated() == x and q.state()["rate"]["rating"]["problem"] == "faeden", "übersteht einen Neustart"
print("1) Bewertung mit den Werten des Drucks gemerkt, auch nach Neustart: OK")

q.cleared()
assert q.state()["rate"] is None and q.rated() == x
assert printed("d")["name"] == "Teil d" and q.rated() == x, "unbewerteter Druck ändert nichts"
b = printed("b")
q.rate(None, b["id"], True)
y = q.rated()[0]
assert y["problem"] == "faeden" and y["used"]["nozzle_temperature"] == "240" and y["good"]["nozzle_temperature"] == "235", y
q.rate(None, b["id"], None)
assert q.rated() == x, "zurücknehmen"
assert q.rated("x") == [], "anderer Drucker"
c = printed("c")
q.rate(None, c["id"], False, "bricht")
assert [(z["filament"], z["problem"]) for z in q.rated()] == [("PETG", "bricht")], "das meistgedruckte Filament zählt"
jobs["m"] = job("m", two=True, grams=(9, 3)); before = list(q.history)
mid = printed("m")["id"]
q.rate(None, mid, False, "faeden"); r = q.history[-1]["rating"]
assert r["used"]["filament_name"] == "X" and r["fils"] == [[0, "X"], [1, "PETG"]], r
q.rate(None, mid, False, "faeden", 1); assert q.history[-1]["rating"]["used"]["filament_name"] == "PETG", "anderes Filament gewählt"
q.rate(None, mid, False, "faeden", 9); assert q.history[-1]["rating"]["used"]["filament_name"] == "X", "unsinnige Nummer: das meistgedruckte"
q.cleared(); assert q.state()["rate"] is None, "bewertet und abgehakt: weg"
printed("m"); q.cleared(); assert q.state()["rate"]["rating"] is None, "erst abgehakt: Bewerten geht noch"
q.rate(None, q.state()["rate"]["id"], False, "faeden"); assert q.state()["rate"]["rating"]["problem"] == "faeden", "Vorschlag bleibt kurz stehen"
q.ps(None)["cleared_at"] -= 3 * 3600; assert q.state()["rate"] is None, "nach zwei Stunden weg"
q.renamed("m", "Neuer Name"); assert q.history[-1]["name"] == "Neuer Name", "Umbenennen gilt auch im Verlauf"
q.history[:] = before

print("2) Je Filament und Drucker die letzte Bewertung, Lösung nach gutem Druck bleibt bekannt: OK")

for bad in ("gibtsnicht", "", None):
    try:
        q.rate(None, str(bad), True)
        raise AssertionError(bad)
    except ValueError:
        pass
(T / "jobs/a/settings.json.gz").write_bytes(b"\x1f\x8bkaputt")
a2 = printed("a", ok=False)
q.rate(None, a2["id"], False, "rau")
assert [z["problem"] for z in q.rated()] == ["bricht"] and q.stats()["history"][0]["rating"]["problem"] == "rau"
print("3) Unbekannter Druck abgelehnt, beschädigter Slice nur ohne Vorschlag: OK")

js = """
import { suggest, lastHint, rateHtml, PROBLEMS } from '%s/addon/orca_server_beta/app/static/rate.js';
import assert from 'node:assert/strict';
assert.deepEqual(['', ...Object.keys(PROBLEMS)].sort(), %s.sort());
const used = { filament_type: 'PETG', nozzle_temperature: '240', nozzle_temperature_range_low: '220', nozzle_temperature_range_high: '260', brim_type: 'no_brim',
  bed: '70', bed_key: 'textured_plate_temp', outer_wall_speed: '100', filament_max_volumetric_speed: '10', support_top_z_distance: '0.2', elefant_foot_compensation: '0', top_shell_layers: '3' };
const val = {}; for (const k in PROBLEMS) val[k] = suggest(k, used);
assert.deepEqual(['faeden', 'rau', 'luecken', 'bricht', 'stuetzen', 'oben', 'fuss'].map(k => val[k].to), [235, 70, 8, 245, 0.25, 5, 0.1]);
// Materialfluss bremst die Außenwand: Vorschlag muss unter dem wirklichen Tempo liegen (12 / (0,28 × 0,36) = 119, davon 70 Prozent)
assert.equal(suggest('rau', { outer_wall_speed: '200', filament_max_volumetric_speed: '12', layer_height: '0.28', outer_wall_line_width: '0.42' }).to, 85);
// Grenze, die der Druck nie erreicht: Vorschlag vom wirklichen Fluss aus; „statt“ nennt den Wert, der jetzt gilt
assert.equal(suggest('luecken', { filament_max_volumetric_speed: '20', flow_peak: '15' }).to, 12);
const low = suggest('luecken', { filament_max_volumetric_speed: '20', flow_peak: '6.1' }); assert.ok(!('to' in low) && /Am Tempo lag es kaum/.test(low.tip));
assert.match(lastHint({ problem: 'rau', used }, { value: () => 120 }).text, /70 mm.s statt 120 mm/);
assert.equal(val.loest.t, 'brim');
assert.deepEqual([suggest('loest', { ...used, brim_type: 'outer_only' }).key, suggest('loest', { ...used, brim_type: 'outer_only' }).to], ['textured_plate_temp', 75]);
for (const k in PROBLEMS) { assert.ok(!('to' in (suggest(k, {}) || {})), k); assert.ok(!suggest(k, undefined)?.key); }   // ohne Werte nur der Tipp
assert.equal(suggest('faeden', { ...used, nozzle_temperature: '222' }).to, undefined);                                // nie unter den Bereich des Filaments
const now = (v, brim = false) => ({ brim, value: () => v }), bad = { type: 'PETG', problem: 'faeden', used };
assert.equal(lastHint(bad, now(240)).to, 235); assert.equal(lastHint(bad, now(235)), null); assert.equal(lastHint(bad, now(230)), null);
assert.equal(lastHint({ type: 'PETG', problem: 'loest', used }, now(0, true)), null);
const good = { ...bad, good: { ...used, nozzle_temperature: '235' } };
assert.equal(lastHint(good, now(240)).to, 235); assert.ok(lastHint(good, now(240)).helped); assert.equal(lastHint(good, now(235)), null);
assert.equal(lastHint({ ...bad, good: used }, now(240)), null);   // ging auch ohne Änderung gut
const evil = '<img src=x onerror=1>';
for (const rating of [null, { ok: true }, { ok: false, problem: '' }, { ok: false, problem: evil, used: { filament_name: evil } }, { ok: false, problem: 'faeden', used: { ...used, filament_name: evil } }])
  assert.ok(!rateHtml({ id: evil, name: evil, result: evil, rating }).includes('<img'));
""" % (ROOT.as_uri(), json.dumps(list(PROBLEMS)))
f = T / "t.mjs"
f.write_text(js)
subprocess.run(["node", str(f)], check=True)
print("4) Vorschläge: Richtung, Grenzen, Erledigt-Erkennung, Schadtext: OK")

import numpy as np  # noqa: E402
import manifold3d as m3  # noqa: E402
from app import mesh_ops  # noqa: E402
from app.meshes import Mesh  # noqa: E402


def without(man, gone):
    m = mesh_ops.from_manifold(man, "x")
    return mesh_ops.repair(Mesh("x", m.vertices, m.faces[~gone(m.vertices[m.faces])], None, 1))[1]["after"]


top = lambda c: (c[:, :, 2] > 9.99).all(1)  # noqa: E731
tube = m3.Manifold.cylinder(10, 8, 8, 48) - m3.Manifold.cylinder(30, 4, 4, 48).translate((0, 0, -5))
assert without(m3.Manifold.cube((10, 10, 10)), top)["closed"], "fehlender Deckel"
r = without(tube, top)
assert r["closed"] and abs(r.get("volume_cm3", 0) * 1000 - tube.volume()) < 20, r   # der Ring wird gefüllt, nicht das Rohr verschlossen
assert not without(m3.Manifold.sphere(10, 32), lambda c: np.arange(len(c)) % 97 < 3)["closed"], "gewölbte Löcher bleiben offen"
# Behälter mit Wandstärke: Die Öffnung ist gewollt. Auch wenn woanders ein Dreieck fehlt, wird nur das ergänzt.
cup = m3.Manifold.cylinder(20, 12, 16, 64) - m3.Manifold.cylinder(20, 10, 14, 64).translate((0, 0, 2))
m = mesh_ops.from_manifold(cup, "x")
side = int(np.argmax(np.ptp(m.vertices[m.faces][:, :, 2], axis=1)))
broken = Mesh("x", m.vertices, np.delete(m.faces, side, axis=0), None, 1)
assert mesh_ops.openings(m) == [] and len(mesh_ops.openings(broken)) == 1
r = mesh_ops.repair(broken)[1]["after"]
assert r["closed"] and abs(r["volume_cm3"] * 1000 - cup.volume()) < 20, r
skin = Mesh("x", *(lambda c: (c.vertices, c.faces[~(c.vertices[c.faces][:, :, 2] > 19.99).all(1)]))(mesh_ops.from_manifold(m3.Manifold.cylinder(20, 12, 16, 64), "x")), None, 1)
o = mesh_ops.openings(skin)
assert len(o) == 1 and o[0]["size"] == 32 and abs(o[0]["n"][2]) > 0.99 and o[0]["p"][2] == 20, o
print("5) Netz reparieren: ebene Löcher geschlossen, gewölbte unangetastet: OK")
