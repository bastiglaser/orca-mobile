"""Orca Mobile Server – FastAPI-Backend für die Android-App und die Weboberfläche."""
from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import meshes, sdcp
from .profiles import TYPES, ProfileStore
from .slicer import Slicer

APP_DIR = Path(__file__).parent
DATA = Path(os.environ.get("DATA_DIR", "/data"))
PROFILES = Path(os.environ.get("ORCA_PROFILES", "/opt/orca/resources/profiles"))
OPTIONS_FILE = DATA / "options.json"  # vom HA-Supervisor
STATE_FILE = DATA / "state.json"
MODELS = DATA / "models"
MODELS.mkdir(parents=True, exist_ok=True)

store = ProfileStore(PROFILES, DATA / "profiles")
slicer = Slicer(store, DATA / "jobs")
printer = sdcp.Printer()
models: dict[str, meshes.Mesh] = {}
upload_progress: dict[str, dict] = {}

DEFAULT_STATE = {"machine": "Elegoo Centauri Carbon 0.4 nozzle", "process": "", "filament": "",
                 "bed_type": "Textured PEI Plate", "printer_ip": "", "plate": [],
                 "leveling": True, "timelapse": False,
                 "quick": {"mode": "profile", "supports": "profile", "brim": "profile", "ironing": False}}


def load_state() -> dict:
    st = dict(DEFAULT_STATE)
    if STATE_FILE.exists():
        st.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    if not st.get("printer_ip") and OPTIONS_FILE.exists():
        st["printer_ip"] = json.loads(OPTIONS_FILE.read_text()).get("printer_ip", "")
    return st


def save_state(st: dict):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def load_models():
    for f in MODELS.glob("*.json"):
        try:
            meta = json.loads(f.read_text(encoding="utf-8"))
            m = meshes.load_stl((MODELS / f"{f.stem}.stl").read_bytes(), meta["name"])[0]
            models[f.stem] = m
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app):
    load_models()
    st = load_state()
    printer.set_ip(st.get("printer_ip"))
    yield


app = FastAPI(title="Orca Mobile Server", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=2000)

META = json.loads((APP_DIR / "data/settings_meta.json").read_text(encoding="utf-8"))
INGRESS_IP = "172.30.32.2"  # HA-Supervisor (Seitenleiste) – immer erlaubt


def _token() -> str:
    if OPTIONS_FILE.exists():
        try:
            return json.loads(OPTIONS_FILE.read_text()).get("access_token") or ""
        except ValueError:
            return ""
    return os.environ.get("ACCESS_TOKEN", "")


@app.middleware("http")
async def auth(request, call_next):
    tok = _token()
    if tok and (request.client and request.client.host) != INGRESS_IP:
        given = (request.headers.get("x-orca-token") or request.cookies.get("orca_token")
                 or request.query_params.get("token"))
        if given != tok:
            return JSONResponse({"detail": "Zugangs-Token fehlt oder ist falsch"}, status_code=401)
        resp = await call_next(request)
        if request.query_params.get("token"):
            resp.set_cookie("orca_token", tok, max_age=3600 * 24 * 365, httponly=True, samesite="lax")
        return resp
    return await call_next(request)


# ---------------------------------------------------------------- Allgemein
@app.get("/api/info")
def info():
    return {"orca_version": META["orca_version"], "profiles_found": PROFILES.exists(),
            "orca_bin": os.path.exists(os.environ.get("ORCA_BIN", "/opt/orca/AppRun"))}


@app.get("/api/meta")
def meta():
    return META


@app.get("/api/state")
def get_state():
    return load_state()


@app.put("/api/state")
async def put_state(patch: dict = Body(...)):
    st = load_state()
    st.update({k: v for k, v in patch.items() if k in DEFAULT_STATE})
    save_state(st)
    if "printer_ip" in patch:
        printer.set_ip(st["printer_ip"])
    return st


# ---------------------------------------------------------------- Profile
def _check_type(t):
    if t not in TYPES:
        raise HTTPException(404, "Unbekannter Profiltyp")


@app.get("/api/presets/{t}")
def presets(t: str, machine: str | None = None):
    _check_type(t)
    return store.list(t, machine)


@app.get("/api/presets/{t}/{name:path}")
def preset(t: str, name: str):
    _check_type(t)
    try:
        return store.detail(t, name)
    except KeyError as ex:
        raise HTTPException(404, str(ex)) from ex


@app.put("/api/presets/{t}/{name:path}")
def save_preset(t: str, name: str, body: dict = Body(...)):
    _check_type(t)
    try:
        return store.save_user(t, name, body.get("inherits", ""), body.get("values", {}), body.get("machine"))
    except (ValueError, KeyError) as ex:
        raise HTTPException(400, str(ex)) from ex


@app.delete("/api/presets/{t}/{name:path}")
def delete_preset(t: str, name: str):
    _check_type(t)
    try:
        store.delete_user(t, name)
    except KeyError as ex:
        raise HTTPException(400, str(ex)) from ex
    return {"ok": True}


# ---------------------------------------------------------------- Modelle
@app.post("/api/models")
async def upload_model(file: UploadFile = File(...)):
    data = await file.read()
    try:
        loaded = await asyncio.to_thread(meshes.load_any, data, file.filename or "modell.stl")
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, f"Datei konnte nicht gelesen werden: {ex}") from ex
    res = []
    for m in loaded:
        m.center_on_origin()
        mid = uuid.uuid4().hex[:10]
        (MODELS / f"{mid}.stl").write_bytes(m.to_stl())
        mn, mx = m.bbox
        meta_d = {"id": mid, "name": m.name, "size": (mx - mn).round(3).tolist(), "triangles": int(len(m.faces))}
        (MODELS / f"{mid}.json").write_text(json.dumps(meta_d, ensure_ascii=False), encoding="utf-8")
        models[mid] = m
        res.append(meta_d)
    return res


