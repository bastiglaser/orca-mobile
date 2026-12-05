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
from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import numpy as np

from .housekeeping import ModelStore, cleanup, storage_info
from . import calib, meshes, sdcp
from .printqueue import PrintQueue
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
models = ModelStore(MODELS)  # nur die zuletzt benutzten Modelle im RAM
upload_progress: dict[str, dict] = {}
queue = PrintQueue(DATA, printer, slicer, OPTIONS_FILE)

DEFAULT_STATE = {"machine": "Elegoo Centauri Carbon 0.4 nozzle", "process": "", "filament": "",
                 "bed_type": "Textured PEI Plate", "printer_ip": "", "plate": [],
                 "leveling": True, "timelapse": False,
                 "quick": {"mode": "profile", "supports": "profile", "brim": "profile", "ironing": False},
                 "slots": [], "flush_factor": 1.0, "plates": 1}


def load_state() -> dict:
    st = dict(DEFAULT_STATE)
    if STATE_FILE.exists():
        st.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    if not st.get("printer_ip") and OPTIONS_FILE.exists():
        st["printer_ip"] = json.loads(OPTIONS_FILE.read_text()).get("printer_ip", "")
    return st


def save_state(st: dict):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def keep_days() -> float:
    try:
        return float(json.loads(OPTIONS_FILE.read_text()).get("keep_days", 14)) if OPTIONS_FILE.exists() else 14.0
    except (ValueError, TypeError):
        return 14.0


async def housekeeping_loop():
    """Beim Start und dann alle 6 Stunden: alte Aufträge und unbenutzte Modelle löschen."""
    await asyncio.sleep(60)
    while True:
        try:
            r = cleanup(slicer, queue, models, load_state(), keep_days())
            if r["jobs"] or r["models"]:
                print(f"Aufgeräumt: {r['jobs']} Aufträge, {r['models']} Modelle (älter als {keep_days():g} Tage)", flush=True)
        except Exception as ex:  # noqa: BLE001
            print("Aufräumen fehlgeschlagen:", ex, flush=True)
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(_app):
    st = load_state()
    printer.set_ip(st.get("printer_ip"))
    task = asyncio.create_task(queue.run())
    hk = asyncio.create_task(housekeeping_loop())
    yield
    task.cancel()
    hk.cancel()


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
    return [store_model(m) for m in loaded]


def store_model(m: meshes.Mesh) -> dict:
    m.center_on_origin()
    mid = uuid.uuid4().hex[:10]
    (MODELS / f"{mid}.stl").write_bytes(m.to_stl())
    if m.painted:
        (MODELS / f"{mid}.paint").write_text(json.dumps(m.paint))
    mn, mx = m.bbox
    meta_d = {"id": mid, "name": m.name, "size": (mx - mn).round(3).tolist(), "triangles": int(len(m.faces)),
              "extruder": m.extruder, "painted": m.painted,
              "colors_used": sorted({int(x) for x in m.face_extruders()} - {0}) if m.painted else []}
    (MODELS / f"{mid}.json").write_text(json.dumps(meta_d, ensure_ascii=False), encoding="utf-8")
    models[mid] = m
    return meta_d


@app.get("/api/models/{mid}/colors")
def model_colors(mid: str):
    m = models.get(mid)
    if not m:
        raise HTTPException(404)
    return Response(m.face_extruders().tobytes(), media_type="application/octet-stream")


@app.put("/api/models/{mid}/paint")
async def model_paint(mid: str, request: Request):
    """Bemalung aus der App: je Dreieck die Filament-Nummer (0 = Objekt-Filament)."""
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    data = np.frombuffer(await request.body(), dtype=np.uint8)
    if len(data) != len(m.faces):
        raise HTTPException(400, f"Falsche Anzahl Dreiecke ({len(data)} statt {len(m.faces)})")
    old = m.paint or [""] * len(m.faces)
    # unveränderte Dreiecke behalten ihre (evtl. fein unterteilte) Original-Bemalung
    m.paint = [old[i] if meshes.paint_extruder(old[i]) == int(e) else meshes.paint_code(int(e)) for i, e in enumerate(data)]
    if m.painted:
        (MODELS / f"{mid}.paint").write_text(json.dumps(m.paint))
    else:
        m.paint = None
        (MODELS / f"{mid}.paint").unlink(missing_ok=True)
    meta_p = MODELS / f"{mid}.json"
    meta_d = json.loads(meta_p.read_text(encoding="utf-8"))
    meta_d["painted"] = m.painted
    meta_d["colors_used"] = sorted({int(x) for x in m.face_extruders()} - {0}) if m.painted else []
    meta_p.write_text(json.dumps(meta_d, ensure_ascii=False), encoding="utf-8")
    return meta_d


