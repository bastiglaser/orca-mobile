#!/usr/bin/env python3
"""UI-Test des Vorab-Checks am Objekt: Überhänge, dünne Wände, „Alle beheben“, Werte direkt ändern, Zweck-Schalter,
feinere Schichten bei „Max. Qualität“, Flussreserve bei „Max. Speed“. Startet den Testserver selbst:
python3 tests/precheck_ui_test.py   (braucht Node für die Testformen, weder Docker noch Drucker)"""
import json, os, subprocess, sys, tempfile, urllib.request, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PORT = 8772
BASE = f"http://127.0.0.1:{PORT}"
STL, SHOTS = Path(tempfile.mkdtemp()), Path(os.environ.get("SHOTS", tempfile.mkdtemp()))
SHOTS.mkdir(exist_ok=True)
subprocess.run(["node", str(ROOT / "tests/analyze_test.mjs"), "--stl", str(STL)], check=True, stdout=subprocess.DEVNULL)
def vase(name, wall):
    """Offener Becher, oben 32 mm: nur Außenhaut (wall=0) oder mit Wandstärke"""
    import math, struct
    P = lambda r, z, i: (r * math.cos(i * math.pi / 32), r * math.sin(i * math.pi / 32), z)  # noqa: E731
    t = [f for i in range(64) for f in ((P(12, 0, i), P(12, 0, i + 1), P(16, 20, i)), (P(16, 20, i), P(12, 0, i + 1), P(16, 20, i + 1)), ((0, 0, 0), P(12, 0, i + 1), P(12, 0, i)))]
    for i in range(64) if wall else ():
        a, b, c, d = P(12 - wall, wall, i), P(12 - wall, wall, i + 1), P(16 - wall, 20, i), P(16 - wall, 20, i + 1)
        t += [(a, c, b), (c, d, b), ((0, 0, wall), a, b), (P(16, 20, i), P(16, 20, i + 1), c), (c, P(16, 20, i + 1), d)]
    (STL / f"{name}.stl").write_bytes(bytes(80) + struct.pack("<I", len(t)) + b"".join(struct.pack("<12fH", 0, 0, 0, *[x for v in f for x in v], 0) for f in t))


vase("vase", 0); vase("becher", 2)
srv = subprocess.Popen([sys.executable, str(ROOT / "tests/slicecard_ui_test.py"), "--keep", str(PORT)], start_new_session=True)
fails, errors = [], []


def check(c, m, extra=""):
    print(("OK     " if c else "FEHLER ") + m, "" if c else extra, flush=True)
    c or fails.append(m)


