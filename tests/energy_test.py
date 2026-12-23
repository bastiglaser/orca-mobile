#!/usr/bin/env python3
"""Test „Energie & Steckdose“ gegen ein simuliertes Home Assistant (keine echte HA nötig).

Prüft: Entitäten-Auswahl, Einheiten, Ausschalt-Sperre beim Druck, Rückfrage bei heißer Düse,
Auto-Aus (Wartezeit, Düsentemperatur, Warteschlange), kWh pro Auftrag (Zähler und Leistungsverlauf),
Verlauf und Erkennung der Rauchmelder-Notabschaltung (Blueprint).
Aufruf: python3 tests/energy_test.py
"""
import asyncio
import os
import sys
import threading
import time
from pathlib import Path
import tempfile

import uvicorn
from fastapi import Body, FastAPI, HTTPException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addon" / "orca_server_beta"))
PORT = 8797
os.environ["HA_API_URL"] = f"http://127.0.0.1:{PORT}/api"
os.environ["HA_TOKEN"] = "test"

from app.energy import Energy, integrate_kwh, humidity_entities, humidity_overview  # noqa: E402

# ------------------------------------------------------------------ simuliertes Home Assistant
NOW = time.time()
STATES = {
    "switch.drucker": {"state": "on", "attributes": {"friendly_name": "Drucker-Steckdose"}},
    "sensor.drucker_leistung": {"state": "150", "attributes": {"friendly_name": "Drucker Leistung", "unit_of_measurement": "W", "device_class": "power"}},
    "sensor.drucker_energie": {"state": "12000", "attributes": {"friendly_name": "Drucker Energie", "unit_of_measurement": "Wh", "device_class": "energy"}},
    "sensor.temperatur": {"state": "21", "attributes": {"unit_of_measurement": "°C"}},
    "sensor.box_feuchte": {"state": "38.5", "attributes": {"friendly_name": "Box PLA Feuchte", "unit_of_measurement": "%", "device_class": "humidity"}},
    "sensor.box_temp": {"state": "23.4", "attributes": {"friendly_name": "Box PLA Temp", "unit_of_measurement": "°C", "device_class": "temperature"}},
    "sensor.box2_feuchte": {"state": "unavailable", "attributes": {"friendly_name": "Box 2", "unit_of_measurement": "%", "device_class": "humidity"}},
    "light.flur": {"state": "off", "attributes": {}},
    "automation.rauch": {"state": "on", "attributes": {"friendly_name": "Rauch Werkstatt", "id": "123"}},
    "automation.andere": {"state": "on", "attributes": {"friendly_name": "Andere", "id": "456"}},
}
CALLS = []
ha = FastAPI()


@ha.get("/api/states")
def states():
    return [{"entity_id": k, **v} for k, v in STATES.items()]


@ha.get("/api/states/{eid}")
def state(eid: str):
    if eid not in STATES:
        raise HTTPException(404)
    return {"entity_id": eid, **STATES[eid]}


@ha.post("/api/services/{domain}/{name}")
def service(domain: str, name: str, body: dict = Body(...)):
    CALLS.append((domain, name, body))
    eid = body.get("entity_id")
    if eid in STATES and name in ("turn_on", "turn_off"):
        STATES[eid]["state"] = "on" if name == "turn_on" else "off"
    return []


@ha.get("/api/history/period/{start}")
def history(start: str, filter_entity_id: str, end_time: str | None = None):
    from datetime import datetime
    t0 = datetime.fromisoformat(start).timestamp()
    iso = lambda t: datetime.fromtimestamp(t).astimezone().isoformat()  # noqa: E731
    # 0 W bis 2 h vor jetzt, dann 1 h lang 200 W, dann 10 W
    return [[{"entity_id": filter_entity_id, "state": "0", "last_changed": iso(t0)},
             {"state": "200", "last_changed": iso(NOW - 7200)},
             {"state": "10", "last_changed": iso(NOW - 3600)}]]


