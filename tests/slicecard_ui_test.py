#!/usr/bin/env python3
"""UI-Test „Das gilt für diesen Slice“ und Vorab-Check. Startet selbst einen Testserver mit nachgestellten Profilen
und tests/fake_orca.py, braucht also weder Docker noch Drucker:  python3 tests/slicecard_ui_test.py [--keep PORT]
--keep: nur den Server mit den Testprofilen starten (zum Ausprobieren im Browser)."""
import json, os, struct, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
T = Path(tempfile.mkdtemp())
M = "Elegoo Centauri Carbon 0.4 nozzle"


def profiles():
    v = T / "prof/Elegoo"
    for d in ("machine", "process", "filament"):
        (v / d).mkdir(parents=True)
    idx = {"name": "Elegoo", "machine_list": [], "process_list": [], "filament_list": []}

    def add(t, name, vals):
        fn = f"{t}/{len(idx[t + '_list'])}.json"
        extra = {} if t == "machine" else {"compatible_printers": [M]}
        (v / fn).write_text(json.dumps({"name": name, "type": t, "instantiation": "true", **extra, **vals}))
        idx[t + "_list"].append({"name": name, "sub_path": fn})
    add("machine", M, {"printer_model": "Elegoo Centauri Carbon", "nozzle_diameter": ["0.4"], "printable_height": "256",
                       "printable_area": ["0x0", "256x0", "256x256", "0x256"]})
    for n, h in (("0.20mm Standard", "0.2"), ("0.12mm Fine", "0.12"), ("0.28mm Draft", "0.28"), ("0.20mm Strength", "0.2")):
        add("process", f"{n} @Elegoo CC 0.4 nozzle", {"layer_height": h, "wall_loops": "2", "sparse_infill_density": "15%",
                                                     "brim_type": "no_brim", "enable_support": "0"})
    for n, t, temp, lo, hi, bed in (("Elegoo PLA @ECC", "PLA", 210, 190, 230, 60), ("Elegoo PETG @ECC", "PETG", 240, 230, 260, 70),
                                    ("Elegoo ABS @ECC", "ABS", 260, 240, 280, 100)):
        add("filament", n, {"filament_type": [t], "nozzle_temperature": [str(temp)], "nozzle_temperature_range_low": [str(lo)],
                            "nozzle_temperature_range_high": [str(hi)], "textured_plate_temp": [str(bed)], "hot_plate_temp": [str(bed)],
                            "cool_plate_temp": ["35" if t == "PLA" else "0"]})
    (T / "prof/Elegoo.json").write_text(json.dumps(idx))


def box(x, y, z):
    v = [(a, b, c) for a in (0, x) for b in (0, y) for c in (0, z)]
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tri = [t for a, b, c, d in q for t in ((a, b, c), (a, c, d))]
    f = T / f"box{x}x{y}x{z}.stl"
    f.write_bytes(b"\0" * 80 + struct.pack("<I", len(tri)) + b"".join(
        struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v[i]) for i in t) + b"\0\0" for t in tri))
    return str(f)


def serve(port):
    profiles()
    orca = T / "orca"
    orca.write_text(f'#!/bin/sh\nexec {sys.executable} {ROOT}/tests/fake_orca.py "$@"\n')
    orca.chmod(0o755)
    env = {**os.environ, "DATA_DIR": str(T / "data"), "ORCA_PROFILES": str(T / "prof"), "ORCA_BIN": str(orca)}
    (T / "data").mkdir()
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
                         cwd=ROOT / "addon/orca_server_beta", env=env)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info"); return p
        except OSError:
            time.sleep(.5)
    raise SystemExit("Server startet nicht")


if "--keep" in sys.argv:
    port = int(sys.argv[-1])
    srv = serve(port)
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/state", json.dumps({"setup_done": True}).encode(), {"Content-Type": "application/json"}, method="PUT")
    urllib.request.urlopen(r)
    box(40, 30, 20); box(10, 10, 100); print("Testmodelle:", T, flush=True)
    srv.wait(); sys.exit()

from playwright.sync_api import sync_playwright
srv, fails, errors = serve(8771), [], []
BASE = "http://127.0.0.1:8771"
SHOTS = Path(os.environ.get("SHOTS", T)); SHOTS.mkdir(exist_ok=True)


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


