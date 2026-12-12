#!/usr/bin/env python3
"""Belastungs- und Fehlbedienungstest der API (mit echter Orca-CLI sinnvoll).

Aufruf: python3 stress_test.py http://127.0.0.1:8765
Prüft: viele Modelle + Farben auf einer Platte, parallele Slices, Modell-Cache-Verdrängung, kaputte Dateien,
falsche Eingaben (müssen 4xx statt 500 liefern), Platte zu voll / Teil außerhalb, Warteschlange ohne Bestätigung.
Sammelt alle Befunde und endet mit Exit 1, wenn etwas nicht stimmt.
"""
import concurrent.futures as cf
import json
import math
import struct
import sys
import time

import httpx

BASE = sys.argv[1]
CLOUD_MOCK = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--cloud-mock=")), None)
c = httpx.Client(base_url=BASE, timeout=300)
problems: list[str] = []


def check(name):
    def deco(fn):
        t = time.time()
        try:
            fn()
            print(f"✔ {name} ({time.time() - t:.1f} s)")
        except Exception as ex:  # noqa: BLE001
            problems.append(f"{name}: {ex}")
            print(f"✘ {name}: {ex}")
        return fn
    return deco


def j(r, *ok_codes):
    codes = ok_codes or (200,)
    if r.status_code not in codes:
        raise AssertionError(f"{r.request.method} {r.request.url.path} → {r.status_code} {r.text[:300]}")
    return r.json() if "json" in r.headers.get("content-type", "") else r


def user_error(r, what):
    """Bedienfehler: erwartet 4xx mit verständlichem Text, kein 500/Absturz."""
    if not 400 <= r.status_code < 500:
        raise AssertionError(f"{what}: erwartet 4xx, bekam {r.status_code} {r.text[:200]}")
    d = r.json().get("detail", "")
    if not isinstance(d, str) or len(d) < 5:
        raise AssertionError(f"{what}: Fehlermeldung unklar: {d!r}")
    return d


def stl(v, f):
    b = b"\0" * 80 + struct.pack("<I", len(f))
    for t in f:
        b += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v[i]) for i in t) + b"\0\0"
    return b


def box(sx, sy, sz):
    v = [(0, 0, 0), (sx, 0, 0), (sx, sy, 0), (0, sy, 0), (0, 0, sz), (sx, 0, sz), (sx, sy, sz), (0, sy, sz)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return stl(v, f)


def cylinder(r, h, n=48):
    v = [(0, 0, 0), (0, 0, h)]
    for z in (0, h):
        v += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
    f = []
    for i in range(n):
        a, b = 2 + i, 2 + (i + 1) % n
        A, B = a + n, b + n
        f += [(0, b, a), (1, A, B), (a, b, B), (a, B, A)]
    return stl(v, f)


def upload(name, data):
    return j(c.post("/api/models", files={"file": (name, data, "application/octet-stream")}))[0]


def mat(x, y, z=0.0, s=1.0):
    return [s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0, x, y, z, 1]


def wait(jid, limit=600):
    t = time.time()
    while time.time() - t < limit:
        r = j(c.get(f"/api/jobs/{jid}"))
        if r["status"] in ("fertig", "fehler"):
            return r
        time.sleep(0.5)
    raise AssertionError(f"Job {jid} hängt seit {limit} s im Status {r['status']}")


st = j(c.get("/api/state"))
procs = j(c.get("/api/presets/process", params={"machine": st["machine"]}))
fils = j(c.get("/api/presets/filament", params={"machine": st["machine"]}))
PROC = next(p["name"] for p in procs if "0.20mm Standard" in p["name"])
FIL = next(p["name"] for p in fils if "PLA" in p["name"])
BASE_REQ = {"machine": st["machine"], "process": PROC, "filament": FIL, "bed_type": "Textured PEI Plate"}
COLORS = ["#FFFFFF", "#E53935", "#1E88E5", "#43A047"]
FILS4 = [{"name": FIL, "color": col} for col in COLORS]
print("Profile:", st["machine"], "|", PROC, "|", FIL)

models = {}


@check("Uploads: 12 Modelle parallel (Würfel, Zylinder, Umlaute/Sonderzeichen im Namen)")
def _():
    files = [(f"Würfel #{i} & Co (v{i}).stl", box(12 + i, 12, 8 + i)) for i in range(8)]
    files += [(f"Zylinder_{i}.STL", cylinder(6 + i, 15)) for i in range(4)]
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda nf: upload(*nf), files))
    for (n, _d), m in zip(files, res):
        models[n] = m
    assert len({m["id"] for m in res}) == 12, "IDs doppelt"


