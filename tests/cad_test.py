"""Test für das Add-on Orca CAD (API, Fehlbedienung, Verknüpfung mit Orca Server).
python3 tests/cad_test.py http://127.0.0.1:8767 [--orca http://127.0.0.1:8766]
--orca: URL des Orca Servers, wie der Test ihn erreicht. Orca CAD selbst schickt an die Adresse, die es gefunden hat."""
import struct
import sys

import httpx

CAD = sys.argv[1].rstrip("/")
ORCA = sys.argv[sys.argv.index("--orca") + 1].rstrip("/") if "--orca" in sys.argv else None
c = httpx.Client(timeout=120)
fails = []


def check(cond, msg):
    print(("OK  " if cond else "FEHLER ") + msg)
    if not cond:
        fails.append(msg)


def stl_info(data: bytes):
    n = struct.unpack_from("<I", data, 80)[0]
    assert 84 + n * 50 == len(data), "STL-Länge passt nicht"
    vol, cols = 0.0, set()
    for i in range(n):
        o = 84 + i * 50
        v = struct.unpack_from("<9f", data, o + 12)
        a, b, d = v[0:3], v[3:6], v[6:9]
        vol += (a[0] * (b[1] * d[2] - b[2] * d[1]) - a[1] * (b[0] * d[2] - b[2] * d[0]) + a[2] * (b[0] * d[1] - b[1] * d[0])) / 6
        cols.add(struct.unpack_from("<H", data, o + 48)[0])
    return n, vol, cols


def bad(method, path, expect=400, **kw):
    r = c.request(method, CAD + path, **kw)
    ok = r.status_code == expect and "detail" in r.json() and len(r.json()["detail"]) > 5
    check(ok, f"Fehlbedienung {method} {path} → {r.status_code} „{r.json().get('detail', '')[:70]}“")


# ---------------------------------------------------------------- Grundlagen
info = c.get(CAD + "/api/info").json()
check(info["name"] == "Orca CAD", f"Info: {info}")
check(c.get(CAD + "/").status_code == 200, "Oberfläche wird ausgeliefert")

KINDS = {"box": {"sx": 20, "sy": 10, "sz": 5, "r": 2}, "cylinder": {}, "cone": {"top": 0.5}, "sphere": {}, "tube": {"wall": 2},
         "torus": {}, "wedge": {}, "pyramid": {}, "polygon": {"n": 8}, "arc": {"angle": 270}, "text": {"text": "Orca äöü"},
         "sketch": {"pts": [[0, 0], [20, 0], [20, 10], [10, 15], [0, 10]], "sz": 4}}
for k, p in KINDS.items():
    r = c.post(CAD + "/api/shape", json={"kind": k, "p": p})
    ok = r.status_code == 200
    n, vol, _ = stl_info(r.content) if ok else (0, 0, 0)
    check(ok and n > 4 and vol > 1, f"Form {k}: {n} Dreiecke, {vol:.0f} mm³")

# Würfel 20³ minus Bohrung Ø6 → Volumen
r = c.post(CAD + "/api/preview", json={"shapes": [
    {"kind": "box", "p": {"sx": 20, "sy": 20, "sz": 20}, "pos": [0, 0, 10]},
    {"kind": "cylinder", "hole": True, "p": {"sx": 6, "sy": 6, "sz": 30}, "pos": [0, 0, 10]}]})
n, vol, cols = stl_info(r.content)
check(abs(vol - (8000 - 3.14159 * 9 * 20)) < 15, f"Körper minus Loch: {vol:.0f} mm³ (erwartet ≈ {8000 - 565:.0f})")
# Zwei Farben, gedreht, Gruppe mit eigenem Loch, das außen nicht schneidet
r = c.post(CAD + "/api/preview", json={"shapes": [
    {"kind": "box", "p": {"sx": 10, "sy": 10, "sz": 10}, "pos": [30, 0, 5], "color": 1},
    {"kind": "group", "pos": [0, 0, 0], "rot": [0, 0, 45], "color": 0, "children": [
        {"kind": "box", "p": {"sx": 10, "sy": 10, "sz": 10}, "pos": [0, 0, 5], "color": 2},
        {"kind": "box", "hole": True, "p": {"sx": 4, "sy": 4, "sz": 20}, "pos": [0, 0, 5]}]},
    ]})