try:
    with sync_playwright() as p:
        exe = "/opt/pw-browsers/chromium"
        b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": 400, "height": 850})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.request.put(BASE + "/api/state", data={"setup_done": True})
        pg.goto(BASE)
        pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2")
        pg.wait_for_timeout(1200)
        txt = lambda s: pg.inner_text(s)
        dot = lambda: pg.evaluate("document.querySelector('#bottomnav [data-view=settings]').classList.contains('dot')")
        wait = lambda ms=900: pg.wait_for_timeout(min(ms, 700))
        # 🧪 liegt frei, obwohl „Diese Platte ist leer“ da ist
        for w in (360, 400, 430, 1400):
            pg.set_viewport_size({"width": w, "height": 850}); wait(300)
            hit = pg.evaluate("""() => { const b = [...document.querySelectorAll('#tools-prep button')].find(x => x.textContent.includes('🧪')), r = b.getBoundingClientRect();
                return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === b; }""")
            check(hit, f"🧪 bei {w} px frei")
        pg.set_viewport_size({"width": 400, "height": 850})
        check("unverändert" in txt("#slice-card-sum"), "Karte: unverändert", txt("#slice-card-sum"))
        check(pg.locator("#pre-check").is_hidden(), "Vorab-Check ohne Teile unsichtbar")

        pg.set_input_files("#file-input", box(40, 30, 20)); pg.wait_for_function("window.__om.plate.objects.length === 1"); wait()
        seen = lambda sel: pg.evaluate("s => { const e = document.querySelector(s), r = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }", sel)
        check(seen("#btn-slice"), "Handy: „Platte slicen“ ohne Scrollen sichtbar")
        check(pg.locator("#object-panel").is_hidden(), "Handy: Teil-Fenster geht nicht von selbst auf")
        pg.evaluate("window.__om.plate.select(window.__om.plate.objects[0])"); wait(300)
        check(seen("#btn-slice") and pg.locator("#quick-mode").is_hidden(), "Teil gewählt: nur sein Fenster und der Slicen-Knopf")
        pg.screenshot(path=str(SHOTS / "teil.png")); pg.evaluate("window.__om.plate.select(null)"); wait(300)
        check("alles gut" in pg.text_content("#pre-check-sum"), "PLA-Quader: grün", pg.text_content("#pre-check-sum"))
        pg.locator("#slots select").first.select_option("Elegoo PETG @ECC"); wait(1500)
        check("Kein Rand" in pg.text_content("#pre-check-sum"), "PETG ohne Brim: Hinweis", pg.text_content("#pre-check-sum"))
        pg.screenshot(path=str(SHOTS / "check.png"))
        pg.click("#pre-check-sum"); pg.click("#pre-check-body [data-fix]"); wait(1500)
        check("alles gut" in pg.text_content("#pre-check-sum"), "Beheben: Rand an, grün", pg.text_content("#pre-check-sum"))
        check(pg.evaluate("window.__om.S.state.quick.brim") == "outer", "Rand steht in der Schnellwahl")
        check("Rand" in txt("#slice-card-sum"), "Karte nennt den Rand", txt("#slice-card-sum"))
        pg.select_option("#quick-brim", "profile"); wait(1200)
        pg.select_option("#sel-bed", "Cool Plate"); wait(1500)
        check("🔴" in pg.text_content("#pre-check-sum") and "Druckplatte" in pg.text_content("#pre-check-sum"), "PETG auf kalter Platte: rot", pg.text_content("#pre-check-sum"))
        pg.select_option("#sel-bed", "Textured PEI Plate"); wait(1500)
        if not pg.evaluate("document.querySelector('#pre-check').open"): pg.click("#pre-check-sum")
        pg.click("#pre-check-body [data-mute]"); wait(1000)
        check("alles gut" in pg.text_content("#pre-check-sum"), "Ausblenden wirkt", pg.text_content("#pre-check-sum"))
        pg.click("#pre-check-body [data-unmute]"); wait(1000)
        check("Kein Rand" in pg.text_content("#pre-check-sum"), "Wieder einblenden wirkt")

        # Änderung im Einstellungen-Reiter → Punkt, Karte, ↺
        pg.evaluate("() => { const S = window.__om.S; S.edits.process.wall_loops = '4'; S.edits.process.layer_height = '0.36'; S.bus.dispatchEvent(new CustomEvent('edits-changed')); }"); wait(1000)
        check(dot(), "Punkt am Einstellungen-Reiter")
        check("2 eigene Änderungen" in txt("#slice-card-sum"), "Karte zählt eigene Änderungen", txt("#slice-card-sum"))
        check("Schichthöhe" in pg.text_content("#pre-check-sum"), "Zu große Schichthöhe: rot", pg.text_content("#pre-check-sum"))
        pg.click("#slice-card-sum"); wait(300)
        check("2 → 4" in txt("#slice-card-body"), "Karte zeigt alt → neu", txt("#slice-card-body"))
        pg.locator("#slice-card").screenshot(path=str(SHOTS / "card.png"))
        pg.locator("#slice-card-body [data-sc=reset]").nth(1).click(); wait(1000)
        check(pg.evaluate("Object.keys(window.__om.S.edits.process).join()") == "wall_loops", "↺ setzt nur diesen Wert zurück")

        # Slicen → Vorschau zeigt, womit gesliced wurde, Prüfdialog nennt den offenen Hinweis
        pg.click("#btn-slice"); pg.wait_for_selector("#view-preview.active", timeout=60000); wait(1500)
        check("1 eigene Änderung" in txt("#pv-used summary"), "Vorschau nennt eigene Änderung", txt("#pv-used summary"))
        pg.click("#pv-used summary"); check("Wände: 2 → 4" in txt("#pv-used") and "Kein Rand" in txt("#pv-used"), "Vorschau: Werte und Hinweis", txt("#pv-used"))
        pg.locator("#view-preview").screenshot(path=str(SHOTS / "preview.png"))
        check(seen("#view-preview [data-act=print]"), "Drucken-Knopf ohne Scrollen sichtbar")
        pg.click("#view-preview [data-act=print]"); wait(500)
        check("kein Drucker" in txt("#dlg-text"), "Ohne Drucker: Hinweis vor der Platten-Abfrage"); pg.click("#dlg button[value=cancel]")
        pg.route("**/api/printer/status", lambda r: r.fulfill(json={"type": "sdcp", "ip": "127.0.0.1", "connected": True, "state": "bereit", "caps": {}}))
        pg.click("#view-preview [data-act=print]"); wait(1000)
        check("Kein Rand" in txt("#mc-checks"), "Prüfdialog nennt offenen Hinweis")
        check(pg.locator("#mc-go").is_disabled(), "„Druck starten“ bleibt gesperrt, bis „Platte leer“ bestätigt ist")
        pg.screenshot(path=str(SHOTS / "dialog.png"))
        pg.click("[data-act=mc-cancel]")
        # Eingelegtes Filament passt nicht
        pg.route("**/api/printer/filaments", lambda r: r.fulfill(json={"source": "Canvas", "slots": [{"index": 0, "type": "PLA", "remaining_g": 1}]}))
        h = pg.evaluate("async () => { window.__om.S.printerFilaments = true; const m = await import('./check.js'); return m.printHints(window.__om.S.currentJob); }")
        check(any("steckt PLA" in x and "PETG" in x for x in h) and any("noch 1 g" in x for x in h), "Falsches Filament und zu wenig Rest erkannt", str(h))

        # Teil geändert → Slice veraltet; Werte je Teil in der Karte; Schnellwahl ersetzt und holt zurück; Eingaben geprüft
        check(pg.locator("#pv-stale").is_hidden(), "Slice aktuell: kein Hinweis")
        pg.evaluate("window.__om.plate.setObjectSetting(window.__om.plate.objects[0].uid, 'wall_loops', '6')"); wait()
        check(pg.locator("#pv-stale").is_visible(), "Teil geändert: „neu slicen“ in der Vorschau")
        pg.click("[data-act=go-prepare]"); wait()
        check("neu slicen" in txt("#slice-status"), "… und beim Vorbereiten", txt("#slice-status"))
        if not pg.evaluate("document.querySelector('#slice-card').open"): pg.click("#slice-card-sum")
        check("box40x30x20: Wände" in txt("#slice-card-body") and "→ 6" in txt("#slice-card-body"), "Karte nennt den Wert des Teils", txt("#slice-card-body"))
        pg.click("[data-sc=part]"); wait()
        check(pg.evaluate("Object.keys(window.__om.plate.objects[0].settings).length") == 0, "↺ am Teil wirkt")
        check(pg.locator("#pv-stale").evaluate("e => e.classList.contains('hidden')"), "Zurückgenommen: Slice wieder aktuell")
        pg.click("#quick-mode [data-mode=strong]"); wait(1000)
        check("Wände 4" in txt("#slice-card-body"), "Schnellwahl nennt ersetzten Wert", txt("#slice-card-body"))
        pg.click("[data-sc=undrop]"); wait()
        check(pg.evaluate("window.__om.S.edits.process.wall_loops") == "4", "Ersetzten Wert zurückgeholt")
        pg.click("#bottomnav [data-view=settings]"); wait(1200)
        check("Vorrang" in txt("#set-quick-note"), "Hinweis bei aktiver Schnellwahl stimmt", txt("#set-quick-note"))
        pg.fill("#set-search", "Fülldichte"); wait(600)
        inp = pg.locator(".opt", has_text="sparse_infill_density").first.locator(".val input")
        check(inp.input_value() == "40", "Einstellungen zeigen den geltenden Wert (Stabil: 40)", inp.input_value())
        for bad in ("abc", "15%55", "140"):
            inp.fill(bad); inp.press("Enter"); wait(200)
            check(pg.evaluate("window.__om.S.edits.process.sparse_infill_density") is None and inp.input_value() == "40", f"Eingabe „{bad}“ abgelehnt")
        inp.fill("15"); inp.press("Enter"); wait(300)
        check(pg.evaluate("window.__om.S.edits.process.sparse_infill_density") == "15%", "Profilwert 15 % trotz Stabil einstellbar")

        # zweites Teil: nah an der Mitte, nicht in der Ecke
        pg.click("#bottomnav [data-view=prepare]"); pg.set_input_files("#file-input", box(10, 10, 100)); pg.wait_for_function("window.__om.plate.objects.length === 2"); wait()
        check(pg.evaluate("window.__om.plate.partInfo().every(p => p.edge > 30)"), "Zweites Teil mit Abstand zur Kante")
        pg.evaluate("() => { const P = window.__om.plate; P.objects[1].x = 7; P.showPlate(); P.setObjectSetting(P.objects[1].uid, 'brim_type', 'outer_only'); P.setObjectSetting(P.objects[1].uid, 'brim_width', '5'); }"); wait()
        pg.screenshot(path=str(SHOTS / "zwei.png"))

        # Drehen lässt das Teil auf der Platte, Anordnen setzt die Gruppe in die Mitte
        r = pg.evaluate("""() => { const P = window.__om.plate, o = P.objects[1]; o.x = 20; o.y = 20; P.select(o); const i = document.querySelector('#obj-rx'); i.value = 90; i.dispatchEvent(new Event('change'));
            const inside = o.inside; P.arrange(); P.select(null); const b = P.objects.reduce((a, q) => [Math.min(a[0], q.bbox.min.x), Math.max(a[1], q.bbox.max.x)], [999, -999]); return [inside, (b[0] + b[1]) / 2]; }""")
        check(r[0], "Gekipptes Teil bleibt auf der Platte"); check(abs(r[1] - 128) < 0.5, "Anordnen mittig", str(r))
        # Materialwissen und Empfehlung passend zum Bauteil
        rec = pg.evaluate("""async () => { const m = await import('./materials.js'), e = t => ({ type: t, nozzle: 0.4, layer: 0.2 });
            const p = (l, h, c) => ({ length: l, height: h, contact: c, volume: l * l * h, surface: 4 * l * h + 2 * l * l, ceiling: 0 });
            const R = (q, u, t) => m.recommend(q, u, e(t)).set;
            return { klein: R(p(40, 20, 1600), 'alltag', 'PLA'), gross: R(p(200, 60, 40000), 'last', 'PLA'), abs: R(p(200, 60, 40000), 'last', 'ABS'), turm: R(p(100, 100, 100), 'deko', 'PLA'),
              keys: ['PLA+', 'PETG-CF', 'PA6-GF', 'PCTG', 'PC', 'TPU 95A', 'PP', 'PPA-CF', 'PLA-CF'].map(t => { const x = m.material(t); return x && x.key + (x.fiber ? '*' : ''); }) }; }""")
        check(rec["klein"]["wall_loops"] == "3" and "brim_type" not in rec["klein"], "Empfehlung kleines PLA-Teil", str(rec["klein"]))
        check(int(rec["gross"]["wall_loops"]) > 4 and rec["gross"]["sparse_infill_density"] == "30%", "Empfehlung großes belastetes Teil", str(rec["gross"]))
        check(rec["abs"]["sparse_infill_density"] == "25%" and rec["abs"]["brim_width"] == "8", "ABS: weniger Füllung, breiter Rand", str(rec["abs"]))
        check(rec["turm"].get("brim_type") == "outer_only", "Hohes schmales Teil bekommt Rand", str(rec["turm"]))
        check(rec["keys"] == ["PLA", "PETG*", "PA*", "PETG", "PC", "TPU", None, None, "PLA*"], "Materialnamen erkannt", str(rec["keys"]))
        wait()
        if not pg.evaluate("document.querySelector('#pre-check').open"): pg.click("#pre-check-sum")
        pg.click("[data-box=advice] > summary"); wait(300); pg.click("[data-purpose=last]"); wait()
        pg.locator("#pre-check").screenshot(path=str(SHOTS / "advice.png"))
        pg.click("[data-advice='0']"); wait(1200)
        check(pg.evaluate("window.__om.plate.objects[0].settings.sparse_infill_density") == "30%", "Empfehlung bei mehreren Teilen nur für dieses Teil")
        check("Übernommen" in txt("[data-box=advice]"), "Danach: übernommen", txt("[data-box=advice]"))
        pg.click("[data-unadvice]"); wait(1200)
        check(not pg.evaluate("window.__om.plate.objects[0].settings.sparse_infill_density"), "Empfehlung an derselben Stelle zurückgenommen")
        pg.click("[data-advice='0']"); wait(1200)

        # Teile ineinander: echter Schnitt wird gemeldet, Nachbar nicht
        col = """() => { const P = window.__om.plate, [a, b] = P.objects, v = b.mesh.position.clone(), back = v.clone();
          const put = (x, y) => { v.set(x - b.mesh.position.x, y - b.mesh.position.y, 0); b.mesh.position.add(v); b.mesh.updateMatrixWorld(true); b.bbox.translate(v); return P.collisions().length; };
          const w = (a.bbox.max.x - a.bbox.min.x + b.bbox.max.x - b.bbox.min.x) / 2;
          const r = [put(a.mesh.position.x + 3, a.mesh.position.y + 2), put(a.mesh.position.x + w + 0.05, a.mesh.position.y)]; put(back.x, back.y); return r; }"""
        got = pg.evaluate(col); check(got == [1, 0], "Ineinander stehende Teile erkannt, Nachbarn nicht", str(got))

        # Teil auf der Kante: hinlegen statt Rand, mit einem Tipp gelöst
        pg.evaluate("const P = window.__om.plate; P.select(P.objects[0])"); wait(400)
        pg.fill("#obj-rx", "45"); pg.press("#obj-rx", "Tab"); wait(1200)
        check("Kante" in pg.text_content("#pre-check-sum") and "🔴" in pg.text_content("#pre-check-sum"), "Teil auf der Kante: rot", pg.text_content("#pre-check-sum"))
        pg.evaluate("document.querySelector('#pre-check').open = false"); wait(300)
        pg.click("#go-fix"); wait(1500)
        check("Kante" not in pg.text_content("#pre-check-sum"), "Hinlegen löst es", pg.text_content("#pre-check-sum"))
        pg.evaluate("document.querySelector('#pre-check').open = true"); wait(300)
        pg.evaluate("window.__om.plate.select(null)"); wait(300)

        # Gekippter Turm: Hinlegen bleibt auf der Platte. Klick am rechten Rand: Teil klebt nicht an der Maus.
        pos = pg.evaluate("""async () => { const P = window.__om.plate, o = P.objects[0], old = [o.x, o.y, o.sz];
          o.sz = 5; P.select(o); return old; }""")
        pg.fill("#obj-ry", "30"); pg.press("#obj-ry", "Tab"); wait(600)
        pg.evaluate("window.__om.plate.orientParts([window.__om.plate.objects[0].uid])"); wait(600)
        check(pg.evaluate("window.__om.plate.objects[0].inside") and not pg.evaluate("window.__om.plate.collisions().length"), "Hinlegen bleibt auf der Platte")
        pg.evaluate("window.__om.plate.objects[0].sz = 1"); pg.fill("#obj-ry", "0"); pg.press("#obj-ry", "Tab"); wait(400); pg.evaluate("window.__om.plate.select(null)"); wait(300)

        # Hohes schmales Teil: Hinlegen statt Rand; wer es stehen lassen will, bekommt den Rand. Eigene Drehung bleibt.
        for k in ("rx", "ry", "rz"):
            pg.evaluate("window.__om.plate.select(window.__om.plate.objects[0])"); pg.fill(f"#obj-{k}", "0"); pg.press(f"#obj-{k}", "Tab"); wait(250)
        pg.evaluate("""() => { const P = window.__om.plate, o = P.objects[0]; window.__tall = [o.s, o.sx, o.sy, o.sz, { ...o.settings }, o.x, o.y]; P.select(o); o.settings.brim_type = 'no_brim';
          const b = o.bbox, w = b.max.x - b.min.x, d = b.max.y - b.min.y, h = b.max.z - b.min.z; o.sx = 10 / w; o.sy = 14 / d; o.sz = 150 / h; }""")
        pg.fill("#obj-rz", "30"); pg.press("#obj-rz", "Tab"); wait(1500)
        t = pg.text_content("#pre-check-body")
        check("hoch und schmal" in t and "statt 150 mm" in t and "Kein Rand" not in t, "Turm: ein Hinweis, Hinlegen", t[:300])
        pg.evaluate("window.__om.S.state.check_off = ['tall']; document.dispatchEvent(new Event('plate-shown')); window.__om.plate.select(window.__om.plate.objects[0])")
        pg.fill("#obj-rz", "31"); pg.press("#obj-rz", "Tab"); wait(1200)
        t = pg.text_content("#pre-check-body")
        check("Kein Rand" in t and "hoch und schmal" not in t and "wieder zeigen (1)" in t, "Ausgeblendet: dafür Rand angeboten, zurückholbar", t[:300])
        pg.evaluate("window.__om.S.state.check_off = []")
        pg.fill("#obj-rz", "30"); pg.press("#obj-rz", "Tab"); wait(1200)
        pg.evaluate("document.querySelector('#pre-check').open = false"); wait(300)
        pg.click("#go-fix"); wait(1500)
        got = pg.evaluate("""() => { const o = window.__om.plate.objects[0], b = o.bbox, e = o.mesh.matrixWorld.elements;
          const ang = [0, 4, 8].map(i => [Math.hypot(e[i], e[i + 1]), Math.atan2(e[i + 1], e[i]) * 180 / Math.PI]).sort((p, q) => q[0] - p[0])[0][1];
          return [b.max.z - b.min.z, ((ang % 90) + 90) % 90, o.inside]; }""")
        check(got[0] < 15 and min(abs(got[1] - 30), abs(got[1] - 60)) < 1 and got[2], "Hingelegt, eigene Drehung (30°) bleibt", str(got))
        got_h = got[0]
        check("hoch und schmal" not in pg.text_content("#pre-check-body"), "Hinweis erledigt")
        pg.evaluate("window.__om.plate.select(window.__om.plate.objects[0])"); pg.fill("#obj-x", "90"); pg.press("#obj-x", "Tab"); wait(300)
        got = pg.evaluate("() => { const b = window.__om.plate.objects[0].bbox; return (b.max.x + b.min.x) / 2; }")
        check(abs(got - 90) < .1 and pg.input_value("#obj-x") == "90.0", "X = Mitte des Teils, auch gekippt", str(got))
        ang = lambda: [float(pg.input_value(f"#obj-r{k}")) for k in "xyz"]
        a0 = ang(); check(min(abs(a0[2] % 90 - 30), abs(a0[2] % 90 - 60)) < .1, "Drehen Z zeigt weiter die eigene Drehung", str(a0))
        pg.fill("#obj-rz", str(a0[2] + 10)); pg.press("#obj-rz", "Tab"); wait(300)
        h = pg.evaluate("() => { const b = window.__om.plate.objects[0].bbox; return b.max.z - b.min.z; }")
        check(abs(h - got_h) < .05 and abs(ang()[2] - a0[2] - 10) < .05, "Liegendes Teil dreht auf dem Bett, kippt nicht", f"{h} {ang()}")
        pg.fill("#obj-rz", str(a0[2])); pg.press("#obj-rz", "Tab"); wait(300)
        was = pg.evaluate("[window.__om.plate.objects[0].rx, window.__om.plate.objects[0].ry, window.__om.plate.objects[0].rz]")
        pg.evaluate("window.__om.plate.orientParts([window.__om.plate.objects[0].uid])"); wait(300)
        check(was == pg.evaluate("[window.__om.plate.objects[0].rx, window.__om.plate.objects[0].ry, window.__om.plate.objects[0].rz]"), "Liegt schon gut: nichts wird verdreht")
        for k in "xy":
            pg.fill(f"#obj-r{k}", "0"); pg.press(f"#obj-r{k}", "Tab"); wait(250)
        h = pg.evaluate("() => { const b = window.__om.plate.objects[0].bbox; return b.max.z - b.min.z; }")
        check(abs(h - 150) < .1 and abs(ang()[2] - a0[2]) < .1, "X und Y auf 0: steht wieder, Drehung bleibt", f"{h} {ang()}")
        pg.evaluate("() => { const o = window.__om.plate.objects[0]; [o.s, o.sx, o.sy, o.sz, o.settings, o.x, o.y] = window.__tall; }")
        for k in ("rx", "ry", "rz"):
            pg.fill(f"#obj-{k}", "0"); pg.press(f"#obj-{k}", "Tab"); wait(250)
        pg.evaluate("document.querySelector('#pre-check').open = true"); wait(300)

        # Zu großes Teil: klare Meldung, passend verkleinern
        pg.evaluate("const P = window.__om.plate; P.select(P.objects[0])"); pg.evaluate("window.__s0 = window.__om.plate.objects[0].s")
        pg.fill("#obj-s", "2000"); pg.press("#obj-s", "Tab"); wait(900)
        check("zu groß" in pg.text_content("#pre-check-body"), "Zu großes Teil erkannt", pg.text_content("#pre-check-sum"))
        pg.evaluate("document.querySelector('#pre-check').open = false"); wait(300); pg.click("#go-fix"); wait(1200)
        check(pg.evaluate("window.__om.plate.objects[0].inside") and "zu groß" not in pg.text_content("#pre-check-body"), "Passend verkleinert")
        pg.fill("#obj-s", str(pg.evaluate("window.__s0"))); pg.press("#obj-s", "Tab"); wait(500)
        pg.evaluate("document.querySelector('#pre-check').open = true"); pg.evaluate("window.__om.plate.select(null)"); wait(300)

        # Speichern bei aktiver Schnellwahl: der eigene Wert und die Vorlage landen im Profil
        pg.click("#quick-mode [data-mode=strong]"); wait()
        pg.evaluate("window.__om.S.edits.process.wall_loops = '7'"); pg.click("#bottomnav [data-view=settings]"); wait(800)
        pg.click("[data-act=set-save]"); wait(400); pg.fill("#dlg-input", "Fest 7"); pg.press("#dlg-input", "Enter"); wait(2500)
        got = pg.evaluate("fetch('api/presets/process/Fest%207').then(r => r.json()).then(d => [String([].concat(d.values.wall_loops)[0]), String([].concat(d.values.sparse_infill_density)[0]), window.__om.S.state.quick.mode, window.__om.S.state.process])")
        check(got[0] == "7" and got[2] == "profile" and got[3] == "Fest 7", "Speichern mit Schnellwahl behält eigenen Wert und Vorlage", str(got))
        pg.evaluate("window.__om.S.edits.process.wall_loops = '4'")  # für die folgenden Schritte wieder eine offene Änderung
        pg.click("#bottomnav [data-view=prepare]"); wait()

        # Eingabetaste im Textfeld = OK
        pg.evaluate("import(new URL('core.js', document.querySelector('script[type=module]').src)).then(m => m.dialog('Name?', { input: 'x' })).then(r => { window.__dlg = r; }); 0"); wait(400)
        pg.fill("#dlg-input", "Mein Profil"); pg.press("#dlg-input", "Enter"); wait(300)
        check(pg.evaluate("window.__dlg") == "Mein Profil", "Eingabetaste bestätigt den Dialog")
        check("trocknen" in pg.locator("[data-box='m-PETG']").text_content(), "Materialtipps da")

        # Langsam abkühlen: Vorschlag bei ABS, Einstellung landet im Endcode; bei PLA wirkt sie nicht
        pg.locator("#slots select").first.select_option("Elegoo ABS @ECC"); wait(); wait()
        check(pg.locator("#go-line").is_visible() and pg.locator("#go-check span").count() == 1, "Über dem Slicen-Knopf genau ein Hinweis", txt("#go-line"))
        check(pg.locator("#pre-check-body > .sc-row").count() <= 2, "Höchstens zwei Hinweise offen, Rest zugeklappt")
        if pg.locator("[data-box=more]").count() and not pg.evaluate("document.querySelector('[data-box=more]').open"): pg.click("[data-box=more] > summary"); wait(200)
        b_ = pg.locator("#pre-check-body [data-fix]", has_text="30 min einschalten"); check(b_.count() == 1, "ABS: langsames Abkühlen vorgeschlagen"); b_.click(); wait(); wait()
        check("langsam ab" in pg.locator("#slice-card-body").text_content(), "Karte nennt das Abkühlen")
        pg.click("#btn-slice"); pg.wait_for_selector("#view-preview.active", timeout=60000); wait()
        job = pg.evaluate("window.__om.S.currentJob"); mj = pg.request.get(f"{BASE}/api/jobs/{job}/gcode").text()
        import re
        steps = [int(x) for x in re.findall(r"^M140 S(\d+)", mj, re.M)]
        secs = sum(int(x) for x in re.findall(r"^G4 P(\d+)", mj, re.M)) / 1000
        check(steps[-1] == 0 and steps[-13:-1] == list(range(95, 39, -5)) and abs(secs - 1800) < 120, "Endcode: 95 → 40 °C in 30 min, dann aus", f"{steps} {secs}")
        pg.click("#bottomnav [data-view=prepare]"); pg.locator("#slots select").first.select_option("Elegoo PLA @ECC"); wait(); wait()
        check("langsam ab" not in pg.locator("#slice-card-body").text_content(), "PLA: kein langsames Abkühlen")

        # alles verwerfen (mit Rückfrage)
        pg.click("#bottomnav [data-view=prepare]"); wait(300)
        if not pg.evaluate("document.querySelector('#slice-card').open"): pg.click("#slice-card-sum")
        pg.click("[data-sc=discard]"); wait(300); pg.locator("dialog[open] button", has_text="Verwerfen").click(); wait(900)
        check(not dot(), "Verwerfen: Punkt weg")
        # Tempo: Prüfung mit großem Modell (400.000 Dreiecke)
        ms = pg.evaluate("""() => { const o = window.__om.plate.objects[0], g = o.mesh.geometry, P = g.attributes.position, A = P.constructor;
            const n = 1200000, a = new Float32Array(n * 3); for (let i = 0; i < a.length; i++) a[i] = P.array[i % P.array.length];
            const save = g.attributes.position; g.attributes.position = new A(a, 3); o._pi = null; const t = performance.now(); window.__om.plate.partInfo(); const d = performance.now() - t;
            g.attributes.position = save; o._pi = null; return d; }""")
        check(ms < 400, f"Prüfung großes Modell {ms:.0f} ms (danach zwischengespeichert)")
        check(not errors, "keine JS-Fehler", str(errors))
        b.close()
finally:
    srv.terminate()
print("FEHLER:" if fails else "Alles OK", fails or "")
sys.exit(bool(fails))
