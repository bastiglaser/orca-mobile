#!/usr/bin/env python3
"""End-to-End-Test der API: Profile, Modell-Upload, Slicen, Vorschau, Senden an (Mock-)Drucker.

Aufruf: python3 api_test.py http://127.0.0.1:8765 [--real]   (--real: echte Orca-CLI, kein Mock-Drucker)
"""
import io
import struct
import sys
import time
import zipfile

import httpx

BASE = sys.argv[1]
REAL = "--real" in sys.argv
c = httpx.Client(base_url=BASE, timeout=600)


def ok(r):
    if r.status_code >= 400:
        raise SystemExit(f"FEHLER {r.request.method} {r.request.url}: {r.status_code} {r.text[:500]}")
    return r.json() if "json" in r.headers.get("content-type", "") else r


def cube_stl(s=20.0):
    v = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0), (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    b = b"\0" * 80 + struct.pack("<I", len(f))
    for t in f:
        b += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v[i]) for i in t) + b"\0\0"
    return b


info = ok(c.get("/api/info"))
print("info", info)
meta = ok(c.get("/api/meta"))
print("meta: Orca", meta["orca_version"], "Optionen", len(meta["options"]))
st = ok(c.get("/api/state"))
machines = ok(c.get("/api/presets/machine"))
assert any(m["name"] == st["machine"] for m in machines), "CC-Maschinenprofil fehlt"
procs = ok(c.get("/api/presets/process", params={"machine": st["machine"]}))
fils = ok(c.get("/api/presets/filament", params={"machine": st["machine"]}))
print(f"{len(machines)} Maschinen, {len(procs)} Prozesse, {len(fils)} Filamente für CC")
proc = next(p["name"] for p in procs if "0.20mm Standard" in p["name"])
fil = next(p["name"] for p in fils if p["name"] == "Elegoo PLA @ECC")
d = ok(c.get(f"/api/presets/process/{proc}"))
print("Prozess", proc, "Werte:", len(d["values"]), "layer_height", d["values"].get("layer_height"))

# eigenes Profil anlegen
vals = dict(d["values"], layer_height="0.16", wall_loops="3")
ok(c.put("/api/presets/process/Test 0.16 @CC", json={"inherits": proc, "values": vals, "machine": st["machine"]}))
mine = ok(c.get("/api/presets/process/Test 0.16 @CC"))
assert mine["own"] == {"layer_height": "0.16", "wall_loops": "3"}, mine["own"]
assert mine["values"]["layer_height"] == "0.16"
print("eigenes Profil ok:", mine["own"])

# Modelle: STL + 3MF mit 2 Objekten
m1 = ok(c.post("/api/models", files={"file": ("wuerfel.stl", cube_stl(), "application/octet-stream")}))[0]
buf = io.BytesIO()
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
verts = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)])
tris = '<triangle v1="0" v2="2" v3="1"/><triangle v1="0" v2="1" v3="3"/><triangle v1="1" v2="2" v3="3"/><triangle v1="0" v2="3" v3="2"/>'
model = (f'<model xmlns="{NS}" unit="millimeter"><resources><object id="1" name="Tetra"><mesh><vertices>{verts}</vertices>'
         f'<triangles>{tris}</triangles></mesh></object></resources><build><item objectid="1"/>'
         f'<item objectid="1" transform="1 0 0 0 1 0 0 0 1 30 0 0"/></build></model>')
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("3D/3dmodel.model", model)
m3 = ok(c.post("/api/models", files={"file": ("tetra.3mf", buf.getvalue(), "application/octet-stream")}))
assert len(m3) == 2, m3
print("Modelle:", m1, m3)
mesh = ok(c.get(f"/api/models/{m1['id']}/mesh")).content
assert len(mesh) == 84 + 12 * 50

def mat(x, y):
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, 0, 1]

job = ok(c.post("/api/slice", json={"objects": [{"id": m1["id"], "matrix": mat(128, 128)}, {"id": m3[0]["id"], "matrix": mat(80, 80)}],
                                   "machine": st["machine"], "process": "Test 0.16 @CC", "filament": fil,
                                   "bed_type": "Textured PEI Plate", "orient": False}))
for _ in range(1200):
    j = ok(c.get(f"/api/jobs/{job['id']}"))
    if j["status"] in ("fertig", "fehler"):
        break
    time.sleep(0.5)
print("Job:", j["status"], j["error"], j["result"].get("stats"), "Schichten", j["result"].get("layers"))
if j["status"] != "fertig":
    print(j["log"][-3000:])
    raise SystemExit(1)
prev = ok(c.get(f"/api/jobs/{job['id']}/preview")).content
nseg, nlay = struct.unpack("<II", prev[:8])
assert nseg > 0 and nlay > 0 and len(prev) == 8 + nlay * 8 + nseg * 21, (nseg, nlay, len(prev))
g = ok(c.get(f"/api/jobs/{job['id']}/gcode")).text
print("G-Code:", len(g), "Zeichen; Vorschau:", nseg, "Segmente,", nlay, "Schichten")
if REAL:
    assert "; layer_height = 0.16" in g or "layer_height = 0.16" in g, "eigene Schichthöhe nicht im G-Code"
    print("Schichthöhe 0.16 im G-Code bestätigt")
    # Positionen: Würfel bei (128,128) ±10, Tetraeder um (80,80) – Orca darf nicht umsortieren
    import re as _re
    xs, ys = [], []
    for line in g.splitlines():
        if line.startswith("G1") and " E" in line and "X" in line and "Y" in line:
            mx, my = _re.search(r"X([-\d.]+)", line), _re.search(r"Y([-\d.]+)", line)
            if mx and my:
                xs.append(float(mx.group(1))); ys.append(float(my.group(1)))
    cube = [(x, y) for x, y in zip(xs, ys) if 110 < x < 146 and 110 < y < 146]
    tetra = [(x, y) for x, y in zip(xs, ys) if 66 < x < 94 and 66 < y < 94]
    print(f"Extrusionen gesamt {len(xs)}, im Würfelbereich {len(cube)}, im Tetraederbereich {len(tetra)}; "
          f"X {min(xs):.1f}..{max(xs):.1f} Y {min(ys):.1f}..{max(ys):.1f}")
    assert cube and tetra, "Objekte liegen nicht an der gewählten Position"
    print("Positionen bestätigt")
    sys.exit(0)

# Drucker (Mock)
ok(c.put("/api/state", json={"printer_ip": "127.0.0.1"}))
for _ in range(40):
    s = ok(c.get("/api/printer/status"))
    if s["connected"] and s["state_code"] is not None:
        break
    time.sleep(0.25)
print("Drucker:", s["name"], s["state"], s["nozzle"], "°C")
print("Suche:", ok(c.get("/api/printer/discover")))
ok(c.post(f"/api/printer/send/{job['id']}", json={"start": True}))
time.sleep(0.5)
ok(c.post("/api/printer/action/refresh"))
time.sleep(0.5)
s = ok(c.get("/api/printer/status"))
print("nach Start:", s["state"], s["filename"], s["upload"])
assert s["state_code"] == 13
ok(c.post("/api/printer/action/pause"))
files = ok(c.get("/api/printer/files"))
print("Dateien am Drucker:", files)
ok(c.post("/api/printer/files/delete", json={"names": [files[0]["name"]]}))
assert ok(c.get("/api/printer/files")) == []
print("ALLE TESTS OK")
