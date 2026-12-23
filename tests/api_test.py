#!/usr/bin/env python3
"""End-to-End-Test der API: Profile, Modell-Upload, Slicen, Vorschau, Senden an (Mock-)Drucker.

Aufruf: python3 api_test.py http://127.0.0.1:8765 [--real]   (--real: echte Orca-CLI, kein Mock-Drucker)
"""
import io
import json
import struct
import sys
from pathlib import Path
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
# STEP (CAD): Quader 40×30×20 mit Bohrung Ø16 → ein Objekt mit richtigen Maßen
step = (Path(__file__).parent / "data" / "quader_bohrung.step").read_bytes()
ms = ok(c.post("/api/models", files={"file": ("quader_bohrung.step", step, "application/octet-stream")}))
assert len(ms) == 1 and ms[0]["triangles"] > 50, ms
assert [round(x) for x in ms[0]["size"]] == [40, 30, 20], ms
print("STEP ok:", ms[0])
print("Modelle:", m1, m3)
mesh = ok(c.get(f"/api/models/{m1['id']}/mesh")).content
assert len(mesh) == 84 + 12 * 50

def mat(x, y):
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, 0, 1]

job = ok(c.post("/api/slice", json={"objects": [{"id": m1["id"], "matrix": mat(128, 128), "extruder": 1, "settings": {"wall_loops": "5"}},
                                               {"id": m3[0]["id"], "matrix": mat(80, 80), "extruder": 2}],
                                   "machine": st["machine"], "process": "Test 0.16 @CC", "filament": fil,
                                   "filaments": [{"name": fil, "color": "#FFFFFF"}, {"name": fil, "color": "#000000"}],
                                   "bed_type": "Textured PEI Plate", "orient": False}))
steps = []
for _ in range(1200):
    j = ok(c.get(f"/api/jobs/{job['id']}"))
    pr = j.get("progress") or {}
    if pr.get("text") and (not steps or steps[-1][1] != pr["text"]):
        steps.append((pr.get("percent"), pr["text"]))
    if j["status"] in ("fertig", "fehler"):
        break
    time.sleep(0.2)
print("Fortschritt:", steps, "| Meldungen von Orca:", (j.get("result") or {}).get("pipe_events"))
assert j["status"] != "fertig" or (j["result"].get("pipe_events") or 0) > 0, "Kein Fortschritt von Orca (--pipe) angekommen"
print("Job:", j["status"], j["error"], j["result"].get("stats"), "Schichten", j["result"].get("layers"))
if j["status"] != "fertig":
    print(j["log"][-3000:])
    raise SystemExit(1)
prev = ok(c.get(f"/api/jobs/{job['id']}/preview")).content
nseg, nlay = struct.unpack("<II", prev[:8])
base = 8 + nlay * 8 + nseg * 22
assert nseg > 0 and nlay > 0 and len(prev) == base + 4 + nseg * 20 and prev[base:base + 4] == b"EXT1", (nseg, nlay, len(prev))
_ext = struct.unpack(f"<{nseg * 5}f", prev[base + 4:])
_speed, _width = _ext[:nseg], _ext[nseg:2 * nseg]
print("Vorschau-Werte: Geschw.", round(min(_speed)), "–", round(max(_speed)), "mm/s, Breite", round(min(_width), 2), "–", round(max(_width), 2), "mm")
assert max(_speed) > 0 and max(_width) > 0
g = ok(c.get(f"/api/jobs/{job['id']}/gcode")).text
print("G-Code:", len(g), "Zeichen; Vorschau:", nseg, "Segmente,", nlay, "Schichten")
import time as _t
def extra():
    cal = ok(c.post("/api/calib/temp", json={"machine": st["machine"], "process": proc, "filament": fil}))
    for _ in range(600):
        jj = ok(c.get(f"/api/jobs/{cal['job']['id']}"))
        if jj["status"] in ("fertig", "fehler"): break
        time.sleep(0.5)
    assert jj["status"] == "fertig", jj["error"]
    gg = ok(c.get(f"/api/jobs/{cal['job']['id']}/gcode")).text
    print("Temperaturturm:", gg.count("Kalibrierung Segment"), "Temperaturwechsel;", cal["legend"][:2])
    assert gg.count("Kalibrierung Segment") >= (5 if REAL else 1)
    ap = ok(c.post("/api/calib-apply", json={"filament": fil, "key": "filament_flow_ratio", "value": 0.95}))
    print("Kalibrierwert gespeichert in:", ap["name"], ok(c.get(f"/api/presets/filament/{ap['name']}"))["own"])
    dry = ok(c.post("/api/calib-apply", json={"filament": fil, "key": "filament_flow_ratio", "value": 0.9, "dry": True}))
    assert "old" in dry and dry["new"] == 0.9, dry
    ok(c.post("/api/calib-apply", json={"filament": ap["name"], "key": "filament_flow_ratio", "value": 0.92}))
    bk = ok(c.get(f"/api/presets/filament/{ap['name']} (vor Kalibrierung)"))["own"]
    assert bk.get("filament_flow_ratio") == ["0.95"], bk  # Sicherung = Wert vor der Änderung
    bad = c.post("/api/calib/temp", json={"machine": st["machine"], "process": proc, "filament": fil, "params": {"start": 9999}})
    assert bad.status_code == 400, bad.status_code
    cutres = ok(c.post(f"/api/models/{m1['id']}/cut", json={"matrix": mat(128, 128), "axis": "z", "value": 10}))
    print("Schnitt:", [(x["name"], x["size"]) for x in cutres])
    assert len(cutres) == 2 and abs(cutres[0]["size"][2] - 10) < 0.01


