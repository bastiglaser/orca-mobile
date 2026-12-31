"""Orca Mobile Server – FastAPI-Backend für die Android-App und die Weboberfläche."""
from __future__ import annotations

import asyncio
import base64
import functools
import hashlib
import hmac
import inspect
import ipaddress
import json
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import numpy as np

from .housekeeping import ModelStore, cleanup, storage_info
import logging

from . import calib, camstream, gcode, meshes, orca_cloud, profile_io, safefile, sdcp, settings_text
from .printers import CLASSES as PRINTER_CLASSES, TYPES as PRINTER_TYPES, PrinterHub, slug
from .printers import BUSY_CODES, DRY_BED, DRY_HOURS, PREHEAT, SOAK_MINUTES, Z_MIN, check_control, check_move, check_temps, parse_coord
from .energy import HA, Energy, humidity_entities, humidity_history, humidity_overview
from .printqueue import PROBLEMS, PrintQueue
from .spools import Spools
from .profiles import TYPES, ProfileStore
from .shape import no_nan
from .slicer import Slicer, safe_filename

APP_DIR = Path(__file__).parent
log = logging.getLogger("orca")
DATA = Path(os.environ.get("DATA_DIR", "/data"))
PROFILES = Path(os.environ.get("ORCA_PROFILES", "/opt/orca/resources/profiles"))
OPTIONS_FILE = DATA / "options.json"  # vom HA-Supervisor
STATE_FILE = DATA / "state.json"
MODELS = DATA / "models"
MODELS.mkdir(parents=True, exist_ok=True)

STATE_LOCK = threading.RLock()  # Lesen–Ändern–Speichern des Zustands nie gleichzeitig (sonst geht eine Änderung verloren)


def state_locked(fn):
    if inspect.iscoroutinefunction(fn):   # nur für Funktionen ohne await innerhalb der Sperre
        @functools.wraps(fn)
        async def run(*a, **kw):
            with STATE_LOCK:
                return await fn(*a, **kw)
    else:
        @functools.wraps(fn)
        def run(*a, **kw):
            with STATE_LOCK:
                return fn(*a, **kw)
    return run


def _initial_vendors() -> list[str]:
    v = safefile.read_json(STATE_FILE).get("vendors")
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) and v else ["Elegoo"]


_opts: dict = {"key": None, "v": None}


def options() -> dict | None:
    """Add-on-Einstellungen vom HA-Supervisor. {} = keine Datei; None = Datei da, aber (noch nie) lesbar.
    Ist sie gerade beschädigt, gilt der zuletzt gelesene Stand weiter."""
    try:
        st = OPTIONS_FILE.stat()
    except OSError:
        return {}
    key = (st.st_mtime_ns, st.st_size)
    if key != _opts["key"]:
        try:
            d = json.loads(OPTIONS_FILE.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise ValueError("kein Objekt")
            _opts["v"] = d
        except (OSError, ValueError) as ex:
            log.error("options.json nicht lesbar: %s", ex)
        _opts["key"] = key
    return _opts["v"]


store = ProfileStore(PROFILES, DATA / "profiles", _initial_vendors())
slicer = Slicer(store, DATA / "jobs")
printer = PrinterHub()  # aktive Drucker-Anbindung (Elegoo, Moonraker, OctoPrint, PrusaLink, keine)
models = ModelStore(MODELS)  # nur die zuletzt benutzten Modelle im RAM
upload_progress: dict[str, dict] = {}
queue = PrintQueue(DATA, printer, slicer, OPTIONS_FILE)
queue.spools = spools = Spools(DATA)
energy = Energy(DATA, printer, queue, lambda: load_state().get("energy") or {},
                heating=lambda pid: pid in _preheat)

DEFAULT_STATE = {"machine": "Elegoo Centauri Carbon 0.4 nozzle", "process": "", "filament": "",
                 "bed_type": "Textured PEI Plate", "printer_ip": "", "plate": [],
                 "leveling": True, "timelapse": False,
                 "quick": {"mode": "profile", "supports": "profile", "brim": "profile", "ironing": False},
                 "hide_seam": True,   # Naht verstecken (static/quick.js, SEAM)
                 "slots": [], "flush_factor": 1.0, "plates": 1, "plate_active": 0,
                 "vendors": ["Elegoo"], "connection": None, "setup_done": False,
                 "printers": [], "active_printer": None, "printer_sel": {}, "plate_names": {}, "keepout": {},
                 "cooldown": 0,  # Bett nach dem Druck langsam abkühlen (Minuten), nur bei ABS/ASA/PC/PA
                 "first_layer": True,  # nach der ersten Schicht Meldung mit Kamerabild
                 "done_photo": True,  # Fertig-Meldung aufs Handy mit Kamerabild
                 "notify_service": "",  # Handy für Meldungen (notify.mobile_app_…); leer = Add-on-Option
                 "check_auto": False,  # Vorschläge des Vorab-Checks vor dem Slicen selbst übernehmen
                 "check_off": [],  # im Vorab-Check ausgeblendete Hinweise
                 "quick_custom": {},  # eigene Werte der Schnellvorlagen: {Druckerprofil: {Vorlage: {Schlüssel: Wert}}}
                 "humidity": {},  # Feuchtesensoren der Filamentboxen: {"boxes": [{name, humidity, temp}], "warn": %, "bad": %}
                 "energy": {}}  # Energie & Steckdose: {"price": €/kWh, "printers": {Drucker-ID: {switch, power, energy, auto_off, …}}}

SEL_KEYS = ("machine", "process", "filament", "bed_type", "slots", "quick", "flush_factor")


def _dicts(v) -> bool:
    return all(isinstance(x, dict) for x in (v.values() if isinstance(v, dict) else v))


# Aufbau der verschachtelten Einstellungen. Unsinn an diesen Stellen würde den Start des Add-ons verhindern.
STATE_SHAPE = {
    "vendors": lambda v: all(isinstance(x, str) for x in v),
    "connection": lambda v: v is None or isinstance(v, dict) and all(isinstance(x, (str, int, float, type(None))) for x in v.values()),
    "active_printer": lambda v: v is None or isinstance(v, str),
    "notify_service": lambda v: re.fullmatch(r"(notify\.[a-z0-9_]+)?", v or "") is not None,  # landet in der HA-Adresse
    "printers": lambda v: _dicts(v) and all(isinstance(p.get(k), (str, type(None)))
                                            for p in v for k in ("id", "name", "type", "host", "vendor", "machine")),
    "plate": lambda v: _dicts(v) and all(isinstance(o.get("id"), (str, type(None))) for o in v),
    "printer_sel": _dicts,
    "slots": lambda v: _dicts(v) and all(isinstance(x.get("name"), (str, type(None))) and isinstance(x.get("set") or {}, dict) for x in v),
    "humidity": lambda v: isinstance(v.get("boxes") or [], list) and _dicts(v.get("boxes") or []),
    "energy": lambda v: isinstance(v.get("printers") or {}, dict) and _dicts(v.get("printers") or {}),
}


def state_ok(k: str, v) -> bool:
    """Hat dieser Teil des Zustands den richtigen Aufbau? (falsch → beim Speichern ablehnen, beim Laden Standardwert)"""
    d = DEFAULT_STATE.get(k)
    if isinstance(d, str) and v is None:
        return k != "machine"
    if isinstance(d, (list, dict, bool, str)) and not isinstance(v, type(d)):
        return False
    return k not in STATE_SHAPE or STATE_SHAPE[k](v)


def load_state() -> dict:
    st = dict(DEFAULT_STATE)
    saved = safefile.read_json(STATE_FILE)
    if saved:
        for k in [k for k, v in saved.items() if v is not None and not state_ok(k, v)]:
            log.error("Einstellung „%s“ ist beschädigt – es gilt der Standardwert", k)
            saved.pop(k)
        st.update({k: v for k, v in saved.items() if v is not None or DEFAULT_STATE.get(k) is None})
        if "setup_done" not in saved:  # bestehende Installationen (vor dem Assistenten): schon eingerichtet
            st["setup_done"] = True
    if not st.get("printer_ip"):
        st["printer_ip"] = (options() or {}).get("printer_ip") or ""
    return st


def connection_of(st: dict) -> dict:
    """Drucker-Anbindung aus dem Zustand; ältere Installationen haben nur printer_ip (Elegoo)."""
    c = st.get("connection")
    if isinstance(c, dict) and c.get("type"):
        return c
    return {"type": "sdcp", "host": st.get("printer_ip") or ""}


def ha_printers() -> list[dict]:
    """Drucker aus der Add-on-Konfiguration (Einstellungen → Apps → Orca Server → Konfiguration)."""
    opts = options() or {}
    out = []
    for p in opts.get("printers") or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        out.append({"id": slug(p["name"]), "name": p["name"], "type": p.get("type") or "sdcp", "host": p.get("host") or "",
                    "api_key": p.get("api_key") or "", "user": p.get("user") or "", "password": p.get("password") or "",
                    "vendor": p.get("vendor") or "", "machine": p.get("profile") or "",
                    "sign_dir": p.get("sign_dir") or "", "source": "ha"})
    return out


def printers_of(st: dict) -> list[dict]:
    """Alle Drucker: aus der HA-Konfiguration + in der App angelegte. Ältere Installationen: ein Elegoo aus printer_ip."""
    res = {p["id"]: p for p in ha_printers()}
    for p in st.get("printers") or []:
        if isinstance(p, dict) and p.get("name"):
            pid = p.get("id") or slug(p["name"])
            res.setdefault(pid, {**p, "id": pid, "source": "app"})
    if not res and (st.get("setup_done") or st.get("printer_ip")):
        c = connection_of(st)
        res["centauri-carbon"] = {"id": "centauri-carbon", "name": "Centauri Carbon", **c, "vendor": "Elegoo",
                                  "machine": st.get("machine") or "", "source": "app"}
    return list(res.values())


def apply_printers(st: dict):
    plist = printers_of(st)
    printer.configure(plist, st.get("active_printer"))
    printer.names = {p["id"]: p["name"] for p in plist}
    vendors = [p["vendor"] for p in plist if p.get("vendor")] + list(st.get("vendors") or [])
    if vendors and set(vendors) != set(store.vendors):
        store.set_vendors(vendors)


def public_state(st: dict) -> dict:
    """Zustand für die App: Passwörter/Schlüssel nicht mitschicken, Druckerliste ergänzt."""
    plist = [{k: v for k, v in p.items() if k not in ("api_key", "password")} | {"has_secret": bool(p.get("api_key") or p.get("password"))}
             for p in printers_of(st)]
    out = dict(st)
    out["printer_list"] = plist
    out["active_printer"] = printer.active
    if isinstance(st.get("connection"), dict):   # alte Installationen
        out["connection"] = {k: v for k, v in st["connection"].items() if k not in ("api_key", "password")}
    out["printers"] = [{k: v for k, v in p.items() if k not in ("api_key", "password")} for p in st.get("printers") or []]
    return out


def save_state(st: dict):
    safefile.write_json(STATE_FILE, st, 0o600, indent=1)


def keep_days() -> float:
    try:
        return float((options() or {}).get("keep_days", 14))
    except (ValueError, TypeError):
        return 14.0


def backup_files():
    """Sicherung der wichtigsten Dateien (Einstellungen, Warteschlange, Verlauf, Spulen) – falls eine beschädigt wird."""
    for f in (STATE_FILE, queue.file, queue.hist_file, spools.file):
        safefile.backup(f)


async def housekeeping_loop():
    """Beim Start und dann alle 6 Stunden: alte Aufträge und unbenutzte Modelle löschen."""
    await asyncio.sleep(60)
    while True:
        try:
            backup_files()
            r = cleanup(slicer, queue, models, _state_for_cleanup(), keep_days())
            if r["jobs"] or r["models"]:
                print(f"Aufgeräumt: {r['jobs']} Aufträge, {r['models']} Modelle (älter als {keep_days():g} Tage)", flush=True)
        except Exception as ex:  # noqa: BLE001
            print("Aufräumen fehlgeschlagen:", ex, flush=True)
        await asyncio.sleep(6 * 3600)


#: Standardordner für die optionale Bambu-Signatur (Schlüssel ohne Entwicklermodus). Muss unter /share liegen.
SIGN_DEFAULT_DIR = "/share/orca_mobile/bambu"


def ensure_sign_dir():
    """Legt den Standard-Signatur-Ordner mit einer Lies-mich an, damit Nutzer nur noch die .pem-Dateien hineinkopieren."""
    try:
        d = Path(SIGN_DEFAULT_DIR)
        if not Path("/share").is_dir():
            return
        d.mkdir(parents=True, exist_ok=True)
        readme = d / "LIES-MICH.txt"
        if not readme.exists():
            readme.write_text(
                "Bambu ohne Entwicklermodus (optional)\n"
                "=====================================\n\n"
                "Lege HIER diese zwei Dateien ab:\n"
                "  - slicer_key.pem\n"
                "  - slicer_cert.pem\n\n"
                "Optional:\n"
                "  - device.pem    (öffentliches Zertifikat des Druckers; sonst holt Orca es automatisch)\n"
                "  - cert_id.txt   (nur falls nötig)\n\n"
                "Danach beim Bambu-Drucker in der App unter „Drucken ohne Entwicklermodus (optional)\"\n"
                f"diesen Ordner eintragen: {SIGN_DEFAULT_DIR}\n"
                "In den Drucker-Details zeigt die App dann, ob die Zertifikate gefunden wurden.\n\n"
                "Die Schlüssel kommen aus deinem eigenen Bambu-Konto und werden NICHT mitgeliefert.\n"
                "Anleitung: Handbuch → Bambu Lab → Drucken ohne Entwicklermodus.\n",
                encoding="utf-8")
    except Exception:  # noqa: BLE001 - nur Komfort, Fehler hier darf den Start nicht stören
        pass


@asynccontextmanager
async def lifespan(_app):
    ensure_sign_dir()
    try:
        apply_printers(load_state())
    except Exception:  # noqa: BLE001 – lieber ohne Drucker starten als gar nicht
        log.exception("Drucker konnten nicht eingerichtet werden – bitte unter „Verbindung“ neu anlegen")
    backup_files()
    task = asyncio.create_task(queue.run())
    hk = asyncio.create_task(housekeeping_loop())
    en = asyncio.create_task(energy.run())
    _restore_preheat()
    yield
    task.cancel()
    hk.cancel()
    en.cancel()



class _NoFrames(logging.Filter):
    """Kamerabilder (viele je Sekunde) nicht einzeln ins Add-on-Protokoll schreiben, Zugangs-Token nie."""
    def filter(self, rec):
        if isinstance(rec.args, tuple) and len(rec.args) > 2 and "token=" in str(rec.args[2]):
            rec.args = (*rec.args[:2], re.sub(r"(token=)[^&\s]*", r"\1***", str(rec.args[2])), *rec.args[3:])
        return "/api/printer/camera/frame" not in rec.getMessage()


logging.getLogger("uvicorn.access").addFilter(_NoFrames())


class SafeJSON(JSONResponse):
    """Meldet ein Drucker eine ungültige Zahl (z. B. Fühler defekt → NaN), kommt der Rest trotzdem in der App an."""
    def render(self, content) -> bytes:
        try:
            return super().render(content)
        except ValueError:
            return super().render(no_nan(content))


app = FastAPI(title="Orca Mobile Server", lifespan=lifespan, default_response_class=SafeJSON)
# Stufe 4 statt 9: 3D-Daten werden praktisch gleich klein, aber um ein Vielfaches schneller gepackt
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=4)