@ha.get("/api/config/automation/config/{aid}")
def autoconf(aid: str):
    if aid == "123":
        return {"use_blueprint": {"path": "orca_mobile/orca_mobile_notabschaltung.yaml",
                                  "input": {"smoke": ["binary_sensor.rauch"], "switches": ["switch.drucker"]}}}
    return {"triggers": []}


# ------------------------------------------------------------------ Drucker und Warteschlange (Attrappen)
class Dev:
    def __init__(self):
        self.s = {"connected": True, "state_code": 13, "current_status": [0], "nozzle": 220.0, "type": "sdcp"}

    def summary(self):
        return dict(self.s)


class Hub:
    def __init__(self):
        self.devices = {"cc": Dev()}
        self.active = "cc"

    def get(self, pid=None):
        return self.devices[pid or self.active]


class Queue:
    def __init__(self, hub):
        self.hub, self.history, self.items, self.notes = hub, [], [], []

    def printer_idle(self, pid=None):
        s = self.hub.get(pid).summary()
        return s["connected"] and s["state_code"] in (0, 8, 9)

    async def notify(self, title, msg):
        self.notes.append(title)

    def label(self, pid):
        return pid

    def _save(self):
        pass


def check(cond, msg):
    print(("OK   " if cond else "FEHLER ") + msg)
    if not cond:
        raise SystemExit(1)