def mushroom_warning():
    """Pilz (dünner Stiel, breiter Hut) ohne Stützen -> Orca sollte vor Überhängen warnen."""
    def box(x0, y0, z0, x1, y1, z1):
        v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        f = [(0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6), (1, 3, 5), (3, 7, 5)]
        return [[v[a], v[b], v[c_]] for a, b, c_ in f]
    tris = box(-2, -2, 0, 2, 2, 10) + box(-20, -20, 10, 20, 20, 12)
    data = b"\0" * 80 + struct.pack("<I", len(tris))
    for t in tris:
        data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *p_) for p_ in t) + b"\0\0"
    mm = ok(c.post("/api/models", files={"file": ("float_pilz.stl", data, "application/octet-stream")}))[0]
    jb = ok(c.post("/api/slice", json={"objects": [{"id": mm["id"], "matrix": mat(128, 128)}], "machine": st["machine"],
                                      "process": st["process"] or "Test 0.16 @CC", "filament": fil, "bed_type": "Textured PEI Plate",
                                      "overrides": {"process": {"enable_support": "0"}}}))
    for _ in range(1200):
        jw = ok(c.get(f"/api/jobs/{jb['id']}"))
        if jw["status"] in ("fertig", "fehler"):
            break
        time.sleep(0.5)
    w = (jw.get("result") or {}).get("warnings")
    print("Pilz ohne Stützen:", jw["status"], jw.get("error"), "Warnungen:", w)
    if not REAL:
        assert w and "schwebende" in w[0], w
    # Stützen malen: Unterseite des Huts (Dreiecke 12 und 13) = erzwingen, Stützen sonst aus
    marks = bytes([0] * 12 + [1, 1] + [0] * 10)
    info = ok(c.put(f"/api/models/{mm['id']}/paint", params={"layer": "supports"}, content=marks))
    assert info["painted_supports"], info
    back = ok(c.get(f"/api/models/{mm['id']}/colors", params={"layer": "supports"})).content
    assert back == marks, back
    js = ok(c.post("/api/slice", json={"objects": [{"id": mm["id"], "matrix": mat(128, 128)}], "machine": st["machine"],
                                      "process": st["process"] or "Test 0.16 @CC", "filament": fil, "bed_type": "Textured PEI Plate",
                                      "overrides": {"process": {"enable_support": "0"}}}))
    for _ in range(1200):
        jsr = ok(c.get(f"/api/jobs/{js['id']}"))
        if jsr["status"] in ("fertig", "fehler"):
            break
        time.sleep(0.5)
    assert jsr["status"] == "fertig", jsr.get("error")
    g = ok(c.get(f"/api/jobs/{js['id']}/gcode")).text
    sup = g.count(";TYPE:Support") + g.count("; FEATURE: Support")
    print("Gemalte Stützen (Stützen sonst aus):", sup, "Stützen-Abschnitte im G-Code")
    if REAL:
        assert sup > 0, "Orca hat die gemalten Stützen nicht erzeugt"
    else:
        assert "paint_supports" in jsr["log"], "paint_supports fehlt im 3MF"