META = json.loads((APP_DIR / "data/settings_meta.json").read_text(encoding="utf-8"))
INGRESS_IP = "172.30.32.2"  # HA-Supervisor (Seitenleiste) – immer erlaubt


_LOCKED = uuid.uuid4().hex


def _token() -> str:
    o = options()
    if o is None:   # Einstellungen nicht lesbar: lieber zu als offen (Seitenleiste geht weiter)
        return _LOCKED
    return str(o.get("access_token") or "") if OPTIONS_FILE.exists() else os.environ.get("ACCESS_TOKEN", "")


def disk_reason(ex: OSError) -> str:
    return "Der Speicher ist voll. Bitte unter Aufträge → Speicher aufräumen" if ex.errno in (28, 122) else str(ex)


def _error_response(ex: Exception) -> JSONResponse:
    """Unerwartete Fehler als saubere Antwort – sonst schließt uvicorn die Verbindung und die
    nächste Anfrage der App scheitert mit „Failed to fetch“."""
    if isinstance(ex, KeyError):
        return JSONResponse({"detail": f"Nicht gefunden: {str(ex).strip(chr(39))}"}, status_code=404)
    if isinstance(ex, (ValueError, TypeError, OverflowError)):
        return JSONResponse({"detail": f"Ungültige Eingabe: {ex}"}, status_code=400)
    if isinstance(ex, OSError) and ex.errno == 36:
        return JSONResponse({"detail": "Der Name ist zu lang"}, status_code=400)
    if isinstance(ex, OSError) and ex.errno in (28, 122):
        return JSONResponse({"detail": disk_reason(ex)}, status_code=500)
    return JSONResponse({"detail": f"Interner Fehler: {ex}"}, status_code=500)


@app.middleware("http")
async def errors(request, call_next):
    try:
        return await call_next(request)
    except RuntimeError as ex:
        # App/Browser hat die Anfrage abgebrochen, bevor eine Antwort fertig war (z. B. Kamera neu geöffnet):
        # kein Fehler des Servers, darum ohne langen Fehlertext im Log
        if str(ex) == "No response returned." and await request.is_disconnected():
            log.debug("Anfrage abgebrochen: %s %s", request.method, request.url.path)
            return Response(status_code=204)
        log.exception("Fehler bei %s %s", request.method, request.url.path)
        return _error_response(ex)
    except Exception as ex:  # noqa: BLE001
        if isinstance(ex, (KeyError, ValueError, TypeError, OverflowError)):
            log.warning("Ungültige Anfrage %s %s: %s", request.method, request.url.path, ex)
        else:
            log.exception("Fehler bei %s %s", request.method, request.url.path)
        return _error_response(ex)


LOOPBACK = {"127.0.0.1", "::1"}
MAX_BODY = 600 * 1024 * 1024  # größere Uploads gar nicht erst annehmen (RAM/Platte)


def foreign_origin(headers) -> bool:
    """Kommt die Anfrage von einer fremden Webseite? Der Browser schickt bei schreibenden Anfragen mit, welche Seite sie auslöst.
    Programme und Apps ohne diese Angabe sind nicht betroffen, ebenso Adressen im Heimnetz (z. B. Reverse-Proxy)."""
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
    if not name:   # „null“: abgeschottete Seite
        return True
    if u.netloc.lower() in (headers.get("host", "").lower(), headers.get("x-forwarded-host", "").lower()):
        return False
    try:
        return not ipaddress.ip_address(name).is_private
    except ValueError:
        return "." in name and not name.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".fritz.box"))


@app.middleware("http")
async def auth(request, call_next):
    tok = _token()
    host = request.client and request.client.host   # echte Gegenstelle – uvicorn läuft mit --no-proxy-headers
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if host != INGRESS_IP and foreign_origin(request.headers):
            log.warning("Anfrage von fremder Webseite abgelehnt: %s %s", request.method, request.url.path)
            return JSONResponse({"detail": "Anfrage von einer fremden Webseite abgelehnt"}, status_code=403)
        if (request.headers.get("content-length") or "0").isdigit() and int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"detail": "Datei ist zu groß (über 600 MB)"}, status_code=413)
    # Orca CAD auf demselben Gerät darf fertige Teile ohne Token abliefern (nur /api/cad/…, nicht über einen Proxy)
    local_cad = host in LOOPBACK and request.url.path.startswith("/api/cad/") and "x-forwarded-for" not in request.headers
    if tok and host != INGRESS_IP and not local_cad:
        given = (request.headers.get("x-orca-token") or request.cookies.get("orca_token")
                 or request.query_params.get("token"))
        if not hmac.compare_digest(str(given or "").encode(), tok.encode()):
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
    return public_state(load_state())


@app.put("/api/state")
@state_locked
async def put_state(patch: dict = Body(...)):
    st = load_state()
    old_active = printer.active
    patch = {k: v for k, v in patch.items() if k in DEFAULT_STATE}
    for k, v in patch.items():  # falscher Aufbau (z. B. Text statt Liste) -> abweisen statt Zustand zu zerstören
        if not state_ok(k, v):
            raise HTTPException(400, f"Ungültiger Wert für „{k}“")
    json.dumps(patch, allow_nan=False)   # NaN/unendlich ablehnen: der Browser könnte den Zustand nicht mehr lesen
    if "printers" in patch:
        # Passwörter/Schlüssel, die die App nicht kennt (leer gelassen), aus dem gespeicherten Eintrag übernehmen
        old = {p.get("id"): p for p in st.get("printers") or []}
        for p in patch["printers"]:
            p["id"] = p.get("id") or slug(p.get("name"))
            for k in ("api_key", "password"):
                if not p.get(k) and old.get(p["id"], {}).get(k):
                    p[k] = old[p["id"]][k]
    new_active = patch.pop("active_printer", None)
    st.update(patch)
    if "printer_ip" in patch and connection_of(st).get("type") == "sdcp":
        st["connection"] = {**connection_of(st), "host": st["printer_ip"]}
        for p in st.get("printers") or []:
            if p.get("id") == (old_active or "") and p.get("type") == "sdcp":
                p["host"] = st["printer_ip"]
    if new_active and new_active != old_active:
        # Auswahl (Drucker-/Prozess-/Filamentprofil, Slots …) je Drucker merken und beim Wechsel tauschen
        sel = st.setdefault("printer_sel", {})
        if old_active:
            sel[old_active] = {k: st.get(k) for k in SEL_KEYS}
        nxt = next((p for p in printers_of(st) if p["id"] == new_active), None)
        if nxt:
            if sel.get(new_active):
                st.update(sel[new_active])
            elif nxt.get("machine"):
                st.update({"machine": nxt["machine"], "process": "", "filament": "", "slots": []})
        st["active_printer"] = new_active
    save_state(st)
    if {"printers", "printer_ip", "connection", "vendors"} & set(patch) or new_active:
        apply_printers(st)
    return public_state(st)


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


# ---------------------------------------------------------------- Eigene Profile verwalten (Issue 165)
def _set_up_machines(st: dict) -> list[str]:
    """Druckerprofile aller eingerichteten Drucker, das gerade gewählte zuerst."""
    pr = printers_of(st)
    ids = {p["id"] for p in pr}
    sel = [v.get("machine") for k, v in (st.get("printer_sel") or {}).items() if k in ids and isinstance(v, dict)]
    known = {p["name"] for p in store.list("machine")}
    return [m for m in dict.fromkeys([st.get("machine"), *sel, *(p.get("machine") for p in pr)]) if m in known]


def _used_profiles(st: dict) -> set[tuple[str, str]]:
    """Profile, die gerade oder bei einem anderen Drucker eingestellt sind."""
    res = {("machine", m) for m in _set_up_machines(st)}
    for s in [st, *(v for v in (st.get("printer_sel") or {}).values() if isinstance(v, dict))]:
        res |= {(t, s[t]) for t in TYPES if s.get(t)}
        res |= {("filament", x["name"]) for x in s.get("slots") or [] if isinstance(x, dict) and x.get("name")}
    return res


def _with_hidden(res: dict) -> dict:
    """Import-Ergebnis ergänzen: Welche übernommenen Profile sieht man bei keinem eingerichteten Drucker?"""
    machines = _set_up_machines(load_state())
    # mit übernommene Drucker zählen mit: ihre Profile erscheinen, sobald man den Drucker wählt
    new = [x["name"] for x in res["imported"] if x["type"] == "machine"]
    imp = {(x["type"], x["name"]) for x in res["imported"]}
    hidden = [{"type": p["type"], "name": p["name"]} for p in store.own([*machines, *new]) if p["hidden"] and (p["type"], p["name"]) in imp]
    return {**res, "hidden": hidden, "machines": machines}


def _own_items(body: dict) -> list[tuple[str, str]]:
    items = body.get("items")
    if not isinstance(items, list) or not items or not all(
            isinstance(x, dict) and x.get("type") in TYPES and isinstance(x.get("name"), str) and x["name"] for x in items):
        raise HTTPException(400, "Keine Profile ausgewählt")
    return [(x["type"], x["name"]) for x in items]


@app.get("/api/profiles/own")
def profiles_own():
    machines = _set_up_machines(load_state())
    return {"profiles": store.own(machines), "machines": machines}


@app.post("/api/profiles/own/delete")
def profiles_own_delete(body: dict = Body(...)):
    return store.delete_own(_own_items(body), _used_profiles(load_state()))


@app.post("/api/profiles/own/assign")
def profiles_own_assign(body: dict = Body(...)):
    items, machine = _own_items(body), body.get("machine")
    if machine not in {p["name"] for p in store.list("machine")}:
        raise HTTPException(400, "Unbekannter Drucker")
    try:
        for t, name in items:
            store.assign(t, name, machine)
    except KeyError as ex:
        raise HTTPException(400, str(ex.args[0])) from ex
    return {"ok": True, "count": len(items)}


# ---------------------------------------------------------------- Modelle
# ---------------------------------------------------------------- Orca Cloud (Beta, inoffiziell)
_cloud = None


def cloud():
    global _cloud
    if _cloud is None:
        _cloud = orca_cloud.OrcaCloud(DATA, {k: v.get("type") for k, v in META.get("options", {}).items()})
    return _cloud


def _cloud_call(fn):
    async def run(*a, **kw):
        try:
            return await fn(*a, **kw)
        except orca_cloud.CloudError as ex:
            raise HTTPException(400, str(ex)) from ex
        except httpx.HTTPError as ex:
            raise HTTPException(502, f"Orca Cloud nicht erreichbar ({type(ex).__name__}). Hat Home Assistant Internet?") from ex
    return run


@app.get("/api/cloud/status")
def cloud_status():
    return cloud().status()


@app.post("/api/cloud/login")
async def cloud_login(body: dict = Body(...)):
    if not body.get("email") or not body.get("password"):
        raise HTTPException(400, "Bitte E-Mail und Passwort eingeben")
    await _cloud_call(cloud().login_password)(body["email"], body["password"])
    return cloud().status()


@app.post("/api/cloud/oauth/start")
def cloud_oauth_start(body: dict = Body(...)):
    try:
        return {"url": cloud().oauth_start(str(body.get("provider", "")))}
    except orca_cloud.CloudError as ex:
        raise HTTPException(400, str(ex)) from ex


@app.post("/api/cloud/oauth/finish")
async def cloud_oauth_finish(body: dict = Body(...)):
    await _cloud_call(cloud().oauth_finish)(str(body.get("url", "")))
    return cloud().status()


@app.post("/api/cloud/logout")
def cloud_logout():
    cloud().logout()
    return cloud().status()


@app.post("/api/cloud/pull")
async def cloud_pull():
    """Cloud → Handy: eigene Profile aus Orca Cloud übernehmen (gleichnamige Profile hier werden aktualisiert)."""
    items = await _cloud_call(cloud().pull)()
    st = load_state()
    res = profile_io.import_profiles(store, items, list(st.get("vendors") or []), overwrite=True)
    if res["vendors_added"]:
        with STATE_LOCK:
            st = load_state()
            st["vendors"] = list(dict.fromkeys([*(st.get("vendors") or []), *res["vendors_added"]]))
            save_state(st)
    for x in res["imported"]:
        p = store._user_path(x["type"], x["name"])
        if p.exists():
            cloud().mark_synced(x["type"], x["name"], p.stat().st_mtime)
    return {**_with_hidden(res), "cloud_count": len(items)}