@check("12 Modelle, 4 Farben, Objekt-Einstellungen auf einer Platte (Cache hält nur 6 → Nachladen von Platte)")
def _():
    objs = []
    for k, m in enumerate(models.values()):
        objs.append({"id": m["id"], "matrix": mat(40 + (k % 4) * 45, 40 + (k // 4) * 50), "extruder": k % 4 + 1,
                     "settings": {"wall_loops": "3"} if k % 3 == 0 else {}})
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": objs, "filaments": FILS4}))["id"])
    assert r["status"] == "fertig", r.get("error")
    used = r["result"].get("used_tools")
    assert used == [0, 1, 2, 3], f"Farben nicht alle benutzt: {used}"
    pv = j(c.get(f"/api/jobs/{r['id']}/preview"))
    assert len(pv.content) > 1000, "Vorschau leer"


@check("Teile ganz am Rand (alle 4 Ecken, 5 mm Abstand) → werden gesliced und landen exakt dort")
def _():
    m = upload("rand.stl", box(10, 10, 10))
    pos = [(10, 10), (246, 32), (10, 246), (246, 246)]   # vorne rechts liegt beim CC die Sperrfläche
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(x, y)} for x, y in pos]}))["id"])
    assert r["status"] == "fertig", r.get("error")
    g = j(c.get(f"/api/jobs/{r['id']}/gcode")).text
    centers = sorted(l.split("CENTER=")[1].split()[0] for l in g.splitlines() if l.startswith("EXCLUDE_OBJECT_DEFINE"))
    assert centers == sorted(f"{x},{y}" for x, y in pos), centers
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(250, 8)}]}))["id"])
    assert r["status"] == "fehler" and "gesperrten Bereich" in r["error"], r.get("error")


@check("5 Slices gleichzeitig abschicken → alle fertig, keiner hängt")
def _():
    ids = list(models.values())
    jobs = []
    for k in range(5):
        req = {**BASE_REQ, "objects": [{"id": ids[k]["id"], "matrix": mat(128, 128)}], "name": f"Parallel {k}"}
        jobs.append(j(c.post("/api/slice", json=req))["id"])
    for jid in jobs:
        r = wait(jid)
        assert r["status"] == "fertig", f"{jid}: {r.get('error')}"


@check("Teil außerhalb der Platte → verständliche Fehlermeldung")
def _():
    m = next(iter(models.values()))
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(-50, 128)}]}))["id"])
    assert r["status"] == "fehler", "Slice hätte scheitern müssen"
    assert r.get("error") and len(r["error"]) > 10, r.get("error")
    print("   Meldung:", r["error"][:160])


@check("Riesiges Teil (größer als Bauraum) → Fehler statt Hänger")
def _():
    big = upload("riesig.stl", box(400, 400, 20))
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": big["id"], "matrix": mat(128, 128)}]}))["id"])
    assert r["status"] == "fehler", "Slice hätte scheitern müssen"
    print("   Meldung:", (r.get("error") or "")[:160])


@check("Zwei Teile überlappend → verständliche Meldung statt Fehlercode")
def _():
    ms = list(models.values())
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": ms[0]["id"], "matrix": mat(128, 128)},
                                                                    {"id": ms[1]["id"], "matrix": mat(130, 130)}]}))["id"])
    if r["status"] == "fehler":
        assert "Code" not in r["error"].split("\n")[0], r["error"][:160]
    print("   Status:", r["status"], (r.get("error") or "")[:120])


@check("Extruder-Nummer größer als Filamentanzahl → kein Absturz")
def _():
    m = next(iter(models.values()))
    r = c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(128, 128), "extruder": 7}],
                                   "filaments": FILS4[:2]})
    if r.status_code == 200:
        rr = wait(r.json()["id"])
        assert rr["status"] == "fertig" or rr.get("error"), rr
        print("   Status:", rr["status"], (rr.get("error") or "")[:120])
    else:
        print("   abgewiesen:", user_error(r, "Extruder 7"))