def object_tools():
    """Objekt-Werkzeuge: Grundform, Text oben einprägen, Teilen, Reparieren, Vereinfachen – und slicen."""
    I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
    cube = ok(c.post("/api/models/primitive", json={"kind": "cube", "x": 40, "y": 40, "z": 20}))
    txt = ok(c.post("/api/models/text", json={"text": "ORCA", "height": 8, "depth": 2}))
    assert ok(c.get(f"/api/models/{txt['id']}/check"))["closed"]
    eng = ok(c.post("/api/models/boolean", json={"op": "difference", "align": "top",
                                                "a": {"id": cube["id"], "matrix": I + [128, 128, 10, 1]},
                                                "b": {"id": txt["id"], "matrix": I + [128, 128, 1, 1]}}))
    info = ok(c.get(f"/api/models/{eng['id']}/check"))
    print("Eingeprägt:", eng["size"], info)
    assert abs(eng["size"][2] - 20) < 0.05 and info["closed"] and info["volume_cm3"] < 32.0
    sph = ok(c.post("/api/models/primitive", json={"kind": "sphere", "x": 20, "y": 20, "z": 20}))
    two = ok(c.post("/api/models/boolean", json={"op": "union", "a": {"id": sph["id"], "matrix": I + [0, 0, 10, 1]},
                                                "b": {"id": sph["id"], "matrix": I + [40, 0, 10, 1]}}))
    parts = ok(c.post(f"/api/models/{two['id']}/split", json={"matrix": I + [0, 0, 0, 1]}))
    assert len(parts) == 2, parts
    simp = ok(c.post(f"/api/models/{sph['id']}/simplify", json={"tolerance": 0.2}))
    rep = ok(c.post(f"/api/models/{eng['id']}/repair"))
    print("Teilen:", len(parts), "| Vereinfacht:", simp["before"], "→", simp["triangles"], "| Reparatur geschlossen:", rep["report"]["after"]["closed"])
    j = ok(c.post("/api/slice", json={"objects": [{"id": eng["id"], "matrix": I + [128, 128, 0, 1]}], "machine": st["machine"],
                                     "process": st["process"] or "Test 0.16 @CC", "filament": fil, "bed_type": "Textured PEI Plate"}))
    for _ in range(1200):
        jj = ok(c.get(f"/api/jobs/{j['id']}"))
        if jj["status"] in ("fertig", "fehler"):
            break
        time.sleep(0.5)
    assert jj["status"] == "fertig", jj.get("error")
    print("Eingeprägter Würfel gesliced:", (jj["result"].get("stats") or {}).get("estimated printing time (normal mode)"))




def project_features():
    """Modifier, Höhenbereiche, variable Schichthöhe (mit echter Orca nachgeprüft), 3MF-Export und Projekte."""
    I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]

    def run(objs):
        jb = ok(c.post("/api/slice", json={"objects": objs, "machine": st["machine"], "process": st["process"] or "Test 0.16 @CC",
                                          "filament": fil, "bed_type": "Textured PEI Plate"}))
        for _ in range(1200):
            jr = ok(c.get(f"/api/jobs/{jb['id']}"))
            if jr["status"] in ("fertig", "fehler"):
                break
            time.sleep(0.5)
        assert jr["status"] == "fertig", jr.get("error")
        return jr["result"]

    cube = ok(c.post("/api/models/primitive", json={"kind": "cube", "x": 30, "y": 30, "z": 20}))
    base = {"id": cube["id"], "matrix": I + [128, 128, 0, 1]}  # gespeicherte Modelle stehen schon auf z = 0
    r0 = run([base])
    r1 = run([{**base, "modifiers": [{"shape": "cube", "size": [20, 20, 20], "center": [128, 128, 10], "settings": {"sparse_infill_density": "100%"}}]}])
    r2 = run([{**base, "ranges": [{"min_z": 10, "max_z": 20, "settings": {"layer_height": "0.1"}}]}])
    sph = ok(c.post("/api/models/primitive", json={"kind": "sphere", "x": 30, "y": 30, "z": 30}))
    sb = {"id": sph["id"], "matrix": I + [128, 128, 0, 1]}
    r3, r4 = run([sb]), run([{**sb, "variable_layer": {"quality": 0.8}}])
    g = lambda r: float((r.get("stats") or {}).get("total filament used [g]") or 0)
    print("Modifier 100 %:", g(r0), "g →", g(r1), "g | Höhenbereich 0,1 mm:", r0["layers"], "→", r2["layers"], "Schichten",
          "| variable Schichthöhe Kugel:", r3["layers"], "→", r4["layers"], "Schichten")
    if REAL:
        assert g(r1) > g(r0) * 1.1, "Modifier hat nicht gewirkt"
        assert r2["layers"] > r0["layers"] + 20, "Höhenbereich hat nicht gewirkt"
        assert r4["layers"] != r3["layers"], "Variable Schichthöhe hat nicht gewirkt"
    # Export als Orca-Projekt
    ex = ok(c.post("/api/export/3mf", json={"name": "Test Projekt", "objects": [{**base, "ranges": [{"min_z": 10, "max_z": 20, "settings": {"layer_height": "0.1"}}]}],
                                          "machine": st["machine"], "process": st["process"] or "Test 0.16 @CC", "filament": fil}))
    data = ok(c.get("/" + ex["url"])).content
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    proj = json.loads(z.read("Metadata/project_settings.config"))
    print("3MF-Export:", len(data), "Bytes,", [n for n in names if n.startswith("Metadata/")], "| Drucker im Projekt:", proj.get("printer_settings_id"))
    assert "Metadata/layer_config_ranges.xml" in names and proj.get("printer_settings_id")
    stl = ok(c.post("/api/export/stl", json={"name": "Test", "objects": [base]}))
    assert ok(c.get("/" + stl["url"])).content[:5] != b"<html"
    # Projekte
    ok(c.put("/api/state", json={"plate": [{"id": cube["id"], "name": "Würfel", "x": 128, "y": 128, "rx": 0, "ry": 0, "rz": 0, "s": 100, "plate": 0}], "plates": 1}))
    pr = ok(c.post("/api/projects", json={"name": "Testprojekt"}))
    ok(c.put("/api/state", json={"plate": [], "plates": 1}))
    lst = ok(c.get("/api/projects"))
    assert any(p["id"] == pr["id"] and p["parts"] == 1 for p in lst), lst
    st2 = ok(c.post(f"/api/projects/{pr['id']}/open", json={}))
    assert len(st2["plate"]) == 1
    ok(c.delete(f"/api/projects/{pr['id']}"))
    print("Projekte: gespeichert, geöffnet, gelöscht ✔")