@app.post("/api/cloud/push")
async def cloud_push():
    """Handy → Cloud: neue oder hier geänderte eigene Profile hochladen. Löscht nie etwas in der Cloud."""
    todo = []
    for t in ("machine", "process", "filament"):
        for f in sorted((store.user_dir / t).glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            name = d.get("name") or f.stem
            if cloud().needs_push(t, name, f.stat().st_mtime):
                todo.append((t, {**d, "name": name}, f))
    if not todo:
        return {"pushed": [], "conflicts": [], "failed": [], "note": "Nichts Neues zum Hochladen"}
    res = await _cloud_call(cloud().push)([(t, d) for t, d, _ in todo])
    for t, d, f in todo:
        if d["name"] in res["pushed"]:
            cloud().mark_synced(t, d["name"], f.stat().st_mtime)
    return res


@app.post("/api/profiles/import")
async def profiles_import(file: UploadFile = File(...)):
    """Eigene OrcaSlicer-Profile vom PC übernehmen (Preset-Bundle, ZIP, JSON oder Orca-Projekt)."""
    data = await file.read()
    if not data:
        raise HTTPException(400, "Die Datei ist leer")
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(400, "Datei zu groß für ein Profilpaket (max. 50 MB)")
    try:
        items = profile_io.collect(data, file.filename or "profil.json")
    except (ValueError, KeyError, UnicodeDecodeError) as ex:
        raise HTTPException(400, str(ex)) from ex
    st = load_state()
    res = profile_io.import_profiles(store, items, list(st.get("vendors") or []))
    if res["vendors_added"]:
        with STATE_LOCK:
            st = load_state()
            st["vendors"] = list(dict.fromkeys([*(st.get("vendors") or []), *res["vendors_added"]]))
            save_state(st)
    return _with_hidden(res)


@app.get("/api/profiles/export")
def profiles_export():
    data, n = profile_io.export_zip(store)
    if not n:
        raise HTTPException(400, "Noch keine eigenen Profile vorhanden – erst ein Profil speichern oder importieren.")
    fn = f"Orca-Mobile-Profile-{uuid.uuid4().hex[:6]}.zip"
    (EXPORTS / fn).write_bytes(data)
    return {"url": f"api/exports/{fn}", "count": n}


@app.post("/api/models")
async def upload_model(file: UploadFile = File(...)):
    if (file.size or 0) > NAS_MAX:
        raise HTTPException(400, "Datei ist zu groß (über 500 MB)")
    data = await file.read()
    return await _read_models(data, file.filename or "modell.stl")


async def _read_models(data: bytes, name: str) -> list[dict]:
    try:
        loaded = await asyncio.to_thread(meshes.load_any, data, name)
        return [store_model(m) for m in loaded]
    except MemoryError as ex:
        raise HTTPException(400, "Das Modell ist zu groß für den Arbeitsspeicher") from ex
    except OSError as ex:
        raise HTTPException(500, f"Speichern fehlgeschlagen: {disk_reason(ex)}") from ex
    except Exception as ex:  # noqa: BLE001
        # Eigene ValueError-Texte sind verständlich, alles andere (kaputtes ZIP/XML, fehlende Zahlen) heißt: Datei beschädigt
        why = str(ex) if type(ex) is ValueError and not re.search(r"could not|invalid literal|cannot|array", str(ex)) else \
            "Sie ist beschädigt oder unvollständig. Bitte neu exportieren oder erneut herunterladen."
        raise HTTPException(400, f"Datei konnte nicht gelesen werden: {why}") from ex


def store_model(m: meshes.Mesh) -> dict:
    m.center_on_origin()
    mid = uuid.uuid4().hex[:10]
    try:
        _store_files(m, mid)
        return models_meta(m, mid)
    except OSError:   # Platte voll: keine halben Dateien liegen lassen, die sie weiter füllen
        for ext in ("stl", "paint", "supports", "seam"):
            (MODELS / f"{mid}.{ext}").unlink(missing_ok=True)
        raise


def _store_files(m: meshes.Mesh, mid: str):
    (MODELS / f"{mid}.stl").write_bytes(m.to_stl())
    if m.painted:
        safefile.write_json(MODELS / f"{mid}.paint", m.paint)
    for layer in ("supports", "seam"):
        if m.layer_painted(layer):
            safefile.write_json(MODELS / f"{mid}.{layer}", m.layer(layer))


def models_meta(m: meshes.Mesh, mid: str) -> dict:
    mn, mx = m.bbox
    meta_d = {"id": mid, "name": m.name, "size": (mx - mn).round(3).tolist(), "triangles": int(len(m.faces)),
              "extruder": m.extruder, "painted": m.painted,
              "painted_supports": m.layer_painted("supports"), "painted_seam": m.layer_painted("seam"),
              "colors_used": sorted({int(x) for x in m.face_extruders()} - {0}) if m.painted else []}
    safefile.write_json(MODELS / f"{mid}.json", meta_d)
    models[mid] = m
    return meta_d


# --- Dateien vom NAS / Netzwerkspeicher -------------------------------------------------
# HA bindet SMB/NFS-Freigaben selbst ein (Einstellungen → System → Speicher). Sie erscheinen unter
# /share/<Name> bzw. /media/<Name>; das Add-on darf dort lesen und schreiben (config.yaml: map share/media).
# Es legt nur neue Dateien/Ordner an und überschreibt nur nach Rückfrage, gelöscht wird nichts.
NAS_ROOTS = [Path(p) for p in os.environ.get("NAS_ROOTS", "/share:/media").split(":") if p]
NAS_EXT = {".stl", ".3mf", ".obj", ".step", ".stp"}
NAS_SHOW = NAS_EXT | {".gcode"}  # G-Code: laden = fertigen Druckauftrag übernehmen
NAS_LOAD = NAS_SHOW
NAS_MAX = 500 * 1024 * 1024  # größere Dateien nicht laden (RAM)


def _nas_path(rel: str) -> tuple[Path, Path]:
    """'share/Drucker/teil.stl' → (Wurzel, echter Pfad). Nichts außerhalb von /share und /media."""
    parts = [x for x in (rel or "").replace("\\", "/").split("/") if x and x != "."]
    if not parts:
        raise HTTPException(400, "Kein Pfad")
    root = next((r for r in NAS_ROOTS if r.name == parts[0]), None)
    if root is None:
        raise HTTPException(404, "Unbekannter Speicherort")
    real = root.joinpath(*parts[1:]).resolve()
    if real != root.resolve() and root.resolve() not in real.parents:
        raise HTTPException(400, "Pfad außerhalb des Speichers")
    return root, real


@app.get("/api/nas")
def nas_list(path: str = "", all: bool = False):
    if not path:  # Übersicht: vorhandene Wurzeln
        roots = [{"name": r.name, "path": r.name, "dir": True} for r in NAS_ROOTS if r.is_dir()]
        return {"path": "", "entries": roots}
    _, real = _nas_path(path)
    if not real.is_dir():
        raise HTTPException(404, "Ordner nicht gefunden (Netzwerkspeicher getrennt?)")
    dirs, files = [], []
    try:
        items = list(os.scandir(real))
    except OSError as ex:
        raise HTTPException(500, f"Ordner nicht lesbar: {ex}") from ex
    for e in items:
        if e.name.startswith("."):
            continue
        try:
            if e.is_dir():
                dirs.append({"name": e.name, "dir": True})
            elif e.is_file() and Path(e.name).suffix.lower() in (NAS_SHOW if all else NAS_LOAD):
                st = e.stat()
                files.append({"name": e.name, "dir": False, "size": st.st_size, "mtime": int(st.st_mtime)})
        except OSError:
            continue
    dirs.sort(key=lambda x: x["name"].lower())
    files.sort(key=lambda x: x["name"].lower())
    base = path.strip("/")
    entries = [{**d, "path": f"{base}/{d['name']}"} for d in dirs] + [{**f, "path": f"{base}/{f['name']}"} for f in files]
    return {"path": base, "entries": entries[:1000], "more": len(entries) > 1000}


def _machine_mismatch(gmachine: str) -> str:
    """Druckerprofil im G-Code passt nicht zum gewählten Drucker → Profilname für die Warnung, sonst ''."""
    cur = str(load_state().get("machine") or "")
    if not gmachine or not cur:
        return ""
    norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower().split("(")[0].replace("nozzle", ""))  # noqa: E731
    return "" if norm(gmachine) == norm(cur) else gmachine


@app.post("/api/nas/load")
async def nas_load(body: dict = Body(...)):
    _, real = _nas_path(str(body.get("path") or ""))
    if not real.is_file() or real.suffix.lower() not in NAS_LOAD:
        raise HTTPException(404, "Datei nicht gefunden")
    if real.stat().st_size > NAS_MAX:
        raise HTTPException(400, "Datei ist zu groß (über 500 MB)")
    if real.suffix.lower() == ".gcode":
        # Fertiger G-Code: als Auftrag übernehmen (Vorschau/Senden/Warteschlange). Nie automatisch starten.
        try:
            j = await asyncio.to_thread(slicer.import_gcode, real, real.stem)
        except Exception as ex:  # noqa: BLE001
            raise HTTPException(400, f"G-Code konnte nicht gelesen werden: {ex}") from ex
        return {"job": j.to_dict(), "machine_mismatch": _machine_mismatch(j.result.get("machine", ""))}
    data = await asyncio.to_thread(real.read_bytes)
    return await _read_models(data, real.name)


def _nas_dir(rel: str) -> Path:
    _, real = _nas_path(rel)
    if not real.is_dir():
        raise HTTPException(404, "Ordner nicht gefunden (Netzwerkspeicher getrennt?)")
    return real


def _nas_name(name: str) -> str:
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name or "")).strip().strip(".")
    if not n:
        raise HTTPException(400, "Kein Name")
    return n[:120]


@app.post("/api/nas/mkdir")
def nas_mkdir(body: dict = Body(...)):
    d = _nas_dir(str(body.get("dir") or ""))
    name = _nas_name(body.get("name"))
    try:
        (d / name).mkdir(exist_ok=True)
    except OSError as ex:
        raise HTTPException(500, f"Ordner konnte nicht angelegt werden: {ex}") from ex
    return {"path": f"{str(body['dir']).strip('/')}/{name}"}


@app.post("/api/nas/save")
async def nas_save(body: dict = Body(...)):
    """Export (3MF/STL) oder G-Code eines Slices in einen NAS-Ordner kopieren. Vorhandenes nur mit overwrite."""
    d = _nas_dir(str(body.get("dir") or ""))
    if body.get("job"):
        j = _job(str(body["job"]))
        src, default = j.folder / "result.gcode", _gcode_name(j)
        g3 = j.folder / "result.gcode.3mf"  # Bambu: Orcas fertige .gcode.3mf (mit Vorschau), sonst normaler G-Code
        if g3.is_file() and body.get("format") != "gcode":
            src, default = g3, default + ".3mf"
    elif body.get("export"):
        src = EXPORTS / re.sub(r"[^\w\-. ]", "", str(body["export"]))
        default = re.sub(r"-[0-9a-f]{6}(\.\w+)$", r"\1", src.name)
    else:
        raise HTTPException(400, "Nichts zum Speichern")
    if not src.is_file():
        raise HTTPException(404, "Datei nicht mehr vorhanden – bitte neu erzeugen")
    name = _nas_name(body.get("name") or default)
    if Path(name).suffix.lower() != src.suffix.lower():
        name += src.suffix
    dst = d / name
    if dst.exists() and not body.get("overwrite"):
        raise HTTPException(409, f"„{name}“ gibt es dort schon")
    tmp = d / f".{name}.orca-tmp"
    try:
        await asyncio.to_thread(shutil.copyfile, src, tmp)
        os.replace(tmp, dst)
    except OSError as ex:
        tmp.unlink(missing_ok=True)
        raise HTTPException(500, f"Speichern fehlgeschlagen: {ex}") from ex
    return {"path": f"{str(body['dir']).strip('/')}/{name}", "name": name, "size": dst.stat().st_size}


@app.get("/api/models/{mid}/colors")
def model_colors(mid: str, layer: str = "color"):
    m = models.get(mid)
    if not m:
        raise HTTPException(404)
    data = m.face_extruders() if layer == "color" else m.layer_states(layer)
    return Response(data.tobytes(), media_type="application/octet-stream")


@app.put("/api/models/{mid}/paint")
async def model_paint(mid: str, request: Request, layer: str = "color"):
    """Bemalung aus der App je Dreieck. Farbe: Filament-Nummer (0 = Objekt-Filament).
    Stützen/Naht: 0 = nichts, 1 = erzwingen, 2 = blockieren (wie in Orca)."""
    if layer not in ("color", "supports", "seam"):
        raise HTTPException(400, "Unbekannte Mal-Ebene")
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    data = np.frombuffer(await request.body(), dtype=np.uint8)
    if len(data) != len(m.faces):
        raise HTTPException(400, f"Falsche Anzahl Dreiecke ({len(data)} statt {len(m.faces)})")
    old = m.layer(layer) or [""] * len(m.faces)
    # unveränderte Dreiecke behalten ihre (evtl. fein unterteilte) Original-Bemalung
    new = [old[i] if meshes.paint_extruder(old[i]) == int(e) else (meshes.paint_code(int(e)) if e else "")
           for i, e in enumerate(data)]
    ext = "paint" if layer == "color" else layer
    if any(new):
        if layer == "color":
            m.paint = new
        else:
            setattr(m, layer, new)
        safefile.write_json(MODELS / f"{mid}.{ext}", new)
    else:
        if layer == "color":
            m.paint = None
        else:
            setattr(m, layer, None)
        (MODELS / f"{mid}.{ext}").unlink(missing_ok=True)
    meta_p = MODELS / f"{mid}.json"
    meta_d = json.loads(meta_p.read_text(encoding="utf-8"))
    meta_d["painted"] = m.painted
    meta_d["painted_supports"], meta_d["painted_seam"] = m.layer_painted("supports"), m.layer_painted("seam")
    meta_d["colors_used"] = sorted({int(x) for x in m.face_extruders()} - {0}) if m.painted else []
    safefile.write_json(meta_p, meta_d)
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


# ---------------------------------------------------------------- Objekt-Werkzeuge (wie Orca)
def _world(mesh: meshes.Mesh, matrix) -> meshes.Mesh:
    """Modell mit der Platzierungs-Matrix der App (three.js, spaltenweise) in Plattenkoordinaten umrechnen."""
    mat = np.array(matrix, dtype=np.float64).reshape(4, 4).T
    v = (np.c_[mesh.vertices, np.ones(len(mesh.vertices))] @ mat.T)[:, :3]
    f = mesh.faces if np.linalg.det(mat[:3, :3]) > 0 else mesh.faces[:, [0, 2, 1]]
    out = meshes.Mesh(mesh.name, v, f, mesh.paint, mesh.extruder)
    out.supports, out.seam = mesh.supports, mesh.seam
    return out


def _placed(m: meshes.Mesh) -> dict:
    mn, mx = m.bbox
    center = [(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2]
    info = store_model(m)
    info["center"] = center
    return info


def _op(fn, *a):
    from . import mesh_ops  # noqa: F401
    try:
        return fn(*a)
    except ValueError as ex:
        raise HTTPException(400, str(ex)) from ex
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, f"Fehlgeschlagen: {ex}") from ex


@app.get("/api/models/{mid}/check")
def model_check(mid: str):
    from . import mesh_ops
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    info = mesh_ops.mesh_info(m)
    return info | ({"openings": mesh_ops.openings(m)} if info["open_edges"] else {})


@app.post("/api/models/{mid}/split")
async def model_split(mid: str, body: dict = Body(...)):
    from . import mesh_ops
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    parts = await asyncio.to_thread(_op, mesh_ops.split, _world(m, body["matrix"]))
    return [_placed(p) for p in parts]


@app.post("/api/models/boolean")
async def model_boolean(body: dict = Body(...)):
    """Vereinigen / Abziehen / Schnittmenge – beide Teile so, wie sie auf der Platte liegen."""
    from . import mesh_ops
    a, b = models.get(body["a"]["id"]), models.get(body["b"]["id"])
    if not a or not b:
        raise HTTPException(404, "Modell fehlt")
    I = np.eye(4)
    wa, wb = _world(a, body["a"]["matrix"]), _world(b, body["b"]["matrix"])
    # Höhe des zweiten Teils: „oben“ = in die Oberseite einprägen (Abziehen) bzw. obendrauf setzen (Vereinigen),
    # „unten“ = von unten einprägen. Sonst wie auf der Platte (beide stehen auf der Platte).
    align, op = body.get("align", "placed"), body.get("op", "union")
    az0, az1 = wa.vertices[:, 2].min(), wa.vertices[:, 2].max()
    bz0, bz1 = wb.vertices[:, 2].min(), wb.vertices[:, 2].max()
    if align == "top":
        dz = (az1 - 0.2 - bz0) if op == "union" else (az1 - bz1 + 0.01)
    elif align == "bottom":
        dz = (az0 + 0.2 - bz1) if op == "union" else (az0 - bz0 - 0.01)
    else:
        dz = 0.0
    if dz:
        wb.vertices = wb.vertices + np.array([0, 0, dz])
    res = await asyncio.to_thread(_op, mesh_ops.boolean, wa, I, wb, I, op)
    return _placed(res)


@app.post("/api/models/primitive")
def model_primitive(body: dict = Body(...)):
    from . import mesh_ops
    m = _op(mesh_ops.primitive, body.get("kind", "cube"), body.get("x", 20), body.get("y", 20), body.get("z", 20))
    return store_model(m)


@app.post("/api/models/text")
async def model_text(body: dict = Body(...)):
    from . import mesh_ops
    m = await asyncio.to_thread(_op, mesh_ops.text, body.get("text", ""), float(body.get("height", 10)), float(body.get("depth", 2)),
                                body.get("font", "sans-bold"))
    return store_model(m)