n, vol, cols = stl_info(r.content)
check(cols == {1, 2} and abs(vol - (1000 + 1000 - 160)) < 2, f"Farben {sorted(cols)}, Gruppen-Loch nur in der Gruppe: {vol:.0f} mm³")

# ---------------------------------------------------------------- Vorlagen
tpls = c.get(CAD + "/api/templates").json()
check(len(tpls) >= 6, f"{len(tpls)} Vorlagen")
for t in tpls:
    sh = c.post(f"{CAD}/api/templates/{t['id']}", json={"params": {}}).json()["shapes"]
    r = c.post(CAD + "/api/preview", json={"shapes": [{"kind": "group", "children": sh, "pos": [0, 0, 0], "rot": [0, 0, 0]}]})
    n, vol, _ = stl_info(r.content) if r.status_code == 200 else (0, 0, 0)
    check(r.status_code == 200 and vol > 50, f"Vorlage {t['name']}: {len(sh)} Formen, {vol:.0f} mm³")
    # Extremwerte der Regler
    for side in ("min", "max"):
        params = {d["k"]: d[side] for d in t["params"] if d["type"] == "num"}
        rr = c.post(f"{CAD}/api/templates/{t['id']}", json={"params": params})
        if rr.status_code == 200:
            rr = c.post(CAD + "/api/preview", json={"shapes": [{"kind": "group", "children": rr.json()["shapes"]}]})
        check(rr.status_code in (200, 400) and (rr.status_code == 200 or "detail" in rr.json()), f"Vorlage {t['id']} Regler alle {side}: {rr.status_code}")

# ---------------------------------------------------------------- Fehlbedienung
bad("POST", "/api/shape", json={"kind": "dodekaeder", "p": {}})
bad("POST", "/api/shape", json={"kind": "text", "p": {"text": "   "}})
bad("POST", "/api/shape", json={"kind": "box", "p": {"sx": "viel"}})
bad("POST", "/api/shape", json={"kind": "sketch", "p": {"pts": [[0, 0], [1, 1]]}})
bad("POST", "/api/shape", json={"kind": "mesh", "p": {"ref": "../../etc/passwd"}})
bad("POST", "/api/preview", json={"shapes": [{"kind": "cylinder", "hole": True, "pos": [0, 0, 0]}]})
bad("POST", "/api/preview", json={"shapes": "nix"})
bad("POST", "/api/preview", json={"shapes": [{"kind": "box"}] * 500})
bad("POST", "/api/templates/gibtsnicht", expect=404, json={})
bad("POST", "/api/templates/spacer", json={"params": {"D": 5, "d": 5}})
bad("GET", "/api/designs/X..Y")
bad("GET", "/api/designs/abcdef123456", expect=404)
bad("POST", "/api/meshes", files={"file": ("x.txt", b"hallo")})
bad("POST", "/api/meshes", files={"file": ("leer.stl", b"")})
# offenes Netz (ein einzelnes Dreieck)
one = b"\0" * 80 + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 10, 0, 0, 0, 10, 0, 0)
bad("POST", "/api/meshes", files={"file": ("offen.stl", one)})