def keepout():
    """Sperrzone (Teil liegt noch auf der Platte): kein Teil darin, Leerfahrten außen herum, sonst klarer Fehler."""
    m = ok(c.post("/api/models", files={"file": ("ko.stl", cube_stl(), "application/octet-stream")}))[0]

    def run(zones, objs=((40, 128), (216, 128))):
        jb = ok(c.post("/api/slice", json={"objects": [{"id": m["id"], "matrix": mat(x, y)} for x, y in objs],
                                           "machine": st["machine"], "process": proc, "filament": fil, "keepout": zones}))
        for _ in range(900):
            jb = ok(c.get(f"/api/jobs/{jb['id']}"))
            if jb["status"] in ("fertig", "fehler"):
                return jb
            time.sleep(0.3)
        raise AssertionError("Sperrzonen-Slice hängt")

    jb = run([{"x0": 30, "y0": 120, "x1": 60, "y1": 150, "h": 10}])
    assert jb["status"] == "fehler" and "Sperrzone" in jb["error"], jb
    jb = run([{"x0": "a", "y0": 0, "x1": 1, "y1": 1}])
    assert jb["status"] == "fehler" and "Sperrzone" in jb["error"], jb
    if REAL:
        jb = run([{"x0": 118, "y0": 60, "x1": 138, "y1": 200, "h": 20}])
        assert jb["status"] == "fertig", jb.get("error")
        assert jb["result"]["keepout"] and any("Sperrzone aktiv" in w for w in jb["result"]["warnings"]), jb["result"]
        # Zone teilt die Platte: Orca findet keinen Weg außen herum → nicht drucken
        jb = run([{"x0": 118, "y0": -2, "x1": 138, "y1": 258, "h": 20}])
        assert jb["status"] == "fehler" and "Sperrzone wird nicht eingehalten" in jb["error"], jb
    print("Sperrzone: Teil darin abgelehnt" + (", Umleitung ok, geteilte Platte abgelehnt" if REAL else ""))

    # Bett langsam abkühlen: steht nach dem Endcode des Druckers, zuletzt geht das Bett aus
    jb = ok(c.post("/api/slice", json={"objects": [{"id": m["id"], "matrix": mat(128, 128)}], "machine": st["machine"], "process": proc,
                                       "filament": fil, "cooldown": 15, "bed_type": "Textured PEI Plate", "used": {"text": "Test", "rows": ["a"], "checks": []}}))
    for _ in range(900):
        jb = ok(c.get(f"/api/jobs/{jb['id']}"))
        if jb["status"] in ("fertig", "fehler"):
            break
        time.sleep(0.3)
    assert jb["status"] == "fertig" and jb["result"]["used"]["rows"] == ["a"], jb
    if REAL:
        import re
        gc = c.get(f"/api/jobs/{jb['id']}/gcode").text
        tail = gc[gc.index("Orca Mobile: Bett kühlt langsam ab"):gc.index("Orca Mobile: Abkühlen fertig")]
        steps = [int(x) for x in re.findall(r"^M140 S(\d+)", tail, re.M)]
        secs = sum(int(x) for x in re.findall(r"^G4 P(\d+)", tail, re.M)) / 1000
        assert steps[-2:] == [40, 0] and steps == sorted(steps, reverse=True) and 780 <= secs <= 1020, (steps, secs)
        print("Langsam abkühlen:", steps, f"in {secs / 60:.0f} min")


