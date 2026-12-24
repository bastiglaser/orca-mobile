"""Orca CAD – einfacher Baukasten-Editor (Formen, Löcher, Vorlagen) als eigenes Home-Assistant-Add-on.
Fertige Teile gehen direkt an den Orca Server (Orca Mobile) und landen dort auf der Platte."""
from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from . import geo, images, templates

VERSION = "0.3.1-beta.1"
APP_DIR = Path(__file__).parent
DATA = Path(os.environ.get("DATA_DIR", "/data"))
DESIGNS = DATA / "designs"
MESHES = DATA / "meshes"
for d in (DESIGNS, MESHES):
    d.mkdir(parents=True, exist_ok=True)
OPTIONS_FILE = DATA / "options.json"
INGRESS_IP = "172.30.32.2"
LOCAL = {"127.0.0.1", "::1", INGRESS_IP}
log = logging.getLogger("orca_cad")
MAX_UPLOAD = 60 * 1024 * 1024

app = FastAPI(title="Orca CAD")
app.add_middleware(GZipMiddleware, minimum_size=2000)


_LOCKED = uuid.uuid4().hex
_last_options: dict | None = None


def options() -> dict | None:
    """Add-on-Einstellungen. Gerade nicht lesbar → letzter guter Stand, nie lesbar gewesen → None."""
    global _last_options
    try:
        o = json.loads(OPTIONS_FILE.read_text(encoding="utf-8"))
        if isinstance(o, dict):
            _last_options = o
            return o
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    return _last_options


def _token() -> str:
    if options() is None:   # Einstellungen nicht lesbar: lieber zu als offen (die HA-Seitenleiste geht weiter)
        return _LOCKED
    return options().get("access_token") or os.environ.get("ACCESS_TOKEN", "")


@app.middleware("http")
async def errors(request, call_next):
    try:
        return await call_next(request)
    except geo.ShapeError as ex:
        return JSONResponse({"detail": str(ex)}, status_code=400)
    except KeyError as ex:
        return JSONResponse({"detail": f"Nicht gefunden: {str(ex).strip(chr(39))}"}, status_code=404)
    except (ValueError, TypeError, OverflowError) as ex:
        log.warning("Ungültige Anfrage %s %s: %s", request.method, request.url.path, ex)
        return JSONResponse({"detail": f"Ungültige Eingabe: {ex}"}, status_code=400)
    except Exception as ex:  # noqa: BLE001
        log.exception("Fehler bei %s %s", request.method, request.url.path)
        return JSONResponse({"detail": f"Interner Fehler: {ex}"}, status_code=500)


def foreign_origin(headers) -> bool:
    """Schreibende Anfrage einer fremden Webseite (gleiche Regel wie im Orca Server)."""
    site = headers.get("sec-fetch-site")
    if site in ("same-origin", "none"):
        return False
    origin = headers.get("origin")
    if not origin:
        return site == "cross-site"
    try:
        u = urlsplit(origin)
        name = (u.hostname or "").lower()
    except ValueError:
        return True
    if not name:
        return True
    if u.netloc.lower() in (headers.get("host", "").lower(), headers.get("x-forwarded-host", "").lower()):
        return False
    try:
        return not ipaddress.ip_address(name).is_private
    except ValueError:
        return "." in name and not name.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".fritz.box"))


@app.middleware("http")
async def auth(request, call_next):
    """Wie Orca Server: optionaler Token; HA-Seitenleiste und der Orca Server auf demselben Gerät brauchen keinen."""
    tok = _token()
    host = request.client and request.client.host   # echte Gegenstelle – uvicorn läuft mit --no-proxy-headers
    if request.method not in ("GET", "HEAD", "OPTIONS") and host != INGRESS_IP and foreign_origin(request.headers):
        return JSONResponse({"detail": "Anfrage von einer fremden Webseite abgelehnt"}, status_code=403)
    # gleiches Gerät ohne Token nur direkt, nicht über einen Proxy, der auf dem Gerät läuft
    local = host == INGRESS_IP or host in LOCAL and "x-forwarded-for" not in request.headers
    if tok and not local:
        given = request.headers.get("x-orca-token") or request.cookies.get("orca_cad_token") or request.query_params.get("token")
        if not hmac.compare_digest(str(given or "").encode(), str(tok).encode()):
            return JSONResponse({"detail": "Zugangs-Token fehlt oder ist falsch"}, status_code=401)
        resp = await call_next(request)
        if request.query_params.get("token"):
            resp.set_cookie("orca_cad_token", tok, max_age=3600 * 24 * 365, httponly=True, samesite="lax")
        return resp
    return await call_next(request)