async def main():
    cfg = {"price": 0.30, "printers": {"cc": {"switch": "switch.drucker", "power": "sensor.drucker_leistung",
                                              "energy": "sensor.drucker_energie", "auto_off": True, "off_delay": 0, "off_temp": 50}}}
    hub = Hub()
    q = Queue(hub)
    en = Energy(Path(tempfile.mkdtemp()), hub, q, lambda: cfg)
    dev = hub.get("cc")

    e = await en.entities()
    check([x["id"] for x in e["switches"]] == ["switch.drucker"], "nur Schalter in der Steckdosen-Liste")
    check([x["id"] for x in e["power"]] == ["sensor.drucker_leistung"], "Leistungssensor erkannt")
    check([x["id"] for x in e["energy"]] == ["sensor.drucker_energie"], "Energiezähler erkannt")

    lv = await en.refresh("cc")
    check(lv["power_w"] == 150 and abs(lv["energy_kwh"] - 12.0) < 1e-9 and lv["switch"] == "on", f"Live-Werte, Wh → kWh: {lv}")

    # Ausschalten während des Drucks gesperrt
    try:
        await en.switch("cc", False, force=True)
        check(False, "Ausschalten beim Druck muss gesperrt sein")
    except ValueError:
        check(True, "Ausschalten beim Druck gesperrt (auch mit force)")
    dev.s["state_code"] = 6
    try:
        await en.switch("cc", False, force=True)
        check(False, "Ausschalten bei Pause muss gesperrt sein")
    except ValueError:
        check(True, "Ausschalten bei Pause gesperrt")

    # Auftrag startet → Zählerstand merken
    q.history.append({"name": "Würfel", "printer": "cc", "started": NOW - 7200, "result": "druckt"})
    dev.s["state_code"] = 13
    await en.tick("cc")
    check(q.history[0].get("kwh_start") == 12.0, "Zählerstand beim Start gespeichert")
    check(en.r("cc")["armed"], "Auto-Aus scharf, weil gedruckt wird")

    # Druck fertig, Düse noch heiß → nicht ausschalten
    STATES["sensor.drucker_energie"]["state"] = "12450"
    q.history[0].update(result="fertig", finished=NOW - 3600)
    dev.s.update(state_code=9, nozzle=180.0)
    CALLS.clear()
    await en.tick("cc")
    check(abs(q.history[0]["kwh"] - 0.45) < 1e-6 and abs(q.history[0]["kwh_cost"] - 0.135) < 0.006, f"kWh pro Auftrag: {q.history[0]}")
    check(not CALLS, "heiße Düse: nicht ausgeschaltet")

    # Rückfrage bei manuellem Ausschalten mit heißer Düse
    r = await en.switch("cc", False)
    check("confirm" in r and not CALLS, "manuelles Ausschalten bei heißer Düse fragt nach")
    STATES["switch.drucker"]["state"] = "on"

    # Warteschlange hat noch einen Auftrag → anlassen
    dev.s["nozzle"] = 35.0
    q.items.append({"status": "wartet", "printer": "cc"})
    await en.tick("cc")
    check(not CALLS, "wartender Auftrag: Drucker bleibt an")
    q.items.clear()

    # „Diesmal nicht“
    en.skip_auto_off("cc", True)
    await en.tick("cc")
    check(not CALLS, "„Diesmal nicht“: bleibt an")
    en.skip_auto_off("cc", False)

    # Drucker nicht erreichbar → nichts tun
    dev.s["connected"] = False
    await en.tick("cc")
    check(not CALLS, "Drucker nicht erreichbar: nichts tun")
    dev.s["connected"] = True

    # Leistung noch über Standby (150 W) → trotz Wartezeit 0 nicht aus
    await en.tick("cc")
    check(not CALLS, "150 W > 10 W Standby: nicht ausgeschaltet")
    # WLAN weg + Leistung hoch (Druck läuft) → nicht aus
    dev.s["connected"] = False
    await en.tick("cc")
    check(not CALLS, "WLAN weg, 150 W: nicht ausgeschaltet")
    # WLAN weg + Standby, aber erst der erste Messwert → Zeit 0 min erlaubt Abschalten; erst Wartezeit prüfen
    STATES["sensor.drucker_leistung"]["state"] = "4"
    cfg["printers"]["cc"]["off_delay"] = 60
    await en.tick("cc")
    check(not CALLS and en.r("cc")["low_since"], "WLAN weg, 4 W: Zeit läuft, noch an")
    STATES["sensor.drucker_leistung"]["state"] = "50"
    await en.tick("cc")
    check(en.r("cc")["low_since"] is None and not CALLS, "Leistung über Schwelle setzt Timer zurück")
    STATES["sensor.drucker_leistung"]["state"] = "4"
    cfg["printers"]["cc"]["off_delay"] = 0
    await en.tick("cc")
    check(CALLS and CALLS[-1][:2] == ("switch", "turn_off"), f"WLAN weg + Standby durchgehend: aus {CALLS}")
    STATES["switch.drucker"]["state"] = "on"
    en.r("cc").update(armed=True)
    CALLS.clear(); q.notes.clear()
    dev.s["connected"] = True
    STATES["sensor.drucker_leistung"]["state"] = "150"

    # Trocknen/Vorheizen aktiv: Auto-Aus pausiert, Ausschalten gesperrt
    STATES["sensor.drucker_leistung"]["state"] = "4"
    en.heating = lambda pid: True
    await en.tick("cc")
    check(not CALLS and STATES["switch.drucker"]["state"] == "on", "Trocknen läuft: kein Auto-Aus")
    try:
        await en.switch("cc", False)
        check(False, "Ausschalten beim Trocknen sollte gesperrt sein")
    except ValueError:
        check(True, "Ausschalten beim Trocknen gesperrt")
    en.heating = lambda pid: False

    # Jetzt: fertig, Wartezeit 0, Düse kalt, Standby → aus
    STATES["sensor.drucker_leistung"]["state"] = "4"
    await en.tick("cc")
    check(CALLS and CALLS[-1][:2] == ("switch", "turn_off") and STATES["switch.drucker"]["state"] == "off", f"Auto-Aus geschaltet: {CALLS}")
    check(q.notes == ["3D-Drucker ausgeschaltet"], "Benachrichtigung gesendet")
    check(not en.r("cc")["armed"], "Auto-Aus danach nicht mehr scharf")
    CALLS.clear()
    await en.tick("cc")
    check(not CALLS, "kein zweites Ausschalten")

    # Einschalten
    r = await en.switch("cc", True)
    check(r.get("ok") and STATES["switch.drucker"]["state"] == "on", "Einschalten per App")
    # Ohne Druck dazwischen: Auto-Aus greift nicht (nur nach einem Druck)
    CALLS.clear()
    await en.tick("cc")
    check(not CALLS, "eingeschaltet ohne Druck: Auto-Aus bleibt ruhig")

    # Wartezeit läuft noch → nicht aus
    cfg["printers"]["cc"]["off_delay"] = 60
    dev.s["state_code"] = 13
    await en.tick("cc")
    dev.s["state_code"] = 9
    await en.tick("cc")
    check(not CALLS and en.r("cc")["off_at"] > time.time() + 3000, "Wartezeit 60 min läuft: noch an")

    # Fallback: kein Zähler → Leistungsverlauf aufsummieren (1 h × 200 W = 0,2 kWh)
    cfg["printers"]["cc"]["energy"] = ""
    q.history.append({"name": "Teil 2", "printer": "cc", "started": NOW - 7200, "finished": NOW - 3600, "result": "fertig"})
    await en.tick("cc")
    check(abs(q.history[1]["kwh"] - 0.2) < 0.002, f"kWh aus Leistungsverlauf: {q.history[1].get('kwh')}")
    a = en.avg_w("cc")
    check(a["samples"] == 2 and 300 <= a["avg_w"] <= 330, f"Ø-Leistung für Prognose: {a}")

    h = await en.power_history("cc", 24, 144)
    check(len(h["points"]) == 144 and max(p[1] or 0 for p in h["points"]) == 200, "Verlauf 24 h mit Spitzenwert")
    check(abs(h["kwh"] - (0.2 + 0.01)) < 0.002, f"Verbrauch 24 h: {h['kwh']}")

    bps = await en.blueprints(force=True)
    check(len(bps) == 1 and bps[0]["switches"] == ["switch.drucker"] and bps[0]["on"], f"Notabschaltung erkannt: {bps}")
    ov = await en.overview("cc")
    check(ov["smoke"]["active"] and ov["configured"] and ov["ha"], "Übersicht zeigt aktive Notabschaltung")

    check(abs(integrate_kwh([(0, 1000.0)], 0, 3600) - 1.0) < 1e-9, "1000 W × 1 h = 1 kWh")
    he = await humidity_entities(en.ha)
    check([x["id"] for x in he["humidity"]] == ["sensor.box2_feuchte", "sensor.box_feuchte"], "Feuchtesensoren erkannt")
    check([x["id"] for x in he["temperature"]] == ["sensor.box_temp"], "Temperatursensor erkannt")
    ho = await humidity_overview(en.ha, {"boxes": [{"name": "PLA", "humidity": "sensor.box_feuchte", "temp": "sensor.box_temp"},
                                                  {"name": "", "humidity": "sensor.box2_feuchte", "temp": ""},
                                                  {"name": "weg", "humidity": "sensor.gibts_nicht", "temp": ""}]})
    b = ho["boxes"]
    check(b[0]["humidity"] == 38.5 and b[0]["temp"] == 23.4, f"Feuchte/Temperatur gelesen: {b[0]}")
    check(b[1]["humidity"] is None and b[1]["error"], "nicht erreichbarer Sensor → Fehlertext")
    check("nicht gefunden" in b[2]["error"] and ho["warn"] == 30 and ho["bad"] == 45, "fehlender Sensor + Standard-Grenzen")
    print("Alle Energie-Tests bestanden")


if __name__ == "__main__":
    srv = uvicorn.Server(uvicorn.Config(ha, port=PORT, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    asyncio.run(main())