@check("Skalierung 0 / NaN in der Matrix → abweisen statt 500")
def _():
    m = next(iter(models.values()))
    for bad, what in ((mat(128, 128, s=0), "Skalierung 0"), ([float("nan")] * 16, "NaN")):
        try:
            r = c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": bad}]})
        except ValueError:
            continue  # NaN lässt sich gar nicht als JSON senden – vom Client schon verhindert
        if r.status_code == 200:
            rr = wait(r.json()["id"])
            assert rr["status"] == "fehler" and rr.get("error"), f"{what}: {rr['status']}"
        else:
            user_error(r, what)


@check("Bedienfehler beim Upload: leer, Müll, falsche Endung, kaputtes 3MF, 0-Dreiecke")
def _():
    cases = [("leer.stl", b""), ("muell.stl", b"\x00\x01garbage" * 10), ("bild.jpg", b"\xff\xd8\xff" + b"0" * 100),
             ("kaputt.3mf", b"PK\x03\x04kaputt"), ("kaputt.step", b"ISO-10303-21;\nkaputt"), ("null.stl", b"\0" * 80 + struct.pack("<I", 0)),
             ("text.obj", b"das ist kein obj")]
    for n, d in cases:
        r = c.post("/api/models", files={"file": (n, d, "application/octet-stream")})
        user_error(r, n)


@check("Bedienfehler beim Slicen: leere Platte, fehlendes Profil, unbekanntes Modell, unbekannte Profile")
def _():
    m = next(iter(models.values()))
    user_error(c.post("/api/slice", json={**BASE_REQ, "objects": []}), "leere Platte")
    user_error(c.post("/api/slice", json={**BASE_REQ, "process": "", "objects": [{"id": m["id"], "matrix": mat(128, 128)}]}), "ohne Prozess")
    user_error(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": "gibtsnicht", "matrix": mat(128, 128)}]}), "unbekanntes Modell")
    r = c.post("/api/slice", json={**BASE_REQ, "process": "Fantasieprofil", "objects": [{"id": m["id"], "matrix": mat(128, 128)}]})
    if r.status_code == 200:
        rr = wait(r.json()["id"])
        assert rr["status"] == "fehler" and rr.get("error"), rr["status"]
    else:
        user_error(r, "unbekanntes Profil")
    user_error(c.post("/api/slice", json={**BASE_REQ, "objects": [{"matrix": mat(128, 128)}]}), "Objekt ohne id")


@check("Bedienfehler Werkzeuge: leerer Text, Boolesch ohne Überlappung, Teilen eines Stücks, unbekannte Form")
def _():
    user_error(c.post("/api/models/text", json={"text": "", "height": 10, "depth": 2}), "leerer Text")
    user_error(c.post("/api/models/primitive", json={"kind": "dodekaeder", "x": 10, "y": 10, "z": 10}), "unbekannte Form")
    r = c.post("/api/models/primitive", json={"kind": "cube", "x": 0, "y": 10, "z": 10})
    if r.status_code == 200:
        assert min(r.json()["size"]) > 0, "Würfel mit Größe 0 angelegt"
    else:
        user_error(r, "Würfel mit Größe 0")
    m = next(iter(models.values()))
    r = c.post(f"/api/models/{m['id']}/split", json={})
    if r.status_code == 200:
        assert len(r.json().get("parts", r.json())) >= 1
    else:
        user_error(r, "Teilen eines Stücks")
    ms = list(models.values())
    I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
    r = c.post("/api/models/boolean", json={"a": ms[0]["id"], "b": ms[1]["id"], "op": "intersect",
                                            "ma": I + [0, 0, 0, 1], "mb": I + [500, 0, 0, 1]})
    user_error(r, "Schnittmenge ohne Überlappung")
    user_error(c.post("/api/models/gibtsnicht/simplify", json={}), "unbekanntes Modell vereinfachen")
    user_error(c.put("/api/models/gibtsnicht/paint", content=b"\0\1"), "unbekanntes Modell bemalen")
    user_error(c.put(f"/api/models/{m['id']}/paint", content=b"\1" * 3), "Bemalung falsche Länge")


@check("Bedienfehler Projekte/Export/Kalibrierung/Warteschlange")
def _():
    user_error(c.post("/api/export/stl", json={"objects": []}), "STL-Export leer")
    user_error(c.post("/api/export/3mf", json={**BASE_REQ, "objects": []}), "3MF-Export leer")
    user_error(c.post("/api/projects/gibtsnicht/open"), "Projekt unbekannt")
    user_error(c.post("/api/calib/quatsch", json={**BASE_REQ}), "unbekannter Kalibriertest")
    user_error(c.post("/api/calib-apply", json={"filament": "gibtsnicht", "key": "x", "value": 1}), "Kalibrierwert an unbekanntes Filament")
    user_error(c.post("/api/queue", json={"jobs": ["gibtsnicht"]}), "Warteschlange mit unbekanntem Job")
    r = c.post("/api/queue/confirm", json={"plate_checked": False})
    user_error(r, "Start ohne bestätigte Platte")
    user_error(c.get("/api/jobs/gibtsnicht/gcode"), "G-Code unbekannter Job")
    user_error(c.get("/api/exports/../../etc/passwd"), "Pfad-Ausbruch Export") if c.get("/api/exports/../../etc/passwd").status_code != 404 else None


@check("Ungültiger Zustand per PUT /api/state wird abgewiesen oder ignoriert, Server bleibt bedienbar")
def _():
    for bad in ({"active_printer": 12345}, {"printers": "kaputt"}, {"plates": "keine liste"}, {"machine": None}):
        r = c.put("/api/state", json=bad)
        assert r.status_code < 500, f"{bad}: {r.status_code} {r.text[:200]}"
    j(c.put("/api/state", json={"machine": st["machine"], "process": PROC, "filament": FIL, "printers": [],
                                "plates": st.get("plates", [])}))
    j(c.get("/api/state"))


@check("Job löschen, während er slict → wird geschützt; danach löschbar")
def _():
    m = list(models.values())[2]
    jid = j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(128, 128)}]}))["id"]
    r = c.delete(f"/api/jobs/{jid}")
    if r.status_code != 200:
        user_error(r, "laufenden Job löschen")
    wait(jid) if r.status_code != 200 else None
    j(c.delete(f"/api/jobs/{jid}"), 200, 404)


