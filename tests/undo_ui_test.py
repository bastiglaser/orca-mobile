#!/usr/bin/env python3
"""UI-Test Vorbereiten: Rückgängig/Wiederholen + Plattenvorderseite. python3 tests/undo_ui_test.py http://127.0.0.1:8766"""
import os, struct, sys, time, tempfile
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
fails, errors = [], []
def check(c, m):
    print(("OK  " if c else "FEHLER ") + m)
    if not c: fails.append(m)

# Quader 20x10x5 als binäres STL
v = [(x, y, z) for x in (0, 20) for y in (0, 10) for z in (0, 5)]
q = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
tri = [t for a,b,c,d in q for t in ((a,b,c),(a,c,d))]
data = b"\0"*80 + struct.pack("<I", len(tri)) + b"".join(struct.pack("<3f",0,0,0)+b"".join(struct.pack("<3f",*v[i]) for i in t)+b"\0\0" for t in tri)
stl = os.path.join(tempfile.mkdtemp(), "box.stl"); open(stl, "wb").write(data)

with sync_playwright() as p:
    exe = os.environ.get("CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
    b = p.chromium.launch(executable_path=exe, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]) if exe else p.chromium.launch()
    pg = b.new_context(bypass_csp=True, viewport={"width": 412, "height": 915}, has_touch=True, is_mobile=True).new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.request.put(BASE + "/api/state", data={"setup_done": True, "plate": [], "plates": 1})
    pg.goto(BASE)
    pg.wait_for_function("window.__om && window.__om.plate", timeout=20000); time.sleep(2)
    pg.set_input_files("#file-input", stl)
    pg.wait_for_function("window.__om.plate.objects.length > 0", timeout=20000)
    pg.evaluate("window.__om.plate.select(window.__om.plate.objects[0])")  # am Handy öffnet erst ein Tipp das Teil-Fenster
    time.sleep(1)
    objs = lambda: pg.evaluate("window.__om.plate.objects.map(o=>({rz:o.rz,x:o.x,plate:o.plate}))")
    check(len(objs()) == 1, "Teil geladen")
    check(pg.is_disabled("[data-act=undo]") is False, "Rückgängig aktiv nach Hinzufügen")
    time.sleep(1)
    pg.fill("#obj-rz", "45"); pg.press("#obj-rz", "Enter"); time.sleep(1)
    check(objs()[0]["rz"] == 45, "Drehung 45°")
    pg.click("[data-act=undo]"); time.sleep(1)
    check(objs()[0]["rz"] == 0, "Rückgängig: Drehung zurück")
    pg.click("[data-act=redo]"); time.sleep(1)
    check(objs()[0]["rz"] == 45, "Wiederholen: Drehung wieder 45°")
    pg.click("[data-act=undo]"); time.sleep(1); pg.click("[data-act=undo]"); time.sleep(1)
    check(len(objs()) == 0, "Zweimal rückgängig: Teil wieder entfernt")
    pg.click("[data-act=redo]"); time.sleep(1.5)
    check(len(objs()) == 1, "Wiederholen: Teil wieder da")
    pg.click("[data-act=redo]"); time.sleep(1.5)
    check(objs()[0]["rz"] == 45, "Nochmal wiederholen: Drehung 45°")
    check(pg.is_disabled("[data-act=redo]") is True, "Wiederholen leer = deaktiviert")
    st = pg.request.get(BASE + "/api/state").json()
    check(len(st.get("plate", [])) == 1, "Zustand am Server gespeichert")
    pg.screenshot(path="/tmp/undo_ui.png")
    b.close()
errors = [e for e in errors if "Profil nicht gefunden" not in e]  # Testserver ohne Orca-Profile
check(not errors, f"keine JS-Fehler {errors[:2]}")
sys.exit(1 if fails else 0)
