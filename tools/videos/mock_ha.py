#!/usr/bin/env python3
"""Simuliertes Home Assistant (nur für die Erklärvideos): Steckdose, Leistung, Energie, Feuchtesensoren.
Aufruf: python3 mock_ha.py [Port]  – Orca Server dann mit HA_API_URL=http://127.0.0.1:<Port>/api und HA_TOKEN=x starten."""
import sys
import time
from datetime import datetime

import uvicorn
from fastapi import Body, FastAPI, HTTPException

NOW = time.time()
S = {
    "switch.drucker_steckdose": {"state": "on", "attributes": {"friendly_name": "Drucker Steckdose"}},
    "sensor.drucker_leistung": {"state": "112", "attributes": {"friendly_name": "Drucker Leistung", "unit_of_measurement": "W", "device_class": "power"}},
    "sensor.drucker_energie": {"state": "18.4", "attributes": {"friendly_name": "Drucker Energie", "unit_of_measurement": "kWh", "device_class": "energy"}},
    "sensor.filamentbox_pla_feuchte": {"state": "24", "attributes": {"friendly_name": "Filamentbox PLA Feuchte", "unit_of_measurement": "%", "device_class": "humidity"}},
    "sensor.filamentbox_pla_temp": {"state": "22.6", "attributes": {"friendly_name": "Filamentbox PLA Temperatur", "unit_of_measurement": "°C", "device_class": "temperature"}},
    "sensor.filamentbox_petg_feuchte": {"state": "47", "attributes": {"friendly_name": "Filamentbox PETG Feuchte", "unit_of_measurement": "%", "device_class": "humidity"}},
    "sensor.filamentbox_petg_temp": {"state": "22.1", "attributes": {"friendly_name": "Filamentbox PETG Temperatur", "unit_of_measurement": "°C", "device_class": "temperature"}},
}
app = FastAPI()


@app.get("/api/states")
def states():
    return [{"entity_id": k, **v} for k, v in S.items()]


@app.get("/api/states/{eid}")
def state(eid: str):
    if eid not in S:
        raise HTTPException(404)
    return {"entity_id": eid, **S[eid]}


@app.post("/api/services/{domain}/{name}")
def service(domain: str, name: str, body: dict = Body(...)):
    eid = body.get("entity_id")
    if eid in S and name in ("turn_on", "turn_off"):
        S[eid]["state"] = "on" if name == "turn_on" else "off"
    return []


@app.get("/api/history/period/{start}")
def history(start: str, filter_entity_id: str, end_time: str | None = None):
    t0 = datetime.fromisoformat(start).timestamp()
    iso = lambda t: datetime.fromtimestamp(t).astimezone().isoformat()  # noqa: E731
    pts = [(t0, "4"), (NOW - 20000, "180"), (NOW - 15000, "120"), (NOW - 11000, "5"), (NOW - 7000, "190"), (NOW - 3000, "110")]
    return [[{"entity_id": filter_entity_id, "state": v, "last_changed": iso(t)} for t, v in pts]]


@app.get("/api/config/automation/config/{aid}")
def autoconf(aid: str):
    return {"triggers": []}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8797, log_level="warning")