# ---------------------------------------------------------------- Verknüpfung mit Orca Server
_ingress = {"url": None, "t": 0.0}


async def ingress_url() -> str | None:
    """Eigene Ingress-Adresse (für den Sprung aus Orca über Nabu Casa), vom HA-Supervisor."""
    tok = os.environ.get("SUPERVISOR_TOKEN")
    if not tok:
        return None
    if _ingress["url"] is None or time.time() - _ingress["t"] > 600:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get("http://supervisor/addons/self/info", headers={"Authorization": f"Bearer {tok}"})
                _ingress["url"] = (r.json().get("data") or {}).get("ingress_url") or ""
        except Exception as ex:  # noqa: BLE001
            log.warning("Ingress-Adresse nicht ermittelt: %s", ex)
            _ingress["url"] = ""
        _ingress["t"] = time.time()
    return _ingress["url"] or None


def orca_candidates() -> list[str]:
    """Wo Orca Server laufen kann: Einstellung/Umgebung, sonst Beta (8766) und stabil (8765) auf demselben Gerät."""
    raw = (options() or {}).get("orca_url") or os.environ.get("ORCA_URLS", "")
    urls = [u.strip().rstrip("/") for u in re.split(r"[,\s]+", raw) if u.strip()]
    return urls or ["http://127.0.0.1:8766", "http://127.0.0.1:8765"]


def _orca_headers() -> dict:
    tok = (options() or {}).get("orca_token") or os.environ.get("ORCA_TOKEN", "")
    return {"x-orca-token": tok} if tok else {}


async def find_orca() -> list[dict]:
    async def probe(u):
        try:
            async with httpx.AsyncClient(timeout=2.5) as c:
                r = await c.get(u + "/api/cad/hello", headers=_orca_headers())
                if r.status_code == 200:
                    return {"url": u, **r.json()}
        except Exception:  # noqa: BLE001
            return None
        return None
    return [x for x in await asyncio.gather(*(probe(u) for u in orca_candidates())) if x]


@app.get("/api/info")
async def info():
    return {"name": "Orca CAD", "version": VERSION, "ingress_url": await ingress_url()}


@app.get("/api/orca")
async def orca_list():
    return await find_orca()


# ---------------------------------------------------------------- Formen, Vorschau, Vorlagen
def _shapes(body: dict) -> list:
    shapes = body.get("shapes")
    if not isinstance(shapes, list):
        raise geo.ShapeError("Keine Formen übergeben")
    if any(not isinstance(x, dict) for x in shapes):
        raise geo.ShapeError("Ungültige Formen")
    return shapes


@app.post("/api/shape")
async def shape_mesh(body: dict = Body(...)):
    """Eine Form (ohne Lage) als STL – für die Anzeige im Editor."""
    man = await asyncio.to_thread(geo.shape_manifold, body, MESHES)
    return Response(geo.manifold_stl(man), media_type="application/octet-stream")


def _build_arrays(shapes):
    parts = geo.build(shapes, MESHES)
    return geo.to_arrays(parts)


@app.post("/api/preview")
async def preview(body: dict = Body(...)):
    """Ergebnis (Körper minus Löcher) als STL; Farbe je Dreieck im Attribut-Feld."""
    v, f, c = await asyncio.to_thread(_build_arrays, _shapes(body))
    return Response(geo.stl_bytes(v, f, c), media_type="application/octet-stream",
                    headers={"x-triangles": str(len(f))})


@app.get("/api/templates")
def template_list():
    return templates.listing()


@app.post("/api/templates/{tid}")
def template_make(tid: str, body: dict = Body(default={})):
    return {"shapes": templates.generate(tid, body.get("params") or {})}