@app.post("/api/models/{mid}/simplify")
async def model_simplify(mid: str, body: dict = Body(default={})):
    from . import mesh_ops
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    n = await asyncio.to_thread(_op, mesh_ops.simplify, m, float(body.get("tolerance", 0.05)))
    info = store_model(n)
    info["before"] = int(len(m.faces))
    return info


@app.post("/api/models/{mid}/repair")
async def model_repair(mid: str):
    from . import mesh_ops
    m = models.get(mid)
    if not m:
        raise HTTPException(404, "Modell fehlt")
    n, report = await asyncio.to_thread(_op, mesh_ops.repair, m)
    info = store_model(n)
    info["report"] = report
    return info


@app.get("/api/models/{mid}/mesh")
def model_mesh(mid: str):
    p = MODELS / f"{mid}.stl"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="application/octet-stream")


@app.delete("/api/models/{mid}")
def delete_model(mid: str):
    models.pop(mid, None)
    for ext in ("stl", "json", "paint", "supports", "seam"):
        (MODELS / f"{mid}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- Orca CAD (eigenes Add-on, optional)
SELF_PORT = int(os.environ.get("ORCA_PORT", "8766"))
CAD_INBOX = DATA / "cad_inbox.json"
_cad_cache: dict = {"t": 0.0, "v": None}


def _cad_urls() -> list[str]:
    """Wo Orca CAD laufen kann: Einstellung/Umgebung, sonst auf demselben Gerät.
    Die Beta nimmt zuerst „Orca CAD Beta“ (8768), dann das normale Orca CAD (8767); die stabile Version nur 8767."""
    url = (options() or {}).get("cad_url") or os.environ.get("CAD_URL")
    if url:
        return [url.rstrip("/")]
    return (["http://127.0.0.1:8768"] if SELF_PORT == 8766 else []) + ["http://127.0.0.1:8767"]


def _cad_url() -> str:
    """Das zuletzt gefundene Orca CAD (sonst das erste mögliche)."""
    v = _cad_cache["v"] or {}
    return v.get("url") or _cad_urls()[0]


@app.get("/api/cad/hello")
def cad_hello():
    """Für Orca CAD: „hier läuft ein Orca Server“ (Beta oder stabil)."""
    return {"name": "Orca Server (Beta)" if SELF_PORT == 8766 else "Orca Server", "port": SELF_PORT}


@app.get("/api/cad")
async def cad_status():
    """Ist das Add-on „Orca CAD“ da? Nur dann zeigt die Oberfläche „Bauen“ an."""
    import time
    v = _cad_cache["v"]
    if v is not None and time.time() - _cad_cache["t"] < (30 if v.get("available") else 5):
        return _cad_cache["v"]
    res = {"available": False}
    async with httpx.AsyncClient(timeout=1.5) as c:
        for url in _cad_urls():
            try:
                r = await c.get(url + "/api/info")
                if r.status_code == 200 and r.json().get("name") == "Orca CAD":
                    d = r.json()
                    port = httpx.URL(url).port or 80
                    res = {"available": True, "version": d.get("version"), "ingress_url": d.get("ingress_url"),
                           "port": port, "self_url": f"http://127.0.0.1:{SELF_PORT}", "url": url}
                    break
            except Exception:  # noqa: BLE001
                continue
    _cad_cache.update(t=time.time(), v=res)
    return res


def _inbox() -> list:
    return safefile.read_json(CAD_INBOX, list)


@app.post("/api/cad/inbox")
async def cad_inbox_put(file: UploadFile = File(...), colors: UploadFile | None = File(None), name: str = Form("CAD-Teil"),
                        design: str = Form(""), replace: str = Form("")):
    """Orca CAD liefert ein fertiges Teil ab (Farben je Dreieck = Filament-Nummer). Die Oberfläche legt es auf die Platte."""
    data = await file.read()
    try:
        m = (await asyncio.to_thread(meshes.load_any, data, "teil.stl"))[0]
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, f"Teil konnte nicht gelesen werden: {ex}") from ex
    m.name = (name or "CAD-Teil")[:60]
    if colors is not None:
        c = np.frombuffer(await colors.read(), dtype=np.uint8)
        if len(c) == len(m.faces) and len(c):
            used = sorted({int(x) for x in c})
            if len(used) == 1:
                m.extruder = max(1, used[0])
            else:
                m.extruder = used[0]
                m.paint = [meshes.paint_code(int(x)) if int(x) != m.extruder else "" for x in c]
    info = store_model(m)
    if re.fullmatch(r"[0-9a-f]{6,32}", design or ""):
        meta_p = MODELS / f"{info['id']}.json"
        meta_d = json.loads(meta_p.read_text(encoding="utf-8"))
        meta_d["cad_design"] = info["cad_design"] = design
        safefile.write_json(meta_p, meta_d)
    items = _inbox()[-19:]
    items.append({"info": info, "replace": replace[:64]})
    safefile.write_json(CAD_INBOX, items)
    return {"ok": True, "id": info["id"]}


@app.get("/api/cad/inbox")
def cad_inbox_get():
    items = _inbox()
    CAD_INBOX.unlink(missing_ok=True)
    return items


# ---------------------------------------------------------------- Android-App: Selbst-Update über das Add-on
APP_RELEASE = "https://github.com/bastiglaser/orca-mobile/releases/download/android-latest/"
_app_cache = {"t": 0.0, "v": None}


@app.get("/api/app/latest")
async def app_latest():
    """Neueste Android-App (Build-Nummer). Die App vergleicht sie mit ihrer eigenen und bietet das Update an."""
    import time
    if _app_cache["v"] is not None and time.time() - _app_cache["t"] < 3600:
        return _app_cache["v"]
    res = {"code": 0, "name": ""}
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True) as c:
            r = await c.get(APP_RELEASE + "version.json")
            if r.status_code == 200:
                d = r.json()
                res = {"code": int(d.get("code", 0)), "name": str(d.get("name", ""))[:40]}
    except Exception:  # noqa: BLE001
        pass  # offline: kein Update anbieten, später nochmal
    _app_cache.update(t=time.time() if res["code"] else time.time() - 3000, v=res)
    return res


@app.get("/api/app/apk")
async def app_apk():
    """Lädt die neueste APK von GitHub und reicht sie an die App weiter (klappt so auch über Nabu Casa)."""
    client = httpx.AsyncClient(timeout=httpx.Timeout(30, read=120), follow_redirects=True)
    req = client.build_request("GET", APP_RELEASE + "OrcaMobile.apk")
    r = await client.send(req, stream=True)
    if r.status_code != 200:
        await r.aclose(); await client.aclose()
        raise HTTPException(502, "Die neue App konnte nicht geladen werden")

    async def body():
        try:
            async for chunk in r.aiter_bytes(65536):
                yield chunk
        finally:
            await r.aclose(); await client.aclose()
    headers = {"Content-Disposition": 'attachment; filename="OrcaMobile.apk"'}
    if r.headers.get("content-length"):
        headers["Content-Length"] = r.headers["content-length"]
    return StreamingResponse(body(), media_type="application/vnd.android.package-archive", headers=headers)


@app.post("/api/cad/edit")
async def cad_edit(body: dict = Body(...)):
    """Teil der Platte im CAD bearbeiten: kam es aus Orca CAD, den Entwurf öffnen, sonst das Modell hinüberschicken."""
    mid = str(body.get("id", ""))
    meta_p = MODELS / f"{mid}.json"
    if not re.fullmatch(r"[0-9A-Za-z_]+", mid) or not meta_p.exists():
        raise HTTPException(404, "Modell fehlt")
    meta_d = json.loads(meta_p.read_text(encoding="utf-8"))
    url = _cad_url()
    async with httpx.AsyncClient(timeout=60) as c:
        if meta_d.get("cad_design"):
            r = await c.get(f"{url}/api/designs/{meta_d['cad_design']}")
            if r.status_code == 200:
                return {"design": meta_d["cad_design"]}
        try:
            r = await c.post(url + "/api/import", files={"file": ("modell.stl", (MODELS / f"{mid}.stl").read_bytes())},
                             data={"name": str(body.get("name") or meta_d.get("name") or "Modell")[:60]})
        except httpx.HTTPError as ex:
            raise HTTPException(502, f"Orca CAD nicht erreichbar: {ex}") from ex
    if r.status_code != 200:
        try:
            msg = r.json().get("detail")
        except ValueError:
            msg = r.text[:200]
        raise HTTPException(400, f"Orca CAD: {msg}")
    return {"design": r.json()["id"]}


# ---------------------------------------------------------------- Export & Projekte
PROJECTS = DATA / "projects"
PROJECTS.mkdir(parents=True, exist_ok=True)
EXPORTS = DATA / "exports"
EXPORTS.mkdir(parents=True, exist_ok=True)


def _save_export(data: bytes, name: str, ext: str) -> dict:
    """Export als Datei ablegen (die Android-App lädt per GET herunter); nur die letzten 10 behalten."""
    for old in sorted(EXPORTS.iterdir(), key=lambda p: p.stat().st_mtime)[:-9]:
        old.unlink(missing_ok=True)
    safe = re.sub(r"[^\w\- ]", "_", name).strip() or "Orca-Mobile"
    fn = f"{safe}-{uuid.uuid4().hex[:6]}.{ext}"
    (EXPORTS / fn).write_bytes(data)
    return {"url": f"api/exports/{fn}", "file": fn, "size": len(data)}


@app.get("/api/exports/{fn}")
def export_download(fn: str):
    p = EXPORTS / re.sub(r"[^\w\-. ]", "", fn)
    if not p.is_file():
        raise HTTPException(404, "Export nicht mehr vorhanden – bitte neu exportieren")
    nice = re.sub(r"-[0-9a-f]{6}(\.\w+)$", r"\1", p.name)
    return FileResponse(p, filename=nice, media_type={".3mf": "model/3mf", ".zip": "application/zip", ".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8"}.get(p.suffix, "model/stl"))


PROJECT_KEYS = ("plate", "plates", "slots", "quick", "machine", "process", "filament", "bed_type", "flush_factor", "active_printer")


@app.post("/api/export/3mf")
async def export_3mf(req: dict = Body(...)):
    """Platte als OrcaSlicer-Projekt (3MF) – mit Profilen, Objekt-Einstellungen, Bemalung, Modifiern, Höhenbereichen."""
    import tempfile
    if not req.get("objects"):
        raise HTTPException(400, "Keine Teile auf der Platte")
    for o in req["objects"]:
        if o["id"] not in models:
            raise HTTPException(400, "Modell fehlt – bitte neu laden")
    with tempfile.TemporaryDirectory() as td:
        try:
            await asyncio.to_thread(slicer.prepare, req, models, Path(td), [], True)
        except KeyError as ex:
            raise HTTPException(400, str(ex)) from ex
        data = (Path(td) / "plate.3mf").read_bytes()
    return _save_export(data, req.get("name") or "Orca-Mobile-Projekt", "3mf")


@app.post("/api/export/stl")
def export_stl(body: dict = Body(...)):
    """Teile so, wie sie auf der Platte liegen, als eine STL-Datei."""
    vs, fs, base = [], [], 0
    for o in body.get("objects") or []:
        m = models.get(o["id"])
        if not m:
            continue
        w = _world(m, o["matrix"])
        vs.append(w.vertices)
        fs.append(w.faces + base)
        base += len(w.vertices)
    if not vs:
        raise HTTPException(400, "Keine Teile")
    merged = meshes.Mesh(body.get("name") or "Platte", np.vstack(vs), np.vstack(fs))
    return _save_export(merged.to_stl(), body.get("name") or "Orca-Mobile", "stl")


def _project_model_ids() -> set[str]:
    ids = set()
    for f in PROJECTS.glob("*.json"):
        try:
            ids |= {o.get("id") for o in json.loads(f.read_text(encoding="utf-8")).get("state", {}).get("plate") or []}
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    return ids


@app.get("/api/projects")
def projects_list():
    out = []
    for f in sorted(PROJECTS.glob("*.json"), key=lambda p: -p.stat().st_mtime):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            st = d.get("state") or {}
            out.append({"id": f.stem, "name": d.get("name"), "saved": d.get("saved"), "parts": len(st.get("plate") or []),
                        "plates": st.get("plates", 1), "machine": st.get("machine")})
        except (OSError, ValueError, AttributeError, TypeError):   # ein beschädigtes Projekt verdeckt nicht die anderen
            continue
    return out


@app.post("/api/projects")
def projects_save(body: dict = Body(...)):
    import time as _time
    name = str(body.get("name") or "").strip()[:80] or "Projekt"
    st = load_state()
    pid = re.sub(r"[^a-z0-9-]", "", str(body.get("id") or "")) or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or uuid.uuid4().hex[:8]
    if not body.get("id"):
        # „Teil Ä“ und „Teil Ö“ ergeben denselben Dateinamen – nur der gleiche Name darf ein Projekt ersetzen
        base, n = pid, 2
        while (PROJECTS / f"{pid}.json").exists() and safefile.read_json(PROJECTS / f"{pid}.json").get("name") != name:
            pid, n = f"{base}-{n}", n + 1
    safefile.write_json(PROJECTS / f"{pid}.json", {"name": name, "saved": _time.time(), "state": {k: st.get(k) for k in PROJECT_KEYS}})
    return {"id": pid, "name": name}


@app.post("/api/projects/{pid}/open")
@state_locked
def projects_open(pid: str):
    f = PROJECTS / f"{re.sub(r'[^a-z0-9-]', '', pid)}.json"
    if not f.exists():
        raise HTTPException(404, "Projekt nicht gefunden")
    snap = safefile.read_json(f).get("state")
    if not isinstance(snap, dict):
        raise HTTPException(400, "Das Projekt ist beschädigt und lässt sich nicht öffnen")
    st = load_state()
    st.update({k: v for k, v in snap.items() if k in PROJECT_KEYS and k != "active_printer" and v is not None and state_ok(k, v)})
    st["plate"] = [o for o in st.get("plate") or [] if o.get("id") in models]  # gelöschte Modelle überspringen
    save_state(st)
    return public_state(st)


@app.delete("/api/projects/{pid}")
def projects_delete(pid: str):
    (PROJECTS / f"{re.sub(r'[^a-z0-9-]', '', pid)}.json").unlink(missing_ok=True)
    return {"ok": True}


def _state_for_cleanup() -> dict:
    st = load_state()
    st["plate"] = list(st.get("plate") or []) + [{"id": i} for i in _project_model_ids()]
    return st


# ---------------------------------------------------------------- Speicher
@app.get("/api/storage")
def storage():
    return storage_info(DATA, slicer, MODELS) | {"keep_days": keep_days()}


@app.post("/api/storage/cleanup")
def storage_cleanup(body: dict = Body(default={})):
    r = cleanup(slicer, queue, models, _state_for_cleanup(), keep_days(), everything=bool(body.get("all")))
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


def _queued_jobs() -> set[str]:
    return {i["job"] for i in queue.items if i.get("status") in ("wartet", "startet", "druckt")}


@app.delete("/api/jobs/{jid}")
def delete_job(jid: str):
    j = _job(jid)
    if jid in _queued_jobs():
        raise HTTPException(400, "Dieser Auftrag steht noch in der Warteschlange – dort zuerst entfernen.")
    if j.status in ("wartend", "slicen"):
        raise HTTPException(400, "Dieser Auftrag wird gerade gesliced.")
    slicer.delete(jid)
    return {"ok": True}


