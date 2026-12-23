#!/usr/bin/env python3
"""Spulen und Startkarte (Browser, Handybreite). Server: python3 tests/slicecard_ui_test.py --keep PORT,
dann: python3 tests/spools_ui_test.py http://127.0.0.1:PORT"""
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
SHOTS = Path(os.environ.get("SHOTS") or tempfile.mkdtemp())
fails, errors = [], []


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


with sync_playwright() as p:
    exe = "/opt/pw-browsers/chromium"
    b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None,
                          args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 400, "height": 850})
    pg.set_default_timeout(8000)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for x in pg.request.get(BASE + "/api/spools").json()["spools"]:
        pg.request.delete(f"{BASE}/api/spools/{x['id']}")
    pg.request.put(BASE + "/api/state", data={"setup_done": True, "plate": [], "plates": 1, "active_printer": "cc",
                                              "printers": [{"id": "cc", "name": "Centauri", "type": "sdcp", "host": "127.0.0.9"}]})
    status, queue = {}, {}
    pg.route("**/api/printer/status", lambda r: r.fulfill(json={**r.fetch().json(), **status}))
    pg.route("**/api/queue", lambda r: r.fulfill(json={**r.fetch().json(), **queue}))
    pg.goto(BASE)
    pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2")
    pg.wait_for_timeout(2500)
    check(pg.locator("#today .today-row").count() == 0 and pg.locator("#plate-empty").is_visible(), "Nichts los: keine Zeile auf der Startkarte")

    pg.click("#bottomnav [data-view=device]")
    pg.click("#spool-box > summary")
    pg.click("[data-act=sp-new]")
    pg.screenshot(path=str(SHOTS / "spule-neu.png"))
    pg.click("[data-act=sp-save]")
    check(pg.locator("#modal-spool").is_visible(), "Ohne Namen wird nicht gespeichert")
    pg.fill("#sp-name", "PLA schwarz")
    pg.fill("#sp-left", "40")
    check(pg.eval_on_selector("#sp-in", "e => e.value") == "0", "Erste Spule: „eingelegt“ ist vorgeschlagen")
    pg.click("[data-act=sp-save]")
    pg.wait_for_selector("#spool-body .item")
    check("fast leer" in pg.inner_text("#spool-body") and "40 g" in pg.inner_text("#spool-sub"), "Liste zeigt Rest und Warnung", pg.inner_text("#spool-body"))
    pg.click("[data-act=sp-new]")
    pg.fill("#sp-name", "PETG <b>rot</b>")
    check(pg.input_value("#sp-type") == "PETG" and pg.input_value("#sp-color") == "#d32f2f", "Material und Farbe aus dem Namen vorgeschlagen")
    pg.click("[data-act=sp-save]")
    pg.wait_for_function("document.querySelectorAll('#spool-body .item').length === 2")
    check("<b>rot</b>" in pg.inner_text("#spool-body"), "Name wird als Text gezeigt")
    pg.locator("#spool-sheet").scroll_into_view_if_needed()
    pg.screenshot(path=str(SHOTS / "spulen.png"))

    hints = pg.evaluate("async () => { const m = await import('./spools.js'); return [m.spoolHints([80]), m.spoolHints([30]), m.spoolHints([80], [0])]; }")
    check(len(hints[0]) == 1 and "reicht nicht" in hints[0][0] and not hints[1] and not hints[2], "„Reicht nicht“ nur, wenn es wirklich nicht reicht", str(hints))

    # Aus dem Prüffenster heraus berichtigen: Hinweis verschwindet, nichts startet
    pg.route("**/api/jobs/x", lambda r: r.fulfill(json={"id": "x", "status": "fertig", "result": {"grams": [80.5], "stats": {}, "filaments": []}}))
    pg.evaluate("async () => { const m = await import('./jobs.js'); m.confirmPlateEmpty(undefined, { job: 'x' }); }")
    pg.wait_for_selector("#mc-spool:not(.hidden)")
    check("80,5 g" in pg.inner_text("#mc-checks"), "Prüffenster warnt mit genauer Menge")
    pg.screenshot(path=str(SHOTS / "reicht-nicht.png"))
    pg.click("#mc-spool")
    pg.fill("#sp-left", "90")
    pg.click("[data-act=sp-save]")
    pg.wait_for_selector("#mc-spool", state="hidden")
    check(pg.locator("#modal-check").is_visible() and pg.locator("#mc-checks").is_hidden(), "Rest berichtigt: Warnung weg, Fenster noch offen")
    pg.click("[data-act=mc-cancel]")
    pg.locator("#spool-body .item").first.click()
    pg.fill("#sp-left", "40")
    pg.click("[data-act=sp-save]")

    queue.update(last={"job": "x", "name": "Halter"})
    pg.click("#bottomnav [data-view=prepare]")
    pg.wait_for_function("document.querySelectorAll('#today .today-row').length === 2")
    pg.screenshot(path=str(SHOTS / "start-ruhe.png"))
    status.update(connected=True, ip="1", state="Druckt", state_code=13, progress=62, total_ticks=7200, ticks=3600)
    pg.wait_for_function("document.querySelector('#today').innerText.includes('fertig gegen')")
    t = pg.inner_text("#today")
    check("62 %" in t and "nochmal" not in t, "Beim Drucken: Fortschritt und Ende, kein „nochmal“", t)
    pg.screenshot(path=str(SHOTS / "start-druckt.png"))
    queue.update(first_layer={"at": 1, "file": "x"})
    pg.wait_for_function("document.querySelector('#today').innerText.includes('Haftet alles?')")
    check(pg.locator("#today .today-row").count() == 2, "Erste Schicht: Fortschritt bleibt, höchstens zwei Zeilen")
    queue.update(first_layer=None)
    status.clear()
    queue.update(awaiting_clear=True, note="Druck fertig. Bitte Platte abräumen.")
    pg.click("#bottomnav [data-view=jobs]")
    pg.wait_for_selector("#q-banner [data-act=q-cleared]")
    hit = []

    def cleared(r):
        if "queue/cleared" in r.url:
            hit.append(r.url)
            queue.update(awaiting_clear=False)
    pg.on("request", cleared)
    pg.evaluate("document.querySelector('#view-device').scrollTop = 900")
    pg.click("#bottomnav [data-view=device]")
    pg.wait_for_timeout(300)
    bb = pg.locator("#dev-clear").bounding_box()
    check(bb and 0 < bb["y"] < 780, "„Gerät“ öffnet beim offenen Hinweis, nicht weiter unten", str(bb))
    pg.click("#bottomnav [data-view=jobs]")
    pg.click("#q-banner [data-act=q-cleared]")
    pg.wait_for_function("document.querySelector('#q-banner').classList.contains('hidden')")
    check(len(hit) == 1, "Erinnerung „Platte abräumen“ lässt sich abhaken")
    pg.click("#bottomnav [data-view=prepare]")
    pg.wait_for_selector("[data-act=today-spools]")
    pg.click("[data-act=today-spools]")
    check(pg.locator("#view-device.active").count() == 1 and pg.locator("#spool-body").is_visible(), "Zeile führt zur Spule")
    pg.locator("#spool-body .item").first.click()
    pg.click("[data-act=sp-del]")
    pg.click("#dlg button[value=ok]")
    pg.wait_for_function("document.querySelectorAll('#spool-body .item').length === 1")
    pg.click("#bottomnav [data-view=prepare]")
    check("PLA" not in pg.inner_text("#today"), "Entfernte Spule warnt nicht mehr")
    b.close()
check(not errors, "Keine JavaScript-Fehler", str(errors))
print("ALLES OK" if not fails else f"{len(fails)} FEHLER")
sys.exit(bool(fails))
