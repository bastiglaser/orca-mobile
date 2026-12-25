#!/usr/bin/env python3
"""Klartext-Fehler mit Lösungsknopf, Nochmal drucken, Rückfrage nach der ersten Schicht (Browser).
Frischer Server (ohne Drucker): python3 tests/slicecard_ui_test.py --keep PORT, dann: python3 tests/again_ui_test.py http://127.0.0.1:PORT"""
import json
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
SHOTS = Path(os.environ.get("SHOTS") or tempfile.mkdtemp())
CUBE = Path(tempfile.mkdtemp()) / "teil.stl"
fails, errors = [], []


def cube(f, s=30):
    v = [(x, y, z) for x in (0, s) for y in (0, s) for z in (0, s)]
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    t = ["solid a"]
    for a, b, c, d in quads:
        for tri in ((a, b, c), (a, c, d)):
            t += ["facet normal 0 0 0", "outer loop"] + ["vertex %d %d %d" % v[i] for i in tri] + ["endloop", "endfacet"]
    f.write_text("\n".join(t + ["endsolid a"]))


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


cube(CUBE)
with sync_playwright() as p:
    exe = "/opt/pw-browsers/chromium"
    b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None,
                          args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(bypass_csp=True, viewport={"width": 400, "height": 850})
    pg.set_default_timeout(8000)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.request.put(BASE + "/api/state", data={"setup_done": True, "plate": [], "plates": 1})
    extra = {}   # Zusätze zur Warteschlange, wie sie der Server bei echtem Drucker liefert

    def queue(route):
        r = route.fetch()
        route.fulfill(json={**r.json(), **extra})
    pg.route("**/api/queue", queue)
    fail = {"on": None}

    def jobs(route):
        r = route.fetch()
        d = r.json()
        if fail["on"] and isinstance(d, dict) and d.get("status") == "fertig":
            d.update(status="fehler", **fail["on"])
        route.fulfill(json=d)
    pg.route("**/api/jobs/*", jobs)
    pg.goto(BASE)
    pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2")
    pg.set_input_files("#file-input", str(CUBE))
    pg.wait_for_function("window.__om.plate.objects.length > 0")
    pg.wait_for_timeout(1200)

    def slice_():
        pg.click("[data-act=slice]")
        pg.wait_for_function("!document.querySelector('#btn-slice').disabled", timeout=20000)
        pg.wait_for_timeout(500)

    # Fehler: Klartext, höchstens ein Knopf
    fail["on"] = {"code": -101, "error": "Druckwege kommen sich in die Quere.\nOrca: conflict"}
    slice_()
    st = pg.locator("#slice-status")
    check("Slicen hat nicht geklappt" in st.inner_text() and st.locator("button").count() == 1, "Fehler im Klartext mit einem Knopf", st.inner_text())
    check(not st.locator("details").evaluate("d => d.open"), "Orca-Einzelheiten zugeklappt")
    st.scroll_into_view_if_needed()
    pg.screenshot(path=str(SHOTS / "fehler.png"))
    fail["on"] = None
    st.locator("button").click()
    pg.wait_for_function("document.querySelector('#view-preview').classList.contains('active')", timeout=20000)
    check(True, "Lösungsknopf ordnet an und slict neu")
    pg.click("#bottomnav [data-view=prepare]")
    pg.wait_for_function("document.querySelector('#slice-status').textContent === 'Gesliced ✔'")
    pg.click("#plate-tabs [data-plate=new]")   # ＋ neue, leere Platte
    pg.wait_for_function("document.querySelector('#slice-status').textContent === ''")
    pg.locator("#plate-tabs button").first.click()
    pg.wait_for_function("document.querySelector('#slice-status').textContent === 'Gesliced ✔'")
    check(True, "„Gesliced“ steht nur bei der Platte, die gesliced ist")
    fail["on"] = {"code": -61, "error": "Das Filament passt nicht zur gewählten Druckplatte."}
    slice_()
    st.locator("button").click()
    check(pg.evaluate("document.activeElement.id") == "sel-bed", "Falsche Platte: führt zur Auswahl")
    fail["on"] = {"code": -100, "error": "Das Slicen ist fehlgeschlagen."}
    slice_()
    check(st.locator("button").count() == 0, "Ohne eindeutige Lösung kein Knopf")
    fail["on"] = None

    # Nochmal drucken: gleicher Weg wie „Drucken“, nie von allein
    jid = pg.request.get(BASE + "/api/jobs").json()[0]["id"]
    check(pg.locator("#q-again").is_hidden(), "Kein „Nochmal“, solange nichts fertig ist")
    extra.update(awaiting_clear=True, note="Druck fertig.", again={"job": jid, "name": "teil"},
                 first_layer={"at": 1, "file": "teil.gcode"})
    pg.click("#bottomnav [data-view=jobs]")
    pg.wait_for_selector("#q-again:not(.hidden)")
    check(pg.locator("#nav-badge").is_hidden(), "„!“ ist weg, sobald der Hinweis zu sehen war")
    pg.screenshot(path=str(SHOTS / "nochmal.png"))
    sent = []
    pg.on("request", lambda r: sent.append(r.url) if "/printer/send/" in r.url else None)
    pg.evaluate("document.querySelector('#send-status').textContent = 'Druck gestartet ✔'")
    pg.click("#q-again")
    pg.wait_for_timeout(1200)
    check(pg.locator("#view-preview.active").count() == 1 and "kein Drucker" in pg.inner_text("#dlg-text"), "Nochmal: öffnet den Slice und prüft den Drucker", pg.inner_text("#dlg-text"))
    pg.click("#dlg button[value=cancel]")
    check(pg.text_content("#send-status") == "", "Alte Startmeldung ist weg")
    check(not sent, "Nichts wurde ohne Bestätigung gesendet", json.dumps(sent))

    # Erste Schicht
    cam = []
    pg.on("request", lambda r: cam.append(r.url))
    check(pg.locator("#dev-badge").is_visible(), "„!“ an „Gerät“ auch von anderen Seiten aus")
    pg.click("#bottomnav [data-view=device]")
    pg.wait_for_timeout(500)
    check(pg.locator("#first-layer").is_visible(), "Rückfrage nach der ersten Schicht unter „Gerät“")
    check(not any("/printer/camera" in u for u in cam), "Drucker ohne Kamera: es wird keine gestartet")
    pg.locator("#first-layer").screenshot(path=str(SHOTS / "schicht.png"))
    extra.update(first_layer=None)
    pg.click("[data-act=q-fl-ok]")
    pg.wait_for_timeout(700)
    check(pg.locator("#first-layer").is_hidden() and pg.locator("#dev-badge").is_hidden(), "„Passt“ blendet beides aus")
    check(pg.locator("#dev-clear").is_visible(), "„Platte abräumen“ auch unter „Gerät“")
    pg.click("#bottomnav [data-view=jobs]")
    extra.update(first_layer={"at": 1, "file": "teil.gcode"})
    pg.click("#bottomnav [data-view=device]")
    pg.wait_for_selector("#first-layer:not(.hidden)")
    check(pg.locator("#dev-again").is_visible(), "Nochmal auch unter „Gerät“")
    # Zeitraffer: erst anbieten, wenn das Video fertig ist
    vid = {"has_video": False, "timelapse": "wird erstellt"}
    pg.route("**/api/printer/history", lambda r: r.fulfill(json=[{"id": "t1", "name": "teil", **vid}]))
    pg.route("**/api/printer/status", lambda r: r.fulfill(json={**(d := r.fetch().json()), "caps": {**(d.get("caps") or {}), "discover": True}}))
    pg.wait_for_timeout(7000)
    check(pg.locator("#dev-tl").is_hidden(), "Zeitraffer noch in Arbeit: kein Knopf")
    vid.update(has_video=True)
    pg.wait_for_selector("#dev-tl:not(.hidden)", timeout=25000)
    check(pg.get_attribute("#dev-tl", "href").endswith("/t1/video"), "Zeitraffer fertig: Knopf zum Speichern")
    extra.update(first_layer=None)
    pg.click("[data-act=q-fl-off]")
    pg.wait_for_timeout(700)
    pg.click("#bottomnav [data-view=jobs]")
    check(not pg.locator("#opt-first-layer").is_checked(), "Schalter folgt")
    check(pg.request.get(BASE + "/api/state").json()["first_layer"] is False, "Meldung abschaltbar")
    pg.click("#fold-notes > summary")
    pg.locator("#opt-first-layer").check()
    pg.click("#bottomnav [data-view=settings]")
    pg.click("#view-settings [data-act=go-notes]")
    pg.wait_for_timeout(300)
    check(pg.locator("#opt-first-layer").is_visible() and pg.locator("#view-jobs.active").count() == 1, "Einstellungen führen zum Meldungsschalter")
    pg.click("#bottomnav [data-view=settings]")
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(SHOTS / "einst.png"))
    b.close()
check(not errors, "Keine JavaScript-Fehler", str(errors))
print("ALLES OK" if not fails else f"{len(fails)} FEHLER")
sys.exit(bool(fails))
