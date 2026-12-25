#!/usr/bin/env python3
"""UI-Test „Wie ist der Druck geworden?“: Druck am simulierten Drucker, 👎 + Problem, Vorschlag im Vorab-Check, übernehmen, 👍.
Startet Testserver und Drucker selbst (Port 3030 muss frei sein): python3 tests/rate_ui_test.py"""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PORT = 8773
BASE = f"http://127.0.0.1:{PORT}"
SHOTS = Path(os.environ.get("SHOTS", tempfile.mkdtemp())); SHOTS.mkdir(exist_ok=True)
fails, errors = [], []
procs = [subprocess.Popen([sys.executable, str(ROOT / "tests/mock_printer.py")], start_new_session=True, stdout=subprocess.DEVNULL),
         subprocess.Popen([sys.executable, str(ROOT / "tests/slicecard_ui_test.py"), "--keep", str(PORT)], start_new_session=True, stdout=subprocess.PIPE, text=True)]


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


def call(path, body=None, method=None):
    r = urllib.request.Request(BASE + "/api/" + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"}, method=method)
    return json.load(urllib.request.urlopen(r))


def until(fn, t=25):
    for _ in range(t * 4):
        if v := fn(): return v
        time.sleep(.25)
    raise SystemExit("Zeitüberschreitung")


mock = lambda code: urllib.request.urlopen(f"http://127.0.0.1:3030/mock/status?code={code}").read()
try:
    stl = Path(next(ln for ln in procs[1].stdout if ln.startswith("Testmodelle:")).split(": ")[1].strip()) / "box40x30x20.stl"
    call("state", {"printers": [{"id": "cc", "name": "Centauri", "type": "sdcp", "host": "127.0.0.1"}], "active_printer": "cc"}, "PUT")
    until(lambda: call("printer/status")["connected"])
    with sync_playwright() as p:
        exe = "/opt/pw-browsers/chromium"
        b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = b.new_page(bypass_csp=True, viewport={"width": 400, "height": 850})
        pg.set_default_timeout(9000)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE)
        pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2"); pg.wait_for_timeout(800)
        ev, wait = pg.evaluate, lambda ms=700: pg.wait_for_timeout(ms)
        view = lambda v: (pg.click(f"#bottomnav [data-view={v}]"), wait(300))
        pg.set_input_files("#file-input", str(stl)); pg.wait_for_function("window.__om.plate.objects.length > 0"); wait(900)
        summ = lambda: pg.text_content("#pre-check-sum")

        def printed(code=9):
            """Slicen, drucken (simuliert), Druckende abwarten"""
            view("prepare"); old = {j["id"] for j in call("jobs")}
            pg.click("[data-act=slice]")
            job = until(lambda: next((j["id"] for j in call("jobs") if j["id"] not in old and j["status"] == "fertig"), None))
            until(lambda: call("printer/status")["state_code"] in (0, 8, 9))
            call(f"printer/send/{job}", {"start": True, "plate_checked": True}); mock(13)
            until(lambda: call("printer/status")["state_code"] == 13); time.sleep(4); mock(code)
            until(lambda: call("queue")["awaiting_clear"]); view("jobs")
            pg.wait_for_selector("#q-banner [data-rate]", timeout=12000)
            return job

        printed()
        ban = lambda: pg.inner_text("#q-banner")
        check("Wie ist er geworden?" in ban() and "Platte ist leer" in ban(), "Frage steht in der Zeile zum Abräumen", ban())
        pg.screenshot(path=str(SHOTS / "rate1.png"))
        pg.click("#q-banner [data-v=schlecht]"); pg.wait_for_selector("#q-banner [data-v=faeden]")
        pg.screenshot(path=str(SHOTS / "rate2.png"))
        pg.click("#q-banner [data-v=faeden]"); pg.wait_for_function("document.querySelector('#q-banner').innerText.includes('Vorschlag')")
        check("statt" in ban() and "°C" in ban(), "Vorschlag mit Zahlen", ban())
        pg.screenshot(path=str(SHOTS / "rate3.png"))
        view("device"); check("Vorschlag" in pg.inner_text("#dev-clear"), "Gleicher Stand unter „Gerät“"); view("jobs")
        pg.click("#q-banner [data-act=q-cleared]"); pg.wait_for_selector("#q-banner", state="hidden")
        check(True, "Platte abhaken wie bisher")
        pg.click("#hist-box > summary"); wait()
        check("Fäden" in pg.inner_text("#st-hist"), "Im Verlauf sichtbar", pg.inner_text("#st-hist"))
        view("prepare"); wait(900)
        check("Letzter Druck" in summ() and "Fäden" in pg.inner_text("#go-line"), "Vorab-Check bietet die Änderung an", summ())
        pg.locator("#go-line").scroll_into_view_if_needed(); pg.screenshot(path=str(SHOTS / "rate4.png"))
        used = float(call("queue")["rated"][0]["used"]["nozzle_temperature"])
        pg.click("#go-fix"); wait(1200)
        check(float(ev("[window.__om.S.edits.filament.nozzle_temperature].flat()[0]")) == used - 5 and "Letzter Druck" not in summ(), f"Übernommen ({used:g} → {used - 5:g} °C), Hinweis weg", summ())
        check("eigene Änderung" in pg.text_content("#slice-card-sum"), "Steht in „Das gilt für diesen Slice“", pg.text_content("#slice-card-sum"))
        pg.reload(); pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2"); wait(1500)
        check(float(ev("[window.__om.S.edits.filament.nozzle_temperature].flat()[0]") or 0) == used - 5, "Eigene Änderung übersteht das Neuladen")
        view("jobs"); pg.click("#fold-slices > summary"); wait(300)
        check(pg.locator("#sl-list .item").count() == len(call("jobs")) and pg.locator("#sl-list [data-del]").first.is_visible(), "Geslicte Dateien: jeder Slice steht da, einzeln löschbar", pg.inner_text("#fold-slices"))
        # gutes Ergebnis: Lösung bleibt bekannt, auch wenn die Änderung nicht gespeichert wurde
        printed(); pg.click("#q-banner [data-v=gut]"); pg.wait_for_function("document.querySelector('#q-banner').innerText.includes('Gut geworden')")
        view("prepare"); ev("document.querySelector('#slice-card').open = true"); pg.click("[data-sc=discard]"); pg.click("#dlg button[value=ok]"); wait()
        pg.reload(); pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2"); wait(2500)
        view("prepare"); wait(900); ev("document.querySelector('#pre-check').open = true"); wait()
        body = pg.text_content("#pre-check-body")
        check("hat geholfen" in body and f"{used - 5:g} °C" in body, "Nach dem Neuladen: erinnert an das, was geholfen hat", body[:300])
        # Abbruch und Zurücknehmen
        printed(8); check("bis dahin" in ban(), "Abgebrochener Druck: passende Frage", ban())
        pg.click("#q-banner [data-v=schlecht]"); pg.click("#q-banner [data-v=loest]"); pg.wait_for_function("document.querySelector('#q-banner').innerText.includes('Vorschlag')")
        check("Rand" in ban() or "Bett" in ban(), "Vorschlag gegen Ablösen", ban())
        pg.click("#q-banner [data-v=schlecht]"); pg.wait_for_selector("#q-banner [data-v=rau]"); pg.click("#q-banner [data-v='']"); pg.wait_for_selector("#q-banner [data-v=gut]"); check(True, "Bewertung änderbar")
        check(not errors, "Keine Skriptfehler", errors)
        b.close()
finally:
    import signal
    for x in procs: os.killpg(x.pid, signal.SIGTERM)
print("ALLES OK" if not fails else f"{len(fails)} FEHLER: {fails}"); sys.exit(bool(fails))
