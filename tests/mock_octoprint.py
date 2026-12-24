"""Nachgestelltes OctoPrint für lokale Tests, Verhalten nach docs.octoprint.org (REST-API):
API-Schlüssel Pflicht (403), 204 bei Befehlen, 409 wenn nichts druckt / schon gedruckt wird / Drucker nicht verbunden,
Zwischenzustände „Starting“, „Pausing“, „Resuming“, „Cancelling“, „Finishing“ wie das echte OctoPrint.
MOCK_PORT=5005 python3 tests/mock_octoprint.py · Steuerung: /mock/finish, /mock/offline?on=1, /mock/state"""
import os
import re
import time

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response

KEY = "OCTOKEY"
STEP = 3.5   # Sekunden je Zwischenzustand (länger als der Abfragetakt der App)
app = FastAPI()
S = {"state": "Operational", "next": [], "t": 0.0, "file": None, "completion": None, "files": {"alt.gcode": 1234}, "tool": 0, "bed": 0,
     "offline": False, "log": [], "feed": 100}
ACTIVE = ("Starting", "Printing", "Pausing", "Paused", "Resuming", "Cancelling", "Finishing")


def go(*seq):
    S["state"], S["next"], S["t"] = seq[0], list(seq[1:]), time.time()


def cur():
    while S["next"] and time.time() - S["t"] >= STEP:
        S["state"], S["t"] = S["next"].pop(0), S["t"] + STEP
        if S["state"] == "Operational" and S["log"][-1:] == ["cancel"]:
            S["completion"] = None
    return "Offline" if S["offline"] else S["state"]


@app.middleware("http")
async def auth(request: Request, call_next):
    if request.url.path.startswith("/api") and request.headers.get("x-api-key") != KEY:
        return JSONResponse({"error": "You don't have the permission to access the requested resource."}, 403)
    return await call_next(request)


def need(cond, text="Conflict"):
    if not cond:
        raise HTTPException(409, text)


@app.get("/api/version")
def version():
    return {"api": "0.1", "server": "1.11.8", "text": "OctoPrint 1.11.8"}


@app.get("/api/connection")
def connection():
    return {"current": {"state": cur(), "port": "/dev/ttyACM0", "baudrate": 115200, "printerProfile": "_default"}}


@app.get("/api/printerprofiles")
def profiles():
    return {"profiles": {"_default": {"id": "_default", "name": "Ender 3", "model": "Ender 3", "current": True, "heatedBed": True, "heatedChamber": False,
                                      "volume": {"width": 220, "depth": 220, "height": 250}, "extruder": {"count": 1, "nozzleDiameter": .4}}}}


@app.get("/api/printer")
def printer():
    st = cur()
    need(st != "Offline", "Printer is not operational")
    return {"temperature": {"tool0": {"actual": 24.0 + (S["tool"] or 0) * .5, "target": S["tool"], "offset": 0},
                            "bed": {"actual": 23.0, "target": S["bed"], "offset": 0}},
            "state": {"text": st, "flags": {"operational": True, "printing": st == "Printing", "paused": st == "Paused"}}}


@app.get("/api/job")
def job():
    st = cur()
    return {"job": {"file": {"name": S["file"], "path": S["file"], "origin": "local"}, "estimatedPrintTime": 720.5, "filament": {"tool0": {"length": 1077}}},
            "progress": {"completion": S["completion"], "printTime": 60, "printTimeLeft": 600}, "state": st}


@app.post("/api/job", status_code=204)
def job_cmd(b: dict = Body(...)):
    st, c = cur(), b.get("command")
    if c == "pause":
        need(st in ACTIVE)
        act = b.get("action", "toggle")
        if act == "pause" and st == "Printing":
            go("Pausing", "Paused")
        elif act == "resume" and st == "Paused":
            go("Resuming", "Printing")
    elif c == "cancel":
        need(st in ACTIVE)
        S["log"].append("cancel")
        go("Cancelling", "Operational")
    else:
        raise HTTPException(400)
    return Response(status_code=204)


def sanitize(n: str) -> str:
    """OctoPrint ersetzt Sonderzeichen und (je nach Einstellung) Leerzeichen durch _."""
    return re.sub(r"[^\w.\-+]", "_", n)


@app.get("/api/files/local")
def files(recursive: str = "false"):
    f = [{"name": n, "display": n, "path": n, "type": "machinecode", "typePath": ["machinecode", "gcode"], "origin": "local", "size": s, "date": 1700000000}
         for n, s in S["files"].items() if "/" not in n]
    sub = [{"name": n.split("/")[1], "display": n.split("/")[1], "path": n, "type": "machinecode", "origin": "local", "size": s, "date": 1600000000}
           for n, s in S["files"].items() if "/" in n]
    if sub:
        f.append({"name": "ordner", "path": "ordner", "type": "folder", "children": sub if recursive == "true" else []})
    return {"files": f, "free": 1}


@app.post("/api/files/local", status_code=201)
async def upload(file: UploadFile):
    n = sanitize(file.filename)
    need(not (n == S["file"] and cur() in ACTIVE), "Trying to overwrite file that is currently being printed")
    S["files"][n] = len(await file.read())
    return {"done": True, "files": {"local": {"name": n, "path": n, "origin": "local"}}}


@app.post("/api/files/local/{p:path}", status_code=204)
def file_cmd(p: str, b: dict = Body(...)):
    if p not in S["files"]:
        raise HTTPException(404, "File not found")
    need(cur() == "Operational", "Printer is already printing or not operational")
    S["file"], S["completion"] = p, 0.0
    S["log"].append("start")
    if b.get("print"):
        go("Starting", "Printing")
    return Response(status_code=204)


@app.delete("/api/files/local/{p:path}", status_code=204)
def file_del(p: str):
    if p not in S["files"]:
        raise HTTPException(404)
    need(not (p == S["file"] and cur() in ACTIVE), "Trying to delete a file that is currently being printed")
    del S["files"][p]
    return Response(status_code=204)


@app.post("/api/printer/tool", status_code=204)
def tool(b: dict = Body(...)):
    need(cur() != "Offline")
    S["tool"] = b["targets"]["tool0"]
    return Response(status_code=204)


@app.post("/api/printer/bed", status_code=204)
def bed(b: dict = Body(...)):
    need(cur() != "Offline")
    S["bed"] = b["target"]
    return Response(status_code=204)


@app.post("/api/printer/printhead", status_code=204)
def head(b: dict = Body(...)):
    if b["command"] == "feedrate":
        S["feed"] = b["factor"]
        return Response(status_code=204)
    need(cur() == "Operational", "Printer is not operational or currently printing")
    S["log"].append(b)
    return Response(status_code=204)


@app.get("/api/settings")
def settings():
    return {"webcam": {"streamUrl": os.environ.get("MOCK_CAM", "/webcam/?action=stream")}}


@app.post("/mock/finish")
def finish():
    """Druck läuft zu Ende: letzter gemeldeter Stand 40 %, dann sofort fertig (kurzer Druck zwischen zwei Abfragen)."""
    S["completion"] = 100.0
    go("Finishing", "Operational")
    return {}


@app.post("/mock/progress")
def progress(p: float):
    S["completion"] = p
    return {}


@app.post("/mock/offline")
def offline(on: int):
    S["offline"] = bool(on)
    return {}


@app.get("/mock/state")
def state():
    return S | {"state": cur()}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MOCK_PORT", 5005)), log_level="warning")
