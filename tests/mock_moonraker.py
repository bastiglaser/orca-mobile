#!/usr/bin/env python3
"""Moonraker-Simulator (Klipper) für Tests: Upload, Start, Druck läuft 6 s, dann „complete“. Port 7125.
MOCK_U1=1: wie ein Snapmaker U1 (4 Köpfe, filament_detect/print_task_config, Spoolman-Spule in T1)."""
import os
import time

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile

app = FastAPI()
S = {"state": "standby", "file": "", "t0": 0.0, "files": {}}
DUR = 6.0


def cur():
    if S["state"] == "printing" and time.time() - S["t0"] > DUR:
        S["state"] = "complete"
    return S["state"]


@app.get("/printer/info")
def info():
    return {"result": {"hostname": "voron-mock", "software_version": "v0.12-mock", "state": "ready"}}


U1 = os.environ.get("MOCK_U1") == "1"
HEADS = ["extruder", "extruder1", "extruder2", "extruder3"] if U1 else ["extruder"]


@app.get("/printer/objects/list")
def objects():
    extra = ["filament_detect", "print_task_config", "toolhead", "gcode_macro T0", "gcode_macro T1"] if U1 else ["toolhead"]
    return {"result": {"objects": ["print_stats", "virtual_sdcard", "heater_bed", "gcode_move", *HEADS, *extra]}}


U1_OBJ = {
    "print_task_config": {"filament_vendor": ["Generic", "Polymaker", "", "Snapmaker"], "filament_type": ["PLA", "PETG", "", "PLA"],
                          "filament_sub_type": ["Basic", "", "", "Silk"], "filament_color_rgba": ["3366CC80", "FF0000FF", "", "00FF00FF"],
                          "filament_official": [True, False, False, True]},
    "filament_detect": {"info": [{"VENDOR": "Generic", "MAIN_TYPE": "PLA", "SUB_TYPE": "Basic", "RGB_1": 3368652}, {}, {}, {}]},
    "toolhead": {"extruder": "extruder"},
    "gcode_macro T0": {"spool_id": None}, "gcode_macro T1": {"spool_id": 7},
}


@app.get("/server/spoolman/spool_id")
def spool_id():
    return {"result": {"spool_id": 7 if U1 else None}}


@app.post("/server/spoolman/proxy")
def spoolman(body: dict):
    if body.get("path") == "/v1/spool/7":
        sp = {"id": 7, "remaining_weight": 612.4, "filament": {"name": "PolyLite PETG", "material": "PETG", "color_hex": "D02020",
                                                               "vendor": {"name": "Polymaker"}}}
        return {"result": {"response": sp, "error": None}}
    return {"result": {"response": None, "error": {"status_code": 404}}}


@app.get("/printer/objects/query")
def query(request: Request):
    st = cur()
    prog = min(1.0, (time.time() - S["t0"]) / DUR) if st == "printing" else (1.0 if st == "complete" else 0.0)
    return {"result": {"status": {
        "print_stats": {"state": st, "filename": S["file"], "print_duration": prog * DUR, "info": {"current_layer": int(prog * 50), "total_layer": 50}},
        "virtual_sdcard": {"progress": prog},
        **{h: {"temperature": 214.8 - 10 * i, "target": 215 if i == 0 else 0} for i, h in enumerate(HEADS)},
        "heater_bed": {"temperature": 59.9, "target": 60}, "gcode_move": {"speed_factor": 1.0},
        **{k: v for k, v in U1_OBJ.items() if U1 and k in request.query_params}}}}


@app.post("/server/files/upload")
async def upload(file: UploadFile = File(...), root: str = Form("gcodes")):
    S["files"][file.filename] = len(await file.read())
    return {"result": {"item": {"path": file.filename, "root": root}}}


@app.post("/printer/print/start")
def start(filename: str):
    if filename not in S["files"]:
        return {"error": "file not found"}
    S.update(state="printing", file=filename, t0=time.time())
    return {"result": "ok"}


@app.post("/printer/print/pause")
def pause():
    S["state"] = "paused"
    return {"result": "ok"}


@app.post("/printer/print/resume")
def resume():
    S["state"] = "printing"
    return {"result": "ok"}


@app.post("/printer/print/cancel")
def cancel():
    S["state"] = "cancelled"
    return {"result": "ok"}


@app.get("/server/files/list")
def files(root: str = "gcodes"):
    return {"result": [{"path": n, "size": s, "modified": time.time()} for n, s in S["files"].items()]}


@app.delete("/server/files/gcodes/{name}")
def delete(name: str):
    S["files"].pop(name, None)
    return {"result": "ok"}


@app.get("/server/webcams/list")
def cams():
    return {"result": {"webcams": [{"name": "cam", "snapshot_url": "http://127.0.0.1:3031/video", "stream_url": "http://127.0.0.1:3031/video"}]}}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MOCK_PORT", "7125")), log_level="warning")
