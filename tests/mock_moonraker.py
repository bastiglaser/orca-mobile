#!/usr/bin/env python3
"""Moonraker-Simulator (Klipper) für Tests: Upload, Start, Druck läuft 6 s, dann „complete“. Port 7125."""
import time

import uvicorn
from fastapi import FastAPI, File, Form, UploadFile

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


@app.get("/printer/objects/query")
def query():
    st = cur()
    prog = min(1.0, (time.time() - S["t0"]) / DUR) if st == "printing" else (1.0 if st == "complete" else 0.0)
    return {"result": {"status": {
        "print_stats": {"state": st, "filename": S["file"], "print_duration": prog * DUR, "info": {"current_layer": int(prog * 50), "total_layer": 50}},
        "virtual_sdcard": {"progress": prog}, "extruder": {"temperature": 214.8, "target": 215},
        "heater_bed": {"temperature": 59.9, "target": 60}, "gcode_move": {"speed_factor": 1.0}}}}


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
    uvicorn.run(app, host="127.0.0.1", port=7125, log_level="warning")
