#!/usr/bin/env python3
"""Moonraker-Simulator (Klipper) für Tests: Upload, Start, Druck läuft 6 s, dann „complete“. Port 7125.
MOCK_U1=1: wie ein Snapmaker U1 (4 Köpfe, filament_detect/print_task_config, Spoolman-Spule in T1)."""
import os
import time

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile

app = FastAPI()
S = {"state": "standby", "file": "", "t0": 0.0, "files": {}, "pos": [120.5, 98.2, 3.4], "homed": "xyz", "gcode": [], "tnoz": 215, "tbed": 60}
CAM = os.environ.get("MOCK_CAM", "http://127.0.0.1:3031/video")
DUR = float(os.environ.get("MOCK_DUR", "6"))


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
    extra = ["filament_detect", "print_task_config", "toolhead", "gcode_macro T4"] if U1 else ["toolhead"]
    extra += ["fan", "heater_fan hotend_fan", "temperature_sensor chamber", "filament_switch_sensor runout", "bed_mesh"]
    return {"result": {"objects": ["print_stats", "virtual_sdcard", "heater_bed", "gcode_move", *HEADS, *extra]}}


# Wie ein echter U1 (Extended Firmware 2.0.0-paxx12-24, Issue 22): print_task_config ist die verlässliche Quelle,
# filament_detect ohne RFID nur Platzhalter („NONE“), keine gcode_macro T0–T3, Spule je Kopf in filament_spool_id
U1_OBJ = {
    "print_task_config": {"filament_vendor": ["3D-Fuel", "Generic", "", "Snapmaker"], "filament_type": ["PLA+", "PETG", "", "PLA"],
                          "filament_sub_type": ["", "", "", "Silk"], "filament_color_rgba": ["CD100EFF", "FF0000FF", "", "00FF00FF"],
                          "filament_official": [False, False, False, True], "filament_exist": [True, True, False, True],
                          "filament_spool_id": [0, 7, 0, 0]},
    "filament_detect": {"info": [{"VENDOR": "NONE", "MAIN_TYPE": "NONE", "SUB_TYPE": "NONE", "RGB_1": 0}] * 4},
    "toolhead": {"extruder": "extruder"},
}


@app.get("/server/spoolman/spool_id")
def spool_id():
    return {"result": {"spool_id": None}}  # der U1 nutzt die Moonraker-Aktivspule nicht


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
        **{h: {"temperature": 214.8 - 10 * i, "target": S["tnoz"] if i == 0 else 0} for i, h in enumerate(HEADS)},
        "heater_bed": {"temperature": 59.9, "target": S["tbed"]},
        "gcode_move": {"speed_factor": 1.0, "extrude_factor": 0.95, "homing_origin": [0, 0, -0.04, 0]},
        "toolhead": {"extruder": "extruder", "position": [*S["pos"], 812.0], "homed_axes": S["homed"],
                     "max_velocity": 300, "max_accel": 5000, "square_corner_velocity": 5.0},
        "fan": {"speed": 0.55}, "heater_fan hotend_fan": {"speed": 1.0},
        "temperature_sensor chamber": {"temperature": 34.2},
        "filament_switch_sensor runout": {"filament_detected": True, "enabled": True},
        "bed_mesh": {"profile_name": "default"},
        **{k: v for k, v in U1_OBJ.items() if U1 and k in request.query_params}}}}


@app.post("/printer/gcode/script")
def gcode_script(script: str):
    """Nur was Orca beim Bewegen schickt: G91/G90, G1 relativ, G28 – wie Klipper mit „Must home axis first“."""
    import re
    from fastapi.responses import JSONResponse
    S["gcode"].append(script)
    rel = False
    for line in script.splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] == "G91":
            rel = True
        elif w[0] == "G90":
            rel = False
        elif w[0] == "G28":
            axes = [a.lower() for a in w[1:]] or ["x", "y", "z"]
            for a in axes:
                S["pos"]["xyz".index(a)] = 0.0
            S["homed"] = "".join(sorted(set(S["homed"]) | set(axes), key="xyz".index))
        elif w[0] == "M104":
            S["tnoz"] = int(w[1][1:])
        elif w[0] == "M140":
            S["tbed"] = int(w[1][1:])
        elif w[0] == "G1":
            for m in re.finditer(r"([XYZ])(-?[\d.]+)", line):
                a, v = m.group(1).lower(), float(m.group(2))
                if a not in S["homed"]:
                    return JSONResponse({"error": {"code": 400, "message": "Must home axis first: 0.000 0.000 0.000 [0.000]"}}, 400)
                S["pos"]["xyz".index(a)] = round(S["pos"]["xyz".index(a)] + v if rel else v, 3)
    return {"result": "ok"}


@app.post("/mock/finish")
def finish():
    S.update(t0=time.time() - DUR - 1, state="printing")
    return {"ok": True}


@app.post("/mock/unhome")
def unhome():
    S["homed"] = ""
    return {"ok": True}


@app.get("/server/info")
def server_info():
    return {"result": {"moonraker_version": "v0.9.3-mock", "klippy_state": "ready"}}


@app.get("/machine/system_info")
def system_info():
    return {"result": {"system_info": {"cpu_info": {"cpu_count": 4, "processor": "BCM2711", "memory": 3884000,
                                                    "hardware_desc": "Raspberry Pi 4 Model B"},
                                       "distribution": {"name": "Debian GNU/Linux 12 (bookworm)"}}}}


@app.get("/server/history/list")
def history(limit: int = 20, order: str = "desc"):
    now = time.time()
    return {"result": {"count": 2, "jobs": [
        {"job_id": "000002", "filename": "teile/halter.gcode", "status": "completed", "start_time": now - 7200, "end_time": now - 3600,
         "print_duration": 3500, "total_duration": 3600, "filament_used": 4321.0,
         "metadata": {"layer_count": 120, "thumbnails": [{"width": 32, "relative_path": ".thumbs/halter-32x32.png"},
                                                          {"width": 300, "relative_path": ".thumbs/halter-300x300.png"}]}},
        {"job_id": "000001", "filename": "test.gcode", "status": "cancelled", "start_time": now - 90000, "end_time": now - 89000,
         "print_duration": 900, "filament_used": 800.0, "metadata": {}}]}}


@app.get("/server/files/gcodes/{path:path}")
def gfile(path: str):
    from fastapi.responses import Response
    if path.endswith(".png"):
        png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8cfc0f01f0005000201"
                            "e2d7a0a50000000049454e44ae426082")
        return Response(png, media_type="image/png")
    return Response(b"G28\n", media_type="text/plain")


@app.post("/server/files/upload")
async def upload(file: UploadFile = File(...), root: str = Form("gcodes")):
    S["files"][file.filename] = len(await file.read())
    return {"result": {"item": {"path": file.filename, "root": root}}}


@app.post("/printer/print/start")
def start(filename: str):
    from fastapi.responses import JSONResponse
    if filename not in S["files"] or cur() in ("printing", "paused"):   # wie Klipper: 400 mit Grund
        msg = "SD busy" if filename in S["files"] else "Unable to open file"
        return JSONResponse({"error": {"code": 400, "message": msg}}, 400)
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
    return {"result": {"webcams": [{"name": "cam", "snapshot_url": CAM, "stream_url": CAM}]}}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MOCK_PORT", "7125")), log_level="warning")
