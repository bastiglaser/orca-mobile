#!/usr/bin/env python3
"""UI-Belastungs- und Fehlbedienungstest (Handy + Tablet): sammelt JS-Fehler, Hänger und tote Bedienelemente.

Aufruf: python3 ui_stress_test.py http://127.0.0.1:8765
"""
import math
import struct
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
SHOTS = Path("/tmp/om/stress")
SHOTS.mkdir(parents=True, exist_ok=True)
api = httpx.Client(base_url=BASE, timeout=60)
problems: list[str] = []
errors: list[str] = []


def stl_file(name, kind, s):
    if kind == "box":
        v = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0), (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
        f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    else:
        n = 32
        v = [(0, 0, 0), (0, 0, s * 1.5)] + [(s / 2 * math.cos(2 * math.pi * i / n), s / 2 * math.sin(2 * math.pi * i / n), z)
                                           for z in (0, s * 1.5) for i in range(n)]
        f = []
        for i in range(n):
            a, b = 2 + i, 2 + (i + 1) % n
            f += [(0, b, a), (1, a + n, b + n), (a, b, b + n), (a, b + n, a + n)]
    data = b"\0" * 80 + struct.pack("<I", len(f))
    for t in f:
        data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v[i]) for i in t) + b"\0\0"
    p = Path("/tmp/om") / name
    p.write_bytes(data)
    return str(p)


FILES = [stl_file(f"st_{i}.stl", "box" if i % 2 else "cyl", 12 + 2 * i) for i in range(6)]
BROKEN = Path("/tmp/om/kaputt.stl")
BROKEN.write_bytes(b"\0\1kaputt")


def step(name):
    def deco(fn):
        n0 = len(errors)
        t = time.time()
        try:
            fn()
            alive(name)
            new = errors[n0:]
            if new:
                raise AssertionError("JS-Fehler: " + " | ".join(new[:3]))
            print(f"✔ {name} ({time.time() - t:.1f} s)")
        except Exception as ex:  # noqa: BLE001
            problems.append(f"{name}: {ex}")
            print(f"✘ {name}: {str(ex)[:300]}")
            try:
                pg.screenshot(path=str(SHOTS / (name[:30].replace(' ', '_').replace('/', '-') + ".png")))
            except Exception:  # noqa: BLE001
                pass
        return fn
    return deco


def alive(name):
    """Hänger-Erkennung: Seite muss sofort antworten, kein Dialog darf hängen bleiben."""
    t = time.time()
    pg.evaluate("1+1")
    if time.time() - t > 2:
        raise AssertionError("Seite reagiert träge")


def jobs_count():
    return len(api.get("/api/jobs").json())


def wait_slice(limit=180):
    t = time.time()
    while time.time() - t < limit:
        if not pg.is_disabled("#btn-slice"):
            return pg.inner_text("#slice-status")
        time.sleep(0.5)
    raise AssertionError(f"Slicen hängt seit {limit} s: {pg.inner_text('#slice-status')[:120]}")


def click_if_visible(sel):
    loc = pg.locator(sel)
    if loc.count() and loc.first.is_visible():
        loc.first.click(timeout=3000)
        return True
    return False


def close_modals():
    for _ in range(3):
        pg.keyboard.press("Escape")
    for sel in ("[data-act=add-close]", "[data-act=shapes-close]", "[data-act=projects-close]", "[data-act=cal-close]",
                "[data-act=mc-cancel]", "#modal-printer .close", "#dlg button[value=cancel]"):
        try:
            click_if_visible(sel)
        except Exception:  # noqa: BLE001
            pass