@app.post("/api/models/{mid}/subdivide")
async def model_subdivide(mid: str, body: dict = Body(default={})):
    """Feiner unterteilen, damit sich kleine Bereiche bemalen lassen. Ergibt ein neues Modell."""
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    n = await asyncio.to_thread(meshes.subdivide, m, float(body.get("max_edge", 2.0)))
    if len(n.faces) == len(m.faces):
        raise HTTPException(400, "Das Modell ist bereits fein genug unterteilt.")
    n.extruder = m.extruder
    mn, mx = m.bbox
    info = store_model(n)
    info["center_shift"] = [0, 0]
    return info


@app.get("/api/models/{mid}/info")
def model_info(mid: str):
    p = MODELS / f"{mid}.json"
    if not p.exists():
        raise HTTPException(404)
    return json.loads(p.read_text(encoding="utf-8"))


@app.post("/api/models/{mid}/cut")
async def model_cut(mid: str, body: dict = Body(...)):
    from . import cut
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    mat = np.array(body["matrix"], dtype=np.float64).reshape(4, 4).T
    try:
        parts = await asyncio.to_thread(cut.cut, m, mat, body.get("axis", "z"), float(body["value"]), bool(body.get("flip", True)))
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex
    res = []
    for p in parts:
        mn, mx = p.bbox
        center = [(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2]
        p.extruder = m.extruder
        info = store_model(p)
        info["center"] = center
        res.append(info)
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
    for ext in ("stl", "json", "paint"):
        (MODELS / f"{mid}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- Speicher
@app.get("/api/storage")
def storage():
    return storage_info(DATA, slicer, MODELS) | {"keep_days": keep_days()}


@app.post("/api/storage/cleanup")
def storage_cleanup(body: dict = Body(default={})):
    r = cleanup(slicer, queue, models, load_state(), keep_days(), everything=bool(body.get("all")))
    return r | {"storage": storage_info(DATA, slicer, MODELS)}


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
            if not body.get("plate_checked"):
                raise RuntimeError("Bitte zuerst bestätigen, dass die Druckplatte leer ist.")
            st = load_state()
            await printer.start_print(name, body.get("leveling", st["leveling"]), body.get("timelapse", st["timelapse"]))
            queue.log_start(j, "direkt")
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
    if not body.get("plate_checked"):
        raise HTTPException(400, "Bitte zuerst bestätigen, dass die Druckplatte leer ist.")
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


# ---------------------------------------------------------------- Warteschlange (nie Autostart)
async def _upload_and_start(jid: str):
    j = _job(jid)
    name = _gcode_name(j)
    upload_progress.clear()
    upload_progress.update({"job": jid, "file": name, "progress": 0.0, "state": "lädt hoch"})
    await printer.upload(j.folder / "result.gcode", name, lambda p: upload_progress.update(progress=p))
    st = load_state()
    await printer.start_print(name, st["leveling"], st["timelapse"])
    upload_progress["state"] = "Druck gestartet"
    queue.log_start(j, "warteschlange")


@app.get("/api/queue")
def queue_state():
    return queue.state() | {"printer_idle": queue.printer_idle()}


@app.post("/api/queue")
def queue_add(body: dict = Body(...)):
    try:
        queue.add(body["jobs"])
    except ValueError as ex:
        raise HTTPException(400, str(ex)) from ex
    return queue.state()


@app.delete("/api/queue/{qid}")
def queue_remove(qid: str):
    queue.remove(qid)
    return queue.state()


@app.post("/api/queue/{qid}/move")
def queue_move(qid: str, body: dict = Body(...)):
    queue.move(qid, int(body.get("delta", 0)))
    return queue.state()


@app.post("/api/queue/confirm")
async def queue_confirm(body: dict = Body(...)):
    try:
        res = await queue.confirm_and_start(_upload_and_start, bool(body.get("plate_checked")))
    except (ValueError, RuntimeError) as ex:
        raise HTTPException(400, str(ex)) from ex
    return queue.state() | res


@app.get("/api/printer/snapshot")
async def printer_snapshot():
    try:
        jpg = await queue.snapshot()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/printer/plate-check")
async def printer_plate_check():
    try:
        jpg = await queue.snapshot()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return queue.compare(jpg) or {"similarity": None, "looks_empty": None}


@app.post("/api/printer/reference")
async def printer_reference():
    try:
        queue.save_reference(await queue.snapshot())
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return {"ok": True}


@app.get("/api/stats")
def stats():
    return queue.stats()


# ---------------------------------------------------------------- Kalibrierung
@app.post("/api/calib/{kind}")
async def calib_start(kind: str, body: dict = Body(...)):
    try:
        fil = store.resolve("filament", body["filament"])
        plan = calib.plan(kind, fil, body.get("params"))
    except (KeyError, ValueError) as ex:
        raise HTTPException(400, str(ex)) from ex
    objs = []
    # Testobjekte als Gruppe mittig auf die Platte
    ext = [(o["x"], o["y"], o["x"] + float(o["mesh"].bbox[1][0] - o["mesh"].bbox[0][0]),
            o["y"] + float(o["mesh"].bbox[1][1] - o["mesh"].bbox[0][1])) for o in plan["objects"]]
    ox = 128 - (min(e[0] for e in ext) + max(e[2] for e in ext)) / 2
    oy = 128 - (min(e[1] for e in ext) + max(e[3] for e in ext)) / 2
    for o in plan["objects"]:
        m = o["mesh"]
        mn = m.bbox[0]
        cid = "calib_" + uuid.uuid4().hex[:8]
        models[cid] = m
        x, y = ox + o["x"] - float(mn[0]), oy + o["y"] - float(mn[1])
        objs.append({"id": cid, "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, -float(mn[2]), 1]})
    req = {"objects": objs, "machine": body["machine"], "process": body["process"], "filament": body["filament"],
           "filaments": [{"name": body["filament"]}], "bed_type": body.get("bed_type"),
           "name": f"Kalibrierung {dict(temp='Temperatur', flow='Fluss', pa='Pressure Advance', retract='Rückzug')[kind]}",
           "overrides": {"process": plan["process"], "machine": plan.get("machine", {})},
           "calib": plan["post"]}
    job = slicer.start(req, models)
    return {"job": job.to_dict(), "legend": plan["legend"], "ask": plan["ask"], "apply": plan["apply"], "kind": kind}


@app.post("/api/calib-apply")
def calib_apply(body: dict = Body(...)):
    """Übernimmt einen Kalibrierwert ins Filamentprofil (Systemprofil -> eigenes Profil „… (kalibriert)“)."""
    name, key, value = body["filament"], body["key"], body["value"]
    det = store.detail("filament", name)
    target = name if not det["system"] else f"{name} (kalibriert)"
    inherits = det["inherits"] if not det["system"] else name
    try:
        cur = store.detail("filament", target)["values"] if target != name else det["values"]
    except KeyError:
        cur = det["values"]
    vals = dict(cur)
    vals[key] = [str(value)]
    if key == "pressure_advance":
        vals["enable_pressure_advance"] = ["1"]
    store.save_user("filament", target, inherits, vals, load_state().get("machine"))
    return {"name": target}


# ---------------------------------------------------------------- Oberfläche
@app.get("/")
def index():
    return FileResponse(APP_DIR / "static/index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=APP_DIR / "static"), name="static")


@app.exception_handler(Exception)
async def all_errors(_req, ex):
    return JSONResponse({"detail": str(ex)}, status_code=500)
