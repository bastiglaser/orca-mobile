"""Test für das Add-on Orca CAD (API, Fehlbedienung, Verknüpfung mit Orca Server).
python3 tests/cad_test.py http://127.0.0.1:8768 [--orca http://127.0.0.1:8766]
--orca: URL des Orca Servers, wie der Test ihn erreicht. Orca CAD selbst schickt an die Adresse, die es gefunden hat."""
import struct
import sys
import zlib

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
         "sketch": {"pts": [[0, 0], [20, 0], [20, 10], [10, 15], [0, 10]], "sz": 4},
         "gear": {"n": 24, "m": 1.5, "bore": 5}, "gridfinity": {"ux": 2, "uy": 1, "uh": 3, "div": 2},
         "halfsphere": {}, "star": {"n": 6, "ri": 0.5}, "heart": {}, "slot": {}, "shell": {"wall": 2, "r": 3},
         "countersink": {"d": 3.5, "dk": 7}, "arrow": {"shaft": 0.3},
         "gfbase": {"ux": 2, "uy": 2, "magnets": 1}}
for k, p in KINDS.items():
    r = c.post(CAD + "/api/shape", json={"kind": k, "p": p})
    ok = r.status_code == 200
    n, vol, _ = stl_info(r.content) if ok else (0, 0, 0)
    check(ok and n > 4 and vol > 1, f"Form {k}: {n} Dreiecke, {vol:.0f} mm³")

# Halbkugel Ø20 h10 = halbe Kugel (2094 mm³), Schale 40×30×20 Wand 2 ohne Rundung
r = c.post(CAD + "/api/shape", json={"kind": "halfsphere", "p": {"sx": 20, "sy": 20, "sz": 10}})
check(abs(stl_info(r.content)[1] - 2094) < 40, f"Halbkugel-Volumen {stl_info(r.content)[1]:.0f} ≈ 2094 mm³")
r = c.post(CAD + "/api/shape", json={"kind": "shell", "p": {"sx": 40, "sy": 30, "sz": 20, "wall": 2, "r": 0}})
check(abs(stl_info(r.content)[1] - (24000 - 36 * 26 * 18)) < 5, f"Schalen-Volumen {stl_info(r.content)[1]:.0f} = {24000 - 36 * 26 * 18} mm³")
bad("POST", "/api/shape", json={"kind": "shell", "p": {"sx": 10, "sy": 10, "sz": 10, "wall": 6}})

# Gridfinity: alle Optionen, Stapelrand macht die Box 4,4 mm höher, Grundplatte, Werkzeughalter
full = {"ux": 2, "uy": 1, "uh": 3, "div": 3, "divy": 2, "lip": 1, "magnets": 1, "screws": 1, "label": 1, "scoop": 1}
r = c.post(CAD + "/api/shape", json={"kind": "gridfinity", "p": full})
check(r.status_code == 200 and stl_info(r.content)[1] > 1000, f"Gridfinity mit allen Optionen ({r.status_code})")
for tid, extra, zmax in (("gridfinity", {"lip": 1}, 25.4), ("gridfinity", {"lip": 0}, 21), ("gfbase", {}, 4.65), ("gfbase", {"magnets": 1}, 11.05),
                         ("gfbits", {}, 21), ("gftools", {"lip": 1}, 32.4)):
    r = c.post(CAD + f"/api/templates/{tid}", json={"params": extra})
    ok = r.status_code == 200
    shp = r.json()["shapes"] if ok else []
    pv = c.post(CAD + "/api/preview", json={"shapes": shp}) if ok else None
    zs = [struct.unpack_from("<9f", pv.content, 84 + i * 50 + 12)[2::3] for i in range(struct.unpack_from("<I", pv.content, 80)[0])] if ok else []
    top = max(max(z) for z in zs) if zs else 0
    check(ok and pv.status_code == 200 and abs(top - zmax) < 0.05, f"Vorlage {tid} {extra}: {len(shp)} Formen, Höhe {top:.2f} mm (erwartet {zmax})")