@app.patch("/api/jobs/{jid}")
def rename_job(jid: str, body: dict = Body(...)):
    """Slice umbenennen – der Name wird zum Dateinamen am Drucker."""
    j = _job(jid)
    name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()
    if not name:
        raise HTTPException(400, "Bitte einen Namen eingeben")
    if len(name) > 80:
        raise HTTPException(400, "Name zu lang (max. 80 Zeichen)")
    j.name = name
    j.save()
    queue.renamed(jid, name)
    return {**j.to_dict(), "file": _gcode_name(j)}


@app.post("/api/jobs/delete")
def delete_jobs(body: dict = Body(default={})):
    """Mehrere oder alle Slices löschen – Aufträge in der Warteschlange und laufende Slices bleiben erhalten."""
    keep = _queued_jobs()
    ids = list(slicer.jobs) if body.get("all") else list(body.get("ids") or [])
    deleted = skipped = 0
    for jid in ids:
        j = slicer.jobs.get(jid)
        if not j:
            continue
        if jid in keep or j.status in ("wartend", "slicen"):
            skipped += 1
            continue
        slicer.delete(jid)
        deleted += 1
    from .housekeeping import release_memory
    release_memory()
    return {"deleted": deleted, "skipped": skipped}


@app.delete("/api/stats/history")
def clear_history():
    """Druck-Verlauf und Verbrauchsstatistik leeren (laufende Drucke bleiben eingetragen)."""
    queue.history = [h for h in queue.history if h.get("result") == "druckt"]
    queue._save()
    return queue.stats()


@app.get("/api/jobs/{jid}/restore")
def job_restore(jid: str):
    """Platte und Auswahl eines fertigen Slice, um ihn neu zu bearbeiten (Teile, Profile, Schnellwahl, Änderungen).
    Es wird nichts gestartet oder gedruckt – das geht weiter nur über die bekannten Knöpfe mit „Platte leer“."""
    j = _job(jid)
    f = j.folder / "restore.json"
    if not f.exists():
        raise HTTPException(404, "Dieser Auftrag wurde mit einer älteren Version gesliced – die Platte wurde nicht gespeichert.")
    r = json.loads(f.read_text(encoding="utf-8"))
    missing = [o.get("name") or o.get("id") for o in (r.get("plate") or []) if o.get("id") not in models]
    return {"restore": r, "name": j.name, "suggested": slicer.next_name(j.name), "missing": missing}


@app.get("/api/jobs/{jid}/gcode")
def job_gcode(jid: str):
    j = _job(jid)
    p = j.folder / "result.gcode"
    if not p.is_file():
        raise HTTPException(404, "Zu diesem Auftrag gibt es keinen G-Code (Slice nicht fertig oder fehlgeschlagen)")
    return FileResponse(p, filename=_gcode_name(j), media_type="text/plain")


@app.get("/api/jobs/{jid}/gcode3mf")
def job_gcode3mf(jid: str):
    j = _job(jid)
    p = j.folder / "result.gcode.3mf"
    if not p.is_file():
        raise HTTPException(404, "Für diesen Slice gibt es keine .gcode.3mf (nur Bambu-Drucker)")
    return FileResponse(p, filename=_gcode_name(j) + ".3mf", media_type="model/3mf")


@app.get("/api/jobs/{jid}/preview")
def job_preview(jid: str, v: int = 1):
    """Vorschau-Linien. v=2: klein gepackt (gcode.compact) – ein Bruchteil der Datenmenge, wichtig für Handy und VPN."""
    f = _job(jid).folder
    if v == 2:
        p = f / "preview.omp.gz"
        if not p.exists():  # Slices aus älteren Versionen
            gcode.compact(f / "preview.bin", p)
        return FileResponse(p, media_type="application/octet-stream", headers={"Content-Encoding": "gzip"})
    return FileResponse(f / "preview.bin", media_type="application/octet-stream")


def _gcode_name(j) -> str:
    return f"{safe_filename(j.name)}.gcode"


def _same_file(a: str, b: str) -> bool:
    """Leerzeichen und Unterstrich gleich behandeln (OctoPrint speichert „Teil 1“ als „Teil_1“), Endung egal (Bambu meldet keine)."""
    a, b = (re.sub(r"[\s_]+", "_", re.sub(r"(\.gcode)?(\.3mf)?$", "", x, flags=re.I)) for x in (a, b))
    return a == b


def _job_for_file(filename: str | None):
    """Auftrag zur Datei, die der Drucker gerade druckt (neuester passender, bevorzugt zuletzt gestartet)."""
    base = str(filename or "").split("/")[-1]
    if not base:
        return None
    started = [h.get("job") for h in reversed(queue.history) if _same_file(f"{safe_filename(h.get('name') or '')}.gcode", base)]
    for jid in started:
        j = slicer.jobs.get(jid)
        if j and j.status == "fertig":
            return j
    hits = [j for j in slicer.jobs.values() if j.status == "fertig" and _same_file(_gcode_name(j), base)]
    return max(hits, key=lambda j: j.created) if hits else None