try:
    for _ in range(60):
        try:
            if json.load(urllib.request.urlopen(BASE + "/api/state")).get("setup_done"): break
        except OSError:
            pass
        time.sleep(.5)
    with sync_playwright() as p:
        exe = "/opt/pw-browsers/chromium"
        b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = b.new_page(bypass_csp=True, viewport={"width": 400, "height": 850})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE)
        pg.wait_for_function("window.__om && document.querySelector('#sel-process').options.length > 2"); pg.wait_for_timeout(800)
        wait = lambda ms=700: pg.wait_for_timeout(ms)
        summ, body = lambda: pg.text_content("#pre-check-sum"), lambda: pg.text_content("#pre-check-body")
        ev = pg.evaluate
        quick = lambda: ev("window.__om.S.state.quick") or {}

        def load(*names):
            """Platte leeren, Einstellungen zurück, Teile laden"""
            ev("async () => { const { S, plate: P } = window.__om; await fetch('api/state', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ quick: { mode: 'profile', supports: 'profile', brim: 'profile', ironing: false }, check_off: [], cooldown: 0 }) }); for (const k in S.edits) S.edits[k] = {}; S.state.quick = {}; S.state.check_off = []; while (P.objects.length) { P.select(P.objects[0]); P.objectAction('del'); } S.bus.dispatchEvent(new CustomEvent('edits-changed')); S.bus.dispatchEvent(new CustomEvent('quick-changed')); }")
            for i, n in enumerate(names):
                pg.set_input_files("#file-input", str(STL / f"{n}.stl")); pg.wait_for_function(f"window.__om.plate.objects.length === {i + 1}")
            wait(900)

        def box(name):
            if not ev("document.querySelector('#pre-check').open"): ev("document.querySelector('#pre-check').open = true"); wait(150)
            if not ev(f"document.querySelector('[data-box={name}]').open"): pg.click(f"[data-box={name}] > summary"); wait(200)

        # --- Hinweise am Objekt
        load("wuerfel"); check("alles gut" in summ(), "Würfel: nichts zu beanstanden", summ())
        load("insel"); check("🔴" in summ() and "frei in der Luft" in summ(), "Schwebende Insel: rot", summ())
        load("galgen"); check("🔴" in summ() and "30 mm frei heraus" in summ(), "Langer Ausleger: rot", summ())
        check("Anders hingelegt" in body(), "… mit der günstigsten Lösung zuerst: hinlegen statt Stützen", body()[:300])
        pg.click("#go-fix"); wait(1200)
        check(quick().get("supports") in (None, "profile") and "🔴" not in summ() and ev("window.__om.plate.objects.some(o => o.rx || o.ry)"), "Hingelegt, ohne Stützen", str(quick()) + summ())
        load("galgen"); ev("document.querySelector('#pre-check').open = true"); wait(300); pg.click("[data-alt]"); wait(1200)
        check(quick().get("supports") == "tree_plate" and "🔴" not in summ() and ev("window.__om.plate.partInfo()[0].height") > 30, "Auf Wunsch doch Stützen, nur auf der Druckplatte", str(quick()) + summ())
        check(str(ev("window.__om.S.edits.process.support_threshold_angle ?? 30")) == "30", "Stützen ab 60 Grad", str(ev("window.__om.S.edits.process")))
        load("kegel65"); check("frei heraus" in summ(), "Schräge mit 65 Grad: Stützen oder anders hinlegen", summ())
        load("kegel57"); check("57°" in summ() and "ohne Stützen" in summ(), "Schräge mit 57 Grad: Kühlung und Tempo statt Stützen", summ())
        pg.screenshot(path=str(SHOTS / "ueberhang.png")); pg.click("#go-fix"); wait(1200)
        ed = ev("window.__om.S.edits")
        check(ed["filament"].get("overhang_fan_threshold") in (["25%"], "25%") and quick().get("supports") in (None, "profile"), "Lüfter früher an, keine Stützen", str(ed))
        check("57°" not in summ() and "Überhänge" not in summ(), "Hinweis ist danach weg", summ())
        load("kegel38"); check("38°" in body(), "Schon ab 35 Grad stärker kühlen", summ())
        ev("window.__om.S.edits.process.layer_height = '0.12'; window.__om.S.bus.dispatchEvent(new CustomEvent('edits-changed'))"); wait(900); pg.click("#go-fix"); wait(900); ed = ev("window.__om.S.edits")
        check(ed["filament"].get("overhang_fan_threshold") in (["10%"], "10%") and "overhang_2_4_speed" not in ed["process"], "Feine Schicht: Lüfter noch früher, Tempo bleibt", str(ed))
        load("kegel30"); check("alles gut" in summ(), "30 Grad: kein Hinweis", summ())
        load("kurze_bruecke")
        ev("document.querySelector('#quick-supports').value = 'tree'; document.querySelector('#quick-supports').dispatchEvent(new Event('change'))"); wait(1200)
        check("nicht gebraucht" in body(), "Stützen an, aber unnötig: Hinweis zum Ausschalten", body()[:300])
        # --- Versteckte Naht
        load("wuerfel"); proc = lambda: ev("fetch('api/state').then(r => r.json()).then(s => s.hide_seam)")  # noqa: E731
        card = lambda: pg.text_content("#slice-card-body")  # noqa: E731
        check(proc() is True and pg.is_checked("#quick-seam") and "Naht versteckt" in card(), "Versteckte Naht ist von Haus aus an", card()[:300])
        ev("document.querySelector('#slice-card').open = true"); pg.click("[data-sc=seam-off]"); wait(900)
        check(proc() is False and not pg.is_checked("#quick-seam") and "Naht versteckt" not in card(), "… und abschaltbar", card()[:300])
        pg.check("#quick-seam"); wait(900); check(proc() is True and "Naht versteckt" in card(), "… und wieder an")
        ev("window.__om.S.edits.process.seam_position = 'random'; window.__om.S.bus.dispatchEvent(new CustomEvent('edits-changed'))"); wait(700)
        check("Naht versteckt" not in card() and "Zufall" in card(), "Eigene Naht-Änderung gewinnt", card()[:400])
        load("pilz"); check("frei heraus" in summ(), "Pilz: Überstand gemeldet", summ())
        load("tisch"); check("Brücke" in summ() and "30 mm" in body(), "Lange Brücke mit Grenze für PLA", summ())
        load("kurze_bruecke"); check("alles gut" in summ(), "Kurze Brücke: kein Hinweis", summ())
        load("kegel45"); check("heraus" not in summ() and "Stützen" not in summ(), "45-Grad-Schräge: kein Hinweis", summ())
        load("schief"); check("kippt" in summ(), "Schwerpunkt neben der Standfläche", summ())
        load("offen"); check("nicht genau gemessen" in body(), "Offenes Netz: ehrlich gesagt, kein Fehler", body()[-300:])
        load("duenn")
        ev("window.__om.S.edits.process.wall_generator = 'classic'; window.__om.S.bus.dispatchEvent(new CustomEvent('edits-changed'))"); wait(900)
        check("würde fehlen" in summ(), "Dünne Wand mit klassischem Generator", summ())
        pg.click("#go-fix"); wait(1000)
        check(ev("window.__om.S.edits.process.wall_generator") == "arachne" and "würde fehlen" not in summ(), "Dünne Wand gelöst")

        # --- Nur das betroffene Teil bekommt Stützen
        load("wuerfel", "pilz"); check("„pilz“ ragt" in body(), "Zwei Teile: Hinweis nennt das richtige", summ())
        pg.click("#go-fix"); wait(1200)
        got = ev("window.__om.plate.objects.map(o => o.settings?.enable_support || '')")
        check(got == ["", "1"] and quick().get("supports") in (None, "profile"), "Stützen nur am Teil, das sie braucht", str(got))

        # --- Alle beheben
        load("pilz"); pg.locator("#slots select").first.select_option("Elegoo ABS @ECC"); wait(1500)
        ev("document.querySelector('#pre-check').open = true"); wait(400)
        check(pg.locator("[data-all]").count() == 1, "Knopf „Alle beheben“ bei mehreren Lösungen", body()[:300])
        pg.screenshot(path=str(SHOTS / "alle.png"))
        pg.click("[data-all]"); wait(1800)
        check("alles gut" in summ(), "Alles behoben", summ() + body()[:300])
        check(quick().get("supports") == "tree_plate" and quick().get("brim") == "outer", "Stützen und Rand stehen in der Schnellwahl", str(quick()))
        ev("window.__om.S.state.cooldown = 0"); pg.locator("#slots select").first.select_option("Elegoo PLA @ECC"); wait(1000)

        # --- Vor dem Slicen: nachfragen, zurück, beheben
        load("pilz"); pg.click("#btn-slice"); wait(900)
        check(pg.locator("#dlg").is_visible() and "schief" in pg.inner_text("#dlg-text"), "Sicherer Fehldruck: Rückfrage vor dem Slicen")
        pg.screenshot(path=str(SHOTS / "rueckfrage.png"))
        pg.keyboard.press("Escape"); wait(700)
        check(pg.locator("#view-prepare.active").count() == 1 and pg.locator("#btn-slice").is_enabled(), "Zurück-Taste: es wird nicht gesliced")
        pg.click("#btn-slice"); wait(700); pg.click("#dlg button[value=ok]"); pg.wait_for_selector("#view-preview.active", timeout=30000)
        check(quick().get("supports") == "tree_plate", "„Beheben und slicen“ schaltet Stützen ein")
        pg.click("#bottomnav [data-view=prepare]"); wait(400)
        load("pilz"); box("values"); pg.check("[data-auto]"); wait(500)
        pg.click("#btn-slice"); pg.wait_for_selector("#view-preview.active", timeout=30000)
        check(quick().get("supports") == "tree_plate" and not pg.locator("#dlg").is_visible(), "Automatisch übernehmen: ohne Rückfrage gelöst")
        pg.click("#bottomnav [data-view=prepare]"); wait(400); load("wuerfel"); box("values"); pg.uncheck("[data-auto]"); wait(400)

        # --- Wichtigste Werte direkt ändern
        def put(k, v): pg.fill(f"[data-val={k}]", v); pg.press(f"[data-val={k}]", "Tab"); wait(900)
        put("wall_loops", "4"); put("sparse_infill_density", "22"); put("nozzle_temperature", "215"); put("bed", "62")
        e = ev("window.__om.S.edits")
        check(e["process"] == {"wall_loops": "4", "sparse_infill_density": "22%"}, "Wände und Füllung geändert", str(e))
        check(e["filament"] == {"nozzle_temperature": ["215"], "textured_plate_temp": ["62"]}, "Düse und Bett geändert", str(e))
        check(pg.input_value("[data-val=wall_loops]") == "4" and "4 von dir geändert" in pg.inner_text("[data-box=values] > summary"), "Check zeigt die neuen Werte")
        check("4 eigene Änderungen" in pg.inner_text("#slice-card-sum"), "Karte zählt sie mit", pg.inner_text("#slice-card-sum"))
        pg.locator("#pre-check").screenshot(path=str(SHOTS / "werte.png"))
        for k, bad in (("sparse_infill_density", "140"), ("wall_loops", "-2")):
            put(k, bad)
        check(ev("window.__om.S.edits.process") == {"wall_loops": "4", "sparse_infill_density": "22%"}, "Unsinnige Werte abgelehnt", str(ev("window.__om.S.edits.process")))
        for k in ("wall_loops", "sparse_infill_density", "nozzle_temperature", "bed"): put(k, "")
        check(ev("Object.values(window.__om.S.edits).every(x => !Object.keys(x).length)"), "Leeres Feld: Wert von vorher")

        # --- Zweck und Schalter
        box("advice"); pg.check("[data-need=fit]"); wait(700)
        t = pg.text_content("[data-box=advice]"); check("Maßhaltig" in t and "Exakte Wand" in t, "„muss genau passen“ schlägt genaue Außenwand vor", t)
        pg.check("[data-need=warm]"); wait(700)
        check("nichts für draußen" in body(), "PLA für draußen: Warnung"); pg.locator("#pre-check").screenshot(path=str(SHOTS / "zweck.png"))
        pg.click("[data-advice='0']"); wait(900)
        check(ev("window.__om.S.edits.process.precise_outer_wall") == "1", "Übernehmen setzt „Exakte Wand“")
        pg.uncheck("[data-need=fit]"); pg.uncheck("[data-need=warm]"); wait(600); check("nichts für draußen" not in body(), "Schalter aus: Hinweis weg")

        # --- Freiwilliger Tipp (Glätten) drängt sich nicht über „Platte slicen“
        load("wuerfel"); ev("window.__om.plate.select(window.__om.plate.objects[0])"); pg.fill("#obj-s", "200"); pg.press("#obj-s", "Tab"); wait(300)
        ev("window.__om.plate.select(null)"); pg.click("#quick-mode [data-mode=quality]"); wait(1200); ev("document.querySelector('#pre-check').open = false"); wait(300)
        check("Glätten macht sie" in body() and pg.locator("#go-line").is_hidden(), "Glätten nur als stiller Tipp", summ() + body()[:200])
        # --- Max. Qualität: feinere Schichten nur bei Rundungen; Max. Speed: Reserve
        sent = []
        pg.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/slice") else None)

        def job():
            if pg.locator("#dlg").is_visible(): pg.click("#dlg button[value=extra]")
            pg.wait_for_selector("#view-preview.active", timeout=30000); wait(500); pg.click("#bottomnav [data-view=prepare]"); wait(300); return sent[-1]
        load("kegel45", "wuerfel"); pg.click("#quick-mode [data-mode=quality]"); wait(1200)
        ev("document.querySelector('#slice-card').open = true"); wait(200)
        check("Feinere Schichten" in pg.inner_text("#slice-card-body"), "Karte nennt die feineren Schichten", pg.inner_text("#slice-card-body"))
        pg.locator("#slice-card").screenshot(path=str(SHOTS / "qualitaet.png"))
        pg.click("#btn-slice"); wait(500); r = job()
        got = {o["name"]: o["variable_layer"] for o in r["objects"]}
        check(got == {"kegel45": {"quality": .8, "auto": True}, "wuerfel": None}, "Nur das runde Teil bekommt feinere Schichten", str(got)); check(r["flow"] == 1, "Qualität: Materialfluss unverändert")
        ev("() => { const P = window.__om.plate; P.select(P.objects[0]); P.setVariableLayer('off'); P.select(null); }"); wait(900)
        check(ev("window.__om.plate.plateForSlicing().every(o => !o.variable_layer)"), "Am Teil abschaltbar")
        ev("() => { const P = window.__om.plate; P.select(P.objects[0]); P.setVariableLayer(''); P.select(null); }")
        pg.click("#quick-mode [data-mode=speed]"); wait(1200)
        check("Reserve gegen Unterextrusion" in pg.inner_text("#slice-card-body"), "Karte nennt die Reserve")
        pg.click("#btn-slice"); wait(500); r = job()
        check(r["flow"] == .8 and all(not o["variable_layer"] for o in r["objects"]), "Speed: 80 % Materialfluss, feste Schichthöhe", str(r["flow"]))
        # --- Vase nur aus Außenhaut: nie still schließen, offen bleibt sie im Vasenmodus
        dlg = lambda: pg.locator("#dlg").is_visible()  # noqa: E731
        fix = lambda: (ev("[...document.querySelectorAll('#pre-check-body [data-fix]')].find(x => /Netz/.test(x.textContent)).click()"), wait(900))  # noqa: E731
        ids = lambda: ev("window.__om.plate.objects.map(o => o.id)")  # noqa: E731
        load("vase"); was = ids(); check("Löcher" in body(), "Vase aus Außenhaut: Hinweis", body()[:200])
        fix(); t = pg.inner_text("#dlg-text"); check(dlg() and "oben offen" in t and "32 mm" in t, "Rückfrage nennt die Öffnung", t)
        pg.screenshot(path=str(SHOTS / "vase.png")); pg.click("#dlg button[value=cancel]"); wait(700)
        check(ids() == was and "spiral_mode" not in ev("window.__om.S.edits.process"), "Abbrechen ändert nichts")
        ev("window.__om.S.state.check_auto = true"); pg.click("#btn-slice"); wait(600); r = job()
        check(r["objects"][0]["id"] == was[0], "Automatisches Übernehmen schließt sie nicht"); ev("window.__om.S.state.check_auto = false")
        load("vase"); fix(); pg.click("#dlg button[value=ok]"); wait(1200)
        check(ev("window.__om.S.edits.process.spiral_mode") == "1" and "Löcher" not in body(), "Vasenmodus an, Hinweis weg", body()[:200])
        pg.click("#btn-slice"); wait(600); r = job()
        check(str(r["overrides"]["process"].get("spiral_mode")) == "1", "Slice bekommt den Vasenmodus", str(r["overrides"]["process"]))
        check("Vasenmodus ist an" in body() and pg.locator("#go-line").is_hidden(), "Vasenmodus: stiller Tipp zum Ausschalten", body()[:200])
        ev("[...document.querySelectorAll('#pre-check-body [data-fix]')].find(x => /Ausschalten/.test(x.textContent)).click()"); wait(900)
        check("spiral_mode" not in ev("window.__om.S.edits.process") and "Löcher" in body(), "Ausgeschaltet, Hinweis auf das Loch ist wieder da")
        load("vase"); fix(); pg.click("#dlg button[value=extra]"); wait(1500); check(ids() != was and "Löcher" not in body(), "Oben schließen repariert", body()[:200])
        load("vase", "wuerfel"); fix(); check(dlg() and "allein auf der Platte" in pg.inner_text("#dlg-text") and not pg.locator("#dlg button[value=extra]").is_visible(), "Mehrere Teile: kein Vasenmodus angeboten"); pg.click("#dlg button[value=cancel]"); wait(400)
        load("becher"); check("Löcher" not in body(), "Becher mit 2 mm Wand: gewollte Öffnung, kein Hinweis", body()[:200])
        ms = ev("""() => { const P = window.__om.plate, o = P.objects[0]; o._deep = null; const t = performance.now(); P.measure(o.uid); return performance.now() - t; }""")
        check(ms < 300, f"Vermessen {ms:.0f} ms"); check(not errors, "keine JS-Fehler", str(errors))
        b.close()
finally:
    import signal
    os.killpg(srv.pid, signal.SIGTERM)
print("FEHLER:" if fails else "Alles OK", fails or "")
sys.exit(bool(fails))