# ---------------------------------------------------------------- Entwürfe
def _did(did: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{6,32}", did or ""):
        raise HTTPException(400, "Ungültige Entwurfs-ID")
    return did


def _design_path(did: str) -> Path:
    return DESIGNS / f"{_did(did)}.json"


def _save_design(d: dict) -> dict:
    d["updated"] = time.time()
    p = _design_path(d["id"])
    tmp = p.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")   # erst fertig schreiben, dann tauschen: nie ein halber Entwurf
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        os.replace(tmp, p)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return d


@app.get("/api/designs")
def designs():
    out = []
    for p in sorted(DESIGNS.glob("*.json"), key=lambda p: -p.stat().st_mtime):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({"id": d["id"], "name": d.get("name", ""), "updated": d.get("updated", 0), "shapes": geo._count(d.get("shapes") or [])})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):   # ein kaputter Entwurf darf nicht alle verstecken
            continue
    return out


@app.post("/api/designs")
def design_new(body: dict = Body(default={})):
    d = {"id": uuid.uuid4().hex[:12], "name": str(body.get("name") or "Neues Teil")[:60], "shapes": body.get("shapes") or []}
    if not isinstance(d["shapes"], list) or any(not isinstance(x, dict) for x in d["shapes"]):
        raise geo.ShapeError("Ungültige Formen")
    return _save_design(d)


@app.get("/api/designs/{did}")
def design_get(did: str):
    p = _design_path(did)
    if not p.exists():
        raise HTTPException(404, "Entwurf nicht gefunden")
    return json.loads(p.read_text(encoding="utf-8"))


MAX_HIST = 60


@app.put("/api/designs/{did}")
def design_put(did: str, body: dict = Body(...)):
    """Speichert Formen plus Rückgängig-Verlauf und den zuletzt an Orca gesendeten Stand („base“).
    So bleibt „Rückgängig“ beim Wechsel zwischen Orca und CAD erhalten – bis zum nächsten Senden."""
    shapes = _shapes(body)
    geo._count(shapes)
    if len(json.dumps(shapes)) > 4_000_000:
        raise geo.ShapeError("Entwurf zu groß")
    d = {"id": _did(did), "name": str(body.get("name") or "Neues Teil")[:60], "shapes": shapes}
    hist = body.get("hist") if isinstance(body.get("hist"), dict) else {}
    undo = [x for x in (hist.get("undo") or []) if isinstance(x, list)][-MAX_HIST:]
    redo = [x for x in (hist.get("redo") or []) if isinstance(x, list)][-MAX_HIST:]
    while undo and len(json.dumps(undo)) + len(json.dumps(redo)) > 12_000_000:  # sehr große Entwürfe: älteste Schritte weg
        undo.pop(0)
    d["hist"] = {"undo": undo, "redo": redo}
    if isinstance(body.get("base"), list):
        d["base"] = body["base"]
    return _save_design(d)


@app.delete("/api/designs/{did}")
def design_delete(did: str):
    _design_path(did).unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- Modelle übernehmen
def _store_mesh(data: bytes) -> dict:
    if len(data) > MAX_UPLOAD:
        raise geo.ShapeError("Datei zu groß (max. 60 MB)")
    v, f = geo.load_stl(data)
    if len(f) == 0:
        raise geo.ShapeError("Die Datei enthält keine Dreiecke.")
    man = geo.mesh_manifold(v, f)
    x0, y0, z0, x1, y1, z1 = man.bounding_box()
    ref = uuid.uuid4().hex[:12]
    (MESHES / f"{ref}.stl").write_bytes(geo.manifold_stl(man))
    return {"ref": ref, "size": [x1 - x0, y1 - y0, z1 - z0]}


def _mesh_shape(m: dict) -> dict:
    sx, sy, sz = m["size"]
    return {"kind": "mesh", "hole": False, "color": 1, "pos": [0, 0, sz / 2], "rot": [0, 0, 0],
            "p": {"ref": m["ref"], "sx": sx, "sy": sy, "sz": sz}}