@app.get("/api/jobs/{jid}/thumb")
async def job_thumb(jid: str):
    """Kleines Bild des gesliceten Objekts (wird beim ersten Abruf gezeichnet und gemerkt)."""
    j = _job(jid)
    png = j.folder / "thumb.png"
    if not png.exists():
        if not (j.folder / "preview.bin").exists():
            raise HTTPException(404, "Keine Vorschau")
        cols = [f.get("color") for f in (j.result or {}).get("filaments") or []]
        try:
            await asyncio.to_thread(gcode.thumbnail, j.folder / "preview.bin", png, cols or None)
        except Exception as ex:  # noqa: BLE001
            raise HTTPException(404, f"Kein Bild: {ex}") from ex
    return FileResponse(png, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/printer/job")
async def printer_job():
    """Welcher Orca-Auftrag läuft gerade auf dem aktiven Drucker? (für das Vorschaubild)"""
    fn = printer.summary().get("filename")
    # Zuletzt von Orca auf diesem Drucker gestarteter Auftrag (direkt oder aus der Warteschlange)
    last, age = None, 1e9
    for h in reversed(queue.history):
        if h.get("printer") == queue.pid():
            c = slicer.jobs.get(h.get("job"))
            if h.get("result") == "druckt" and c and c.status == "fertig":
                last, age = c, time.time() - (h.get("started") or 0)
            break
    # Frisch gestartet: der Drucker meldet beim Aufheizen/Nivellieren oft noch keinen oder den alten
    # Dateinamen → in den ersten Minuten gilt der gerade gestartete Auftrag.
    j = last if last and age < 300 else _job_for_file(fn)
    if not j and not fn and last and age < 1800:
        j = last
    # Kein Orca-Auftrag (z. B. am Drucker-Display gestartet) → Vorschaubild direkt vom Drucker
    thumb = None
    if not j and hasattr(printer.dev, "current_thumb"):
        t = await printer.dev.current_thumb()
        thumb = t and t[0]
    return {"job": j.id if j else None, "name": j.name if j else None, "printer_thumb": thumb}


def _image_type(t: str | None) -> str:
    """Was der Drucker als Bild liefert, darf nie als Webseite laufen."""
    t = (t or "image/png").split(";")[0].strip().lower()
    return t if t in ("image/png", "image/jpeg", "image/webp", "image/gif", "image/bmp") else "application/octet-stream"


@app.get("/api/printer/thumb")
async def printer_thumb():
    """Vorschaubild des laufenden Auftrags vom Drucker selbst (über das Add-on, damit es auch per Fernzugriff geht)."""
    t = await printer.dev.current_thumb() if hasattr(printer.dev, "current_thumb") else None
    if not t:
        raise HTTPException(404, "Der Drucker liefert für diesen Auftrag kein Vorschaubild")
    return Response(t[1], media_type=_image_type(t[2]), headers={"Cache-Control": "max-age=86400"})


# ---------------------------------------------------------------- Drucker
@app.get("/api/printer/discover")
async def printer_discover():
    return await sdcp.discover()


@app.get("/api/printer/status")
def printer_status():
    d = printer.summary()
    d["upload"] = upload_progress
    pre = _preheat.get(printer.active)
    d["preheat"] = {k: v for k, v in pre.items() if k != "task"} if pre else None
    return d


def _leveling(j, wanted) -> bool:
    """Auto-Nivellierung nie bei Sperrzone: der Drucker tastet dabei die ganze Platte ab und träfe das liegende Teil."""
    return bool(wanted) and not ((j.result or {}).get("keepout"))


def _not_busy():
    """Nie in einen laufenden oder pausierten Druck hinein starten (nicht jeder Drucker lehnt das selbst ab)."""
    if queue.is_starting():
        raise HTTPException(400, "Es wird gerade schon ein Druck gestartet – bitte kurz warten.")
    if printer.get().summary().get("connected") and not _heat_free(printer.get().summary()):
        raise HTTPException(400, "Der Drucker druckt gerade – bitte warten oder den Auftrag in die Warteschlange legen.")


@app.post("/api/printer/send/{jid}")
async def printer_send(jid: str, body: dict = Body(default={})):
    j = _job(jid)
    if j.status != "fertig":
        raise HTTPException(400, "Job ist noch nicht fertig gesliced")
    if printer.kind == "none" or not printer.ip:
        raise HTTPException(400, "Kein Drucker eingerichtet – unter „Gerät“ einrichten oder G-Code herunterladen")
    name = _gcode_name(j)
    if body.get("start", True):
        if body.get("plate_checked") is not True:
            raise HTTPException(400, "Bitte zuerst bestätigen, dass die Druckplatte leer ist.")
        _not_busy()
    with queue.starting(printer.active, bool(body.get("start", True))):
        return await _send(j, jid, name, body)


async def _send(j, jid: str, name: str, body: dict) -> dict:
    pid, dev = printer.active, printer.get()   # festhalten: Wechselt jemand beim Hochladen den Drucker, startet sonst der falsche
    upload_progress.clear()
    upload_progress.update({"job": jid, "file": name, "progress": 0.0, "state": "lädt hoch"})
    try:
        await dev.upload(j.folder / "result.gcode", name, lambda p: upload_progress.update(progress=p))
        upload_progress["state"] = "hochgeladen"
        if body.get("start", True):
            st = load_state()
            queue.still_free(pid)
            await dev.start_print(name, _leveling(j, body.get("leveling", st["leveling"])), body.get("timelapse", st["timelapse"]))
            queue.started(pid)
            queue.log_start(j, "direkt", pid, name)
            upload_progress["state"] = "Druck gestartet"
    except Exception as ex:  # noqa: BLE001
        upload_progress["state"] = f"Fehler: {ex}"
        # 400 statt 502: HA-Ingress reicht den JSON-Body (mit Klartext-Grund) bei 4xx durch, bei 502 nicht –
        # sonst bleibt in der App nur eine leere Fehlerzeile und der Grund steht allein im Protokoll.
        raise HTTPException(400, str(ex)) from ex
    return {"ok": True, "file": name}


@app.post("/api/printer/action/{action}")
async def printer_action(action: str, body: dict = Body(default={})):
    if action == "control":
        check_control(body)
    try:
        if action == "stop":
            queue._recent.pop(printer.active, None)   # nach „Stopp“ darf sofort neu gestartet werden
        return await printer.action(action, body)
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex


# ---------------------------------------------------------------- Achsen von Hand (Tasten beim Kamerabild)
_move_lock = asyncio.Lock()


def _move_guard():
    """Nur wenn der Drucker verbunden ist, Bewegen kann und kein Druck läuft. Fehler als 4xx (HA zeigt den Text)."""
    dev = printer.dev
    if not (getattr(dev, "caps", {}) or {}).get("move"):
        raise HTTPException(400, "Bewegen wird für diesen Drucker nicht unterstützt")
    s = dev.summary()
    if not s.get("connected"):
        raise HTTPException(409, "Drucker ist nicht verbunden")
    cur = s.get("current_status")
    cur = cur[0] if isinstance(cur, list) and cur else cur
    if s.get("state_code") in BUSY_CODES or cur not in (0, None):
        raise HTTPException(409, "Bewegen geht nur, wenn kein Druck läuft (auch nicht pausiert)")
    if queue.is_starting():
        raise HTTPException(409, "Es startet gerade ein Druck – Bewegen geht jetzt nicht")
    if _move_lock.locked():
        raise HTTPException(409, "Die letzte Bewegung läuft noch – kurz warten")
    return dev, s


@app.post("/api/printer/move")
async def printer_move(body: dict = Body(...)):
    axis, dist = check_move(body.get("axis"), body.get("dist"))
    dev, s = _move_guard()
    xyz = parse_coord(s.get("coord"))
    if axis == "Z" and dist < 0 and xyz and xyz[2] + dist < Z_MIN:
        raise HTTPException(400, f"Düse wäre zu nah am Bett (Z {xyz[2]:.1f} mm) – kleineren Schritt wählen")
    async with _move_lock:
        try:
            await dev.move(axis, dist)
        except Exception as ex:  # noqa: BLE001
            raise HTTPException(400, str(ex)) from ex
    log.info("Bewegen %s %+g mm", axis, dist)
    return {"ok": True, "coord": dev.summary().get("coord")}


@app.post("/api/printer/home")
async def printer_home(body: dict = Body(default={})):
    axes = str(body.get("axes") or "XY").upper()
    if axes not in ("XY", "XYZ", "Z"):
        raise HTTPException(400, "Referenzfahrt nur für X/Y, Z oder alle Achsen")
    dev, _ = _move_guard()
    async with _move_lock:
        try:
            await dev.home(axes)
        except Exception as ex:  # noqa: BLE001
            raise HTTPException(400, str(ex)) from ex
    log.info("Referenzfahrt %s", axes)
    return {"ok": True, "coord": dev.summary().get("coord")}


# ---------------------------------------------------------------- Temperaturen / Vorheizen (ASA, ABS)
# Heizt nur auf ausdrücklichen Tipp, nie vor oder während eines Drucks, und schaltet sich nach der gewählten Zeit
# selbst ab, wenn bis dahin kein Druck läuft (Drucker bleibt nicht unbeaufsichtigt heiß). Startet NIE einen Druck.
_preheat: dict[str, dict] = {}
PREHEAT_FILE = DATA / "preheat.json"
KEEPALIVE_S = 1800
OFF_RETRY_S, OFF_WARN_S, OFF_GIVE_UP_S = 5, 120, 12 * 3600   # Abschalten: Abstand der Versuche, Warnung nach, aufgeben nach (s)


def _save_preheat():
    """Laufendes Trocknen/Vorheizen merken, damit es einen Neustart des Add-ons (z. B. Update) überlebt."""
    try:
        safefile.write_json(PREHEAT_FILE, {p: {k: v for k, v in e.items() if k != "task"} for p, e in _preheat.items()})
    except OSError as ex:
        log.warning("Vorheizen/Trocknen konnte nicht gespeichert werden: %s", ex)


def _restore_preheat():
    """Nach einem Neustart die Zeitschaltung wieder aufnehmen (abgelaufene sofort beenden)."""
    for pid, e in safefile.read_json(PREHEAT_FILE).items():
        if not isinstance(e, dict) or not isinstance(e.get("until"), (int, float)):
            continue
        left = max(e["until"] - time.time(), 5)
        e["task"] = asyncio.create_task(_preheat_timer(pid, None, left, e.get("msg"),
                                                          e.get("bed") if e.get("kind") == "dry" else None, True))
        _preheat[pid] = e
        log.info("Trocknen/Vorheizen nach Neustart fortgesetzt: %s, noch %d min", e.get("name"), left // 60)


def _heat_guard(allow_busy: bool = False):
    dev = printer.dev
    if not (getattr(dev, "caps", {}) or {}).get("heat"):
        raise HTTPException(400, "Temperaturen setzen wird für diesen Drucker hier nicht unterstützt")
    s = dev.summary()
    if not s.get("connected"):
        raise HTTPException(409, "Drucker ist nicht verbunden")
    cur = s.get("current_status")
    cur = cur[0] if isinstance(cur, list) and cur else cur
    if not allow_busy and (s.get("state_code") in BUSY_CODES or cur not in (0, None)):
        raise HTTPException(409, "Während eines Drucks bitte unter ⚙ Drucker-Details → Steuerung ändern")
    if not allow_busy and queue.is_starting():
        raise HTTPException(409, "Es startet gerade ein Druck – bitte kurz warten")
    return dev, s


def _cancel_preheat(pid):
    old = _preheat.pop(pid, None)
    if old and old.get("task"):
        old["task"].cancel()
    _save_preheat()


def _heat_free(s: dict) -> bool:
    """Verbunden und kein Druck: dann gehört die Heizung uns."""
    cur = s.get("current_status")
    cur = cur[0] if isinstance(cur, list) and cur else cur
    return bool(s.get("connected")) and s.get("state_code") not in BUSY_CODES and cur in (0, None)


async def _keep_bed(pid: str, dev, bed: int, restored: bool) -> bool | None:
    """Bett-Ziel erneuern. False = Drucker gerade nicht erreichbar, None = Bett war nach einem Neustart schon aus."""
    try:
        d = dev or printer.get(pid)
        s = d.summary()
        if not s.get("connected"):
            return False
        if _heat_free(s):
            if restored and s.get("bed_target") is not None and s["bed_target"] <= 0:
                return None   # z. B. nach Stromausfall: ein kaltes Bett nie unbeaufsichtigt wieder aufheizen
            await d.set_temps({"bed": bed})
            log.info("Trocknen: Bett-Ziel %d °C erneuert", bed)
        return True
    except Exception as ex:  # noqa: BLE001
        log.warning("Trocknen: Bett-Ziel erneuern fehlgeschlagen: %s", ex)
        return False


async def _heat_off(pid: str, dev, dry: bool) -> bool:
    """Ausschalten und dranbleiben, bis es geklappt hat (Drucker kurz weg, WLAN gestört). False = ein Druck läuft."""
    start, warned = time.time(), False
    while time.time() - start < OFF_GIVE_UP_S:
        try:
            d = dev or printer.get(pid)
            s = d.summary()
            if s.get("connected"):
                if not _heat_free(s):
                    log.info("Vorheizen abgelaufen – Druck läuft, Heizung bleibt unberührt")
                    return False
                await d.set_temps({"nozzle": 0, "bed": 0, "chamber": 0})
                log.info("Vorheizen abgelaufen – Heizung aus")
                if warned and not dry:
                    await queue.notify("Heizung ist aus", f"{queue.label(pid)} ist wieder erreichbar, die Heizung ist jetzt aus.")
                return True
        except Exception as ex:  # noqa: BLE001
            log.warning("Vorheizen: Abschalten fehlgeschlagen, neuer Versuch folgt: %s", ex)
        if not warned and time.time() - start >= OFF_WARN_S:
            warned = True
            await queue.notify("Bitte Heizung prüfen", f"{queue.label(pid)}: Die Zeit ist um, aber der Drucker ist nicht erreichbar. "
                               "Das Bett kann noch heiß sein. Orca schaltet es aus, sobald der Drucker wieder antwortet.")
        await asyncio.sleep(OFF_RETRY_S)
    raise RuntimeError("Drucker blieb unerreichbar")


async def _preheat_timer(pid: str, dev, seconds: float, done_msg: str | None = None, keep_bed: int | None = None, restored: bool = False):
    """Nach Ablauf alles ausschalten – aber nur, wenn inzwischen kein Druck läuft (sonst gehört die Heizung dem Druck)."""
    try:
        end = time.time() + seconds
        # Trocknen: Manche Drucker (CC) schalten die Heizung nach ca. 1 h ohne Druck von selbst ab → Ziel alle 30 min erneuern,
        # nach einem Neustart sofort (der letzte Zeitpunkt ist unbekannt)
        renew = time.time() + (0 if restored else KEEPALIVE_S)
        while (rest := end - time.time()) > 0:
            await asyncio.sleep(min(rest, max(renew - time.time(), 0.1)) if keep_bed else rest)
            if keep_bed and time.time() >= renew and end - time.time() > 1:
                ok = await _keep_bed(pid, dev, keep_bed, restored)
                if ok is None:
                    log.info("Trocknen beendet: Bett war nach dem Neustart aus")
                    await queue.notify("Trocknen unterbrochen", f"{queue.label(pid)}: Das Bett war nach einem Neustart aus und bleibt aus. "
                                       "Bei Bedarf das Trocknen neu starten.")
                    return
                restored = restored and not ok
                renew = time.time() + (KEEPALIVE_S if ok else OFF_RETRY_S)
        off = await _heat_off(pid, dev, bool(done_msg))
        if done_msg:
            done_msg = done_msg.removesuffix(" Bett ist aus.")
            await queue.notify("Filament trocken", done_msg + (" Bett ist aus." if off else " Es läuft ein Druck, das Bett bleibt an."))
    except asyncio.CancelledError:
        raise
    except Exception as ex:  # noqa: BLE001
        log.warning("Vorheizen: Abschalten nach Ablauf fehlgeschlagen: %s", ex)
    finally:
        cur_pre = _preheat.get(pid)
        if cur_pre and cur_pre.get("task") is asyncio.current_task():
            _preheat.pop(pid, None)
            _save_preheat()


@app.post("/api/printer/temps")
async def printer_temps(body: dict = Body(...)):
    """Zieltemperaturen von Hand (Düse/Bett/Raum). 0 = aus. Ein laufendes Vorheizen wird beendet."""
    try:
        temps = check_temps(body)
    except ValueError as ex:
        raise HTTPException(400, str(ex)) from ex
    live = bool(body.get("live"))  # Nachjustieren während des Drucks (nur Düse/Bett, nie Raum)
    dev, _ = _heat_guard(allow_busy=live)
    if live:
        temps.pop("chamber", None)
        if not temps:
            raise HTTPException(400, "Während des Drucks nur Düse oder Bett")
    try:
        await dev.set_temps(temps)
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex
    _cancel_preheat(printer.active)
    log.info("Temperaturen gesetzt%s: %s", " (live im Druck)" if live else "", temps)
    return {"ok": True, "temps": temps}


@app.post("/api/printer/preheat")
async def printer_preheat(body: dict = Body(...)):
    """ASA/ABS: Bett heizen, damit sich der geschlossene Bauraum aufwärmt. Schaltet nach „minutes“ selbst ab."""
    pre = PREHEAT.get(str(body.get("preset") or "asa_abs"))
    if not pre:
        raise HTTPException(400, "Unbekannte Vorheiz-Vorlage")
    try:
        minutes = int(body.get("minutes") or pre["minutes"])
    except (TypeError, ValueError):
        raise HTTPException(400, "Minuten müssen eine Zahl sein") from None
    if minutes not in SOAK_MINUTES:
        raise HTTPException(400, f"Erlaubt sind {', '.join(map(str, SOAK_MINUTES))} Minuten")
    dev, s = _heat_guard()
    temps = {"nozzle": pre["nozzle"], "bed": pre["bed"]}
    if (dev.summary().get("caps") or {}).get("chamber_heat"):
        temps["chamber"] = pre["chamber"]
    try:
        await dev.set_temps(temps)
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex
    pid = printer.active
    _cancel_preheat(pid)
    until = time.time() + minutes * 60
    _preheat[pid] = {"name": pre["name"], "until": until, "minutes": minutes, "bed": pre["bed"], "ready": pre["ready"],
                     "chamber_heater": "chamber" in temps,
                     "task": asyncio.create_task(_preheat_timer(pid, dev, minutes * 60))}
    _save_preheat()
    log.info("Vorheizen %s: %s für %d min", pre["name"], temps, minutes)
    return {"ok": True, **{k: v for k, v in _preheat[pid].items() if k != "task"}}


@app.post("/api/printer/dry")
async def printer_dry(body: dict = Body(...)):
    """Filament trocknen: nur das Bett heizen (Düse kalt), nach der Zeit ausschalten und benachrichtigen. Nie Druckstart."""
    try:
        bed = int(round(float(body.get("bed"))))
        hours = float(body.get("hours"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Bett-Temperatur und Stunden müssen Zahlen sein") from None
    if not DRY_BED[0] <= bed <= DRY_BED[1]:
        raise HTTPException(400, f"Bett zum Trocknen: {DRY_BED[0]} … {DRY_BED[1]} °C")
    if not DRY_HOURS[0] <= hours <= DRY_HOURS[1]:
        raise HTTPException(400, f"Dauer: {DRY_HOURS[0]} … {DRY_HOURS[1]} Stunden")
    dev, _ = _heat_guard()
    try:
        await dev.set_temps({"bed": bed})
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex
    pid = printer.active
    _cancel_preheat(pid)
    secs = hours * 3600
    label = str(body.get("label") or "Filament")[:30]
    msg = f"{queue.label(pid)}: {label} ist fertig getrocknet ({hours:g} h bei {bed} °C Bett). Bett ist aus."
    _preheat[pid] = {"name": "Trocknen", "kind": "dry", "until": time.time() + secs, "minutes": round(secs / 60),
                     "bed": bed, "ready": 0, "chamber_heater": False, "msg": msg,
                     "task": asyncio.create_task(_preheat_timer(pid, dev, secs, msg, bed))}
    _save_preheat()
    log.info("Filament trocknen: Bett %d °C für %g h", bed, hours)
    return {"ok": True, **{k: v for k, v in _preheat[pid].items() if k != "task"}}


@app.post("/api/printer/preheat/off")
async def printer_preheat_off():
    dev, _ = _heat_guard()
    try:
        await dev.set_temps({"nozzle": 0, "bed": 0, "chamber": 0})
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex
    _cancel_preheat(printer.active)
    return {"ok": True}


# ---------------------------------------------------------------- Einrichtung (Hersteller, Drucker, Anbindung)
@app.get("/api/setup/vendors")
def setup_vendors():
    return {"vendors": store.available_vendors(), "selected": store.vendors}


@app.get("/api/setup/printers/{vendor}")
def setup_printers(vendor: str):
    try:
        return store.vendor_printers(vendor)
    except KeyError as ex:
        raise HTTPException(404, str(ex)) from ex


@app.get("/api/printer/types")
def printer_types():
    return PRINTER_TYPES


# ---------------------------------------------------------------- Bambu-Cloud-Anmeldung (Drucken ohne Entwicklermodus)
from . import bambu_cloud as _bcloud  # noqa: E402


async def _bambu_cloud_result(cloud: "_bcloud.BambuCloud") -> dict:
    """Nach erfolgreicher Anmeldung: Token (als Secret speichern), Benutzername und Geräteliste zurückgeben."""
    await cloud.ensure_uid()
    devs, dev_err = [], None
    try:
        devs = await cloud.devices()
    except _bcloud.CloudError as ex:
        dev_err = str(ex)
        log.warning("Bambu-Cloud Geräteliste fehlgeschlagen: %s", ex)
    if not devs and not dev_err:
        log.info("Bambu-Cloud: angemeldet, aber 0 Drucker im Konto gefunden (Benutzer %s, Region %s).",
                 cloud.username or "?", cloud.region)
    return {"status": "ok", "token": cloud.token, "username": cloud.username, "region": cloud.region,
            "devices_error": dev_err,
            "devices": [{"dev_id": d.get("dev_id"), "name": d.get("name"),
                         "model": d.get("dev_model_name") or d.get("dev_product_name") or "",
                         "online": bool(d.get("online"))} for d in devs]}


@app.post("/api/bambu-cloud/login")
async def bambu_cloud_login(body: dict = Body(...)):
    """Schritt 1: mit E-Mail + Passwort am Bambu-Konto anmelden. Verlangt das Konto einen Code,
    kommt status=code_required zurück; dann /api/bambu-cloud/code aufrufen."""
    email, password = (body.get("email") or "").strip(), body.get("password") or ""
    if not email or not password:
        raise HTTPException(400, "Bitte E-Mail und Passwort des Bambu-Kontos eingeben.")
    cloud = _bcloud.BambuCloud(email, body.get("region"))
    try:
        await cloud.login(password)
    except _bcloud.CodeRequired:
        # Der Login-Aufruf selbst verschickt keinen Code – genau EINEN anfordern (Doppel-Klicks fängt die App ab).
        try:
            await cloud.request_code()
        except _bcloud.CloudError:
            pass  # Kein harter Fehler: der Nutzer kann „Code erneut senden" drücken.
        return {"status": "code_required", "region": cloud.region}
    except _bcloud.TfaRequired as ex:
        raise HTTPException(400, str(ex)) from ex
    except _bcloud.CloudError as ex:
        raise HTTPException(400, str(ex)) from ex
    return await _bambu_cloud_result(cloud)


@app.post("/api/bambu-cloud/resend")
async def bambu_cloud_resend(body: dict = Body(...)):
    """Nur auf Wunsch: einen neuen Verifizierungscode per E-Mail anfordern (falls keiner ankam)."""
    email = (body.get("email") or "").strip()
    if not email:
        raise HTTPException(400, "Bitte zuerst die E-Mail eingeben.")
    cloud = _bcloud.BambuCloud(email, body.get("region"))
    try:
        await cloud.request_code()
    except _bcloud.CloudError as ex:
        raise HTTPException(400, str(ex)) from ex
    return {"status": "sent"}


@app.post("/api/bambu-cloud/code")
async def bambu_cloud_code(body: dict = Body(...)):
    """Schritt 2: den per E-Mail erhaltenen Verifizierungscode einlösen."""
    email, code = (body.get("email") or "").strip(), body.get("code") or ""
    if not email or not code:
        raise HTTPException(400, "Bitte den Code aus der E-Mail eingeben.")
    cloud = _bcloud.BambuCloud(email, body.get("region"))
    try:
        await cloud.submit_code(code)
    except _bcloud.CloudError as ex:
        raise HTTPException(400, str(ex)) from ex
    return await _bambu_cloud_result(cloud)


@app.post("/api/printer/test")
async def printer_test(body: dict = Body(...)):
    """Verbindung prüfen, ohne die aktuelle Einstellung zu ändern."""
    cls = PRINTER_CLASSES.get(body.get("type"))
    if not cls or body.get("type") == "none":
        return {"ok": True, "text": "Kein Drucker – nur slicen."}
    if body.get("type") == "sdcp":
        found = await sdcp.discover(1.5)
        hit = next((f for f in found if f.get("ip") == body.get("host")), None)
        return {"ok": bool(hit), "text": f"Gefunden: {hit.get('name')}" if hit else "Drucker nicht gefunden (Suche per Broadcast). Speichern geht trotzdem – die Verbindung wird dann direkt aufgebaut."}
    dev = cls.__new__(cls)
    dev.cfg, dev.ip, dev.data, dev.code, dev._task = body, body.get("host"), {}, 0, None
    try:
        await dev.poll()
        from .printers import STATE_TEXT
        return {"ok": True, "text": f"Verbunden ✔ – {dev.data.get('name') or 'Drucker'}: {STATE_TEXT.get(dev.code, dev.code)}"}
    except Exception as ex:  # noqa: BLE001
        if isinstance(ex, ValueError) and "IPv4" in str(ex):
            return {"ok": False, "text": "Keine Verbindung: Die IP-Adresse ist ungültig. Bitte prüfen (z. B. 192.168.1.50)."}
        return {"ok": False, "text": f"Keine Verbindung: {ex}"}


@app.get("/api/printer/filaments")
async def printer_filaments():
    """Im Drucker eingelegte Filamente (Klipper/Moonraker: Snapmaker U1, Happy Hare, AFC, Spoolman)."""
    dev = printer.get()
    if not getattr(dev, "caps", {}).get("filaments"):
        raise HTTPException(400, "Dieser Drucker meldet keine eingelegten Filamente.")
    try:
        return await dev.filaments()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Drucker hat nicht geantwortet: {ex}") from ex


@app.get("/api/printer/details")
async def printer_details():
    """Alle Infos, die der aktive Drucker über seine Schnittstelle liefert (Abschnitte + Rohdaten)."""
    dev = printer.dev
    if not hasattr(dev, "details"):
        return {"sections": [], "raw": {}}
    try:
        return await dev.details()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex


def _dev_host(dev) -> str:
    from urllib.parse import urlparse
    return urlparse(dev.url).hostname if getattr(dev, "url", None) else str(dev.ip)


@app.get("/api/printer/history")
async def printer_history():
    """Druckverlauf direkt vom Drucker (Elegoo), mit Ergebnis, Fehlergrund und Zeitraffer."""
    dev = printer.dev
    if not hasattr(dev, "history"):
        return []
    try:
        items = await dev.history()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    return [{k: v for k, v in i.items() if k not in ("video_url", "thumb_url")} for i in items]


async def _printer_file_url(task: str, key: str) -> str:
    dev = printer.dev
    if not hasattr(dev, "history"):
        raise HTTPException(404, "Kein Verlauf bei diesem Drucker")
    hit = next((i for i in await dev.history(50) if i.get("id") == task), None)
    url = (hit or {}).get(key) or ""
    if not url:
        raise HTTPException(404, "Nicht vorhanden")
    host = _dev_host(dev)
    if url.startswith(host):
        url = f"http://{url}"
    elif url.startswith("/"):
        url = f"http://{host}{url}"
    elif not url.startswith("http"):
        url = f"http://{host}/{url}"
    # nur vom Drucker selbst laden (keine fremden Adressen)
    from urllib.parse import urlparse
    if urlparse(url).hostname != host:
        raise HTTPException(400, "Adresse gehört nicht zum Drucker")
    return url


@app.get("/api/printer/history/{task}/thumb")
async def printer_history_thumb(task: str):
    url = await _printer_file_url(task, "thumb_url")
    dev = printer.dev
    async with (dev.client(15) if hasattr(dev, "client") else httpx.AsyncClient(timeout=15)) as c:
        r = await c.get(url)
    if r.status_code != 200:
        raise HTTPException(502, "Bild nicht erreichbar")
    return Response(r.content, media_type=_image_type(r.headers.get("content-type")), headers={"Cache-Control": "max-age=86400"})


@app.get("/api/printer/history/{task}/video")
async def printer_history_video(task: str):
    """Zeitraffer-Video vom Drucker durchreichen (zum Ansehen oder Speichern)."""
    url = await _printer_file_url(task, "video_url")
    client = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=8))
    try:
        r = await client.send(client.build_request("GET", url), stream=True)
    except Exception as ex:  # noqa: BLE001
        await client.aclose()
        raise HTTPException(502, f"Video nicht erreichbar: {ex}") from ex

    async def gen():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose()
            await client.aclose()

    headers = {"Content-Disposition": f'inline; filename="zeitraffer-{task[:8]}.mp4"'}
    if r.headers.get("content-length"):
        headers["Content-Length"] = r.headers["content-length"]
    return StreamingResponse(gen(), media_type=r.headers.get("content-type", "video/mp4"), headers=headers)


@app.get("/api/printer/files")
async def printer_files():
    try:
        return await printer.files()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex


@app.post("/api/printer/files/print")
async def printer_file_print(body: dict = Body(...)):
    st = load_state()
    name = str(body["name"]).lstrip("/")
    if printer.get().kind == "sdcp":   # Elegoo meldet „/local/Datei“, startet aber mit dem reinen Namen
        name = name.split("/")[-1]
    if body.get("plate_checked") is not True:
        raise HTTPException(400, "Bitte zuerst bestätigen, dass die Druckplatte leer ist.")
    _not_busy()
    try:
        with queue.starting(printer.active):
            await printer.start_print(name, body.get("leveling", st["leveling"]), body.get("timelapse", st["timelapse"]))
        queue.started()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(400, str(ex)) from ex  # 400 statt 502: Ingress reicht den Klartext-Grund durch
    return {"ok": True}


@app.post("/api/printer/files/delete")
async def printer_file_delete(body: dict = Body(...)):
    try:
        await printer.delete_files(body["names"])
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, str(ex)) from ex
    return {"ok": True}


# Offene Kamera-Weiterleitungen. Der Drucker liefert nur wenige Videoströme gleichzeitig. Verschwindet ein Browser
# ohne Abmelden (z. B. WLAN-Wechsel, Handy schläft), hielt sein alter Strom den Platz bis zum Neustart besetzt.
# Darum gilt: der neueste Zuschauer gewinnt, ältere Ströme werden beendet.
_cam_streams: list[tuple] = []
CAM_MAX = 1


async def _cam_close(h):
    if h in _cam_streams:
        _cam_streams.remove(h)
    r, client = h
    try:
        await r.aclose()
    finally:
        await client.aclose()


async def _cam_open(url: str, first_timeout: float = 6):
    """Strom öffnen und auf das erste Bild-Stück warten. Liefert der Drucker nichts (z. B. 200 ohne Daten),
    gibt es eine Fehlermeldung statt eines schwarzen Kamerabilds ohne Grund."""
    client = httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8))
    r = None
    try:
        r = await client.send(client.build_request("GET", url), stream=True)
        if r.status_code >= 400:
            raise RuntimeError(f"Kamera antwortet mit HTTP {r.status_code}")
        it = r.aiter_raw()
        first = b""
        while not first:
            first = await asyncio.wait_for(it.__anext__(), first_timeout)
        return r, client, it, first
    except BaseException as ex:
        if r is not None:
            await r.aclose()
        await client.aclose()
        if isinstance(ex, StopAsyncIteration):
            raise RuntimeError("Kamera liefert kein Bild (Strom sofort beendet)") from None
        if isinstance(ex, asyncio.TimeoutError):
            raise RuntimeError(f"Kamera liefert {first_timeout:.0f} s lang kein Bild") from None
        raise


