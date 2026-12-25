#!/usr/bin/env python3
"""UI-Test Leistung am PC: Die 3D-Ansicht zeichnet nur bei Änderungen, und jede Änderung wird auch sichtbar.
python3 tests/perf_ui_test.py http://127.0.0.1:8766   (nur lokaler Testserver: leert die Platte)"""
import io
import os, struct, sys, tempfile
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
fails, errors = [], []
def check(c, m):
    print(("OK  " if c else "FEHLER ") + m)
    if not c: fails.append(m)

v = [(x, y, z) for x in (0, 40) for y in (0, 30) for z in (0, 20)]
q = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
tri = [t for a,b,c,d in q for t in ((a,b,c),(a,c,d))]
data = b"\0"*80 + struct.pack("<I", len(tri)) + b"".join(struct.pack("<3f",0,0,0)+b"".join(struct.pack("<3f",*v[i]) for i in t)+b"\0\0" for t in tri)
stl = os.path.join(tempfile.mkdtemp(), "box.stl"); open(stl, "wb").write(data)

# Zeichenvorgänge zählen (jedes Bild beginnt mit clear)
COUNT = "window.__n=0;const c=WebGL2RenderingContext.prototype.clear;WebGL2RenderingContext.prototype.clear=function(...a){window.__n++;return c.apply(this,a)}"

with sync_playwright() as p:
    exe = os.environ.get("CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
    b = p.chromium.launch(executable_path=exe, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(bypass_csp=True, viewport={"width": 1400, "height": 900})
    pg.add_init_script(COUNT)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.request.put(BASE + "/api/state", data={"setup_done": True, "plate": [], "plates": 1})
    pg.goto(BASE)
    pg.wait_for_function("window.__om && document.querySelector('#plate-canvas').width > 400", timeout=20000)
    pg.wait_for_timeout(1500)
    pg.set_input_files("#file-input", stl)
    pg.wait_for_selector("#object-panel:not(.hidden)", timeout=20000)
    pg.wait_for_timeout(1500)
    n = lambda: pg.evaluate("window.__n")
    shot = lambda: pg.locator("#plate-canvas").screenshot()
    def idle(what):
        a = n(); pg.wait_for_timeout(1500)
        check(n() - a <= 2, f"{what}: Ruhe = kein Dauerzeichnen ({n() - a} Bilder in 1,5 s)")
    def changes(what, fn, wait=700):
        a, s = n(), shot(); fn(); pg.wait_for_timeout(wait)
        check(n() > a and shot() != s, f"{what}: Bild aktualisiert")
    idle("Platte")
    r = pg.evaluate("(()=>{const r=document.querySelector('#plate-canvas').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
    def drag():
        pg.mouse.move(*r); pg.mouse.down(); pg.mouse.move(r[0] + 90, r[1] + 30, steps=8); pg.mouse.up()
    x0 = pg.evaluate("window.__om.plate.objects[0].x")
    changes("Teil verschieben", drag)
    check(pg.evaluate("window.__om.plate.objects[0].x") > x0 + 5, "Teil wurde verschoben")
    # Umriss aus dem Zwischenspeicher = frisch über alle Eckpunkte gerechnet
    pg.fill("#obj-rx", "30"); pg.press("#obj-rx", "Enter"); pg.wait_for_timeout(300)
    d = pg.evaluate("""(async()=>{const T=await import('./vendor/three.module.js');const o=__om.plate.objects[0];
      const f=new T.Box3().setFromObject(o.mesh,true);return Math.max(f.min.distanceTo(o.bbox.min),f.max.distanceTo(o.bbox.max))+Math.abs(o.bbox.min.z)})()""")
    check(d < 1e-3, f"Umriss stimmt nach Verschieben und Drehen ({d:.1e} mm)")
    def orbit():
        pg.mouse.move(r[0] - 150, r[1] + 250); pg.mouse.down(); pg.mouse.move(r[0] - 50, r[1] + 200, steps=6); pg.mouse.up()
    changes("Ansicht drehen", orbit, 1500)
    changes("Ansicht oben", lambda: pg.evaluate("window.__om.plate.setView('top')"))
    changes("Rückgängig", lambda: pg.evaluate("window.__om.plate.undo()"))
    changes("Teil löschen", lambda: pg.evaluate("(()=>{const P=window.__om.plate;P.select(P.objects[0]);P.objectAction('del')})()"))
    changes("Löschen rückgängig", lambda: pg.evaluate("window.__om.plate.undo()"), 1200)
    changes("Neue leere Platte", lambda: pg.click("#plate-tabs [data-plate=new]"))
    changes("Zurück zu Platte 1", lambda: pg.click("#plate-tabs [data-plate='0']"))
    changes("Fenstergröße", lambda: pg.set_viewport_size({"width": 1200, "height": 800}))
    pg.wait_for_timeout(6000)  # Hinweise ausgeblendet
    def tabs():
        pg.click("#bottomnav [data-view=settings]"); pg.wait_for_timeout(300)
        pg.click("#bottomnav [data-view=prepare]"); pg.wait_for_timeout(700)
    tabs(); s = shot(); tabs()  # erste Runde: Mauszeiger/Fokus liegen danach gleich
    a, b2 = (np.asarray(Image.open(io.BytesIO(x)).convert("RGB")).astype(int) for x in (s, shot()))
    check(a.shape == b2.shape and abs(a - b2).max() <= 2, "Reiter-Wechsel: Bild ist wieder da")   # Kantenglättung rundet um 1 von 255
    idle("Platte am Ende")
    if [j for j in pg.request.get(BASE + "/api/jobs").json() if j["status"] == "fertig"]:
        pg.click("#bottomnav [data-view=preview]"); pg.wait_for_timeout(4000)
        idle("Vorschau")
        ps = lambda: pg.locator("#preview-canvas").screenshot()
        s = ps()
        pg.evaluate("(()=>{const e=document.querySelector('#layer-max');e.value=Math.floor(e.max/3);e.dispatchEvent(new Event('input'))})()"); pg.wait_for_timeout(500)
        check(ps() != s, "Schichtregler: Bild aktualisiert")
        pg.click("#fold-look > summary"); s = ps(); pg.select_option("#pv-mode", "tool"); pg.wait_for_timeout(1500)
        check(ps() != s, "Vorschau nach Filament")
        s = ps(); pg.locator("#pv-legend input").first.uncheck(); pg.wait_for_timeout(500)
        check(ps() != s, "Legende: Filament ausblenden")
    b.close()
errors = [e for e in errors if "Profil nicht gefunden" not in e]  # Testserver ohne Orca-Profile
check(not errors, f"keine JS-Fehler {errors[:2]}")
sys.exit(1 if fails else 0)