@app.post("/api/meshes")
async def mesh_upload(file: UploadFile = File(...)):
    """STL im Editor hinzufügen (z. B. um ein Loch hineinzumachen)."""
    if (file.size or 0) > MAX_UPLOAD:
        raise geo.ShapeError("Datei zu groß (max. 60 MB)")
    if not (file.filename or "").lower().endswith(".stl"):
        raise geo.ShapeError("Bitte eine STL-Datei wählen.")
    m = await asyncio.to_thread(_store_mesh, await file.read())
    return {**m, "shape": _mesh_shape(m)}


@app.post("/api/images")
async def image_upload(file: UploadFile = File(...)):
    """Bild/Logo hochladen → Farben erkennen. Daraus entstehen Formen „image“ (einfarbig oder je Farbe ein Teil)."""
    return await asyncio.to_thread(images.store, await file.read(), geo.image_dir(MESHES))


@app.post("/api/import")
async def import_model(file: UploadFile = File(...), name: str = Form("Modell")):
    """Vom Orca Server: Teil der Platte zum Bearbeiten übernehmen → neuer Entwurf."""
    m = await asyncio.to_thread(_store_mesh, await file.read())
    shapes = [_mesh_shape(m)]
    return _save_design({"id": uuid.uuid4().hex[:12], "name": name[:60] or "Modell", "shapes": shapes, "base": shapes})


# ---------------------------------------------------------------- An Orca senden / Export
@app.post("/api/send")
async def send(body: dict = Body(...)):
    """Entwurf verrechnen und an den Orca Server schicken (landet dort auf der Platte)."""
    shapes = _shapes(body)
    target = str(body.get("orca") or "").rstrip("/")
    allowed = orca_candidates()
    if not target:
        found = await find_orca()
        if not found:
            raise HTTPException(409, "Kein Orca Server gefunden. Läuft das Add-on „Orca Server“? (Einstellung „Orca-Adresse“ im CAD-Add-on prüfen)")
        target = found[0]["url"]
    elif target not in allowed:
        raise HTTPException(400, "Unbekannter Orca Server")
    v, f, c = await asyncio.to_thread(_build_arrays, shapes)
    name = str(body.get("name") or "CAD-Teil")[:60]
    files = {"file": ("teil.stl", geo.stl_bytes(v, f), "application/octet-stream"),
             "colors": ("farben.bin", c.tobytes(), "application/octet-stream")}
    data = {"name": name, "design": str(body.get("design") or ""), "replace": str(body.get("replace") or ""),
            "cad_version": VERSION}
    try:
        async with httpx.AsyncClient(timeout=60) as cl:
            r = await cl.post(target + "/api/cad/inbox", files=files, data=data, headers=_orca_headers())
    except httpx.HTTPError as ex:
        raise HTTPException(502, f"Orca Server nicht erreichbar ({target}): {ex}") from ex
    if r.status_code != 200:
        try:
            msg = r.json().get("detail")
        except ValueError:
            msg = r.text[:200]
        raise HTTPException(502, f"Orca Server lehnt ab: {msg}")
    return {"ok": True, "orca": target, "triangles": int(len(f)), "colors": sorted({int(x) for x in c})}


EXPORTS = DATA / "exports"
EXPORTS.mkdir(parents=True, exist_ok=True)


@app.post("/api/export")
async def export(body: dict = Body(...)):
    v, f, _c = await asyncio.to_thread(_build_arrays, _shapes(body))
    for old in sorted(EXPORTS.iterdir(), key=lambda p: p.stat().st_mtime)[:-9]:
        old.unlink(missing_ok=True)
    safe = re.sub(r"[^\w\- ]", "_", str(body.get("name") or "Teil")).strip()[:60] or "Teil"
    fn = f"{safe}-{uuid.uuid4().hex[:6]}.stl"
    (EXPORTS / fn).write_bytes(geo.stl_bytes(v, f))
    return {"url": f"api/exports/{fn}", "file": fn}


@app.get("/api/exports/{fn}")
def export_get(fn: str):
    p = EXPORTS / re.sub(r"[^\w\-. ]", "", fn)
    if not p.is_file():
        raise HTTPException(404, "Export nicht mehr vorhanden")
    return FileResponse(p, media_type="model/stl", filename=p.name)


app.mount("/", StaticFiles(directory=APP_DIR / "static", html=True), name="static")
