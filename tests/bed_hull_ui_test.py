#!/usr/bin/env python3
"""UI-Test große Platten (Centauri Carbon: Sperrfläche x 246–256, y 0–20): echte Grundfläche statt Umriss-Rechteck,
„In die Mitte legen“ und „Anordnen“ ändern nie die Größe, der Vorab-Check meldet Sperrfläche/Rand/Größe.  python3 tests/bed_hull_ui_test.py"""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

PORT = 8843
AREA, EXCL = ["0x0", "256x0", "256x256", "0x256"], ["246x0", "256x0", "256x20", "246x20"]
srv = subprocess.Popen([sys.executable, str(ROOT / "tests/slicecard_ui_test.py"), "--keep", str(PORT)], stdout=subprocess.DEVNULL)
fails = []


def check(ok, what, extra=""):
    print(("ok     " if ok else "FEHLER ") + what, extra if not ok else "")
    if not ok:
        fails.append(what)


try:
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/info")
            break
        except OSError:
            time.sleep(.3)
    time.sleep(1)
    with sync_playwright() as p:
        exe = "/opt/pw-browsers/chromium"
        b = p.chromium.launch(**({"executable_path": exe} if Path(exe).exists() else {}))
        pg = b.new_page(bypass_csp=True, viewport={"width": 1500, "height": 800}); pg.set_default_timeout(20000)
        pg.on("pageerror", lambda e: fails.append(f"Seitenfehler: {e}"))
        pg.goto(f"http://127.0.0.1:{PORT}/")
        pg.wait_for_function("() => document.querySelector('canvas')")
        pg.wait_for_timeout(1500)
        mod = pg.evaluate("performance.getEntriesByType('resource').map(r => r.name).find(n => n.includes('plate.js'))")
        pg.evaluate("async m => { window.P = await import(m); }", mod)

        def setup(shape, rz=0, scale=100):
            return pg.evaluate("""async ([a, e, s, rz, sc]) => { const P = window.P;
                while (P.objects.length) P.objects.pop();
                P.setMachine({printable_area: a, bed_exclude_area: e, printable_height: '250'});
                const o = await P.addShape(s); const q = P.objects[P.objects.length - 1];
                q.rz = rz; q.s = sc; P.setMachine({printable_area: a, bed_exclude_area: e, printable_height: '250'});
                return q.uid; }""", [AREA, EXCL, shape, rz, scale])

        def info():
            return pg.evaluate("() => { const i = window.P.partInfo()[0], o = window.P.objects[0]; return {excl: i.excl, tight: i.tight, big: i.big, s: o.s, rz: o.rz, inside: i.inside, "
                               "bb: [o.bbox.min.x, o.bbox.min.y, o.bbox.max.x, o.bbox.max.y]}; }")

        # Raute (Würfel 45° gedreht): Umriss-Rechteck 248 × 248 trifft die Sperrfläche, die echte Grundfläche nicht
        uid = setup({"kind": "cube", "x": 175.4, "y": 175.4, "z": 30}, rz=45)
        pg.evaluate("u => window.P.centerPart(u)", uid)
        i = info()
        check(abs(i["bb"][2] - i["bb"][0] - 248.06) < 0.5 and i["bb"][2] > 246 and i["bb"][1] < 20, "Umriss-Rechteck liegt in der Sperrfläche", str(i))
        check(i["excl"] < 0 and i["inside"], "Hülle berührt die Sperrfläche nicht (Abstand > 0)", str(i))
        check(i["s"] == 100 and i["rz"] == 45, "Mitte legen ändert Größe und Drehung nicht", str(i))
        # Anordnen: passt nur ohne 5 mm Abstand → mittig, Größe 100 %, Drehung bleibt
        pg.evaluate("() => { const o = window.P.objects[0]; o.x += 3; o.y += 4; window.P.setMachine({printable_area: %s, bed_exclude_area: %s, printable_height: '250'}); window.P.arrange(); }" % (AREA, EXCL))
        i = info()
        check(i["s"] == 100 and i["rz"] == 45 and i["inside"] and i["excl"] < 0.3, "Anordnen: Teil liegt, Größe 100 %, Drehung gleich", str(i))
        check(abs((i["bb"][0] + i["bb"][2]) / 2 - 128) < 1 and abs((i["bb"][1] + i["bb"][3]) / 2 - 128) < 1, "Anordnen: mittig", str(i))
        # Würfel gleicher Außenmaße (ohne abgeschnittene Ecke) berührt die Sperrfläche
        uid = setup({"kind": "cube", "x": 248, "y": 249.3, "z": 30})
        pg.evaluate("u => window.P.centerPart(u)", uid)
        i = info()
        check(i["excl"] > 0.3, "Rechteckiges Teil dieser Größe berührt die Sperrfläche", str(i))
        # Brim 5 mm bei der Raute: Anordnen hilft nicht
        uid = setup({"kind": "cube", "x": 175.4, "y": 175.4, "z": 30}, rz=45)
        pg.evaluate("u => window.P.centerPart(u)", uid)
        ok0 = pg.evaluate("u => window.P.canPlace(u, 5)", uid)
        ok1 = pg.evaluate("u => window.P.canPlace(u, 0)", uid)
        check(not ok0 and ok1, "Platz mit 5 mm Rand: nein, ohne Rand: ja", f"{ok0} {ok1}")
        # Größe zurück auf 100 % ändert die Mitte nicht
        uid = setup({"kind": "cube", "x": 50, "y": 50, "z": 20}, scale=97.8)
        c0 = pg.evaluate("() => { const b = window.P.objects[0].bbox; return [(b.min.x + b.max.x) / 2, (b.min.y + b.max.y) / 2]; }")
        pg.evaluate("u => window.P.resetScale(u)", uid)
        i = info(); c1 = [(i["bb"][0] + i["bb"][2]) / 2, (i["bb"][1] + i["bb"][3]) / 2]
        check(i["s"] == 100 and abs(c0[0] - c1[0]) < 0.01 and abs(c0[1] - c1[1]) < 0.01, "Auf 100 %: Größe 100, Mitte bleibt", str((i, c0, c1)))

        # ---- Vorab-Check im Browser
        def hints():
            pg.evaluate("document.dispatchEvent(new Event('plate-shown'))")
            pg.wait_for_timeout(1200)
            pg.evaluate("() => { document.querySelector('#pre-check').open = true; }")
            return pg.evaluate("() => [...document.querySelectorAll('#pre-check-body .sc-row')].map(r => ({t: r.innerText, b: [...r.querySelectorAll('button')].map(x => x.innerText)}))")

        has = lambda hs, word, btn=None: any(word in h["t"] and (btn is None or btn in h["b"]) for h in hs)
        uid = setup({"kind": "cube", "x": 248, "y": 249.3, "z": 30}); pg.evaluate("u => window.P.centerPart(u)", uid)
        hs = hints()
        check(has(hs, "gesperrte Fläche") and not has(hs, "gesperrte Fläche", "Verschieben oder drehen"), "Zu großes Teil: rote Meldung, ehrlich ohne Knopf, der nicht hilft", str(hs))
        uid = setup({"kind": "cube", "x": 30, "y": 30, "z": 30}, scale=97.8)
        pg.evaluate("u => { const o = window.P.objects.find(x => x.uid === u); o.x = 232; o.y = 22; window.P.setMachine({printable_area: %s, bed_exclude_area: %s, printable_height: '250'}); }" % (AREA, EXCL), uid)
        hs = hints()
        check(has(hs, "gesperrte Fläche", "Verschieben oder drehen") and has(hs, "Größe 97,8 %", "Auf 100 %"), "Würfel an der Sperrfläche: Lösung + Größe 97,8 % mit „Auf 100 %“", str(hs))
        pg.click("#pre-check-body button:has-text('Verschieben oder drehen')"); pg.wait_for_timeout(1200)
        i = info()
        check(i["excl"] <= 0.3 and i["inside"] and i["s"] == 97.8, "„Verschieben oder drehen“ löst es, Größe bleibt", str(i))
        pg.click("#pre-check-body button:has-text('Auf 100 %')"); pg.wait_for_timeout(1000)
        check(info()["s"] == 100, "„Auf 100 %“ setzt die Größe zurück")
        uid = setup({"kind": "cube", "x": 175.4, "y": 175.4, "z": 30}, rz=45)
        pg.evaluate("u => { window.P.setObjectSetting(u, 'brim_type', 'outer_only'); window.P.setObjectSetting(u, 'brim_width', '5'); }", uid)
        hs = hints()
        check(has(hs, "Rand von", "Rand ausschalten") and not has(hs, "Rand von", "Anordnen"), "Brim 5 mm beim großen Teil: „Rand ausschalten“ statt „Anordnen“", str(hs))
        pg.click("#pre-check-body button:has-text('Rand ausschalten')"); pg.wait_for_timeout(1000)
        check(not has(hints(), "Rand von"), "Rand aus: Hinweis weg")
        uid = setup({"kind": "cube", "x": 175.4, "y": 175.4, "z": 30}, rz=45); pg.evaluate("u => { const o = window.P.objects.find(x => x.uid === u); o.x -= 30; o.y += 2; window.P.setMachine({printable_area: %s, bed_exclude_area: %s, printable_height: '250'}); }" % (AREA, EXCL), uid)
        hs = hints()
        check(has(hs, "passt nur genau", "In die Mitte legen"), "Fast plattengroßes Teil neben der Mitte: „In die Mitte legen“", str(hs))
        pg.click("#pre-check-body button:has-text('In die Mitte legen')"); pg.wait_for_timeout(1000)
        check(info()["s"] == 100 and not has(hints(), "passt nur genau"), "„In die Mitte legen“ ändert die Größe nicht")
        b.close()
finally:
    srv.terminate()
if fails:
    print("FEHLER:", fails)
    sys.exit(1)
print("Große Platten (Browser): OK")