if REAL:
    assert j["result"].get("used_tools") and len(j["result"]["used_tools"]) == 2, f"Erwartet 2 Filamente, G-Code nutzt {j['result'].get('used_tools')}"
    print("Mehrfarbig: Werkzeuge im G-Code", j["result"]["used_tools"], "Gramm je Filament", j["result"].get("grams"))
    # Objekt-Einstellung: 5 Wände nur beim Würfel -> mehr Außenumfänge im Würfelbereich als ohne
    import re as _re2
    assert "; wall_loops = " in g, "Konfiguration fehlt im G-Code"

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
    for l in g.splitlines():
        if l.startswith("EXCLUDE_OBJECT_DEFINE"):
            print("  ", l[:160])
    print("Orca-Log:", "\n".join(l for l in j["log"].splitlines() if any(w in l.lower() for w in ("arrang", "plate", "warn", "error", "offset", "3mf", "load")))[-3000:])
    assert cube and tetra, "Objekte liegen nicht an der gewählten Position"
    print("Positionen bestätigt")
    extra()
    # Bemalung: Würfel unterteilen, obere Hälfte mit Filament 2 bemalen -> beide Werkzeuge im G-Code
    sub = ok(c.post(f"/api/models/{m1['id']}/subdivide", json={"max_edge": 3}))
    stl = ok(c.get(f"/api/models/{sub['id']}/mesh")).content
    n = struct.unpack("<I", stl[80:84])[0]
    arr = bytearray(n)
    for i in range(n):
        vals = struct.unpack("<12f", stl[84 + i * 50: 84 + i * 50 + 48])
        zc = (vals[5] + vals[8] + vals[11]) / 3
        arr[i] = 2 if zc > 10 else 0
    ok(c.put(f"/api/models/{sub['id']}/paint", content=bytes(arr), headers={"Content-Type": "application/octet-stream"}))
    jb = ok(c.post("/api/slice", json={"objects": [{"id": sub["id"], "matrix": mat(128, 128), "extruder": 1}],
                                      "machine": st["machine"], "process": proc, "filament": fil,
                                      "filaments": [{"name": fil, "color": "#FFFFFF"}, {"name": fil, "color": "#FF0000"}]}))
    for _ in range(600):
        jbb = ok(c.get(f"/api/jobs/{jb['id']}"))
        if jbb["status"] in ("fertig", "fehler"): break
        time.sleep(0.5)
    assert jbb["status"] == "fertig", jbb["error"]
    print("Bemalter Würfel: Werkzeuge", jbb["result"].get("used_tools"), "Gramm", jbb["result"].get("grams"))
    assert jbb["result"].get("used_tools") == [0, 1], "Bemalung wurde nicht übernommen"
    # Fluss-Test: Extrusion je Plättchen muss skaliert sein (Objekt-Beschriftung im echten G-Code)
    calf = ok(c.post("/api/calib/flow", json={"machine": st["machine"], "process": proc, "filament": fil}))
    for _ in range(600):
        jf = ok(c.get(f"/api/jobs/{calf['job']['id']}"))
        if jf["status"] in ("fertig", "fehler"): break
        time.sleep(0.5)
    assert jf["status"] == "fertig", jf["error"]
    gf = ok(c.get(f"/api/jobs/{calf['job']['id']}/gcode")).text
    starts = [l for l in gf.splitlines() if l.upper().startswith("EXCLUDE_OBJECT_START")]
    print("Fluss-Test Objekte:", starts[:3])
    assert any("fluss_p15" in l.lower() for l in starts), "Objektnamen fehlen im G-Code"
    calp = ok(c.post("/api/calib/pa", json={"machine": st["machine"], "process": proc, "filament": fil}))
    for _ in range(600):
        jp = ok(c.get(f"/api/jobs/{calp['job']['id']}"))
        if jp["status"] in ("fertig", "fehler"): break
        time.sleep(0.5)
    assert jp["status"] == "fertig", jp["error"]
    gp = ok(c.get(f"/api/jobs/{calp['job']['id']}/gcode")).text
    print("PA-Turm:", gp.count("SET_PRESSURE_ADVANCE ADVANCE="), "PA-Wechsel")
    assert gp.count("SET_PRESSURE_ADVANCE ADVANCE=") > 30
    # Max. Volumenstrom: Vorschub muss mit der Höhe steigen (5 -> 30 mm³/s)
    calm = ok(c.post("/api/calib/maxflow", json={"machine": st["machine"], "process": proc, "filament": fil}))
    for _ in range(600):
        jm = ok(c.get(f"/api/jobs/{calm['job']['id']}"))
        if jm["status"] in ("fertig", "fehler"): break
        time.sleep(0.5)
    assert jm["status"] == "fertig", jm["error"]
    gm = ok(c.get(f"/api/jobs/{calm['job']['id']}/gcode")).text
    import re as _re
    feeds = [float(m.group(1)) for l in gm.splitlines() if l.startswith("G1") and " E" in l and "X" in l
             for m in [_re.search(r" F(\d+)$", l)] if m]
    print("Volumenstrom-Vase: F min", min(feeds), "max", max(feeds), "Zeilen", len(feeds))
    assert len(feeds) > 500 and max(feeds) > 3 * min(feeds) and max(feeds) <= 60000, "Vorschub steigt nicht"
    mushroom_warning()
    object_tools()
    project_features()
    keepout()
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
ok(c.post(f"/api/printer/send/{job['id']}", json={"start": True, "plate_checked": True}))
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
# --- Neue Funktionen (Mock) ---
import zipfile as _zf, io as _io
z3 = _zf.ZipFile("/tmp/om/jobs/" + job["id"] + "/plate.3mf") if False else None
q = ok(c.post("/api/queue", json={"jobs": [job["id"]]}))
assert q["items"][0]["status"] == "wartet"
r = c.post("/api/queue/confirm", json={"plate_checked": False})
assert r.status_code == 400, "Start ohne Bestätigung darf nicht gehen"
ok(c.post("/api/printer/action/stop")); time.sleep(0.3); ok(c.post("/api/printer/action/refresh")); time.sleep(0.5)
r = ok(c.post("/api/queue/confirm", json={"plate_checked": True}))
print("Warteschlange gestartet:", r["started"]["name"] if r.get("started") else None)
pj = ok(c.get("/api/printer/job"))
print("Auftragsbild nach Warteschlangen-Start:", pj)
assert pj["job"] == job["id"], "Auftragsbild muss nach Start aus der Warteschlange den Auftrag kennen"
r = c.post(f"/api/printer/send/{job['id']}", json={"start": True})
assert r.status_code >= 400, "Direktstart ohne Bestätigung muss abgelehnt werden"
st2 = ok(c.get("/api/stats"))
print("Statistik:", st2["prints"], "Drucke,", st2["grams"], "g,", st2["cost"], "€")
extra()


