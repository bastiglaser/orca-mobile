"""Nachgestelltes PrusaLink für lokale Tests, nach der offiziellen Beschreibung (Prusa-Link-Web, spec/openapi.yaml):
Digest-Anmeldung (401), Dateien unter /api/v1/files/<Speicher>/…, kurze Namen (name) + lange Namen (display_name),
204/409 bei Befehlen, /api/v1/job 204 ohne Auftrag.
MOCK_STORAGE=usb (MK4, XL, MINI, CORE One) oder local (MK3 mit PrusaLink auf dem Raspberry Pi).
MOCK_PORT=5006 python3 tests/mock_prusalink.py · Steuerung: /mock/finish, /mock/state, /mock/set?state=ATTENTION"""
import hashlib
import os
import re
import time

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response

USER, PW, REALM, NONCE = "maker", "geheim", "Printer API", "abc123"
STORE = os.environ.get("MOCK_STORAGE", "usb")
app = FastAPI()
S = {"state": "IDLE", "file": None, "id": 0, "progress": 0, "files": {"alt.gcode": b"x"}, "anon_bytes": 0, "starts": 0}


def h(x):
    return hashlib.md5(x.encode()).hexdigest()


@app.middleware("http")
async def digest(request: Request, call_next):
    if not request.url.path.startswith("/api"):
        return await call_next(request)
    a = dict(re.findall(r'(\w+)="?([^",]+)"?', request.headers.get("authorization", "")))
    if a.get("username") == USER and a.get("nonce") == NONCE:
        ha2 = h(f"{request.method}:{a['uri']}")
        ha1 = h(f"{USER}:{REALM}:{PW}")
        want = h(f"{ha1}:{NONCE}:{a['nc']}:{a['cnonce']}:{a['qop']}:{ha2}") if a.get("qop") else h(f"{ha1}:{NONCE}:{ha2}")
        if want == a.get("response"):
            return await call_next(request)
    S["anon_bytes"] += len(await request.body())
    return JSONResponse({"title": "Unauthorized"}, 401, headers={"WWW-Authenticate": f'Digest realm="{REALM}", nonce="{NONCE}", qop="auth"'})


def short(n: str) -> str:
    """8.3-Kurzname wie auf dem USB-Stick der Buddy-Drucker."""
    b, _, e = n.rpartition(".")
    b = re.sub(r"[^A-Za-z0-9_]", "", b)
    return n if len(b) <= 8 and e in ("gco",) else f"{b[:6].upper()}~1.{e[:3].upper()}"


def find(p: str):
    return next((n for n in S["files"] if p in (n, short(n))), None)


def active():
    return S["state"] in ("PRINTING", "PAUSED", "ATTENTION", "BUSY")


@app.get("/api/version")
def version():
    return {"api": "2.0.0", "server": "2.1.2", "nozzle_diameter": .4, "text": "PrusaLink", "firmware": "6.2.4", "hostname": "prusa", "capabilities": {"upload-by-put": True}}


@app.get("/api/v1/info")
def info():
    return {"name": "MK4S Werkstatt", "location": "Regal", "serial": "10589-1", "nozzle_diameter": .4, "mmu": False, "min_extrusion_temp": 170}


@app.get("/api/v1/status")
def status():
    on = active()
    d = {"printer": {"state": S["state"], "temp_nozzle": 210.4 if on else 24.5, "target_nozzle": 210 if on else 0, "temp_bed": 60.1 if on else 23.0, "target_bed": 60 if on else 0,
                     "axis_z": 1.2, "flow": 100, "speed": 100, "fan_hotend": 1, "fan_print": 2},
         "storage": {"path": f"/{STORE}/", "name": STORE, "read_only": False}}
    if S["id"] and S["state"] not in ("IDLE", "READY"):
        d["job"] = {"id": S["id"], "progress": S["progress"], "time_remaining": 600, "time_printing": 120}
    return d


@app.get("/api/v1/storage")
def storage():
    return {"storage_list": [{"name": STORE, "type": STORE.upper(), "path": f"/{STORE}", "available": True, "free_space": 12e9, "read_only": False},
                             {"name": "PrusaCam", "type": "SDCARD", "path": "/sdcard", "available": False, "read_only": True}]}


@app.get("/api/v1/job")
def job():
    if not S["id"] or S["state"] in ("IDLE", "READY"):
        return Response(status_code=204)
    n = S["file"]
    return {"id": S["id"], "state": "PRINTING", "progress": S["progress"], "time_printing": 120, "time_remaining": 600,
            "file": {"name": short(n), "display_name": n, "path": f"/{STORE}", "size": len(S["files"].get(n, b"")),
                     "refs": {"thumbnail": f"/thumb/l/{STORE}/{short(n)}", "download": f"/{STORE}/{short(n)}"}}}


def _job(i: int, frm: tuple, to: str):
    if i != S["id"]:
        raise HTTPException(404)
    if S["state"] not in frm:
        raise HTTPException(409)
    S["state"] = to
    return Response(status_code=204)


@app.put("/api/v1/job/{i}/pause")
def pause(i: int):
    return _job(i, ("PRINTING",), "PAUSED")


@app.put("/api/v1/job/{i}/resume")
def resume(i: int):
    return _job(i, ("PAUSED",), "PRINTING")


@app.delete("/api/v1/job/{i}")
def stop(i: int):
    return _job(i, ("PRINTING", "PAUSED", "ATTENTION", "BUSY"), "STOPPED")


def st(s):
    if s != STORE:
        raise HTTPException(404, "Storage not found")


@app.get("/api/v1/files/{s}")
@app.get("/api/v1/files/{s}/")
def files(s: str):
    st(s)
    return {"name": s, "type": "FOLDER", "read_only": False, "children": [
        {"name": short(n), "display_name": n, "type": "PRINT_FILE", "size": len(b), "m_timestamp": 1700000000, "read_only": False} for n, b in S["files"].items()]}


@app.put("/api/v1/files/{s}/{p:path}", status_code=201)
async def put(s: str, p: str, request: Request):
    st(s)
    if p in S["files"] and request.headers.get("overwrite") != "?1" or p == S["file"] and active():
        raise HTTPException(409)
    S["files"][p] = await request.body()
    if request.headers.get("print-after-upload") == "?1":
        start(s, p)
    return {"name": short(p), "display_name": p}


@app.post("/api/v1/files/{s}/{p:path}", status_code=204)
def start(s: str, p: str):
    st(s)
    n = find(p)
    if not n:
        raise HTTPException(404)
    if active():
        raise HTTPException(409)
    S.update(state="PRINTING", file=n, id=S["id"] + 1, progress=0, starts=S["starts"] + 1)
    return Response(status_code=204)


@app.delete("/api/v1/files/{s}/{p:path}", status_code=204)
def delete(s: str, p: str):
    st(s)
    n = find(p)
    if not n:
        raise HTTPException(404)
    if n == S["file"] and active():
        raise HTTPException(409)
    del S["files"][n]
    return Response(status_code=204)


@app.post("/mock/finish")
def finish():
    S.update(state="FINISHED", progress=100)
    return {}


@app.post("/mock/set")
def setst(state: str):
    S["state"] = state
    return {}


@app.post("/mock/progress")
def progress(p: float):
    S["progress"] = p
    return {}


@app.get("/mock/state")
def state():
    return {**S, "files": {k: len(v) for k, v in S["files"].items()}}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MOCK_PORT", 5006)), log_level="warning")
