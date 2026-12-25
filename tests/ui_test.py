#!/usr/bin/env python3
"""UI-Test im mobilen Chrome (Pixel-Größe): Modell laden, slicen, Vorschau, Einstellungen, Gerät. Screenshots nach /tmp/om/shots."""
import os
import struct
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1]
SHOTS = Path("/tmp/om/shots")
SHOTS.mkdir(parents=True, exist_ok=True)

stl = Path("/tmp/om/benchy_like.stl")
# kleiner Turm mit Loch (8 Seiten) als Testmodell
import math
v, f = [], []
n = 24
for z in (0, 30):
    for r in (12, 6):
        for i in range(n):
            a = 2 * math.pi * i / n
            v.append((r * math.cos(a), r * math.sin(a), z))
def idx(z, r, i): return z * 2 * n + r * n + (i % n)
for i in range(n):
    for (a, b, c, d) in [((0, 0), (1, 0), (1, 0), (0, 0))]:
        pass
    # außen
    f += [(idx(0, 0, i), idx(0, 0, i + 1), idx(1, 0, i + 1)), (idx(0, 0, i), idx(1, 0, i + 1), idx(1, 0, i))]
    # innen
    f += [(idx(0, 1, i), idx(1, 1, i + 1), idx(0, 1, i + 1)), (idx(0, 1, i), idx(1, 1, i), idx(1, 1, i + 1))]
    # unten / oben Ring
    f += [(idx(0, 0, i), idx(0, 1, i + 1), idx(0, 0, i + 1)), (idx(0, 0, i), idx(0, 1, i), idx(0, 1, i + 1))]
    f += [(idx(1, 0, i), idx(1, 0, i + 1), idx(1, 1, i + 1)), (idx(1, 0, i), idx(1, 1, i + 1), idx(1, 1, i))]
data = b"\0" * 80 + struct.pack("<I", len(f))
for t in f:
    data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v[i]) for i in t) + b"\0\0"
stl.write_bytes(data)

errors = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = b.new_context(bypass_csp=True, viewport={"width": 412, "height": 915}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.on("console", lambda m: m.type in ("error",) and errors.append(m.text))
    pg.on("pageerror", lambda e: errors.append(str(e)))
    ctx.request.put(BASE.rstrip("/") + "/api/state", data={"setup_done": True})
    pg.goto(BASE)
    pg.wait_for_selector("#sel-process option", state="attached", timeout=20000)
    time.sleep(1.5)
    pg.screenshot(path=str(SHOTS / "1_prepare_leer.png"))
    pg.set_input_files("#file-input", str(stl))
    pg.wait_for_function("window.__om.plate.objects.length > 0", timeout=20000)
    pg.evaluate("window.__om.plate.select(window.__om.plate.objects[0])")  # am Handy öffnet erst ein Tipp das Teil-Fenster
    time.sleep(1)
    pg.fill("#obj-rz", "45"); pg.press("#obj-rz", "Enter")
    pg.click("[data-act=dup]")
    time.sleep(1)
    pg.screenshot(path=str(SHOTS / "2_prepare_modelle.png"))
    pg.click("[data-act=deselect]")
    pg.click("[data-act=slice]")
    pg.wait_for_selector("#view-preview.active", timeout=120000)
    time.sleep(2)
    pg.screenshot(path=str(SHOTS / "3_vorschau.png"))
    pg.evaluate("document.querySelector('#layer-max').value = 8; document.querySelector('#layer-max').dispatchEvent(new Event('input'))")
    time.sleep(0.5)
    pg.screenshot(path=str(SHOTS / "3b_vorschau_schicht.png"))
    # Einstellungen
    pg.click("#bottomnav [data-view=settings]")
    pg.wait_for_selector(".group .opt", timeout=20000)
    time.sleep(0.5)
    pg.screenshot(path=str(SHOTS / "4_einstellungen_qualitaet.png"))
    n_opts = pg.eval_on_selector_all("#set-groups .opt input, #set-groups .opt select, #set-groups .opt textarea", "e => e.length")
    first = pg.locator("#set-groups input[type=number]").first
    first.fill("0.16"); first.press("Enter")
    time.sleep(0.3)
    dirty = pg.inner_text("#set-dirty")
    pg.click("#set-pages button:nth-child(3)")
    time.sleep(0.5)
    pg.screenshot(path=str(SHOTS / "5_einstellungen_speed.png"))
    pg.fill("#set-search", "Naht")
    time.sleep(0.5)
    found = pg.eval_on_selector_all("#set-groups .opt", "e => e.length")
    pg.screenshot(path=str(SHOTS / "6_suche.png"))
    pg.fill("#set-search", "")
    pg.click("#set-type [data-type=machine]")
    time.sleep(0.5)
    pg.screenshot(path=str(SHOTS / "6b_dialog.png"))
    # Reiterwechsel fragt nicht mehr nach und verwirft nichts
    assert not pg.locator("#dlg").is_visible() and pg.evaluate("Object.keys(window.__om.S.edits.process).length") > 0, "Änderung ging beim Reiterwechsel verloren"
    time.sleep(1)
    pg.click("#set-pages button:nth-child(2)")
    time.sleep(0.5)
    pg.screenshot(path=str(SHOTS / "7_drucker_gcode.png"))
    # Gerät
    pg.click("#bottomnav [data-view=device]")
    time.sleep(3)
    pg.screenshot(path=str(SHOTS / "8_geraet.png"))
    dev_state = pg.inner_text("#dev-state")
    print("Optionen-Editoren auf Seite Qualität:", n_opts, "| Status:", dirty, "| Suche Naht:", found, "| Gerät:", dev_state)
    b.close()

errors = [e for e in errors if "camera" not in e]
print("JS-Fehler:", errors or "keine")
sys.exit(1 if errors else 0)