@check("Modell löschen, das auf einer Platte liegt → Slice meldet 'neu laden' statt 500")
def _():
    tmp = upload("weg.stl", box(10, 10, 10))
    j(c.delete(f"/api/models/{tmp['id']}"))
    user_error(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": tmp["id"], "matrix": mat(128, 128)}]}), "gelöschtes Modell")


@check("Server bleibt schnell: /api/info während 3 Slices laufen < 1 s")
def _():
    ms = list(models.values())
    ids = [j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": ms[k]["id"], "matrix": mat(128, 128)}]}))["id"] for k in range(3)]
    worst = 0.0
    for _ in range(10):
        t = time.time()
        j(c.get("/api/info"))
        j(c.get("/api/jobs"))
        worst = max(worst, time.time() - t)
        time.sleep(0.3)
    for jid in ids:
        wait(jid)
    assert worst < 1.0, f"API antwortet träge: {worst:.2f} s"


@check("Eigene Orca-Profile: Bundle, fremder Hersteller, Projekt-3MF, Export→Import, danach slicen")
def _():
    import io, json as _json, zipfile
    def zbytes(files):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for n, d in files.items():
                z.writestr(n, d if isinstance(d, str) else _json.dumps(d))
        return b.getvalue()
    M = st["machine"]
    bundle = zbytes({
        "bundle_structure.json": {"bundle_type": "printer config bundle", "printer_preset_name": "Mein CC"},
        "printer/Mein CC.json": {"name": "Mein CC", "inherits": M, "from": "User", "printer_settings_id": "Mein CC",
                                 "retraction_length": ["0.6"], "version": "2.5.0.0", "user_id": "123"},
        "filament/Mein PLA.json": {"name": "Mein PLA", "inherits": FIL, "from": "User", "filament_settings_id": ["Mein PLA"],
                                   "nozzle_temperature": ["212"], "filament_flow_ratio": ["0.97"], "compatible_printers": ["Mein CC"]},
        "process/Mein 0.2.json": {"name": "Mein 0.2", "inherits": PROC, "from": "User", "print_settings_id": "Mein 0.2",
                                  "wall_loops": "4", "sparse_infill_density": "22%"},
        "process/Kaputt.json": {"name": "Kaputt", "inherits": "Gibt es nicht 0.2mm", "print_settings_id": "Kaputt"},
    })
    r = j(c.post("/api/profiles/import", files={"file": ("Mein CC.orca_printer", bundle, "application/zip")}))
    names = {(x["type"], x["name"]) for x in r["imported"]}
    assert {("machine", "Mein CC"), ("filament", "Mein PLA"), ("process", "Mein 0.2")} <= names, r
    assert any(x["name"] == "Kaputt" for x in r["skipped"]), "unbekanntes Basisprofil nicht gemeldet"
    print("   Bundle:", sorted(n for _, n in names), "| übersprungen:", [x["name"] for x in r["skipped"]])
    # Fremder Hersteller: Bambu-Lab-Drucker (Hersteller wird automatisch geladen)
    r2 = j(c.post("/api/profiles/import", files={"file": ("x1c.json", _json.dumps({"name": "Mein X1C", "inherits": "Bambu Lab X1 Carbon 0.4 nozzle",
                                                                                     "printer_settings_id": "Mein X1C", "z_hop": ["0.6"]}).encode())}))
    assert r2["imported"] and "BBL" in r2["vendors_added"], r2
    assert any(m["name"] == "Bambu Lab X1 Carbon 0.4 nozzle" for m in j(c.get("/api/presets/machine"))), "Bambu-Hersteller nicht geladen"
    # Orca-Projekt: geänderte Profile stecken in project_settings.config
    cfg = {"print_settings_id": "Projekt fein", "filament_settings_id": ["Projekt PLA rot", FIL], "printer_settings_id": M,
           "inherits_group": [PROC, FIL, "", ""], "different_settings_to_system": ["layer_height;wall_loops", "nozzle_temperature", "", ""],
           "layer_height": "0.12", "wall_loops": "3", "nozzle_temperature": ["225", "215"]}
    proj = zbytes({"3D/3dmodel.model": "<model/>", "Metadata/project_settings.config": cfg})
    r3 = j(c.post("/api/profiles/import", files={"file": ("teil.3mf", proj, "application/zip")}))
    got = {x["name"]: x for x in r3["imported"]}
    assert "Projekt fein" in got and "Projekt PLA rot" in got, r3
    pf = j(c.get("/api/presets/process/Projekt fein"))
    assert pf["values"]["layer_height"] == "0.12" and pf["own"].get("wall_loops") == "3", pf["own"]
    ff = j(c.get("/api/presets/filament/Projekt PLA rot"))
    assert ff["values"]["nozzle_temperature"] == ["225"], ff["own"]
    assert r3["select"]["machine"] == M and r3["select"]["filaments"][0] == "Projekt PLA rot", r3["select"]
    # Liste: Filament „Mein PLA“ nur beim passenden Drucker
    lst = [x["name"] for x in j(c.get("/api/presets/filament", params={"machine": "Mein CC"}))]
    assert "Mein PLA" in lst, lst[:5]
    # Export → wieder importieren (Rundreise)
    ex = j(c.get("/api/profiles/export"))
    zb = c.get("/" + ex["url"]).content
    zf = zipfile.ZipFile(io.BytesIO(zb))
    d = _json.loads(zf.read("process/Mein 0.2.json"))
    assert d["print_settings_id"] == "Mein 0.2" and d["inherits"] == PROC and d["wall_loops"] == "4", d
    for t, n in (("process", "Mein 0.2"), ("filament", "Mein PLA"), ("machine", "Mein CC")):
        j(c.delete(f"/api/presets/{t}/{n}"))
    r4 = j(c.post("/api/profiles/import", files={"file": ("export.zip", zb, "application/zip")}))
    assert {"Mein 0.2", "Mein PLA", "Mein CC"} <= {x["name"] for x in r4["imported"]}, r4
    # Mit importierten Profilen slicen
    m = next(iter(models.values()))
    jb = wait(j(c.post("/api/slice", json={"objects": [{"id": m["id"], "matrix": mat(128, 128)}], "machine": "Mein CC",
                                           "process": "Mein 0.2", "filament": "Mein PLA", "bed_type": "Textured PEI Plate"}))["id"])
    assert jb["status"] == "fertig", jb.get("error")
    g = j(c.get(f"/api/jobs/{jb['id']}/gcode")).text
    assert "M104 S212" in g or "M109 S212" in g or "S212" in g, "Temperatur aus importiertem Filament fehlt"
    assert "; wall_loops = 4" in g, "Wände aus importiertem Prozess fehlen"
    # Bedienfehler
    user_error(c.post("/api/profiles/import", files={"file": ("x.json", b"{kaputt")}), "kaputtes JSON")
    user_error(c.post("/api/profiles/import", files={"file": ("x.zip", zbytes({"readme.txt": "hallo"}))}), "ZIP ohne Profile")
    user_error(c.post("/api/profiles/import", files={"file": ("x.json", b'{"foo": 1}')}), "JSON ohne Typ")
    user_error(c.post("/api/profiles/import", files={"file": ("leer.zip", b"")}), "leere Datei")


@check("Slice-Namen: eigener Name (Umlaute), automatischer Name, Umbenennen → Dateiname am Drucker")
def _():
    m = next(iter(models.values()))
    r = wait(j(c.post("/api/slice", json={**BASE_REQ, "name": "Kühlschrank-Halter für Oma #2", "objects": [{"id": m["id"], "matrix": mat(128, 128)}]}))["id"])
    assert r["status"] == "fertig", r.get("error")
    assert r["name"] == "Kühlschrank-Halter für Oma #2" and r["file"] == "Kuehlschrank-Halter fuer Oma_2.gcode", (r["name"], r["file"])
    cd = c.get(f"/api/jobs/{r['id']}/gcode").headers.get("content-disposition", "")
    assert "Kuehlschrank-Halter" in cd, cd
    a = wait(j(c.post("/api/slice", json={**BASE_REQ, "objects": [{"id": m["id"], "matrix": mat(128, 128)}]}))["id"])
    assert "_PLA_" in a["name"] and a["name"].startswith(m["name"]), a["name"]
    print("   automatisch:", a["name"], "→", a["file"])
    pl = wait(j(c.post("/api/slice", json={**BASE_REQ, "plate": 1, "plates": 3, "objects": [{"id": m["id"], "matrix": mat(128, 128)}]}))["id"])
    assert " P2_" in pl["name"], pl["name"]
    rn = j(c.patch(f"/api/jobs/{a['id']}", json={"name": "  Ersatzteil   Spülmaschine  "}))
    assert rn["name"] == "Ersatzteil Spülmaschine" and rn["file"] == "Ersatzteil Spuelmaschine.gcode", rn["file"]
    assert j(c.get(f"/api/jobs/{a['id']}"))["name"] == "Ersatzteil Spülmaschine"
    user_error(c.patch(f"/api/jobs/{a['id']}", json={"name": "   "}), "leerer Name")
    user_error(c.patch(f"/api/jobs/{a['id']}", json={"name": "x" * 81}), "zu langer Name")
    user_error(c.patch("/api/jobs/gibtsnicht", json={"name": "a"}), "unbekannter Job")
    odd = j(c.patch(f"/api/jobs/{a['id']}", json={"name": "../../etc/passwd"}))
    assert "/" not in odd["file"] and not odd["file"].startswith("."), odd["file"]


@check("Orca Cloud (Simulator): Anmeldung, Fehlbedienung, Cloud → Handy, Handy → Cloud mit Konfliktschutz")
def _():
    if not CLOUD_MOCK:
        print("   (übersprungen – ohne --cloud-mock=URL)")
        return
    user_error(c.post("/api/cloud/pull"), "Pull ohne Anmeldung")
    user_error(c.post("/api/cloud/login", json={"email": "test@example.com", "password": "falsch"}), "falsches Passwort")
    user_error(c.post("/api/cloud/login", json={"email": "", "password": ""}), "leere Anmeldung")
    user_error(c.post("/api/cloud/oauth/finish", json={"url": "http://localhost:41172/callback?code=X"}), "OAuth ohne Start")
    # Google-Weg: Start → (Browser) → kopierte Adresse einfügen
    url = j(c.post("/api/cloud/oauth/start", json={"provider": "google"}))["url"]
    assert "code_challenge=" in url and "provider=google" in url and "redirect_to=" in url, url
    user_error(c.post("/api/cloud/oauth/finish", json={"url": "http://localhost:41172/callback?error=access_denied&error_description=abgebrochen"}), "OAuth abgebrochen")
    stt = j(c.post("/api/cloud/oauth/finish", json={"url": "http://localhost:41172/callback?code=CODE123"}))
    assert stt["logged_in"] and stt["email"] == "test@example.com", stt
    j(c.post("/api/cloud/logout"))
    assert not j(c.get("/api/cloud/status"))["logged_in"]
    stt = j(c.post("/api/cloud/login", json={"email": "test@example.com", "password": "geheim123"}))
    assert stt["logged_in"] and "token" not in json.dumps(stt).lower(), stt
    r = j(c.post("/api/cloud/pull"))
    names = {x["name"] for x in r["imported"]}
    assert {"Cloud PLA Silk", "Cloud 0.16 fein"} <= names, r
    f = j(c.get("/api/presets/filament/Cloud PLA Silk"))
    assert f["values"]["nozzle_temperature"] == ["221"] or f["values"]["nozzle_temperature"] == "221" or f["own"].get("nozzle_temperature") in (["221"], "221"), f["own"]
    assert f["own"].get("filament_start_gcode") == ["; Silk\nM900 K0.03"], f["own"].get("filament_start_gcode")
    pr = j(c.get("/api/presets/process/Cloud 0.16 fein"))
    assert pr["values"]["layer_height"] == "0.16" and pr["values"]["seam_position"] == "back", pr["own"]
    # Handy → Cloud: neues Profil hochladen, unverändertes nicht erneut
    vals = dict(j(c.get(f"/api/presets/process/{PROC}"))["values"], wall_loops="5")
    j(c.put("/api/presets/process/Handy Stabil", json={"inherits": PROC, "values": vals, "machine": st["machine"]}))
    pu = j(c.post("/api/cloud/push"))
    assert "Handy Stabil" in pu["pushed"] and "Cloud PLA Silk" not in pu["pushed"], pu
    pushes = httpx.get(CLOUD_MOCK + "/_pushes").json()
    last = next(x for x in pushes if x["name"] == "Handy Stabil")
    assert last["content"]["type"] == "print" and last["content"]["wall_loops"] == "5" and last["content"]["inherits"] == PROC, last
    assert len(last["id"]) == 36 and "original_updated_time" not in last, last
    pu2 = j(c.post("/api/cloud/push"))
    assert not pu2["pushed"], f"unverändert erneut hochgeladen: {pu2}"
    # Cloud-Profil hier ändern → Hochladen mit Versionsprüfung
    fv = dict(f["values"], nozzle_temperature=["224"])
    j(c.put("/api/presets/filament/Cloud PLA Silk", json={"inherits": "Elegoo PLA @ECC", "values": fv, "machine": st["machine"]}))
    pu3 = j(c.post("/api/cloud/push"))
    assert "Cloud PLA Silk" in pu3["pushed"], pu3
    last = [x for x in httpx.get(CLOUD_MOCK + "/_pushes").json() if x["name"] == "Cloud PLA Silk"][-1]
    assert last["original_updated_time"] == "1700000000" and last["content"]["nozzle_temperature"] == "224", last
    assert last["content"]["filament_start_gcode"] == '"; Silk\\nM900 K0.03"', last["content"]["filament_start_gcode"]
    # Konflikt: Cloud hat neueren Stand → kein Überschreiben
    j(c.put("/api/presets/filament/Cloud PLA Silk", json={"inherits": "Elegoo PLA @ECC", "values": dict(fv, nozzle_temperature=["226"]), "machine": st["machine"]}))
    httpx.post(CLOUD_MOCK + "/_touch", json={"id": "11111111-1111-5111-8111-111111111111"})  # am PC geändert
    pu4 = j(c.post("/api/cloud/push"))
    assert not pu4["pushed"] and pu4["conflicts"] and "neueren Stand" in pu4["conflicts"][0]["reason"], pu4
    j(c.post("/api/cloud/logout"))


print()
if problems:
    print(f"{len(problems)} Problem(e):")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("Alles ok ✔")