async def _cam_connect():
    """Erst direkt am Kamera-Port versuchen (ohne Befehl an den Drucker), sonst Kamera per Befehl einschalten
    und erneut versuchen. Gibt den letzten Fehler im Klartext weiter."""
    while len(_cam_streams) >= CAM_MAX:
        await _cam_close(_cam_streams[0])
    errs = []
    direct = getattr(printer.dev, "direct_video_url", None)
    if direct and direct():
        try:
            return await _cam_open(direct(), 4)
        except Exception as ex:  # noqa: BLE001
            errs.append(f"direkt: {ex}")
    try:
        url = await printer.video_url()
        return await _cam_open(url)
    except Exception as ex:  # noqa: BLE001
        errs.append(str(ex))
    msg = errs[-1]
    log.warning("Kamera nicht verfügbar: %s", " | ".join(errs))
    raise HTTPException(502, msg)


_cam_last_error = {"msg": "", "t": 0.0}


async def _cam_source():
    """Für den Hub: Strom zum aktuell gewählten Drucker öffnen."""
    r, client, it, first = await _cam_connect()
    h = (r, client)
    _cam_streams.append(h)
    return first, it, lambda: _cam_close(h)


_cam_hubs: dict = {}  # Drucker-Verbindung → Hub (nur der des gewählten Druckers läuft)


async def _cam_hub() -> camstream.Hub:
    dev = printer.dev
    hub = _cam_hubs.get(id(dev))
    if hub is None or hub.dev is not dev:
        old = list(_cam_hubs.values())
        _cam_hubs.clear()
        hub = _cam_hubs[id(dev)] = camstream.Hub(_cam_source)
        hub.dev = dev
        for o in old:  # Drucker gewechselt
            await o.stop(final=True)
    return hub


async def _cam_frame(after: int = 0, viewer: str = "") -> tuple[int, bytes]:
    """Neuestes Kamerabild; Fehlergrund merken, sonst zeigt die Oberfläche „getrennt“ ohne Grund."""
    try:
        res = await (await _cam_hub()).frame(after, viewer=viewer)
    except camstream.NotJpeg:
        raise
    except Exception as ex:  # noqa: BLE001
        _cam_last_error.update(msg=str(ex), t=time.time())
        raise HTTPException(502, str(ex)) from ex
    _cam_last_error["msg"] = ""
    return res


# „identity“: Bilder sind schon komprimiert – die gzip-Stufe würde nur Rechenzeit kosten und Bilder zurückhalten
CAM_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no", "Content-Encoding": "identity"}


@app.get("/api/printer/camera")
async def printer_camera():
    """Dauerstrom (Rückfall der Oberfläche und für andere Programme). Beliebig viele Zuschauer teilen sich einen Strom."""
    try:
        n, jpg = await _cam_frame()
    except camstream.NotJpeg:
        return await _cam_passthrough()

    async def gen():
        nonlocal n, jpg
        try:
            while True:
                yield camstream.frame(jpg)
                n, jpg = await _cam_frame(n)
        except (HTTPException, camstream.NotJpeg):  # Strom beendet
            return

    return StreamingResponse(gen(), media_type=camstream.MEDIA_TYPE, headers=CAM_HEADERS)


async def _cam_passthrough():
    """Kein JPEG-Strom: unverändert durchreichen."""
    try:
        r, client, it, first = await _cam_connect()
    except HTTPException as ex:
        _cam_last_error.update(msg=str(ex.detail), t=time.time())
        raise
    h = (r, client)
    _cam_streams.append(h)

    async def gen():
        try:
            yield first
            async for chunk in it:
                yield chunk
        except Exception:  # noqa: BLE001 – Strom wurde beendet
            pass
        finally:
            await _cam_close(h)

    return StreamingResponse(gen(), media_type=r.headers.get("content-type", "multipart/x-mixed-replace"),
                             headers=CAM_HEADERS)


@app.get("/api/printer/camera/frame")
async def printer_camera_frame(after: int = 0, q: int = 0, v: str = ""):
    """Neuestes Bild nach Nummer „after“ (wartet darauf). So holt die Oberfläche das Live-Bild: Bei langsamer Verbindung
    fallen Bilder weg, statt dass sich ein Rückstand aufbaut. q=1/2: kleineres Bild. v: Kennung des Zuschauers."""
    try:
        n, jpg = await _cam_frame(after, v[:40])
    except camstream.NotJpeg as ex:
        raise HTTPException(415, str(ex)) from ex
    if q in (1, 2):
        jpg = await (await _cam_hub()).small(n, jpg, q)
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Frame": str(n)})


async def _cam_snapshot() -> bytes:
    """Einzelbild (z. B. „Platte leer?“). Läuft das Live-Bild, ein garantiert NEUES Bild daraus nehmen – der Drucker hat meist
    nur einen Kamera-Platz, ein zweiter Strom würde das Live-Bild abwürgen."""
    hub = await _cam_hub()
    if hub.task is not None and hub.jpg is not None:
        try:
            return (await hub.frame(hub.n, 5))[1]
        except Exception:  # noqa: BLE001 – dann einzeln versuchen
            await hub.stop()
    for h in list(_cam_streams):
        await _cam_close(h)
    return await queue.snapshot()


async def _snap_for(pid: str) -> bytes:
    """Bild für die Meldung nach der ersten Schicht: Beim aktiven Drucker das laufende Live-Bild mitnutzen."""
    return await (_cam_snapshot() if pid == printer.active else queue.snapshot(pid))


queue.snap = _snap_for
queue.first_layer_on = lambda: load_state().get("first_layer", True)
queue.done_photo_on = lambda: load_state().get("done_photo", True)
queue.notify_to = lambda: load_state().get("notify_service") or ""


@app.get("/api/notify")
async def notify_targets():
    """Handys mit der Home-Assistant-App (notify.mobile_app_…) und der gerade benutzte Dienst."""
    try:
        domains = await HA().get("/services")
        phones = sorted(f"notify.{n}" for d in domains if d.get("domain") == "notify"
                        for n in d.get("services", {}) if n.startswith("mobile_app_"))
    except Exception:  # noqa: BLE001 – ohne HA gibt es keine Auswahl
        phones = []
    return {"phones": phones, "current": queue._service()}


@app.post("/api/notify/test")
async def notify_test():
    """Probe-Meldung mit dem aktuellen Kamerabild an das gewählte Handy."""
    if not queue._service().startswith("notify.mobile_app_"):
        raise HTTPException(400, "Bitte zuerst ein Handy auswählen.")
    img = await queue.photo(queue.pid())
    if not await queue.notify("Orca Mobile: Test", "So kommt die Meldung, wenn ein Druck fertig ist.", img):
        raise HTTPException(502, "Home Assistant hat die Meldung nicht angenommen.")
    return {"photo": bool(img)}


@app.get("/api/printer/camera/error")
def printer_camera_error():
    """Grund, warum die Kamera zuletzt nicht ging (für die Meldung in der App – ein Bild kann keinen Text zeigen)."""
    return {"error": _cam_last_error["msg"] if time.time() - _cam_last_error["t"] < 120 else ""}


@app.post("/api/printer/reconnect")
async def printer_reconnect():
    """Von der Weboberfläche nach Netzwechsel/Aufwachen: hängt die Verbindung zum Drucker, neu verbinden."""
    dev = printer.dev
    if hasattr(dev, "reconnect") and not (dev.connected and time.time() - getattr(dev, "_last_rx", 0) < 15):
        dev.reconnect()
    return {"ok": True}


# ---------------------------------------------------------------- Warteschlange (nie Autostart)
async def _upload_and_start(jid: str, pid: str | None = None):
    dev = printer.get(pid)
    j = _job(jid)
    name = _gcode_name(j)
    upload_progress.clear()
    upload_progress.update({"job": jid, "file": name, "progress": 0.0, "state": "lädt hoch"})
    await dev.upload(j.folder / "result.gcode", name, lambda p: upload_progress.update(progress=p))
    st = load_state()
    queue.still_free(pid)
    await dev.start_print(name, _leveling(j, st["leveling"]), st["timelapse"])
    queue.started(pid)
    upload_progress["state"] = "Druck gestartet"
    queue.log_start(j, "warteschlange", pid, name)


