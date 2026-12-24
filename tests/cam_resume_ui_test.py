#!/usr/bin/env python3
"""UI-Test Kamera: Bild muss nach App-Wechsel, Netzausfall und Neuladen von selbst wiederkommen (Fehler in beta.95).
Braucht einen lokalen Testserver mit eingerichtetem Elegoo-Drucker 127.0.0.1 und tests/mock_printer.py (Kamera auf 3031).
python3 tests/cam_resume_ui_test.py http://127.0.0.1:8766"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
SET_VISIBLE = """v => {
  Object.defineProperty(document, 'visibilityState', { value: v, configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
}"""
RESUME = "window.dispatchEvent(new Event('orca-resume'))"  # sendet die Android-App in onResume
CAM_BTN = "document.querySelector('#cam-btn').click()"
SRC = "document.querySelector('#dev-cam').getAttribute('src') || ''"
failed = []


def check(ok, name):
    print("OK    " if ok else "FEHLER", name, flush=True)
    if not ok:
        failed.append(name)


def live(page):
    """Es kommen laufend neue Bilder."""
    a = page.evaluate(SRC)
    page.wait_for_timeout(700)
    return a.startswith("blob:") and a != page.evaluate(SRC)


def start(browser):
    ctx = browser.new_context(bypass_csp=True, viewport={"width": 400, "height": 800})
    page = ctx.new_page()
    page.goto(BASE)
    page.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 0")
    page.click("#bottomnav [data-view=device]")
    page.evaluate(CAM_BTN)
    page.wait_for_timeout(1500)
    return ctx, page


def no_hidden_event(ctx, page):
    check(live(page), "Start: Bild läuft")
    ctx.set_offline(True)
    page.wait_for_timeout(14000)
    ctx.set_offline(False)
    page.evaluate(RESUME)
    page.wait_for_timeout(2500)
    check(live(page), "14 s ohne Netz im Hintergrund, „hidden“ nicht gemeldet")


def late_hidden_event(ctx, page):
    page.evaluate(RESUME)
    page.wait_for_timeout(400)
    page.evaluate(SET_VISIBLE, "hidden")
    page.wait_for_timeout(100)
    page.evaluate(SET_VISIBLE, "visible")
    page.wait_for_timeout(2500)
    check(live(page), "hidden/visible trifft verspätet nach orca-resume ein")


def network_back_later(ctx, page):
    page.evaluate(SET_VISIBLE, "hidden")
    page.wait_for_timeout(500)
    ctx.set_offline(True)
    page.evaluate(SET_VISIBLE, "visible")
    page.evaluate(RESUME)
    page.wait_for_timeout(12000)
    ctx.set_offline(False)
    page.wait_for_timeout(6000)
    check(live(page), "Netz (VPN) erst 12 s nach der Rückkehr da")


def dead_connection(ctx, page):
    page.evaluate(SET_VISIBLE, "hidden")
    page.wait_for_timeout(500)
    held, hang = [], [True]
    page.route("**/api/printer/**", lambda r: held.append(r) if hang[0] else r.continue_())
    page.evaluate(SET_VISIBLE, "visible")
    page.evaluate(RESUME)
    t = time.time()
    page.wait_for_timeout(2000)
    hang[0] = False
    while time.time() - t < 30 and not live(page):
        pass
    check(time.time() - t < 9, f"erste Anfragen hängen: Bild nach {time.time() - t:.0f} s")


def reload_and_off(ctx, page):
    page.reload()
    page.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 0")
    page.click("#bottomnav [data-view=device]")
    page.wait_for_timeout(1500)
    check(live(page), "App lädt die Seite neu (nach > 10 min)")
    page.evaluate(CAM_BTN)
    page.evaluate(RESUME)
    page.wait_for_timeout(1500)
    check(not page.evaluate(SRC), "vom Nutzer ausgeschaltet bleibt aus")


def camera_error(ctx, page):
    page.route("**/camera/frame*", lambda r: r.fulfill(status=502, body='{"detail":"Test"}'))
    page.wait_for_timeout(9000)
    check(not page.evaluate(SRC), "echter Kamerafehler: schaltet ab")
    page.unroute("**/camera/frame*")
    page.evaluate(RESUME)
    page.wait_for_timeout(1500)
    check(live(page), "danach Rückkehr: läuft wieder")


with sync_playwright() as p:
    exe = os.environ.get("CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
    browser = p.chromium.launch(executable_path=exe)
    for case in (no_hidden_event, late_hidden_event, network_back_later, dead_connection, reload_and_off, camera_error):
        ctx, page = start(browser)
        case(ctx, page)
        ctx.close()
    browser.close()
print("FEHLER: " + ", ".join(failed) if failed else "cam_resume_ui_test: OK")
sys.exit(bool(failed))