mushroom_warning()


def second_printer():
    """Zweiter Drucker (Klipper/Moonraker-Simulator): eigene Warteschlange, Start nur mit Bestätigung, Fertig-Erkennung."""
    import subprocess
    sim = subprocess.Popen([sys.executable, str(Path(__file__).parent / "mock_moonraker.py")])
    try:
        time.sleep(2)
        t = ok(c.post("/api/printer/test", json={"type": "moonraker", "host": "127.0.0.1"}))
        print("Verbindungstest Moonraker:", t)
        assert t["ok"], t
        st0 = ok(c.get("/api/state"))
        plist = [p for p in st0["printers"]] or []
        if not any(p.get("id") == "centauri-carbon" for p in plist):
            plist.append({"id": "centauri-carbon", "name": "Centauri Carbon", "type": "sdcp", "host": "127.0.0.1", "vendor": "Elegoo",
                          "machine": st0["machine"]})
        plist.append({"name": "Voron Test", "type": "moonraker", "host": "127.0.0.1", "vendor": "Voron", "machine": "Voron 2.4 350 0.4 nozzle"})
        st1 = ok(c.put("/api/state", json={"printers": plist, "active_printer": "voron-test"}))
        print("Drucker:", [(p["id"], p["type"]) for p in st1["printer_list"]], "aktiv:", st1["active_printer"], "Profil:", st1["machine"])
        assert st1["active_printer"] == "voron-test" and st1["machine"].startswith("Voron")
        procs = ok(c.get("/api/presets/process", params={"machine": st1["machine"]}))
        fils = ok(c.get("/api/presets/filament", params={"machine": st1["machine"]}))
        print("Voron-Profile:", len(procs), "Prozess,", len(fils), "Filament")
        assert procs and fils
        time.sleep(4)
        s2 = ok(c.get("/api/printer/status"))
        print("Status Voron:", s2.get("name"), s2["state"], s2.get("nozzle"))
        assert s2["connected"] and s2["type"] == "moonraker"
        fl = ok(c.get("/api/printer/filaments"))
        print("Filamente Voron (keine gemeldet):", fl)
        assert fl["slots"] == [] and s2["caps"].get("filaments"), fl
        mm = ok(c.post("/api/models", files={"file": ("wuerfel.stl", open(stl_path, "rb").read(), "application/octet-stream")}))[0] if False else None
        jb = ok(c.post("/api/slice", json={"objects": [{"id": m1["id"], "matrix": mat(175, 175)}], "machine": st1["machine"],
                                          "process": procs[0]["name"], "filament": fils[0]["name"]}))
        for _ in range(600):
            jv = ok(c.get(f"/api/jobs/{jb['id']}"))
            if jv["status"] in ("fertig", "fehler"):
                break
            time.sleep(0.5)
        assert jv["status"] == "fertig", jv.get("error")
        q = ok(c.post("/api/queue", json={"jobs": [jb["id"]]}))
        assert len(q["items"]) == 1 and q["printer"] == "voron-test", q
        r = c.post("/api/queue/confirm", json={"plate_checked": False})
        assert r.status_code == 400, "Start ohne Bestätigung darf nicht gehen"
        r = ok(c.post("/api/queue/confirm", json={"plate_checked": True}))
        assert r["started"], r
        for _ in range(30):
            time.sleep(1)
            q = ok(c.get("/api/queue"))
            if q["awaiting_clear"]:
                break
        print("Voron fertig erkannt:", q["awaiting_clear"], q["note"], [i["status"] for i in q["items"]])
        assert q["awaiting_clear"] and q["items"][0]["status"] == "fertig"
        # Elegoo-Warteschlange ist davon getrennt
        st2 = ok(c.put("/api/state", json={"active_printer": "centauri-carbon"}))
        assert st2["machine"].startswith("Elegoo"), st2["machine"]
        qe = ok(c.get("/api/queue"))
        assert all(i.get("printer") == "centauri-carbon" for i in qe["items"]), qe
        print("Zurück auf Elegoo:", st2["machine"], "| Warteschlange Elegoo:", len(qe["items"]))
    finally:
        sim.terminate()