api.put("/api/state", json={"setup_done": True})
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome",
                          args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    for dev, vp in (("Handy", {"width": 412, "height": 915}), ("Tablet", {"width": 1280, "height": 800})):
        print(f"\n=== {dev} {vp['width']}×{vp['height']} ===")
        ctx = b.new_context(viewport=vp, device_scale_factor=2, is_mobile=dev == "Handy", has_touch=True)
        pg = ctx.new_page()
        pg.on("console", lambda m: m.type == "error" and "camera" not in m.text and "Failed to load resource" not in m.text and errors.append(m.text))
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("dialog", lambda d: d.accept())
        pg.goto(BASE)
        pg.wait_for_selector("#sel-process option", state="attached", timeout=30000)
        time.sleep(1)
        # Platte leeren (Zustand aus vorherigem Lauf)
        
        @step(f"{dev}: Slicen mit leerer Platte → Hinweis statt Fehler")
        def _():
            n = jobs_count()
            if pg.evaluate("__om.plate.objects.length") == 0:
                pg.click("[data-act=slice]")
                time.sleep(0.8)
                assert "Modell" in pg.inner_text("#toast"), pg.inner_text("#toast")
                assert jobs_count() == n, "Job trotz leerer Platte angelegt"

        @step(f"{dev}: kaputte Datei laden → Fehlermeldung, App bleibt bedienbar")
        def _():
            pg.set_input_files("#file-input", str(BROKEN))
            time.sleep(1.5)
            assert pg.inner_text("#toast").strip(), "keine Meldung"

        @step(f"{dev}: 6 Dateien auf einmal laden")
        def _():
            n0 = pg.evaluate("__om.plate.objects.length")
            pg.set_input_files("#file-input", FILES)
            t = time.time()
            while pg.evaluate("__om.plate.objects.length") < n0 + 6 and time.time() - t < 30:
                time.sleep(0.5)
            assert pg.evaluate("__om.plate.objects.length") >= n0 + 6, f"nur {pg.evaluate('__om.plate.objects.length') - n0} geladen"

        @step(f"{dev}: Anordnen + Farben 1–4 verteilen")
        def _():
            click_if_visible("[data-act=deselect]")
            pg.click("[data-act=arrange]")
            time.sleep(1)
            pg.evaluate("""() => {
              const n = Math.max(1, Math.min(4, (__om.S.state.slots||[]).length || 1));
              __om.plate.objects.forEach((o, i) => { o.extruder = (i % n) + 1; });
            }""")
            off = pg.evaluate("__om.plate.objects.length - __om.plate.plateForSlicing(__om.plate.plates.active).length")
            assert off == 0, f"{off} Teile nach Anordnen nicht auf der Platte"

        @step(f"{dev}: dreimal schnell auf Slicen tippen → nur ein Job")
        def _():
            n = jobs_count()
            for _ in range(3):
                try:
                    pg.click("[data-act=slice]", timeout=500, force=True)
                except Exception:  # noqa: BLE001
                    pass
            res = wait_slice()
            assert "Fehler" not in res, res
            assert jobs_count() - n == 1, f"{jobs_count() - n} Jobs angelegt"

        @step(f"{dev}: während des Slicens wild zwischen allen Reitern wechseln")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            pg.click("[data-act=slice]")
            for _ in range(3):
                for v in ("jobs", "settings", "device", "preview", "prepare"):
                    pg.click(f"#bottomnav [data-view={v}]")
                    time.sleep(0.15)
            res = wait_slice()
            assert "Fehler" not in res, res

        @step(f"{dev}: WLAN weg während des Slicens (6 s) → Slicen läuft weiter")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            pg.click("[data-act=slice]")
            time.sleep(0.4)
            ctx.set_offline(True)
            time.sleep(6)
            ctx.set_offline(False)
            res = wait_slice()
            assert "Fehler" not in res, res

        @step(f"{dev}: Seite neu laden während des Slicens → Platte bleibt erhalten")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            n = pg.evaluate("__om.plate.objects.length")
            pg.click("[data-act=slice]")
            time.sleep(0.3)
            pg.reload()
            pg.wait_for_selector("#sel-process option", state="attached", timeout=30000)
            m, t0 = -1, time.time()
            while time.time() - t0 < 10:   # Wiederherstellen kann auf langsamen Geräten dauern
                time.sleep(1)
                m2 = pg.evaluate("__om.plate.objects.length")
                if m2 == m and m2 == n:
                    break
                m = m2
            m = pg.evaluate("__om.plate.objects.length")
            srv = len(api.get("/api/state").json().get("plate") or [])
            assert m == n, f"nach Neuladen {m} statt {n} Teile (Server gespeichert: {srv})"

        @step(f"{dev}: alle Menüs/Fenster öffnen und schließen")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            for act in ("add", "shapes", "projects", "calib"):
                pg.evaluate("document.querySelectorAll('.modal:not(.hidden)').forEach(m => m.classList.add('hidden'))")
                if not click_if_visible(f"[data-act={act}]"):
                    click_if_visible("[data-act=add]")
                    click_if_visible(f"[data-act={act}]")
                time.sleep(0.4)
                close_modals()
                time.sleep(0.2)
            still = pg.evaluate("[...document.querySelectorAll('.modal:not(.hidden)')].map(m => m.id)")
            assert not still, f"Fenster bleiben offen: {still}"

        @step(f"{dev}: Objekt-Werkzeuge ohne Auswahl und mit Auswahl durchtippen")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            for act in ("dup", "orient", "lay-flat", "rot-z", "mirror-x", "scale-reset", "del"):
                click_if_visible(f"[data-act={act}]")
            pg.evaluate("__om.plate.select(__om.plate.objects[0])")
            time.sleep(0.5)
            for act in ("dup", "rot-z", "mirror-x", "mirror-y", "scale-reset", "orient", "lay-flat", "check"):
                click_if_visible(f"[data-act={act}]")
                time.sleep(0.3)
                close_modals()
            pg.fill("#obj-mx", "-5") if pg.locator("#obj-mx").is_visible() else None
            pg.press("#obj-mx", "Enter") if pg.locator("#obj-mx").is_visible() else None
            pg.evaluate("(() => { const e = document.querySelector('#obj-rz'); e.value = ''; e.dispatchEvent(new Event('change')); })()")
            sz = pg.evaluate("(() => { const o = __om.plate.objects[0]; return [o.s * (o.sx ?? 1), o.s * Math.abs(o.sy ?? 1), o.s * (o.sz ?? 1)].map(Math.abs); })()")
            assert all(isinstance(s, (int, float)) and s == s and s > 0 for s in sz), f"Skalierung kaputt: {sz}"

        @step(f"{dev}: Malen öffnen, wechseln, abbrechen")
        def _():
            pg.evaluate("__om.plate.select(__om.plate.objects[0])")
            time.sleep(0.3)
            if click_if_visible("[data-act=paint]"):
                time.sleep(1)
                for lay in ("supports", "seam", "color"):
                    click_if_visible(f"[data-layer={lay}]")
                    time.sleep(0.2)
                box = pg.locator("canvas").first.bounding_box()
                pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                pg.mouse.down(); pg.mouse.move(box["x"] + box["width"] / 2 + 40, box["y"] + box["height"] / 2 + 20); pg.mouse.up()
                click_if_visible("[data-act=paint-cancel]")
                time.sleep(0.5)

        @step(f"{dev}: Einstellungen: Unsinn eintippen (Text, negativ, riesig) → kein Absturz")
        def _():
            pg.click("#bottomnav [data-view=settings]")
            pg.wait_for_selector(".group .opt", timeout=20000)
            nums = pg.locator("#set-groups input[type=number]")
            for val in ("-5", "abc", "99999999", ""):
                if nums.count():
                    nums.first.fill(val) if val != "abc" else nums.first.evaluate("e => { e.value = 'abc'; e.dispatchEvent(new Event('change')); }")
                    nums.first.press("Enter")
                    time.sleep(0.2)
            click_if_visible("[data-act=set-discard]")
            time.sleep(0.5)

        @step(f"{dev}: Slice-Name eingeben, slicen, in der Vorschau umbenennen")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            if pg.evaluate("__om.plate.objects.length") == 0:
                pg.set_input_files("#file-input", FILES[0])
                time.sleep(2)
            pg.evaluate("__om.plate.select(null)")
            pg.fill("#slice-name", "Mein Teil für Test")
            time.sleep(0.8)
            pg.click("[data-act=slice]")
            res = wait_slice()
            assert "Fehler" not in res, res
            time.sleep(1)
            f = pg.inner_text("#pv-file")
            assert "Mein Teil fuer Test.gcode" in f, f
            pg.once("dialog", lambda d: d.accept())
            pg.click("#fold-file > summary")
            pg.click("[data-act=pv-ren]")
            pg.fill("#dlg-input", "Umbenannt")
            pg.click("#dlg button[value=ok]")
            time.sleep(1.2)
            assert "Umbenannt.gcode" in pg.inner_text("#pv-file"), pg.inner_text("#pv-file")
            pg.reload()
            pg.wait_for_selector("#sel-process option", state="attached", timeout=30000)
            time.sleep(1)
            # Umbenannter Slice: Die Platte übernimmt den Namen, der nächste Slice heißt dann auch so
            assert pg.input_value("#slice-name") == "Umbenannt", "Name nach Neuladen weg: " + pg.input_value("#slice-name")
            pg.fill("#slice-name", "")
            time.sleep(0.8)

        @step(f"{dev}: Hilfe-Tipps: jeder Knopf zeigt passende Einstellungen")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            n = None
            empty = []
            i = 0
            while n is None or i < n:
                pg.evaluate("document.querySelectorAll('.modal').forEach(m => m.classList.add('hidden'))")
                pg.click("#bottomnav [data-view=prepare]")
                pg.click("#slice-panel [data-act=help]")
                time.sleep(0.15)
                n = pg.eval_on_selector_all("[data-tip]", "e => e.length")
                pg.evaluate(f"document.querySelectorAll('[data-tip]')[{i}].click()")
                time.sleep(0.6)
                if pg.eval_on_selector_all("#set-groups .opt", "e => e.length") == 0:
                    empty.append(i)
                i += 1
            assert n > 20 and not empty, f"{n} Tipps, ohne Treffer: {empty}"
            pg.click("#set-groups .focus-note button")
            time.sleep(0.4)
            assert not pg.locator(".focus-note").count(), "Filter lässt sich nicht aufheben"

        @step(f"{dev}: Profile-Fenster (PC/Cloud) öffnen, Fehlbedienung, schließen")
        def _():
            pg.click("#bottomnav [data-view=settings]")
            time.sleep(0.5)
            pg.click("[data-act=oprof]")
            time.sleep(0.6)
            pg.click("[data-act=cl-login]")      # leer anmelden
            time.sleep(0.6)
            assert "E-Mail" in pg.inner_text("#toast"), pg.inner_text("#toast")
            pg.click("[data-act=oprof-close]")
            assert pg.locator("#modal-oprof.hidden").count() == 1

        @step(f"{dev}: Alle Teile löschen, dann 'Alle Platten' slicen")
        def _():
            pg.click("#bottomnav [data-view=prepare]")
            pg.evaluate("__om.plate.objects.slice().forEach(o => { __om.plate.select(o); }); ")
            while pg.evaluate("__om.plate.objects.length"):
                pg.evaluate("__om.plate.select(__om.plate.objects[0])")
                if not click_if_visible("[data-act=del]"):
                    break
                time.sleep(0.1)
            assert pg.evaluate("__om.plate.objects.length") == 0, "Teile ließen sich nicht löschen"
            if pg.locator("[data-act=slice-all]").is_visible():
                pg.click("[data-act=slice-all]")
            pg.click("[data-act=slice]")
            time.sleep(0.8)

        pg.screenshot(path=str(SHOTS / f"ende_{dev}.png"))
        ctx.close()
    b.close()

print()
if problems:
    print(f"{len(problems)} Problem(e):")
    for x in problems:
        print(" -", x)
    sys.exit(1)
print("Alles ok ✔")