# ---------------------------------------------------------------- Entwürfe & STL
d = c.post(CAD + "/api/designs", json={"name": "Test"}).json()
shapes = [{"kind": "box", "p": {"sx": 20, "sy": 20, "sz": 20}, "pos": [0, 0, 10], "rot": [0, 0, 0], "color": 2}]
check(c.put(f"{CAD}/api/designs/{d['id']}", json={"name": "Test 2", "shapes": shapes}).status_code == 200, "Entwurf speichern")
check(c.get(f"{CAD}/api/designs/{d['id']}").json()["name"] == "Test 2", "Entwurf laden")
c.put(f"{CAD}/api/designs/{d['id']}", json={"name": "Test 2", "shapes": shapes, "base": [], "hist": {"undo": [[], shapes], "redo": ["kaputt"]}})
dd = c.get(f"{CAD}/api/designs/{d['id']}").json()
check(dd["hist"]["undo"] == [[], shapes] and dd["hist"]["redo"] == [] and dd["base"] == [], "Rückgängig-Verlauf und gesendeter Stand werden gespeichert")
check(any(x["id"] == d["id"] for x in c.get(CAD + "/api/designs").json()), "Entwurf in der Liste")
cube = c.post(CAD + "/api/preview", json={"shapes": shapes}).content
m = c.post(CAD + "/api/meshes", files={"file": ("w.stl", cube)})
check(m.status_code == 200 and abs(m.json()["size"][0] - 20) < 0.01, "STL in den Editor laden")
r = c.post(CAD + "/api/shape", json=m.json()["shape"])
check(r.status_code == 200 and abs(stl_info(r.content)[1] - 8000) < 1, "übernommenes Modell als Form")
e = c.post(CAD + "/api/export", json={"shapes": shapes, "name": "Würfel"}).json()
check(c.get(f"{CAD}/{e['url']}").status_code == 200, "STL-Export herunterladen")

# ---------------------------------------------------------------- Verknüpfung mit Orca Server
if ORCA:
    st = c.get(ORCA + "/api/cad").json()
    check(st.get("available") is True, f"Orca findet Orca CAD: {st}")
    found = c.get(CAD + "/api/orca").json()
    check(len(found) >= 1, f"Orca CAD findet Orca Server: {[f['name'] for f in found]}")
    c.get(ORCA + "/api/cad/inbox")  # leeren
    two = [{"kind": "box", "p": {"sx": 20, "sy": 20, "sz": 4}, "pos": [0, 0, 2], "color": 1},
           {"kind": "text", "p": {"text": "Hi", "h": 8, "sz": 1}, "pos": [0, 0, 4.5], "color": 2}]
    r = c.post(CAD + "/api/send", json={"shapes": two, "name": "Schild Test", "design": d["id"], "orca": found[0]["url"], "replace": "obj-123"})
    check(r.status_code == 200 and r.json()["colors"] == [1, 2], f"An Orca senden: {r.status_code} {r.text[:120]}")
    inbox = c.get(ORCA + "/api/cad/inbox").json()
    check(len(inbox) == 1 and inbox[0]["replace"] == "obj-123", "Teil liegt im Orca-Eingang")
    if inbox:
        info = inbox[0]["info"]
        check(info["name"] == "Schild Test" and info["painted"] and info["colors_used"] == [2] and info.get("cad_design") == d["id"],
              f"Orca: Name, Bemalung (Farbe 2), Entwurf gemerkt: {info}")
        check(c.get(ORCA + "/api/cad/inbox").json() == [], "Eingang danach leer")
        ed = c.post(ORCA + "/api/cad/edit", json={"id": info["id"]}).json()
        check(ed.get("design") == d["id"], "„Im CAD bearbeiten“ öffnet den ursprünglichen Entwurf")
        # fremdes Modell (nicht aus CAD) → wird an CAD übergeben
        up = c.post(ORCA + "/api/models", files={"file": ("wuerfel.stl", cube)}).json()[0]
        ed = c.post(ORCA + "/api/cad/edit", json={"id": up["id"], "name": "Würfel"}).json()
        dd = c.get(f"{CAD}/api/designs/{ed.get('design', 'x' * 12)}").json()
        check(dd.get("shapes", [{}])[0].get("kind") == "mesh", "Modell der Platte wird im CAD zum Bearbeiten übernommen")
    r = c.post(CAD + "/api/send", json={"shapes": two, "orca": "http://evil.example:1"})
    check(r.status_code == 400, "Senden nur an bekannte Orca Server")
    r = c.post(ORCA + "/api/cad/inbox", files={"file": ("x.stl", b"kaputt")})
    check(r.status_code == 400, "Orca-Eingang lehnt kaputte Dateien ab")

c.delete(f"{CAD}/api/designs/{d['id']}")
print(f"\n{len(fails)} Fehler" if fails else "\nAlles OK")
sys.exit(1 if fails else 0)