def delete_slices():
    q = ok(c.get("/api/queue"))
    queued = [i["job"] for i in q["items"] if i["status"] in ("wartet", "startet", "druckt")]
    if queued:
        r = c.delete(f"/api/jobs/{queued[0]}")
        assert r.status_code == 400, "Auftrag in der Warteschlange darf nicht gelöscht werden"
    n0 = len(ok(c.get("/api/jobs")))
    r = ok(c.post("/api/jobs/delete", json={"all": True}))
    n1 = len(ok(c.get("/api/jobs")))
    print("Slices löschen:", n0, "→", n1, r)
    assert n1 == r["skipped"] and r["deleted"] == n0 - n1
    h = ok(c.delete("/api/stats/history"))
    print("Verlauf geleert:", h["prints"], "Drucke übrig (laufende bleiben)")


def nas():
    roots = ok(c.get("/api/nas"))["entries"]
    print("NAS-Wurzeln:", [r["name"] for r in roots])
    for bad in ("share/../..", "share/../../etc", "etc"):
        r = c.get("/api/nas", params={"path": bad})
        assert r.status_code in (400, 404), (bad, r.status_code)
    r = c.post("/api/nas/load", json={"path": "share/../../etc/passwd"})
    assert r.status_code in (400, 404), r.status_code
    for path, body in (("mkdir", {"dir": "share/..", "name": "x"}), ("mkdir", {"dir": "share", "name": ".."}),
                       ("save", {"dir": "share/../..", "export": "x.stl"}), ("save", {"dir": "share"})):
        r = c.post(f"/api/nas/{path}", json=body)
        assert r.status_code in (400, 404), (path, body, r.status_code)
    # G-Code aufs NAS und zurück: wird ein fertiger Auftrag, startet aber nichts
    done = [j for j in ok(c.get("/api/jobs")) if j["status"] == "fertig"]
    if done and any(r["name"] == "share" for r in roots):
        r = c.post("/api/nas/save", json={"dir": "share", "job": done[0]["id"], "name": "nas-test.gcode", "overwrite": True})
        if r.status_code == 200:
            back = ok(c.post("/api/nas/load", json={"path": "share/nas-test.gcode"}))
            j = back["job"]
            assert j["status"] == "fertig" and j["result"]["layers"] > 0 and j["result"].get("imported"), j
            assert "nas-test.gcode" in [e["name"] for e in ok(c.get("/api/nas", params={"path": "share"}))["entries"]]
            ok(c.delete(f"/api/jobs/{j['id']}"))
            print("G-Code vom NAS geladen:", j["name"], j["result"]["layers"], "Schichten, Drucker:", j["result"].get("machine"))