tl = c.get(CAD + "/api/templates").json()
check({t["id"] for t in tl if t.get("folder") == "Gridfinity"} == {"gridfinity", "gfbase", "gfbits", "gftools"}, "Gridfinity-Vorlagen im eigenen Ordner")
bad("POST", "/api/templates/gftools", json={"params": {"uy": 1, "rows": 6, "pitch": 30}})

# Beschriftungsschild: schlicht, keine Löcher, feste Größe, Rahmen, zwei Zeilen, zu klein = Fehler
r = c.post(CAD + "/api/templates/label", json={"params": {"text": "Keller", "text2": "Regal 2", "W": 80, "H": 30, "frame": 1, "bc": 1, "tc": 3}})
shp = r.json()["shapes"] if r.status_code == 200 else []
def _holes(sh):
    return sum(_holes(x.get("children", [])) + (1 if x.get("hole") and not x.get("children") and x.get("kind") != "box" else 0) for x in sh)
pv = c.post(CAD + "/api/preview", json={"shapes": [{"kind": "group", "children": shp}]})
n, vol, cols = stl_info(pv.content) if pv.status_code == 200 else (0, 0, set())
check(r.status_code == 200 and shp[0]["p"]["sx"] == 80 and shp[0]["p"]["sy"] == 30 and _holes(shp) == 0 and cols == {1, 3},
      f"Beschriftungsschild 80×30 mit Rahmen, 2 Zeilen, ohne Bohrung, Farben {sorted(cols)}")
check(vol > 80 * 30 * 2 * 0.95, f"Schild-Volumen {vol:.0f} mm³ (Platte + Schrift + Rahmen)")
bad("POST", "/api/templates/label", json={"params": {"text": "Sehr langer Text", "W": 20, "th": 10}})

# Konstruktion: Schraublöcher (Volumen nach Norm), Drehkörper, Fase/Rundung, Spiegeln
import math
for typ in range(5):
    r = c.post(CAD + "/api/shape", json={"kind": "screw", "p": {"m": 3, "type": typ, "sz": 20, "c": 0.2}})
    check(r.status_code == 200 and stl_info(r.content)[1] > 50, f"Schraubloch M3 Art {typ}: {stl_info(r.content)[1]:.0f} mm³")
r = c.post(CAD + "/api/shape", json={"kind": "screw", "p": {"m": 3, "type": 0, "sz": 20, "c": 0.2}})
check(abs(stl_info(r.content)[1] - math.pi * 1.8 ** 2 * 20) < 3, "M3-Durchgangsloch Ø3,6 (3,4 + Spiel 0,2)")
r = c.post(CAD + "/api/shape", json={"kind": "revolve", "p": {"pts": [[0, 0], [10, 0], [10, 10], [0, 10]], "angle": 360}})
check(abs(stl_info(r.content)[1] - math.pi * 100 * 10) < 15, f"Drehkörper = Zylinder Ø20×10 ({stl_info(r.content)[1]:.0f} mm³)")
bad("POST", "/api/shape", json={"kind": "revolve", "p": {"pts": [[0, 0], [1, 1]]}})
r = c.post(CAD + "/api/shape", json={"kind": "box", "p": {"sx": 20, "sy": 20, "sz": 20, "et": 2, "eb": 2, "ek": 1}})
check(abs(stl_info(r.content)[1] - (8000 - 2 * 4 * 20 * 2 + 0)) < 60, f"Würfel mit Fase 2 mm oben/unten ({stl_info(r.content)[1]:.0f} mm³)")
r = c.post(CAD + "/api/shape", json={"kind": "cylinder", "p": {"sx": 20, "sy": 20, "sz": 20, "et": 3}})
check(stl_info(r.content)[1] < math.pi * 100 * 20 - 20, "Zylinder mit Rundung oben ist kleiner")
r1 = c.post(CAD + "/api/preview", json={"shapes": [{"kind": "wedge", "p": {}, "pos": [10, 0, 10]}]})
r2 = c.post(CAD + "/api/preview", json={"shapes": [{"kind": "wedge", "p": {}, "pos": [10, 0, 10], "mir": [-1, 1, 1]}]})
check(abs(stl_info(r1.content)[1] - stl_info(r2.content)[1]) < 1 and stl_info(r2.content)[1] > 100, "Gespiegelter Keil: gleiches Volumen, Netz bleibt gültig")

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