@app.get("/api/models/{mid}/mesh")
def model_mesh(mid: str):
    p = MODELS / f"{mid}.stl"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="application/octet-stream")


@app.delete("/api/models/{mid}")
def delete_model(mid: str):
    models.pop(mid, None)
    for ext in ("stl", "json"):
        (MODELS / f"{mid}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- Slicen
@app.post("/api/slice")
async def slice_plate(req: dict = Body(...)):
    if not req.get("objects"):
        raise HTTPException(400, "Keine Objekte auf der Platte")
    for o in req["objects"]:
        if o["id"] not in models:
            raise HTTPException(400, f"Modell {o['id']} fehlt – bitte neu laden")
    for k in ("machine", "process", "filament"):
        if not req.get(k):
            raise HTTPException(400, f"Kein {k}-Profil gewählt")
    return slicer.start(req, models).to_dict()


@app.get("/api/jobs")
def jobs():
    return slicer.list()


def _job(jid):
    j = slicer.jobs.get(jid)
    if not j:
        raise HTTPException(404, "Job nicht gefunden")
    return j


@app.get("/api/jobs/{jid}")
def job(jid: str):
    return _job(jid).to_dict()


@app.delete("/api/jobs/{jid}")
def delete_job(jid: str):
    _job(jid)
    slicer.delete(jid)
    return {"ok": True}


@app.get("/api/jobs/{jid}/gcode")
def job_gcode(jid: str):
    j = _job(jid)
    return FileResponse(j.folder / "result.gcode", filename=_gcode_name(j), media_type="text/plain")


@app.get("/api/jobs/{jid}/preview")
def job_preview(jid: str):
    return FileResponse(_job(jid).folder / "preview.bin", media_type="application/octet-stream")


def _gcode_name(j) -> str:
    base = re.sub(r"[^\w\-. ]", "_", j.name).strip() or "druck"
    return f"{base}.gcode"


# ---------------------------------------------------------------- Drucker
@app.get("/api/printer/discover")
async def printer_discover():
    return await sdcp.discover()


@app.get("/api/printer/status")
def printer_status():
    d = printer.summary()
    d["upload"] = upload_progress
    return d


@app.post("/api/printer/send/{jid}")
async def printer_send(jid: str, body: dict = Body(default={})):
    j = _job(jid)
    if j.status != "fertig":
        raise HTTPException(400, "Job ist noch nicht fertig gesliced")
    if not printer.ip:
        raise HTTPException(400, "Keine Drucker-IP eingestellt")
    name = _gcode_name(j)
    upload_progress.clear()
    upload_progress.update({"job": jid, "file": name, "progress": 0.0, "state": "lädt hoch"})
    try:
        await printer.upload(j.folder / "result.gcode", name, lambda p: upload_progress.update(progress=p))
        upload_progress["state"] = "hochgeladen"
        if body.get("start", True):
            st = load_state()
            await printer.start_print(name, body.get("leveling", st["leveling"]), body.get("timelapse", st["timelapse"]))
            upload_progress["state"] = "Druck gestartet"
    except Exception as ex:  # noqa: BLE001
        upload_progress["state"] = f"Fehler: {ex}"
        raise HTTPException(502, str(ex)) from ex
    return {"ok": True, "file": name}


@app.post("/api/printer/action/{action}")
async def printer_action(action: str, body: dict = Body(default={})):
    try:
        if action == "pause":
            return await printer.command(sdcp.CMD_PAUSE)
        if action == "resume":
            return await printer.command(sdcp.CMD_RESUME)
        if action == "stop":
            return await printer.command(sdcp.CMD_STOP)
        if action == "light":
            on = bool(body.get("on", True))
            return await printer.command(sdcp.CMD_CONTROL, {"LightStatus": {"SecondLight": on, "RgbLight": [0, 0, 0]}})
        if action == "control":  # z.B. {"TargetTempNozzle":220} / {"PrintSpeedPct":100} / {"TargetFanSpeed":{...}}
            return await printer.command(sdcp.CMD_CONTROL, body)
        if action == "refresh":
            return await printer.command(sdcp.CMD_STATUS, wait=False)
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    raise HTTPException(404, "Unbekannte Aktion")


@app.get("/api/printer/files")
async def printer_files():
    try:
        return await printer.files()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex


@app.post("/api/printer/files/print")
async def printer_file_print(body: dict = Body(...)):
    st = load_state()
    name = body["name"].split("/")[-1]
    try:
        await printer.start_print(name, body.get("leveling", st["leveling"]), body.get("timelapse", st["timelapse"]))
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    return {"ok": True}


@app.post("/api/printer/files/delete")
async def printer_file_delete(body: dict = Body(...)):
    try:
        await printer.delete_files(body["names"])
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    return {"ok": True}


@app.get("/api/printer/camera")
async def printer_camera():
    try:
        url = await printer.video_url()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    client = httpx.AsyncClient(timeout=None)
    req = client.build_request("GET", url)
    try:
        r = await client.send(req, stream=True)
    except Exception as ex:  # noqa: BLE001
        await client.aclose()
        raise HTTPException(502, f"Kamera nicht erreichbar: {ex}") from ex

    async def gen():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose()
            await client.aclose()

    return StreamingResponse(gen(), media_type=r.headers.get("content-type", "multipart/x-mixed-replace"))


# ---------------------------------------------------------------- Oberfläche
@app.get("/")
def index():
    return FileResponse(APP_DIR / "static/index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=APP_DIR / "static"), name="static")


@app.exception_handler(Exception)
async def all_errors(_req, ex):
    return JSONResponse({"detail": str(ex)}, status_code=500)
