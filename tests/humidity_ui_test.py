#!/usr/bin/env python3
"""Browsertest „Filament-Feuchte“ (Handybreite) gegen ein simuliertes Home Assistant.

Prüft: Bereich erscheint nur mit HA, Einrichten (Sensorlisten aus HA), Speichern, Anzeige mit Farbstufen,
Entfernen. Screenshots nach /tmp/om/shots. Aufruf: python3 tests/humidity_ui_test.py
"""
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HA_PORT, APP_PORT = 8798, 8799
SHOTS = Path("/tmp/om/shots")
SHOTS.mkdir(parents=True, exist_ok=True)


def sensor(name, state, unit, dc):
    return {"state": state, "attributes": {"friendly_name": name, "unit_of_measurement": unit, "device_class": dc}}


STATES = {
    "sensor.box_pla_feuchte": sensor("Box PLA Feuchte", "24", "%", "humidity"),
    "sensor.box_pla_temp": sensor("Box PLA Temperatur", "22.5", "°C", "temperature"),
    "sensor.box_petg_feuchte": sensor("Box PETG Feuchte", "36.4", "%", "humidity"),
    "sensor.box_tpu_feuchte": sensor("Box TPU Feuchte", "58", "%", "humidity"),
}
ha = FastAPI()


@ha.get("/api/states")
def states():
    return [{"entity_id": k, **v} for k, v in STATES.items()]


@ha.get("/api/states/{eid}")
def state(eid: str):
    if eid not in STATES:
        raise HTTPException(404)
    return {"entity_id": eid, **STATES[eid]}


HIST_CALLS = []


@ha.get("/api/history/period/{start}")
def history(start: str, filter_entity_id: str):
    """Eine Woche mit Wechseln alle 20 min, dazwischen ein Tag „unavailable“ (Batterie leer)."""
    HIST_CALLS.append(filter_entity_id)
    if "tpu" in filter_entity_id:
        return []
    now, out = time.time(), []
    for k in range(7 * 72, 0, -1):
        t = now - k * 1200
        s = "unavailable" if 72 * 3 < k < 72 * 4 else f"{24 + 14 * math.exp(-((k - 90) / 60) ** 2) + 2 * math.sin(k / 11):.1f}"
        out.append({"state": s, "last_changed": datetime.fromtimestamp(t, timezone.utc).isoformat()})
    return [out]


def check(c, msg):
    print(("OK   " if c else "FEHLER ") + msg)
    if not c:
        raise SystemExit(1)