def _queue_printer(body: dict) -> str | None:
    pid = body.get("printer")
    if pid and (not isinstance(pid, str) or pid not in printer.devices):
        raise HTTPException(400, "Diesen Drucker gibt es nicht")
    return pid or None


@app.get("/api/queue")
def queue_state():
    return queue.state() | {"printer_idle": queue.printer_idle()}


@app.post("/api/queue/cleared")
def queue_cleared(body: dict = Body(default={})):
    """Erinnerung „Bitte Platte abräumen“ abhaken. Startet nichts, vor jedem Druck wird weiter gefragt."""
    queue.cleared(_queue_printer(body))
    return queue.state()


@app.post("/api/queue/rate")
def queue_rate(body: dict = Body(...)):
    """„Wie ist der Druck geworden?“ {id, ok: true|false|null, problem}. Ändert keine Einstellungen."""
    ok, problem, fil = body.get("ok"), body.get("problem") or "", body.get("fil")
    if not isinstance(ok, (bool, type(None))) or problem not in PROBLEMS or type(fil) not in (int, type(None)):
        raise HTTPException(400, "Bewertung unverständlich")
    pid = _queue_printer(body)
    try:
        queue.rate(pid, str(body.get("id")), ok, problem, fil)
    except ValueError as ex:
        raise HTTPException(404, str(ex)) from ex
    return queue.state()


@app.post("/api/queue/first-layer-seen")
def queue_first_layer_seen(body: dict = Body(default={})):
    """„Passt“ nach der ersten Schicht: Rückfrage unter „Gerät“ ausblenden."""
    queue.first_layer_seen(_queue_printer(body))
    return queue.state()


@app.post("/api/queue")
def queue_add(body: dict = Body(...)):
    try:
        queue.add(body["jobs"], _queue_printer(body))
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
        res = await queue.confirm_and_start(_upload_and_start, body.get("plate_checked"), _queue_printer(body))
    except (ValueError, RuntimeError) as ex:
        raise HTTPException(400, str(ex)) from ex
    return queue.state() | res


@app.get("/api/printer/snapshot")
async def printer_snapshot():
    try:
        jpg = await _cam_snapshot()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/printer/plate-check")
async def printer_plate_check():
    # Drucker ohne Kamera (z. B. Bambu) können nicht automatisch prüfen – kein Fehler, nur Hinweis.
    if not printer.caps.get("camera"):
        return {"similarity": None, "looks_empty": None, "no_camera": True}
    try:
        jpg = await _cam_snapshot()
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return queue.compare(jpg) or {"similarity": None, "looks_empty": None}


@app.post("/api/printer/reference")
async def printer_reference():
    try:
        queue.save_reference(await _cam_snapshot())
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Kamerabild nicht verfügbar: {ex}") from ex
    return {"ok": True}


@app.get("/api/stats")
def stats():
    return queue.stats()


# ---------------------------------------------------------------- Energie & Steckdose (über Home Assistant)
def _epid(pid: str | None) -> str:
    pid = pid or printer.active
    if not pid or pid not in printer.devices:
        raise HTTPException(404, "Kein Drucker ausgewählt")
    return pid


# ---------------------------------------------------------------- Filamentspulen (Restmenge)
@app.get("/api/spools")
def spools_get():
    return {"spools": spools.items}


@app.post("/api/spools")
def spools_new(body: dict = Body(...)):
    try:
        return spools.put(body)
    except (ValueError, TypeError) as ex:
        raise HTTPException(400, str(ex)) from ex


@app.put("/api/spools/{sid}")
def spools_put(sid: str, body: dict = Body(...)):
    try:
        return spools.put(body, sid)
    except LookupError as ex:
        raise HTTPException(404, str(ex)) from ex
    except (ValueError, TypeError) as ex:
        raise HTTPException(400, str(ex)) from ex


@app.delete("/api/spools/{sid}")
def spools_del(sid: str):
    spools.remove(sid)
    return {"ok": True}


@app.get("/api/humidity")
async def humidity_get():
    cfg = load_state().get("humidity") or {}
    if not energy.ha.available:
        return {"ha": False, "boxes": [], "cfg": cfg}
    try:
        return await humidity_overview(energy.ha, cfg) | {"cfg": cfg}
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Home Assistant nicht erreichbar: {ex}") from ex


@app.get("/api/humidity/history/{index}")
async def humidity_hist(index: int):
    try:
        return await humidity_history(energy.ha, load_state().get("humidity") or {}, index)
    except LookupError as ex:
        raise HTTPException(404, str(ex)) from ex
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Verlauf aus Home Assistant nicht lesbar: {ex}") from ex


@app.get("/api/humidity/entities")
async def humidity_ents():
    try:
        return await humidity_entities(energy.ha)
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Home Assistant nicht erreichbar: {ex}") from ex


@app.put("/api/humidity/config")
@state_locked
def humidity_config(body: dict = Body(...)):
    boxes = []
    for b in (body.get("boxes") or [])[:20]:
        h, t = str(b.get("humidity") or "").strip(), str(b.get("temp") or "").strip()
        if not h.startswith("sensor.") or (t and not t.startswith("sensor.")):
            raise HTTPException(400, "Ungültiger Sensor")
        boxes.append({"name": str(b.get("name") or "").strip()[:40], "humidity": h, "temp": t})
    try:
        warn, bad = float(body.get("warn", 30)), float(body.get("bad", 45))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ungültige Grenzwerte") from None
    st = load_state()
    st["humidity"] = {"boxes": boxes, "warn": max(1, min(99, warn)), "bad": max(1, min(100, bad))}
    save_state(st)
    return {"ok": True}


@app.get("/api/energy")
async def energy_overview(pid: str | None = None):
    return await energy.overview(_epid(pid))


@app.get("/api/energy/entities")
async def energy_entities():
    try:
        return await energy.entities() | {"blueprints": await energy.blueprints(force=True)}
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Home Assistant nicht erreichbar: {ex}") from ex


@app.get("/api/energy/history")
async def energy_history(pid: str | None = None, hours: float = 24):
    try:
        return await energy.power_history(_epid(pid), max(1.0, min(hours, 24 * 7)))
    except HTTPException:
        raise
    except Exception as ex:  # noqa: BLE001
        raise HTTPException(502, f"Verlauf aus Home Assistant nicht lesbar: {ex}") from ex


@app.put("/api/energy/config")
@state_locked
def energy_config(body: dict = Body(...)):
    pid = _epid(body.get("pid"))
    st = load_state()
    en = dict(st.get("energy") or {})
    prs = dict(en.get("printers") or {})

    def ent(k, prefixes):
        v = str(body.get(k) or "").strip()
        if v and not v.startswith(prefixes):
            raise HTTPException(400, f"Ungültige Entität für „{k}“: {v}")
        return v

    def num(k, lo, hi, d):
        try:
            return max(lo, min(hi, float(body.get(k, d))))
        except (TypeError, ValueError):
            raise HTTPException(400, f"Ungültiger Wert für „{k}“") from None

    prs[pid] = {"switch": ent("switch", ("switch.", "input_boolean.")), "power": ent("power", ("sensor.",)),
                "energy": ent("energy", ("sensor.",)), "auto_off": bool(body.get("auto_off")),
                "off_delay": num("off_delay", 5, 24 * 60, 60), "off_temp": num("off_temp", 30, 120, 50),
                "standby_w": num("standby_w", 1, 200, 10)}
    en["printers"] = prs
    if "price" in body:
        en["price"] = num("price", 0, 5, 0)
    st["energy"] = en
    save_state(st)
    energy.live.pop(pid, None)
    return {"ok": True}


@app.post("/api/energy/switch")
async def energy_switch(body: dict = Body(...)):
    pid = _epid(body.get("pid"))
    try:
        return await energy.switch(pid, bool(body.get("on")), bool(body.get("force")))
    except ValueError as ex:
        raise HTTPException(409, str(ex)) from ex
    except httpx.HTTPError as ex:
        raise HTTPException(502, f"Home Assistant hat nicht geschaltet: {ex}") from ex


@app.post("/api/energy/skip")
def energy_skip(body: dict = Body(...)):
    energy.skip_auto_off(_epid(body.get("pid")), bool(body.get("skip", True)))
    return {"ok": True}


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
           "name": f"Kalibrierung {dict(temp='Temperatur', flow='Fluss', pa='Pressure Advance', retract='Rückzug', maxflow='Max. Volumenstrom')[kind]}",
           "overrides": {"process": plan["process"], "machine": plan.get("machine", {})},
           "calib": plan["post"]}
    job = slicer.start(req, models)
    return {"job": job.to_dict(), "legend": plan["legend"], "ask": plan["ask"], "apply": plan["apply"], "kind": kind}


@app.post("/api/calib-apply")
def calib_apply(body: dict = Body(...)):
    """Übernimmt einen Kalibrierwert ins Filamentprofil (Systemprofil -> eigenes Profil „… (kalibriert)“).

    dry=true: ändert nichts, liefert nur Alt-/Neuwert und Zielprofil (für die Bestätigung in der App).
    Vor dem Überschreiben eines eigenen Profils wird einmalig eine Sicherung „… (vor Kalibrierung)“ angelegt.
    """
    name, key, value = body["filament"], body["key"], body["value"]
    det = store.detail("filament", name)
    target = name if not det["system"] else f"{name} (kalibriert)"
    inherits = det["inherits"] if not det["system"] else name
    try:
        cur = store.detail("filament", target)["values"] if target != name else det["values"]
    except KeyError:
        cur = det["values"]
    old = cur.get(key)
    old = old[0] if isinstance(old, list) and old else old
    if body.get("dry"):
        return {"name": target, "old": old, "new": value, "backup": target != name or not det["system"]}
    backup = None
    if target != name or not det["system"]:
        try:
            store.detail("filament", target)
            backup = f"{target} (vor Kalibrierung)"
            try:
                store.detail("filament", backup)  # bestehende Sicherung = echtes Original, nicht überschreiben
            except KeyError:
                store.save_user("filament", backup, inherits, dict(cur), load_state().get("machine"))
        except KeyError:
            backup = None  # Zielprofil neu: Original ist das Systemprofil
    vals = dict(cur)
    vals[key] = [str(value)]
    if key == "pressure_advance":
        vals["enable_pressure_advance"] = ["1"]
    store.save_user("filament", target, inherits, vals, load_state().get("machine"))
    return {"name": target, "old": old, "backup": backup}


# ---------------------------------------------------------------- Einstellungen als Text (für KI)
def _sel_check(body: dict):
    if not body.get("machine") or not body.get("process"):
        raise HTTPException(400, "Drucker- und Prozessprofil fehlen")


def _plate_parts(objects) -> list[dict]:
    """Kennzahlen der Teile auf der Platte (Maße, Volumen, Auflage, Überhänge) aus den geladenen Modellen."""
    out = []
    for o in (objects or [])[:60]:
        if not isinstance(o, dict) or o.get("id") not in models:
            continue
        mesh = models[o["id"]]
        mat = np.array(o["matrix"], dtype=np.float64).reshape(4, 4).T
        info = settings_text.part_info(mesh, mat, o)
        if o.get("name"):
            info["name"] = str(o["name"])[:80]
        out.append(info)
    return out


@app.post("/api/settings-text/export")
def settings_text_export(body: dict = Body(...)):
    """Aktuelle Slice-Einstellungen als Markdown-Text (Auswahl, Teile, Abweichungen, alle Werte). Ohne Zugangsdaten."""
    _sel_check(body)
    text = settings_text.export_text(store, META, body, parts=_plate_parts(body.get("objects")),
                                     purpose=str(body.get("purpose") or ""))
    name = "Orca-Einstellungen " + re.sub(r"[^\w\- ]", "_", body["process"])[:40]
    res = _save_export(text.encode("utf-8"), name, "txt")
    return {"text": text, **res}


@app.post("/api/jobs/{jid}/settings-text")
def job_settings_text(jid: str, body: dict = Body(default={})):
    """Einstellungen genau dieses Slice (wie Orca sie benutzt hat) + Teile + Ergebnis als Text."""
    import gzip
    j = _job(jid)
    f = j.folder / "settings.json.gz"
    if not f.exists():
        raise HTTPException(404, "Für diesen Slice sind keine Einstellungen gespeichert (älter als Beta 0.8.4-beta.58 oder fertiger G-Code) – bitte neu slicen.")
    snap = json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
    sel = snap["sel"]
    text = settings_text.export_text(store, META, sel, sections=settings_text.sections_saved(store, snap),
                                     parts=snap.get("parts"), purpose=str((body or {}).get("purpose") or ""),
                                     result={**(j.result or {}), "name": j.name})
    res = _save_export(text.encode("utf-8"), "Orca-Slice " + re.sub(r"[^\w\- ]", "_", j.name)[:40], "txt")
    return {"text": text, **res}


@app.post("/api/settings-text/parse")
def settings_text_parse(body: dict = Body(...)):
    """Text (Export oder KI-Antwort) lesen und Unterschiede zur aktuellen Auswahl liefern – übernimmt noch nichts."""
    _sel_check(body)
    text = body.get("text") or ""
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, "Kein Text eingefügt")
    if len(text) > 2_000_000:
        raise HTTPException(400, "Text zu lang (max. 2 MB)")
    parsed = settings_text.parse_text(text, META)
    ov = body.get("overrides") or {}
    cur = {}
    for t, name in (("process", body["process"]), ("filament", body.get("filament") or ""), ("machine", body["machine"])):
        try:
            cur[t] = {**store.resolve(t, name), **(ov.get(t) or {})} if name else {}
        except KeyError:
            cur[t] = dict(ov.get(t) or {})
    cur["parts"] = [p for p in (body.get("parts") or []) if isinstance(p, dict)]
    res = settings_text.diff(parsed, cur, META)
    res.update(unknown=parsed["unknown"], secret=parsed["secret"], head=parsed["head"])
    return res


# ---------------------------------------------------------------- Oberfläche
@app.middleware("http")
async def static_no_cache(request, call_next):
    """Oberfläche (JS/CSS/HTML) nie ungeprüft aus dem Handy-Cache nehmen. Ohne diese Angabe hielt die
    Android-WebView nach einem Add-on-Update tagelang die alte Oberfläche fest. Mit ETag kostet die
    Prüfung kaum etwas (304, wenn unverändert)."""
    resp = await call_next(request)
    if request.method == "GET" and not request.url.path.startswith("/api/") and "cache-control" not in resp.headers:
        resp.headers["Cache-Control"] = "no-cache"
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


def _csp() -> str:
    """Nur eigene Skripte erlauben: Selbst wenn fremder Text (Dateiname, Teilname) als HTML durchrutscht, läuft darin nichts."""
    html = (APP_DIR / "static/index.html").read_text(encoding="utf-8")
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)
    ok = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()}'" for x in inline)
    return f"script-src 'self' {ok}; object-src 'none'; base-uri 'self'"


INDEX_HEADERS = {"Cache-Control": "no-cache", "Content-Security-Policy": _csp()}


@app.get("/index.html")
@app.get("/")
def index():
    return FileResponse(APP_DIR / "static/index.html", headers=INDEX_HEADERS)


app.mount("/", StaticFiles(directory=APP_DIR / "static"), name="static")


@app.exception_handler(Exception)
async def all_errors(_req, ex):
    return _error_response(ex)
