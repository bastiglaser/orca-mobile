#!/usr/bin/env python3
"""UI-Test „Eigene Profile aufräumen“ und Import-Hinweis (Issue 165). Startet den Testserver selbst:
python3 tests/own_profiles_ui_test.py   (braucht weder Docker noch Drucker)"""
import io, json, os, signal, subprocess, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8774"
SHOTS = Path(os.environ.get("SHOTS", tempfile.mkdtemp())); SHOTS.mkdir(exist_ok=True)
M = "Elegoo Centauri Carbon 0.4 nozzle"
srv = subprocess.Popen([sys.executable, str(ROOT / "tests/slicecard_ui_test.py"), "--keep", "8774"], start_new_session=True)
fails, errors = [], []


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


def until(pg, expr):   # wait_for_function geht wegen der Inhaltsrichtlinie (CSP) nicht
    for _ in range(100):
        if pg.evaluate(expr): return
        pg.wait_for_timeout(100)
    raise SystemExit("Zeit abgelaufen: " + expr)


def bundle():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for i in range(12):   # für einen fremden Drucker
            z.writestr(f"e{i}.json", json.dumps({"type": "filament", "name": f"eSUN PLA {i}", "inherits": "Elegoo PLA @ECC", "from": "User",
                                                 "filament_vendor": ["eSUN"], "compatible_printers": ["Anderer Drucker"]}))
        z.writestr("m.json", json.dumps({"type": "filament", "name": "Mein <b>PLA</b>", "inherits": "Elegoo PLA @ECC", "from": "User"}))
    return b.getvalue()


try:
    for _ in range(60):
        try:
            if json.load(urllib.request.urlopen(BASE + "/api/state")).get("setup_done"): break
        except OSError: pass
        time.sleep(.5)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else None)
        pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE); until(pg, "!!window.__om?.S?.presets?.filament?.length")
        fil = lambda: pg.evaluate("window.__om.S.presets.filament.map(p => p.name)")  # noqa: E731
        pg.click("#bottomnav [data-view=settings]"); pg.click("[data-act=oprof]")
        pg.set_input_files("#oprof-input", {"name": "esun.zip", "mimeType": "application/zip", "buffer": bundle()})
        pg.wait_for_selector("#oprof-hidden")
        check("12 Profile erscheinen bei keinem" in pg.text_content("#oprof-hidden"), "Import nennt die 12 unsichtbaren Profile", pg.text_content("#oprof-hidden"))
        pg.locator("#oprof-hidden").scroll_into_view_if_needed(); pg.screenshot(path=SHOTS / "import-hinweis.png")
        until(pg, "window.__om.S.presets.filament.some(p => p.name.startsWith('Mein'))")
        check(not any("eSUN" in n for n in fil()), "Vor dem Zuordnen nicht in der Liste")
        pg.click("[data-oprof-assign]"); check(M in pg.text_content("#dlg-text"), "Rückfrage nennt den Drucker"); pg.click("#dlg button[value=ok]")
        until(pg, "window.__om.S.presets.filament.filter(p => p.name.startsWith('eSUN')).length === 12")
        check(pg.locator("#oprof-hidden").count() == 0, "Zugeordnet: in der Liste, Hinweis weg")

        pg.evaluate("fetch('api/state', {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({filament:'eSUN PLA 3'})})")
        pg.click("#own-box > summary"); pg.wait_for_selector("#own-list label")
        check(pg.locator("#own-list label").count() == 13 and pg.locator("#own-list b").count() == 0, "13 eigene Profile, Namen als Text")
        check(pg.locator("[data-act=oprof-own-del]").is_disabled(), "Ohne Auswahl kein Löschen")
        pg.fill("#own-q", "esun"); check(pg.locator("#own-list label").count() == 12, "Suche nach Hersteller")
        pg.check("#own-all"); check(pg.text_content("[data-act=oprof-own-del]") == "12 löschen", "Alle Treffer angehakt")
        check(pg.evaluate("(() => { const l = document.querySelector('#own-list label'), a = l.children[0].getBoundingClientRect(), b = l.children[1].getBoundingClientRect(); return a.right <= b.left; })()"), "Häkchen steht links neben dem Namen")
        pg.locator("#own-box").scroll_into_view_if_needed(); pg.screenshot(path=SHOTS / "profile-aufraeumen.png")
        pg.click("[data-act=oprof-own-del]"); pg.click("#dlg button[value=cancel]")
        check(pg.locator("#own-list label").count() == 12, "Abbrechen löscht nichts")
        pg.click("[data-act=oprof-own-del]"); pg.click("#dlg button[value=ok]")
        until(pg, "document.querySelector('#dlg-text').textContent.includes('behalten')")
        check("11 gelöscht, 1 behalten" in pg.text_content("#dlg-text") and "eSUN PLA 3" in pg.text_content("#dlg-text"), "Eingestelltes Profil bleibt", pg.text_content("#dlg-text"))
        pg.click("#dlg button[value=ok]"); pg.fill("#own-q", "")
        check(pg.locator("#own-list label").count() == 2, "Nur eingestelltes und fremdes Profil übrig")
        until(pg, "window.__om.S.presets.filament.filter(p => p.name.startsWith('eSUN')).length === 1")
        check(True, "Auswahllisten aktualisiert")

        # leerer Kopf: Drucker meldet nichts → Marke warnt; meldet er selbst → nur eine Meldung
        hints = pg.evaluate("""async () => { const { S } = window.__om; const c = await import('./check.js'); const f = window.fetch, r = [];
            S.printerFilaments = true; S.state.slots = [{ name: 'a' }, { name: 'b', empty: true }];
            for (const sl of [[], [{ index: 0, type: 'PLA' }]]) {
              window.fetch = async (u, o) => /jobs\\/xx/.test(u) ? new Response(JSON.stringify({ result: { filaments: [{ name: 'Elegoo PLA @ECC' }, { name: 'Elegoo PLA @ECC' }], grams: [5, 5] } }), { headers: { 'Content-Type': 'application/json' } })
                : /printer\\/filaments/.test(u) ? new Response(JSON.stringify({ slots: sl }), { headers: { 'Content-Type': 'application/json' } }) : f(u, o);
              r.push((await c.printHints('xx')).filter(t => /leer/.test(t)));
            } window.fetch = f; return r; }""")
        check([len(x) for x in hints] == [1, 1], "Leerer Kopf wird genau einmal gemeldet", str(hints))
        check(not errors, "keine JS-Fehler", str(errors))
        b.close()
finally:
    os.killpg(srv.pid, signal.SIGTERM)
print("FEHLER:" if fails else "Alles OK", fails or "")
sys.exit(bool(fails))