def main():
    srv = uvicorn.Server(uvicorn.Config(ha, port=HA_PORT, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    data = tempfile.mkdtemp()
    prof = tempfile.mkdtemp()
    env = dict(os.environ, DATA_DIR=data, ORCA_PROFILES=prof, HA_API_URL=f"http://127.0.0.1:{HA_PORT}/api", HA_TOKEN="t")
    app = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(APP_PORT)],
                           cwd=ROOT / "addon" / "orca_server_beta", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{APP_PORT}/api/humidity", timeout=1)
                break
            except Exception:
                time.sleep(0.3)
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN") or None)
            pg = b.new_page(bypass_csp=True, viewport={"width": 393, "height": 851}, device_scale_factor=1)
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)) if "Profil nicht gefunden" not in str(e) else None)
            pg.goto(f"http://127.0.0.1:{APP_PORT}/")
            pg.wait_for_timeout(1500)
            pg.evaluate("document.querySelector('[data-view=device]')?.click()")
            pg.wait_for_timeout(500)
            check(pg.is_visible("#hum-sheet"), "Bereich 💧 Filament-Feuchte sichtbar (mit HA)")
            pg.click("#hum-box > summary")
            check("nicht eingerichtet" in pg.inner_text("#hum-sub"), "Anfangszustand: nicht eingerichtet")
            pg.click("[data-act=hum-setup]")
            pg.wait_for_selector("#hum-list select.hum-h")
            check(pg.locator("select.hum-h option").count() == 4, "Feuchtesensoren aus HA gelistet (3 + leer)")
            check(pg.locator("select.hum-t option").count() == 2, "Temperatursensor gelistet")
            pg.fill(".hum-name", "PLA-Box")
            pg.select_option("select.hum-h", "sensor.box_pla_feuchte")
            pg.select_option("select.hum-t", "sensor.box_pla_temp")
            pg.click("[data-act=hum-add]")
            pg.locator(".hum-h").nth(1).select_option("sensor.box_petg_feuchte")
            pg.click("[data-act=hum-add]")
            pg.locator(".hum-name").nth(2).fill("TPU")
            pg.locator(".hum-h").nth(2).select_option("sensor.box_tpu_feuchte")
            pg.screenshot(path=str(SHOTS / "feuchte-einrichten.png"))
            pg.click("[data-act=hum-save]")
            pg.wait_for_timeout(1200)
            body = pg.inner_text("#hum-body")
            check("PLA-Box" in body and "24 %" in body and "22.5 °C" in body, "PLA-Box mit Feuchte + Temperatur")
            check("Box PETG Feuchte" in body and "36 %" in body, "Name aus HA übernommen, wenn leer")
            check("58 %" in body, "dritte Box angezeigt")
            check("🟢" in body and "🟡" in body and "🔴" in body, "alle drei Farbstufen")
            check("24 % · 36 % · 58 %" in pg.inner_text("#hum-sub").replace("\n", " "), "Kurzfassung in der Titelzeile")
            pg.locator("#hum-sheet").scroll_into_view_if_needed()
            pg.screenshot(path=str(SHOTS / "feuchte-anzeige.png"))
            # Wochenverlauf
            row = pg.locator("[data-act=hum-hist]")
            check(not HIST_CALLS, "Verlauf wird erst beim Antippen geladen")
            row.nth(0).click()
            pg.wait_for_selector("#hum-hist svg")
            d = pg.get_attribute("#hum-hist .curve", "d")
            check(d.count("M") == 2, "Lücke ohne Messwerte bleibt eine Lücke")
            check("Letzte 7 Tage" in pg.inner_text("#hum-read"), "Kurzfassung: " + pg.inner_text("#hum-read"))
            pg.locator("#hum-hist svg").scroll_into_view_if_needed()
            pg.screenshot(path=str(SHOTS / "feuchte-woche.png"))
            bb = pg.locator("#hum-hist svg").bounding_box()
            pg.mouse.move(bb["x"] + bb["width"] * .8, bb["y"] + 40)
            check("Uhr" in pg.inner_text("#hum-read") or ":" in pg.inner_text("#hum-read"), "Antippen zeigt den Wert: " + pg.inner_text("#hum-read"))
            base = pg.inner_text("#hum-read")
            pg.evaluate("([x, y]) => { const s = document.querySelector('#hum-hist svg'); for (const t of ['pointerdown', 'pointerleave']) s.dispatchEvent(new PointerEvent(t, { pointerType: 'touch', clientX: x, clientY: y })); }",
                        [bb["x"] + bb["width"] * .9, bb["y"] + 40])
            check(pg.inner_text("#hum-read") not in (base, "") and "Letzte" not in pg.inner_text("#hum-read"), "am Handy bleibt der angetippte Wert stehen")
            row.nth(2).click()
            pg.wait_for_function("document.querySelector('#hum-hist')?.innerText.includes('Noch kein Verlauf')")
            check(pg.locator("#hum-hist").count() == 1, "immer nur ein Verlauf offen, ohne Daten verständlicher Text")
            row.nth(2).click()
            check(pg.locator("#hum-hist").count() == 0, "nochmal antippen klappt zu")
            # Entfernen
            pg.click("[data-act=hum-setup]")
            pg.wait_for_selector("#hum-list select.hum-h")
            check(pg.locator("#hum-list div[data-i]").count() == 3, "Einrichten lädt gespeicherte Boxen")
            pg.locator("[data-act=hum-del]").nth(2).click()
            pg.click("[data-act=hum-save]")
            pg.wait_for_timeout(1200)
            check("TPU" not in pg.inner_text("#hum-body"), "Box entfernt")
            check(not errs, f"keine JS-Fehler {errs}")
            b.close()
        print("Alle Feuchte-UI-Tests bestanden")
    finally:
        app.terminate()


if __name__ == "__main__":
    main()
