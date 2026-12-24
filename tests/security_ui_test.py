#!/usr/bin/env python3
"""Namen aus fremden Dateien dürfen in der Oberfläche nichts ausführen:  python3 tests/security_ui_test.py http://127.0.0.1:PORT
(Server vorher mit: python3 tests/slicecard_ui_test.py --keep PORT)"""
import io
import os
import sys
import time
import zipfile

import httpx
from playwright.sync_api import sync_playwright

B = sys.argv[1]
EVIL = "<img src=x onerror=window.PWN=(window.PWN||0)+1>"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
xml = EVIL.replace("<", "&lt;").replace(">", "&gt;")
b = io.BytesIO()
s = 15
V = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0), (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
F = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
with zipfile.ZipFile(b, "w") as z:
    z.writestr("3D/3dmodel.model", f'<model xmlns="{NS}"><resources><object id="1" name="{xml}"><mesh><vertices>' + "".join('<vertex x="%d" y="%d" z="%d"/>' % v for v in V)
               + "</vertices><triangles>" + "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in F) + '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
c = httpx.Client(base_url=B, timeout=60)
st = c.get("/api/state").json()
proc = st.get("process") or c.get("/api/presets/process", params={"machine": st["machine"]}).json()[0]["name"]
fil = st.get("filament") or c.get("/api/presets/filament", params={"machine": st["machine"]}).json()[0]["name"]
r = c.put(f"/api/presets/filament/{EVIL}", json={"inherits": fil, "values": {}, "machine": st["machine"]})
assert r.status_code == 200, r.text
info = c.post("/api/models", files={"file": ("a.3mf", b.getvalue())}).json()[0]
assert info["name"] == EVIL
j = c.post("/api/slice", json={"objects": [{"id": info["id"], "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 128, 128, 0, 1]}], "machine": st["machine"], "process": proc, "name": EVIL,
                               "quick": EVIL, "filament": EVIL, "filaments": [{"name": EVIL, "color": '"><img src=x onerror=window.PWN=1>'}]}).json()
while c.get(f"/api/jobs/{j['id']}").json()["status"] in ("wartend", "slicen"):
    time.sleep(.2)
j = c.get(f"/api/jobs/{j['id']}").json()
assert j["status"] == "fertig", j["error"]
c.post("/api/queue", json={"jobs": [j["id"]]})
with sync_playwright() as p:
    br = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN", "/opt/pw-browsers/chromium"))
    pg = br.new_page(viewport={"width": 420, "height": 900})
    logs = []
    pg.on("console", lambda m: logs.append(m.text) if "Content Security" in m.text or "Refused" in m.text else None)
    pg.goto(B)
    pg.wait_for_selector("#topbar")
    pg.wait_for_timeout(1500)
    pg.evaluate("i => window.orcaAddUploaded([i])", info)
    pg.evaluate("i => window.orcaAddUploaded([i])", info)
    pg.wait_for_timeout(800)
    seen = 0
    for v in pg.eval_on_selector_all("[data-view]", "e => [...new Set(e.map(x => x.dataset.view))]"):
        pg.evaluate("v => document.querySelector(`[data-view=${v}]`).click()", v)
        pg.wait_for_timeout(900)
        seen += pg.content().count("&lt;img src=x")
    pwn = pg.evaluate("window.PWN || 0")
    img = pg.evaluate("document.querySelectorAll('img[src=x]').length")
    br.close()
print("Ausgeführt:", pwn, "| als HTML eingesetzt:", img, "| als Text gezeigt:", seen, "| CSP-Meldungen:", logs[:3])
ok = not pwn and not img and seen > 2 and not logs
print("OK" if ok else "FEHLER")
sys.exit(0 if ok else 1)