def settings_text():
    """Einstellungen als Text: Export ohne Zugangsdaten, Import nur gültiger Werte, nichts wird gespeichert."""
    sel = {"machine": st["machine"], "process": proc, "filament": fil, "filaments": [fil],
           "overrides": {"process": {"wall_loops": "4"}}}
    ex = ok(c.post("/api/settings-text/export", json=sel))
    assert "orca-mobile-settings v1" in ex["text"] and "wall_loops = 4" in ex["text"] and "printhost_apikey" not in ex["text"]
    assert c.get("/" + ex["url"]).status_code == 200
    same = ok(c.post("/api/settings-text/parse", json={**sel, "text": ex["text"]}))
    assert not same["changes"] and not same["errors"], same
    r = ok(c.post("/api/settings-text/parse", json={**sel, "text": "[process]\nwall_loops = 3\nsparse_infill_density = 500%\nfoo_bar = 1"}))
    assert [x["key"] for x in r["changes"]] == ["wall_loops"] and r["errors"][0]["key"] == "sparse_infill_density", r
    assert c.post("/api/settings-text/parse", json={**sel, "text": " "}).status_code == 400
    done = [j for j in ok(c.get("/api/jobs")) if j["status"] == "fertig" and not j["result"].get("imported")]
    if done:
        t = ok(c.post(f"/api/jobs/{done[0]['id']}/settings-text", json={"purpose": "Testzweck"}))["text"]
        if True:
            assert "## Teile auf der Platte" in t and "Testzweck" in t and "fertigen Slice" in t, t[:800]
    print("Einstellungen als Text: Export/Import OK")


def reopen():
    """Fertigen Slice neu bearbeiten: Platte + Auswahl werden mitgespeichert, Name wird hochgezählt, nichts startet."""
    m = ok(c.post("/api/models", files={"file": ("reopen_wuerfel.stl", cube_stl(), "application/octet-stream")}))[0]
    snap = {"uid": 1, "id": m["id"], "name": m["name"], "x": 128, "y": 128, "rx": 0, "ry": 0, "rz": 0, "s": 1, "plate": 0}
    jb = ok(c.post("/api/slice", json={"objects": [{"id": m["id"], "matrix": mat(128, 128)}], "machine": st["machine"], "process": proc,
                                      "filament": fil, "name": "Reopen Test",
                                      "restore": {"plate": [snap], "edits": {"process": {"wall_loops": "4"}, "machine": {}, "filament": {}},
                                                  "state": {"machine": st["machine"], "process": proc, "filament": fil}}}))
    for _ in range(1200):
        jw = ok(c.get(f"/api/jobs/{jb['id']}"))
        if jw["status"] in ("fertig", "fehler"):
            break
        time.sleep(0.5)
    assert jw["status"] == "fertig", jw.get("error")
    assert jw["reopenable"]
    r = ok(c.get(f"/api/jobs/{jb['id']}/restore"))
    assert r["restore"]["plate"][0]["id"] == m["id"] and r["restore"]["edits"]["process"]["wall_loops"] == "4", r
    assert r["name"] == "Reopen Test" and r["suggested"] == "Reopen Test 1" and not r["missing"], r
    assert [x for x in ok(c.get("/api/jobs")) if x["id"] == jb["id"]][0]["reopenable"]
    # ältere Aufträge ohne gespeicherte Platte: klare Meldung statt Fehler
    old = [j for j in ok(c.get("/api/jobs")) if not j["reopenable"]]
    if old:
        assert c.get(f"/api/jobs/{old[0]['id']}/restore").status_code == 404
    assert c.get("/api/jobs/gibtsnicht/restore").status_code == 404
    print("Auftrag neu bearbeiten: OK, Vorschlag", r["suggested"])


settings_text()
reopen()
nas()
keepout()
object_tools()
project_features()
if not REAL:
    second_printer()
    delete_slices()
print("ALLE TESTS OK")