# ---------------------------------------------------------------- Bild / Logo
def png(w, h, px):  # kleines RGBA-PNG ohne Pillow bauen
    raw = b"".join(b"\0" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


# weißer Hintergrund, rotes Quadrat links, blauer Ring rechts
def logo(x, y):
    if 10 <= x < 40 and 15 <= y < 45:
        return (220, 30, 30, 255)
    if 16 ** 2 < (x - 75) ** 2 + (y - 30) ** 2 < 24 ** 2:
        return (30, 60, 220, 255)
    return (255, 255, 255, 255)


r = c.post(CAD + "/api/images", files={"file": ("logo.png", png(110, 60, logo), "image/png")})
img = r.json() if r.status_code == 200 else {}
check(r.status_code == 200 and len(img.get("colors", [])) == 2, f"Logo hochgeladen, Farben erkannt: {[x['hex'] for x in img.get('colors', [])]}")
check(img.get("w") == 91, f"Logo auf das Motiv zugeschnitten: {img.get('w')} px breit (89 + Rand)")
if img:
    W = img["w"] * 0.5  # 0,5 mm pro Pixel
    one = c.post(CAD + "/api/shape", json={"kind": "image", "p": {"ref": img["ref"], "layer": -1, "sx": W, "sz": 2}})
    n, vol, _ = stl_info(one.content) if one.status_code == 200 else (0, 0, 0)
    sq = (30 * 0.5) ** 2 * 2  # Quadrat 30 px bei 0,5 mm/px, 2 mm dick
    ringv = 3.14159 * ((24 * 0.5) ** 2 - (16 * 0.5) ** 2) * 2
    check(abs(vol - (sq + ringv)) < 0.12 * (sq + ringv), f"Logo einfarbig: {vol:.0f} mm³ (erwartet ≈ {sq + ringv:.0f})")
    lay = [{"kind": "image", "color": i + 1, "p": {"ref": img["ref"], "layer": i, "sx": W, "sz": 2}} for i in range(2)]
    g = {"kind": "group", "img": img["ref"], "p": {"sx": W, "sz": 2}, "color": 0, "pos": [0, 0, 1], "children": lay}
    r = c.post(CAD + "/api/preview", json={"shapes": [g]})
    n, vol2, cols = stl_info(r.content) if r.status_code == 200 else (0, 0, set())
    check(cols == {1, 2} and abs(vol2 - vol) < 0.03 * vol, f"Logo mehrfarbig: Farben {sorted(cols)}, {vol2:.0f} mm³")
    # Logo senkrecht an eine Wand (gedreht 90° um X), erhaben 0,2 mm eingesunken
    wall = {"kind": "box", "p": {"sx": 80, "sy": 4, "sz": 50}, "pos": [0, 0, 25]}
    on = {"kind": "image", "color": 2, "rot": [90, 0, 0], "pos": [0, -2 - 0.8, 25], "p": {"ref": img["ref"], "layer": -1, "sx": W, "sz": 2}}
    r = c.post(CAD + "/api/preview", json={"shapes": [wall, on]})
    n, vol3, cols = stl_info(r.content) if r.status_code == 200 else (0, 0, set())
    check(cols == {1, 2} and abs(vol3 - (16000 + vol * 0.9)) < 0.05 * vol + 30, f"Logo an der Wand: Farben {sorted(cols)}, {vol3:.0f} mm³")
bad("POST", "/api/images", files={"file": ("x.png", b"kein bild", "image/png")})
bad("POST", "/api/images", files={"file": ("x.png", png(20, 20, lambda x, y: (255, 255, 255, 255)), "image/png")})
bad("POST", "/api/shape", json={"kind": "image", "p": {"ref": "../../etc", "sx": 20}})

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
