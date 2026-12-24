#!/usr/bin/env python3
"""UI-Test Sperrflächen der Druckplatte: Rahmen (Anycubic Kobra 3), mehrere Streifen (Kobra 3 Max, Qidi X-Plus 4), Ecke (Bambu).
„Anordnen“ muss Teile auf freie Fläche legen, und der Server muss dasselbe Ergebnis annehmen.  python3 tests/bed_exclude_ui_test.py [Bildordner]"""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from playwright.sync_api import sync_playwright  # noqa: E402
from app.slicer import bed_points, in_area  # noqa: E402

PORT = 8842
BEDS = {
    "Kobra 3": (["0x0", "255x0", "255x255", "0x255"], ["0x0", "255x0", "255x255", "0x255", "0x0", "2x2", "2x253", "253x253", "253x2", "2x2"]),
    "Kobra 3 Max": (["0x0", "426x0", "426x420", "0x420"], ["0x0", "3x0", "3x420", "0x420", "0x0", "423x0", "423x0", "423x0", "423x0", "426x0",
                                                          "426x420", "423x420", "423x0", "0x0", "0x0", "0x0"]),
    "X-Plus 4": (["0x0", "305x0", "305x305", "0x305"], ["0x305", "0x302", "35x302", "35x305", "305x305", "305x305", "305x305", "305x20", "293x20",
                                                       "293x0", "305x0", "305x20", "305x305"]),
    "X1E": (["0x0", "256x0", "256x256", "0x256"], ["0x0", "18x0", "18x28", "0x28"]),
    "Creality (Text)": ("0x0,260x0,260x260,0x260", "0x0"),
}
srv = subprocess.Popen([sys.executable, str(ROOT / "tests/slicecard_ui_test.py"), "--keep", str(PORT)], stdout=subprocess.DEVNULL)
fails = []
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
        pg = b.new_page(bypass_csp=True, viewport={"width": 1500, "height": 800})
        pg.on("pageerror", lambda e: fails.append(f"Seitenfehler: {e}"))
        pg.goto(f"http://127.0.0.1:{PORT}/")
        pg.wait_for_function("() => document.querySelector('canvas')")
        pg.wait_for_timeout(1500)
        mod = pg.evaluate("performance.getEntriesByType('resource').map(r => r.name).find(n => n.includes('plate.js'))")
        pg.evaluate("async m => { const P = window.P = await import(m); for (const s of [60, 40, 30, 30]) await P.addShape({kind: 'cube', x: s, y: s, z: 10}); }", mod)
        for name, (area, ex) in BEDS.items():
            r = pg.evaluate("""([a, e]) => { const P = window.P; P.setMachine({printable_area: a, bed_exclude_area: e, printable_height: '250'});
                P.objects.forEach(o => { o.plate = 0; }); P.arrange();
                return P.objects.map(o => [o.plate, [o.bbox.min.x, o.bbox.min.y], [o.bbox.max.x, o.bbox.max.y]]); }""", [area, ex])
            pts, poly = bed_points(area), bed_points(ex)
            w, d = max(x for x, _ in pts), max(y for _, y in pts)
            good = all(pl == 0 and mn[0] >= 0 and mn[1] >= 0 and mx[0] <= w and mx[1] <= d and not (poly and in_area(poly, mn, mx)) for pl, mn, mx in r)
            mid = [(min(q[1][i] for q in r) + max(q[2][i] for q in r)) / 2 for i in (0, 1)]
            if not good or abs(mid[0] - w / 2) > 2 or abs(mid[1] - d / 2) > 2:
                fails.append(f"{name}: {r}")
            print(name, "ok" if good else "FEHLER", "Mitte", [round(x) for x in mid])
            if len(sys.argv) > 1:
                pg.evaluate("window.P.select(null)")
                pg.wait_for_timeout(400)
                pg.screenshot(path=f"{sys.argv[1]}/{name}.png")
        b.close()
finally:
    subprocess.run(["pkill", "-P", str(srv.pid)], check=False)
    srv.terminate()
print("\n".join(fails) or "OK – Sperrflächen")
sys.exit(1 if fails else 0)
