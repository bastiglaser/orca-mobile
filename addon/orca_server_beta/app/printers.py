"""Drucker-Anbindungen. Alle liefern dieselbe Schnittstelle wie sdcp.Printer (Elegoo):
summary(), upload(), start_print(), files(), delete_files(), video_url(), action(), connected, ip.

Zustandscodes wie beim Elegoo-SDCP, damit Warteschlange und Fertig-Erkennung für alle gleich arbeiten:
0 Bereit · 13 Druckt · 6 Pausiert · 9 Fertig · 8 Abgebrochen/Gestoppt · 16 Heizt auf
"""
from __future__ import annotations

import asyncio
import ftplib
import json
import logging
import re
import ssl
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from .shape import VALUE, fit
from . import bambu, bambu_cloud, bambu_sign, sdcp

log = logging.getLogger("orca")

# ---------------------------------------------------------------- Achsen von Hand bewegen (Tasten beim Kamerabild)
# Zweck: nach dem Druck gelöste Teile mit dem Kopf vorsichtig von der Platte schieben, ohne zum Drucker zu gehen.
# Sicherheit: nur kleine feste Schritte, langsam, eine Bewegung nach der anderen, nie während eines Drucks.
MOVE_STEPS = (0.1, 1.0, 10.0)
MOVE_F_XY, MOVE_F_Z = 1200, 300          # mm/min: 20 mm/s waagrecht, 5 mm/s senkrecht
BUSY_CODES = {1, 2, 5, 6, 7, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22}  # Druck läuft/pausiert/startet (SDCP-Zustandscodes)
Z_MIN = 0.2                              # Z nie tiefer als 0,2 mm fahren (Düse nicht aufs Bett)


def check_move(axis: str, dist) -> tuple[str, float]:
    """Achse und Weg prüfen: nur X/Y/Z und die festen Schritte ±0,1/1/10 mm."""
    axis = str(axis or "").upper()
    if axis not in ("X", "Y", "Z"):
        raise ValueError("Achse muss X, Y oder Z sein")
    try:
        d = float(dist)
    except (TypeError, ValueError):
        raise ValueError("Weg muss eine Zahl sein") from None
    if round(abs(d), 3) not in MOVE_STEPS:
        raise ValueError("Erlaubt sind nur Schritte von 0,1 / 1 / 10 mm")
    return axis, d


def gcode_move(axis: str, dist: float) -> str:
    """Relativ fahren und danach wieder absolut – langsam."""
    f = MOVE_F_Z if axis == "Z" else MOVE_F_XY
    return f"G91\nG1 {axis}{dist:g} F{f}\nG90"


def parse_coord(c) -> list[float] | None:
    """„x,y,z“ (SDCP) bzw. Liste → [x, y, z]."""
    try:
        v = [float(x) for x in (c.split(",") if isinstance(c, str) else c)][:3]
        return v if len(v) == 3 else None
    except (TypeError, ValueError, AttributeError):
        return None


def _klipper_err(text: str) -> str:
    t = text or ""
    if "home" in t.lower():
        return "Achse noch nicht referenziert – erst „🏠 X/Y“ tippen"
    if "out of range" in t.lower() or "move out" in t.lower():
        return "Ziel liegt außerhalb des Druckbereichs"
    return t[:200] or "Drucker hat abgelehnt"

# ---------------------------------------------------------------- Temperaturen von Hand / Vorheizen (ASA, ABS)
TEMP_MAX = {"nozzle": 300, "bed": 110, "chamber": 60}   # °C, 0 = aus
# ASA/ABS verzieht sich ohne warmen Bauraum. Der CC hat keine Bauraumheizung: das Bett (100 °C) wärmt den geschlossenen
# Raum. „ready“ = Bauraumtemperatur, ab der es sich lohnt zu starten. Düse bleibt kalt (kein Nachtropfen beim Warten).
PREHEAT = {"asa_abs": {"bed": 100, "nozzle": 0, "chamber": 45, "ready": 40, "minutes": 30,
                       "name": "ASA/ABS"}}
SOAK_MINUTES = (10, 15, 20, 30, 45, 60)
# Filament trocknen auf dem Heizbett (Spule unter Deckel/Box aufs Bett). Richtwerte Bett-°C und Stunden je Material.
DRY_PRESETS = {"pla": (50, 5), "petg": (65, 6), "tpu": (55, 6), "abs_asa": (80, 5), "pa": (80, 8), "pc": (80, 6)}
DRY_BED = (40, 100)      # °C, erlaubter Bereich
DRY_HOURS = (1, 12)      # Stunden


def check_temps(body: dict) -> dict:
    """Zieltemperaturen prüfen: nur Düse/Bett/Raum, ganze Zahlen 0 … Höchstwert."""
    out = {}
    for k, mx in TEMP_MAX.items():
        if body.get(k) is None or body.get(k) == "":
            continue
        try:
            v = float(body[k])
        except (TypeError, ValueError):
            raise ValueError(f"{k}: Temperatur muss eine Zahl sein") from None
        if not 0 <= v <= mx:
            raise ValueError(f"{ {'nozzle': 'Düse', 'bed': 'Bett', 'chamber': 'Raum'}[k] } darf 0 … {mx} °C sein")
        out[k] = int(round(v))
    if not out:
        raise ValueError("Keine Temperatur angegeben")
    return out


def check_control(body: dict):
    """Direkte Steuerung (Temperaturen, Tempo): nur Werte im üblichen Bereich an den Drucker geben."""
    for k, lo, hi, name in (("TargetTempNozzle", 0, 350, "Düse"), ("TempTargetNozzle", 0, 350, "Düse"),
                            ("TargetTempHotbed", 0, 130, "Bett"), ("TempTargetHotbed", 0, 130, "Bett"),
                            ("PrintSpeedPct", 10, 300, "Tempo")):
        if body.get(k) is None:
            continue
        try:
            ok = lo <= float(body[k]) <= hi
        except (TypeError, ValueError):
            ok = False
        if not ok:
            raise ValueError(f"{name}: erlaubt sind {lo} … {hi}")


STATE_TEXT = {0: "Bereit", 6: "Pausiert", 8: "Abgebrochen", 9: "Fertig", 13: "Druckt", 16: "Heizt auf", -1: "Fehler"}

TYPES = {
    "sdcp": {"name": "Elegoo (Centauri Carbon, SDCP)", "fields": ["host"], "discover": True},
    "moonraker": {"name": "Klipper / Moonraker (Voron, Creality K1/K2, Sovol, Qidi …)", "fields": ["host", "api_key"]},
    "octoprint": {"name": "OctoPrint", "fields": ["host", "api_key"]},
    "prusalink": {"name": "PrusaLink (Prusa MK4/MK3.9/XL/Mini/Core One)", "fields": ["host", "user", "password"]},
    "bambu": {"name": "Bambu Lab im LAN-Modus (X1, P1, A1, H2 …) – Test", "fields": ["host", "user", "password"]},
    "bambu_cloud": {"name": "Bambu Lab über Cloud-Konto (ohne Entwicklermodus) – Test", "fields": ["cloud"]},
    "none": {"name": "Kein Drucker – nur slicen und G-Code herunterladen", "fields": []},
}


class _FileBody:
    """Datei stückweise senden. Lässt sich mehrmals lesen: Lehnt der Drucker die Anmeldung zuerst ab, geht sie noch einmal raus."""

    def __init__(self, path: Path):
        self.path = path

    async def __aiter__(self):
        with open(self.path, "rb") as f:
            while chunk := await asyncio.to_thread(f.read, 1 << 18):
                yield chunk


def base_url(host: str, default_port: int | None = None) -> str:
    h = (host or "").strip().rstrip("/")
    if not h:
        return ""
    if not h.startswith("http"):
        h = "http://" + h
    if default_port and h.count(":") == 1:  # kein Port angegeben
        h += f":{default_port}"
    return h


def _num(v, unit="", nd=0):
    if v is None or isinstance(v, bool):
        return v
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return f"{f:.{nd}f}{(' ' + unit) if unit else ''}"


def _pct(v):
    """Lüfter/Faktor 0…1 → „55 %“."""
    return None if v is None else f"{round(float(v) * 100)} %"


def _sec(title: str, rows: list) -> dict | None:
    """Abschnitt für die Drucker-Details; leere Werte fallen weg."""
    rows = [[k, v if not isinstance(v, (list, dict)) else ", ".join(map(str, v)) if isinstance(v, list) else str(v)]
            for k, v in rows if v not in (None, "", [], {})]
    return {"title": title, "rows": rows} if rows else None


def _secs(*xs) -> list:
    return [x for x in xs if x]


def http_reason(status: int, text: str = "") -> str:
    """Ablehnung des Druckers in verständlichen Worten (statt „Client error 409 for url …“)."""
    if status in (401, 403):
        return "Zugang abgelehnt – API-Schlüssel bzw. Benutzer und Passwort prüfen."
    if status == 404:
        return "Am Drucker nicht gefunden – gibt es die Datei noch, stimmen Adresse und Anbindung?"
    if status == 409:
        return "Das geht am Drucker gerade nicht – druckt er noch oder ist er nicht bereit?"
    if status == 507:
        return "Speicher am Drucker voll – bitte alte Dateien löschen."
    try:
        d = json.loads(text)
        err = d.get("error") or d.get("detail") or d.get("title") or ""
        text = str(err.get("message") if isinstance(err, dict) else err)
    except (ValueError, AttributeError):
        text = "" if "<" in text else text
    return f"Drucker meldet einen Fehler ({status})" + (f": {text[:200]}" if text else ".")


def _ok(r: httpx.Response) -> httpx.Response:
    if r.status_code >= 400:
        raise RuntimeError(http_reason(r.status_code, r.text))
    return r


class _Client(httpx.AsyncClient):
    async def send(self, *a, **k):
        try:
            return await super().send(*a, **k)
        except httpx.TimeoutException as ex:
            raise RuntimeError("Drucker antwortet nicht (Zeit abgelaufen) – ist er eingeschaltet und im WLAN?") from ex
        except httpx.TransportError as ex:
            raise RuntimeError("Drucker nicht erreichbar – ist er eingeschaltet, stimmen IP-Adresse und Port?") from ex


class _HttpPrinter:
    """Gemeinsame Basis: Status alle 3 s abfragen, Codes 9/8 bleiben stehen, bis ein neuer Druck startet."""
    kind = ""
    caps = {"files": True, "camera": False, "light": False, "fans": False, "temps": True, "discover": False}

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.ip = cfg.get("host") or None
        self.connected = False
        self.last_error = ""
        self.updated = 0.0
        self.data: dict = {}
        self.code = 0
        self._task: asyncio.Task | None = None
        if self.ip:
            self._task = asyncio.create_task(self._loop())

    def close(self):
        if self._task:
            self._task.cancel()

    def client(self, timeout=10) -> httpx.AsyncClient:
        return _Client(timeout=timeout, headers=self.headers(), auth=self.auth())

    def headers(self) -> dict:
        return {}

    def auth(self):
        return None

    async def _loop(self):
        while True:
            try:
                await self.poll()
                self.connected, self.last_error, self.updated = True, "", time.time()
            except asyncio.CancelledError:
                raise
            except (ValueError, KeyError, TypeError, AttributeError):
                self.connected, self.last_error = False, "Unerwartete Antwort – ist die richtige Anbindung gewählt und stimmt die Adresse?"
            except Exception as ex:  # noqa: BLE001
                self.connected, self.last_error = False, str(ex)
            await asyncio.sleep(3)

    def _set_code(self, new: int):
        # Fertig/Abgebrochen nicht sofort mit „Bereit“ überschreiben – die Warteschlange braucht den Übergang
        if new == 0 and self.code in (9, 8):
            return
        self.code = new

    def summary(self) -> dict:
        d = self.data
        return {"ip": self.ip, "connected": self.connected, "error": self.last_error, "updated": self.updated,
                "type": self.kind, "caps": self.caps,
                "name": d.get("name") or TYPES[self.kind]["name"].split(" (")[0], "firmware": d.get("firmware"),
                "state": STATE_TEXT.get(self.code, str(self.code)), "state_code": self.code,
                "current_status": [0], "filename": d.get("filename"), "progress": d.get("progress"),
                "layer": d.get("layer"), "layers": d.get("layers"),
                "ticks": d.get("elapsed"), "total_ticks": d.get("total"), "speed_pct": d.get("speed_pct"),
                "nozzle": d.get("nozzle"), "nozzle_target": d.get("nozzle_target"),
                "nozzles": d.get("nozzles"),
                "bed": d.get("bed"), "bed_target": d.get("bed_target"), "chamber": d.get("chamber"),
                "fans": None, "light": None, "z_offset": None, "coord": d.get("coord"), "raw": {}}

    async def video_url(self) -> str:
        raise RuntimeError("Für diesen Drucker ist keine Kamera eingerichtet.")

    async def details(self) -> dict:
        """Alles, was der Drucker über seine Schnittstelle meldet: Abschnitte (Text) + Rohdaten.
        Unterklassen holen mehr; hier nur die Werte aus der Statusabfrage."""
        return {"sections": [], "raw": {"status": self.data}}

    async def _get_json(self, c, path: str, **params):
        """GET → JSON, Fehler ergeben None (manche Endpunkte gibt es nicht bei jeder Version)."""
        try:
            r = await c.get(f"{self.url}{path}", params=params or None)
            return r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            return None

    async def action(self, action: str, body: dict):
        if action == "refresh":
            await self.poll()
            return {"ok": True}
        if action == "control":
            return await self.control(body)
        fn = {"pause": self.pause, "resume": self.resume, "stop": self.stop}.get(action)
        if not fn:
            raise RuntimeError("Diese Aktion gibt es für diesen Drucker nicht.")
        await fn()
        return {"ok": True}

    async def control(self, body: dict):
        raise RuntimeError("Wird für diesen Drucker nicht unterstützt.")

    async def set_temps(self, temps: dict):
        raise RuntimeError("Temperaturen setzen wird für diesen Drucker nicht unterstützt.")

    async def move(self, axis: str, dist: float):
        raise RuntimeError("Bewegen wird für diesen Drucker nicht unterstützt.")

    async def home(self, axes: str):
        raise RuntimeError("Referenzfahrt wird für diesen Drucker nicht unterstützt.")


# ---------------------------------------------------------------- Klipper / Moonraker
def _hex(v) -> str | None:
    """Farbe in #rrggbb: Zahl (RGB/ARGB), „3366CC“, „#3366CC80“ (RGBA) – sonst None."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return f"#{int(v) & 0xFFFFFF:06x}"
    t = str(v).strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", t):
        return "#" + t[:6].lower()
    return None


def _empty(i: int) -> dict:
    return {"index": i, "type": "", "sub": "", "vendor": "", "color": None, "name": "", "remaining_g": None, "spool_id": None}


def _merge_slot(slots: list, idx: int, data: dict):
    s = next((x for x in slots if x["index"] == idx), None)
    if s is None:
        s = _empty(idx)
        slots.append(s)
    s.update({k: v for k, v in data.items() if v not in (None, "")})


def _at(v, i):
    """Eintrag i aus Liste oder Dict (Schlüssel als Text oder Zahl)."""
    if isinstance(v, list):
        return v[i] if i < len(v) else None
    if isinstance(v, dict):
        return v.get(str(i), v.get(i))
    return None


def parse_filaments(st: dict) -> tuple[list, str]:
    """Filamente je Kopf/Kanal aus den Klipper-Objekten lesen (ohne Spoolman)."""
    slots: list = []
    # Snapmaker U1 (Extended Firmware): print_task_config hat Listen je Kanal (zuverlässig, auch ohne RFID).
    # filament_detect.info nur als Ersatz – ohne RFID-Etikett stehen dort Platzhalter wie „NONE“.
    ptc = st.get("print_task_config") or {}
    fd = (st.get("filament_detect") or {}).get("info")
    bad = ("", "NONE", "UNKNOWN", "-")
    clean = lambda v: "" if v is None or str(v).strip().upper() in bad else str(v).strip()  # noqa: E731
    if ptc.get("filament_type") or fd:
        use_ptc = bool(ptc.get("filament_type"))
        n = len(ptc["filament_type"]) if use_ptc else (len(fd) if isinstance(fd, (list, dict)) else 0)
        for i in range(n):
            if use_ptc:
                if _at(ptc.get("filament_exist"), i) is False:
                    continue
                typ = clean(_at(ptc.get("filament_type"), i))
                data = {"sub": clean(_at(ptc.get("filament_sub_type"), i)), "vendor": clean(_at(ptc.get("filament_vendor"), i)),
                        "color": _hex(_at(ptc.get("filament_color_rgba"), i))}
                sid = _at(ptc.get("filament_spool_id"), i)
                if isinstance(sid, int) and sid > 0:
                    data["spool_id"] = sid
            else:
                d = _at(fd, i) or {}
                typ = clean(d.get("MAIN_TYPE"))
                rgb = d.get("RGB_1") if d.get("RGB_1") not in (None, 0, -1) else None
                data = {"sub": clean(d.get("SUB_TYPE")), "vendor": clean(d.get("VENDOR")),
                        "color": _hex(rgb) or _hex(d.get("ARGB_COLOR"))}
            if typ:
                _merge_slot(slots, i, {"type": typ, **data})
        return slots, "Snapmaker"
    # Happy Hare: Werkzeug k → Gate ttg_map[k]
    mmu = st.get("mmu") or {}
    if mmu.get("gate_material"):
        ttg = mmu.get("ttg_map") or list(range(len(mmu["gate_material"])))
        for tool, gate in enumerate(ttg):
            if gate is None or gate < 0:
                continue
            typ = _at(mmu.get("gate_material"), gate) or ""
            if not typ:
                continue
            sid = _at(mmu.get("gate_spool_id"), gate)
            _merge_slot(slots, tool, {"type": str(typ), "color": _hex(_at(mmu.get("gate_color"), gate)),
                                      "name": str(_at(mmu.get("gate_filament_name"), gate) or ""),
                                      "spool_id": sid if isinstance(sid, int) and sid > 0 else None})
        return slots, "Happy Hare"
    # AFC: Bahnen mit Zuordnung „T0“ … „T3“
    lanes = [v for k, v in st.items() if k.startswith(("AFC_stepper ", "AFC_lane ")) and isinstance(v, dict)]
    for ln in lanes:
        m = re.fullmatch(r"T(\d+)", str(ln.get("map") or ""))
        if m and ln.get("material"):
            sid = ln.get("spool_id")
            _merge_slot(slots, int(m.group(1)), {"type": str(ln["material"]), "color": _hex(ln.get("color")),
                                                 "remaining_g": ln.get("weight"),
                                                 "spool_id": int(sid) if str(sid or "").isdigit() and int(sid) > 0 else None})
    return slots, ("AFC" if slots else "")


def spool_ids_from_macros(st: dict) -> dict:
    """Spoolman-Spule je Kopf, wenn sie wie üblich in gcode_macro T0 … T3 als Variable spool_id steht."""
    out = {}
    for k, v in st.items():
        m = re.fullmatch(r"gcode_macro T(\d)", k)
        sid = (v or {}).get("spool_id") if m else None
        if m and str(sid or "").strip().isdigit() and int(sid) > 0:
            out[int(m.group(1))] = int(sid)
    return out


def spool_to_slot(sp: dict) -> dict:
    f = sp.get("filament") or {}
    hexes = f.get("color_hex") or (f.get("multi_color_hexes") or "").split(",")[0]
    return {"type": f.get("material") or "", "vendor": (f.get("vendor") or {}).get("name") or "",
            "name": f.get("name") or "", "color": _hex(hexes),
            "remaining_g": round(sp["remaining_weight"]) if sp.get("remaining_weight") is not None else None,
            "spool_id": sp.get("id")}


class Moonraker(_HttpPrinter):
    kind = "moonraker"
    caps = {"files": True, "camera": True, "light": False, "fans": False, "temps": True, "discover": False, "filaments": True,
            "control": True, "history": True, "move": True, "heat": True}
    HIST = {"completed": (1, "Fertig"), "cancelled": (3, "Abgebrochen"), "error": (2, "Fehler"),
            "klippy_shutdown": (2, "Klipper abgeschaltet"), "klippy_disconnect": (2, "Klipper getrennt"),
            "interrupted": (2, "Unterbrochen"), "in_progress": (0, "Läuft")}

    async def details(self) -> dict:
        async with self.client() as c:
            objs = await self._objects(c)
            st = {}
            if objs:
                r = await c.get(f"{self.url}/printer/objects/query", params={o: "" for o in objs})
                if r.status_code == 200:
                    st = r.json()["result"]["status"]
            pinfo = ((await self._get_json(c, "/printer/info")) or {}).get("result") or {}
            sinfo = ((await self._get_json(c, "/server/info")) or {}).get("result") or {}
            sysi = (((await self._get_json(c, "/machine/system_info")) or {}).get("result") or {}).get("system_info") or {}
        th, mv = st.get("toolhead") or {}, st.get("gcode_move") or {}
        pos = th.get("position") or []
        fans, temps, sensors = [], [], []
        for k, v in sorted(st.items()):
            if not isinstance(v, dict):
                continue
            typ, _, name = k.partition(" ")
            if typ in ("fan", "fan_generic", "heater_fan", "controller_fan", "temperature_fan") and "speed" in v:
                fans.append([name or "Bauteillüfter", _pct(v.get("speed"))])
            if re.fullmatch(r"extruder\d*|heater_bed|heater_generic|temperature_sensor|temperature_fan", typ) and v.get("temperature") is not None:
                t = _num(v.get("temperature"), "°C", 1)
                if v.get("target"):
                    t += f" / {_num(v['target'], '°C')}"
                temps.append([name or typ, t])
            if typ in ("filament_switch_sensor", "filament_motion_sensor"):
                sensors.append([name, ("Filament da" if v.get("filament_detected") else "kein Filament")
                                + ("" if v.get("enabled", True) else " (aus)")])
        cpu = sysi.get("cpu_info") or {}
        dist = sysi.get("distribution") or {}
        mesh = st.get("bed_mesh") or {}
        ex = st.get("extruder") or {}
        sections = _secs(
            _sec("Klipper", [["Zustand", pinfo.get("state")], ["Meldung", (pinfo.get("state_message") or "").strip()],
                             ["Klipper-Version", pinfo.get("software_version")], ["Moonraker-Version", sinfo.get("moonraker_version")],
                             ["Rechnername", pinfo.get("hostname")], ["Konfiguration", pinfo.get("config_file")]]),
            _sec("Temperaturen", temps),
            _sec("Lüfter", fans),
            _sec("Werkzeugkopf", [["Position X/Y/Z", " / ".join(_num(x, nd=2) for x in pos[:3]) if pos else None],
                                  ["Referenziert", (th.get("homed_axes") or "").upper() or "nein"],
                                  ["Aktiver Kopf", th.get("extruder")],
                                  ["Max. Geschwindigkeit", _num(th.get("max_velocity"), "mm/s")],
                                  ["Max. Beschleunigung", _num(th.get("max_accel"), "mm/s²")],
                                  ["Square Corner Velocity", _num(th.get("square_corner_velocity"), "mm/s", 1)],
                                  ["Tempo-Faktor", _pct(mv.get("speed_factor"))], ["Fluss-Faktor", _pct(mv.get("extrude_factor"))],
                                  ["Pressure Advance", _num(ex.get("pressure_advance"), nd=3)],
                                  ["Z-Versatz", _num((mv.get("homing_origin") or [None] * 3)[2], "mm", 3)]]),
            _sec("Filamentsensoren", sensors),
            _sec("Bett-Mesh", [["Profil", mesh.get("profile_name")]]),
            _sec("System", [["Betriebssystem", dist.get("name")], ["CPU", cpu.get("processor") or cpu.get("model")],
                            ["Kerne", cpu.get("cpu_count")], ["Arbeitsspeicher", cpu.get("memory") and f"{round(cpu['memory'] / 1024)} MB"],
                            ["Gerät", cpu.get("hardware_desc")]]))
        return {"sections": sections, "raw": {"printer_info": pinfo, "server_info": sinfo, "system_info": sysi, "objects": st}}

    async def history(self, limit: int = 20) -> list:
        async with self.client() as c:
            r = await c.get(f"{self.url}/server/history/list", params={"limit": limit, "order": "desc"})
            _ok(r)
            jobs = r.json()["result"].get("jobs") or []
        out = []
        for j in jobs:
            code, text = self.HIST.get(j.get("status"), (0, j.get("status") or ""))
            md = j.get("metadata") or {}
            th = sorted(md.get("thumbnails") or [], key=lambda t: -(t.get("width") or 0))
            thumb = ""
            if th and th[0].get("relative_path"):
                d = (j.get("filename") or "").rpartition("/")[0]
                thumb = f"{self.url}/server/files/gcodes/{quote((d + '/' if d else '') + th[0]['relative_path'])}"
            fil = j.get("filament_used")
            out.append({"id": str(j.get("job_id")), "name": j.get("filename"), "begin": j.get("start_time"),
                        "end": j.get("end_time"), "status": text, "status_code": code, "reason_code": None,
                        "reason": "", "layers": md.get("layer_count"), "timelapse": "", "has_video": False,
                        "has_thumb": bool(thumb), "video_url": "", "thumb_url": thumb,
                        "extra": f"{fil / 1000:.1f} m Filament" if fil else ""})
        return out
    MAP = {"standby": 0, "printing": 13, "paused": 6, "complete": 9, "cancelled": 8, "error": -1}

    @property
    def url(self):
        return base_url(self.cfg.get("host"), 7125)

    def headers(self):
        return {"X-Api-Key": self.cfg["api_key"]} if self.cfg.get("api_key") else {}

    objects: list[str] | None = None  # Klipper-Objekte des Druckers (einmal abgefragt)

    async def _objects(self, c) -> list[str]:
        if self.objects is None:
            r = await c.get(f"{self.url}/printer/objects/list")  # Verbindungsfehler: beim nächsten Mal neu
            try:
                objs = list(r.json()["result"]["objects"])
            except Exception:  # noqa: BLE001 – Antwort ohne Liste (Klipper fährt noch hoch): nur der Standard-Kopf
                objs = []
            if not objs:   # leere/fehlerhafte Liste NICHT merken, sonst fehlen Köpfe bis zum Neustart (Issue 164)
                return []
            self.objects = objs
        return self.objects

    def _extruders(self) -> list[str]:
        ex = sorted((o for o in (self.objects or []) if re.fullmatch(r"extruder\d*", o)),
                    key=lambda o: int(o[8:] or 0))
        return ex or ["extruder"]

    async def poll(self):
        async with self.client() as c:
            await self._objects(c)
            q = {"print_stats": "", "virtual_sdcard": "", "heater_bed": "", "display_status": "", "gcode_move": "", "toolhead": ""}
            q.update({e: "" for e in self._extruders()})
            r = await c.get(f"{self.url}/printer/objects/query", params=q)
            _ok(r)
            st = r.json()["result"]["status"]
            if not self.data.get("name"):
                try:
                    info = (await c.get(f"{self.url}/printer/info")).json()["result"]
                    self.data["name"], self.data["firmware"] = info.get("hostname"), info.get("software_version")
                except Exception:  # noqa: BLE001
                    pass
        ps, vs = st.get("print_stats", {}), st.get("virtual_sdcard", {})
        info = ps.get("info") or {}
        ex, bed = st.get("extruder", {}), st.get("heater_bed", {})
        self._set_code(self.MAP.get(ps.get("state"), 0))
        prog = vs.get("progress") or 0
        dur = ps.get("print_duration") or 0
        # Mehrere Köpfe (Werkzeugwechsler wie Snapmaker U1, IDEX): alle Temperaturen mitliefern
        heads = [{"name": e, "temp": st[e].get("temperature"), "target": st[e].get("target")}
                 for e in self._extruders() if isinstance(st.get(e), dict)]
        self.data.update(filename=ps.get("filename"), progress=round(prog * 100), layer=info.get("current_layer"),
                         layers=info.get("total_layer"), elapsed=dur, total=(dur / prog) if prog > 0.01 else None,
                         speed_pct=round((st.get("gcode_move", {}).get("speed_factor") or 1) * 100),
                         nozzle=ex.get("temperature"), nozzle_target=ex.get("target"),
                         nozzles=heads if len(heads) > 1 else None,
                         bed=bed.get("temperature"), bed_target=bed.get("target"))
        th = st.get("toolhead") or {}
        pos, homed = th.get("position") or [], str(th.get("homed_axes") or "")
        # Position nur, wenn referenziert – sonst sind die Zahlen bedeutungslos
        self.data["coord"] = ",".join(f"{v:.2f}" for v in pos[:3]) if len(pos) >= 3 and "z" in homed else None
        self.data["homed"] = homed

    async def _gcode(self, script: str):
        async with self.client(timeout=60) as c:
            r = await c.post(f"{self.url}/printer/gcode/script", params={"script": script})
        if r.status_code >= 400:
            try:
                msg = r.json()["error"]["message"]
            except Exception:  # noqa: BLE001
                msg = r.text
            raise RuntimeError(_klipper_err(str(msg)))

    async def move(self, axis: str, dist: float):
        await self._gcode(gcode_move(axis, dist))

    async def home(self, axes: str):
        await self._gcode("G28 " + " ".join(axes))

    def _chamber_heater(self) -> str | None:
        """Name der Bauraumheizung in Klipper („heater_generic chamber“), sonst None."""
        return next((o.split(" ", 1)[1] for o in (self.objects or []) if re.fullmatch(r"heater_generic \S*chamber\S*", o, re.I)), None)

    def summary(self) -> dict:
        d = super().summary()
        d["caps"] = {**self.caps, "chamber_heat": bool(self._chamber_heater())}
        return d

    async def set_temps(self, temps: dict):
        if "nozzle" in temps:
            await self._gcode(f"M104 S{temps['nozzle']}")
        if "bed" in temps:
            await self._gcode(f"M140 S{temps['bed']}")
        if "chamber" in temps and self._chamber_heater():
            await self._gcode(f"SET_HEATER_TEMPERATURE HEATER={self._chamber_heater()} TARGET={temps['chamber']}")

    # ------------------------------------------------ eingelegte Filamente (Issue 22)
    async def filaments(self) -> dict:
        """Was steckt in welchem Kopf/Kanal? Quellen der Reihe nach: Snapmaker U1 (filament_detect /
        print_task_config), Happy Hare (mmu), AFC, dann Spoolman (Spule je Kopf aus der Firmware, z. B. U1
        print_task_config.filament_spool_id, oder gcode_macro Tn → spool_id, sonst die aktive Spule). Spoolman-Daten ergänzen bzw. ersetzen die anderen.
        Liefert {"source": "...", "slots": [{index, type, sub, vendor, color, name, remaining_g, spool_id}]}."""
        async with self.client() as c:
            objs = await self._objects(c)
            want = [o for o in objs if o in ("filament_detect", "print_task_config", "mmu", "AFC", "toolhead")
                    or o.startswith(("AFC_stepper ", "AFC_lane ")) or re.fullmatch(r"gcode_macro T\d", o)]
            st = {}
            if want:
                r = await c.get(f"{self.url}/printer/objects/query", params={o: "" for o in want})
                _ok(r)
                st = r.json()["result"]["status"]
            slots, src = parse_filaments(st)
            sp_ids = spool_ids_from_macros(st)
            for x in slots:  # Spule je Kopf aus der Firmware (U1: print_task_config.filament_spool_id, Happy Hare, AFC)
                if x.get("spool_id"):
                    sp_ids.setdefault(x["index"], x["spool_id"])
            if not sp_ids:
                try:
                    r = await c.get(f"{self.url}/server/spoolman/spool_id")
                    sid = r.json()["result"].get("spool_id") if r.status_code == 200 else None
                except Exception:  # noqa: BLE001
                    sid = None
                if sid:
                    act = (st.get("toolhead") or {}).get("extruder") or "extruder"
                    sp_ids = {int(act[8:] or 0): sid}
            used = False
            for idx, sid in sp_ids.items():
                try:
                    r = await c.post(f"{self.url}/server/spoolman/proxy",
                                     json={"request_method": "GET", "path": f"/v1/spool/{int(sid)}", "use_v2_response": True})
                    spool = (r.json().get("result") or {}).get("response") if r.status_code == 200 else None
                except Exception:  # noqa: BLE001
                    spool = None
                if spool:
                    _merge_slot(slots, idx, spool_to_slot(spool))
                    used = True
        if used:
            src = (src + " + Spoolman") if src else "Spoolman"
        slots.sort(key=lambda s: s["index"])
        return {"source": src, "slots": slots}

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            with open(path, "rb") as f:   # stückweise senden, nicht die ganze Datei in den Speicher laden
                r = await c.post(f"{self.url}/server/files/upload", data={"root": "gcodes"},
                                 files={"file": (filename, f, "application/octet-stream")})
            _ok(r)
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        async with self.client() as c:
            _ok(await c.post(f"{self.url}/printer/print/start", params={"filename": filename}))
        self.code = 13

    async def _post(self, path, **params):
        async with self.client() as c:
            r = await c.post(f"{self.url}{path}", params=params)
            _ok(r)

    async def pause(self):
        await self._post("/printer/print/pause")

    async def resume(self):
        await self._post("/printer/print/resume")

    async def stop(self):
        await self._post("/printer/print/cancel")

    async def control(self, body: dict):
        cmds = []
        if "TargetTempNozzle" in body:
            cmds.append(f"M104 S{int(body['TargetTempNozzle'])}")
        if "TargetTempHotbed" in body:
            cmds.append(f"M140 S{int(body['TargetTempHotbed'])}")
        if "PrintSpeedPct" in body:
            cmds.append(f"M220 S{int(body['PrintSpeedPct'])}")
        for cmd in cmds:
            await self._post("/printer/gcode/script", script=cmd)
        return {"ok": True}

    async def files(self) -> list[dict]:
        async with self.client() as c:
            r = await c.get(f"{self.url}/server/files/list", params={"root": "gcodes"})
            _ok(r)
        return [{"name": f["path"], "usedSize": f.get("size"), "CreateTime": f.get("modified")}
                for f in sorted(r.json()["result"], key=lambda f: -(f.get("modified") or 0))]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                _ok(await c.delete(f"{self.url}/server/files/gcodes/{quote(n.lstrip('/'))}"))

    async def video_url(self) -> str:
        async with self.client() as c:
            r = await c.get(f"{self.url}/server/webcams/list")
            cams = r.json().get("result", {}).get("webcams", []) if r.status_code == 200 else []
        if not cams:
            raise RuntimeError("In Moonraker ist keine Kamera eingerichtet.")
        u = cams[0].get("snapshot_url") or cams[0].get("stream_url") or ""
        if u.startswith("/"):
            # relative Pfade liefert der Webserver (Mainsail/Fluidd, Port 80), nicht Moonraker selbst
            h = (self.cfg.get("host") or "").strip()
            scheme = "https" if h.startswith("https") else "http"
            u = f"{scheme}://{h.split('://')[-1].split('/')[0].split(':')[0]}{u}"
        return u


# ---------------------------------------------------------------- OctoPrint
class OctoPrint(_HttpPrinter):
    kind = "octoprint"
    _cancelled = False

    @property
    def _names(self) -> dict:
        """Name in OctoPrint → Name bei uns. OctoPrint macht z. B. aus „Teil 1.gcode“ „Teil_1.gcode“."""
        return self.__dict__.setdefault("_name_map", {})
    caps = {"files": True, "camera": True, "light": False, "fans": False, "temps": True, "discover": False, "control": True,
            "move": True, "heat": True}

    async def details(self) -> dict:
        async with self.client() as c:
            ver = await self._get_json(c, "/api/version") or {}
            con = await self._get_json(c, "/api/connection") or {}
            pr = await self._get_json(c, "/api/printer") or {}
            job = await self._get_json(c, "/api/job") or {}
            profs = await self._get_json(c, "/api/printerprofiles") or {}
        if not (ver or pr or job):
            raise RuntimeError("OctoPrint antwortet nicht (Adresse/API-Schlüssel prüfen)")
        cur = (con.get("current") or {})
        prof = next((p for p in (profs.get("profiles") or {}).values() if p.get("current")), None) \
            or (profs.get("profiles") or {}).get(cur.get("printerProfile") or "") or {}
        vol, ext = prof.get("volume") or {}, prof.get("extruder") or {}
        temps = [[k, f"{_num(v.get('actual'), '°C', 1)}" + (f" / {_num(v['target'], '°C')}" if v.get("target") else "")]
                 for k, v in (pr.get("temperature") or {}).items() if isinstance(v, dict) and "actual" in v]
        flags = (pr.get("state") or {}).get("flags") or {}
        jb = job.get("job") or {}
        fil = sum((f or {}).get("length") or 0 for f in (jb.get("filament") or {}).values())
        sections = _secs(
            _sec("OctoPrint", [["Version", ver.get("server")], ["API", ver.get("api")], ["Text", ver.get("text")]]),
            _sec("Verbindung", [["Zustand", cur.get("state")], ["Anschluss", cur.get("port")], ["Baudrate", cur.get("baudrate")]]),
            _sec("Temperaturen", temps),
            _sec("Druckerprofil", [["Name", prof.get("name")], ["Modell", prof.get("model")],
                                   ["Bauraum", vol and f"{vol.get('width')} × {vol.get('depth')} × {vol.get('height')} mm"],
                                   ["Düse", _num(ext.get("nozzleDiameter"), "mm", 2)], ["Köpfe", ext.get("count")],
                                   ["Beheiztes Bett", {True: "ja", False: "nein"}.get(prof.get("heatedBed"))],
                                   ["Beheizter Bauraum", {True: "ja", False: "nein"}.get(prof.get("heatedChamber"))]]),
            _sec("Zustand", [[k, "ja"] for k, v in flags.items() if v]),
            _sec("Auftrag", [["Datei", (jb.get("file") or {}).get("name")], ["Größe", _num(((jb.get("file") or {}).get("size") or 0) / 1e6, "MB", 1) if (jb.get("file") or {}).get("size") else None],
                             ["Filament", f"{fil / 1000:.1f} m" if fil else None], ["Gestartet von", jb.get("user")],
                             ["Restzeit-Quelle", (job.get("progress") or {}).get("printTimeLeftOrigin")]]))
        return {"sections": sections, "raw": {"version": ver, "connection": con, "printer": pr, "job": job, "profile": prof}}

    @property
    def url(self):
        return base_url(self.cfg.get("host"))

    def headers(self):
        return {"X-Api-Key": self.cfg.get("api_key") or ""}

    async def poll(self):
        async with self.client() as c:
            job = await c.get(f"{self.url}/api/job")
            _ok(job)
            j = job.json()
            pr = await c.get(f"{self.url}/api/printer")
            temps = pr.json().get("temperature", {}) if pr.status_code == 200 else {}
        state = (j.get("state") or "").lower()
        comp = (j.get("progress") or {}).get("completion")
        if state.startswith(("offline", "error", "closed", "opening", "detecting", "connecting")):
            self.code = -1
            raise RuntimeError("OctoPrint läuft, hat aber keine Verbindung zum Drucker – Drucker einschalten und in OctoPrint auf „Verbinden“ tippen.")
        if state.startswith("paus"):
            new = 6
        elif state.startswith("cancel"):    # fährt noch zur Seite: gilt erst danach als abgebrochen
            new, self._cancelled = self.code if self.code in (13, 6) else 13, True
        elif state.startswith(("printing", "starting", "resuming", "finishing", "sending", "transfer")):
            new, self._cancelled = 13, False
        else:  # Operational
            new = 0
            if self.code in (13, 6):
                # Der letzte gesehene Stand reicht nicht: Zwischen zwei Abfragen kann der Druck fertig geworden sein
                done = comp if comp is not None else self.data.get("progress") or 0
                new = 8 if self._cancelled or done < 99 else 9
        self._set_code(new)
        t0, bed = temps.get("tool0", {}), temps.get("bed", {})
        name = ((j.get("job") or {}).get("file") or {}).get("name")
        self.data.update(filename=self._names.get(name, name),
                         progress=round(comp) if comp is not None else self.data.get("progress"),
                         elapsed=(j.get("progress") or {}).get("printTime"),
                         total=(j.get("job") or {}).get("estimatedPrintTime"),
                         nozzle=t0.get("actual"), nozzle_target=t0.get("target"), bed=bed.get("actual"), bed_target=bed.get("target"))

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            with open(path, "rb") as f:
                r = await c.post(f"{self.url}/api/files/local", data={"select": "false", "print": "false"},
                                 files={"file": (filename, f, "application/octet-stream")})
            _ok(r)
            try:
                self._names[r.json()["files"]["local"]["path"]] = filename
            except (ValueError, KeyError, TypeError):
                pass
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        there = next((k for k, v in reversed(self._names.items()) if v == filename), filename)
        async with self.client() as c:
            _ok(await c.post(f"{self.url}/api/files/local/{quote(there)}", json={"command": "select", "print": True}))
        self.code, self._cancelled, self.data["progress"] = 13, False, 0

    async def _job(self, payload):
        async with self.client() as c:
            _ok(await c.post(f"{self.url}/api/job", json=payload))

    async def pause(self):
        await self._job({"command": "pause", "action": "pause"})

    async def resume(self):
        await self._job({"command": "pause", "action": "resume"})

    async def stop(self):
        await self._job({"command": "cancel"})

    async def control(self, body: dict):
        async with self.client() as c:
            if "TargetTempNozzle" in body:
                _ok(await c.post(f"{self.url}/api/printer/tool", json={"command": "target", "targets": {"tool0": int(body["TargetTempNozzle"])}}))
            if "TargetTempHotbed" in body:
                _ok(await c.post(f"{self.url}/api/printer/bed", json={"command": "target", "target": int(body["TargetTempHotbed"])}))
            if "PrintSpeedPct" in body:
                _ok(await c.post(f"{self.url}/api/printer/printhead", json={"command": "feedrate", "factor": int(body["PrintSpeedPct"])}))
        return {"ok": True}

    async def set_temps(self, temps: dict):
        async with self.client() as c:
            if "nozzle" in temps:
                r = await c.post(f"{self.url}/api/printer/tool", json={"command": "target", "targets": {"tool0": temps["nozzle"]}})
                _ok(r)
            if "bed" in temps:
                r = await c.post(f"{self.url}/api/printer/bed", json={"command": "target", "target": temps["bed"]})
                _ok(r)

    async def _printhead(self, payload: dict):
        async with self.client() as c:
            r = await c.post(f"{self.url}/api/printer/printhead", json=payload)
        _ok(r)

    async def move(self, axis: str, dist: float):
        await self._printhead({"command": "jog", axis.lower(): dist, "absolute": False,
                               "speed": MOVE_F_Z if axis == "Z" else MOVE_F_XY})

    async def home(self, axes: str):
        await self._printhead({"command": "home", "axes": [a.lower() for a in axes]})

    async def files(self) -> list[dict]:
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/files/local")
            _ok(r)
        fl = [f for f in r.json().get("files", []) if f.get("type") == "machinecode"]
        return [{"name": f["name"], "usedSize": f.get("size"), "CreateTime": f.get("date")} for f in sorted(fl, key=lambda f: -(f.get("date") or 0))]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                _ok(await c.delete(f"{self.url}/api/files/local/{quote(n.lstrip('/'))}"))

    async def video_url(self) -> str:
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/settings")
            s = r.json() if r.status_code == 200 else {}
        wc = s.get("webcam") or {}
        u = wc.get("streamUrl") or wc.get("snapshotUrl") or "/webcam/?action=stream"
        return u if u.startswith("http") else self.url + u


# ---------------------------------------------------------------- PrusaLink
class PrusaLink(_HttpPrinter):
    kind = "prusalink"
    caps = {"files": True, "camera": False, "light": False, "fans": False, "temps": True, "discover": False}

    async def details(self) -> dict:
        async with self.client() as c:
            ver = await self._get_json(c, "/api/version") or {}
            info = await self._get_json(c, "/api/v1/info") or {}
            st = await self._get_json(c, "/api/v1/status") or {}
            sto = await self._get_json(c, "/api/v1/storage") or {}
        if not (ver or info or st):
            raise RuntimeError("PrusaLink antwortet nicht (Adresse/Zugangsdaten prüfen)")
        p, job = st.get("printer") or {}, st.get("job") or {}
        drives = [[d.get("name") or d.get("path"), ("bereit" if d.get("available") else "nicht da")
                   + (f", {d['free_space'] / 1e9:.1f} GB frei" if d.get("free_space") else "")]
                  for d in (sto.get("storage_list") or [])]
        yn = {True: "ja", False: "nein"}
        sections = _secs(
            _sec("Drucker", [["Name", info.get("name")], ["Standort", info.get("location")], ["Seriennummer", info.get("serial")],
                             ["Rechnername", info.get("hostname")], ["Düse", _num(info.get("nozzle_diameter"), "mm", 2)],
                             ["MMU", yn.get(info.get("mmu"))], ["Min. Extrusionstemperatur", _num(info.get("min_extrusion_temp"), "°C")]]),
            _sec("Firmware", [["PrusaLink", ver.get("server")], ["Firmware", ver.get("firmware")], ["API", ver.get("api")],
                              ["Text", ver.get("text")]]),
            _sec("Status", [["Zustand", p.get("state")], ["Düse", _num(p.get("temp_nozzle"), "°C", 1)], ["Bett", _num(p.get("temp_bed"), "°C", 1)],
                            ["Lüfter Hotend", _num(p.get("fan_hotend"), "U/min")], ["Bauteillüfter", _num(p.get("fan_print"), "U/min")],
                            ["Tempo", _num(p.get("speed"), "%")], ["Fluss", _num(p.get("flow"), "%")],
                            ["Position X/Y/Z", " / ".join(str(_num(p.get(a), nd=2)) for a in ("axis_x", "axis_y", "axis_z") if p.get(a) is not None)],
                            ["Verbindung", (p.get("status_connect") or {}).get("message")],
                            ["Hinweis", (p.get("status_printer") or {}).get("message")]]),
            _sec("Auftrag", [["Nr.", job.get("id")], ["Fortschritt", _num(job.get("progress"), "%")]]),
            _sec("Speicher", drives))
        return {"sections": sections, "raw": {"version": ver, "info": info, "status": st, "storage": sto}}
    MAP = {"IDLE": 0, "READY": 0, "BUSY": 13, "PRINTING": 13, "PAUSED": 6, "FINISHED": 9, "STOPPED": 8, "ERROR": -1, "ATTENTION": 6}

    _store: str | None = None      # Speicher für Druckdateien, einmal abgefragt
    job_id = _job_seen = None

    @property
    def _names(self) -> dict:
        """Langer Name (Anzeige) → kurzer Name im Gerät, z. B. „Halter klein.gcode“ → „HALTER~1.GCO“."""
        return self.__dict__.setdefault("_name_map", {})

    async def _files_url(self, c, name: str | None = None) -> str:
        """Adresse der Druckdateien: USB-Stick beim MK4/XL/MINI/CORE One, „local“ beim MK3 mit Raspberry Pi.
        Die Abfrage vorab meldet den Client auch gleich an; sonst ginge die ganze Datei erst einmal vergeblich raus."""
        d = await self._get_json(c, "/api/v1/storage")
        if d or not self._store:
            use = [str(s.get("path") or s.get("name") or "").strip("/") for s in (d or {}).get("storage_list") or []
                   if s.get("available", True) and not s.get("read_only")]
            self._store = ("usb" if "usb" in use or not use else use[0])
        return f"{self.url}/api/v1/files/{self._store}" + (f"/{quote(name)}" if name else "")

    @property
    def url(self):
        return base_url(self.cfg.get("host"))

    def auth(self):
        return httpx.DigestAuth(self.cfg.get("user") or "maker", self.cfg.get("password") or "")

    async def poll(self):
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/v1/status")
            _ok(r)
            d = r.json()
            p, job = d["printer"], d.get("job") or {}
            if job.get("id") and job["id"] != self._job_seen:   # Dateiname steht nur im Auftrag, einmal je Druck holen
                f = ((await self._get_json(c, "/api/v1/job")) or {}).get("file") or {}
                if f:
                    self.data["filename"], self._job_seen = f.get("display_name") or f.get("name"), job["id"]
        self._set_code(self.MAP.get(p.get("state"), 0))
        self.job_id = job.get("id")
        self.data.update(progress=job.get("progress"), elapsed=job.get("time_printing"),
                         total=(job.get("time_printing") or 0) + (job.get("time_remaining") or 0) if job else None,
                         nozzle=p.get("temp_nozzle"), nozzle_target=p.get("target_nozzle"),
                         bed=p.get("temp_bed"), bed_target=p.get("target_bed"), speed_pct=p.get("speed"))

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            r = await c.put(await self._files_url(c, filename), content=_FileBody(path),
                            headers={"Content-Type": "text/x.gcode", "Content-Length": str(path.stat().st_size), "Overwrite": "?1", "Print-After-Upload": "?0"})
            _ok(r)
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        async with self.client() as c:
            _ok(await c.post(await self._files_url(c, self._names.get(filename, filename))))
        self.code, self.data["filename"], self._job_seen = 13, filename, None

    async def _job(self, method: str, suffix: str = ""):
        jid = getattr(self, "job_id", None)
        if not jid:
            raise RuntimeError("Kein laufender Druck.")
        async with self.client() as c:
            _ok(await c.request(method, f"{self.url}/api/v1/job/{jid}{suffix}"))

    async def pause(self):
        await self._job("PUT", "/pause")

    async def resume(self):
        await self._job("PUT", "/resume")

    async def stop(self):
        await self._job("DELETE")

    async def files(self) -> list[dict]:
        async with self.client() as c:
            r = await c.get(await self._files_url(c))
            _ok(r)
        ch = [f for f in r.json().get("children") or [] if f.get("type") == "PRINT_FILE"]
        self._names.clear()
        self._names.update({f.get("display_name") or f.get("name"): f.get("name") for f in ch})
        return [{"name": f.get("display_name") or f.get("name"), "usedSize": f.get("size"), "CreateTime": f.get("m_timestamp")} for f in ch]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                n = n.lstrip("/")
                _ok(await c.delete(await self._files_url(c, self._names.get(n, n))))


# ---------------------------------------------------------------- Bambu Lab (LAN-Modus) – ungetestet am echten Gerät
class Bambu(_HttpPrinter):
    """Bambu-Drucker über MQTT (Status/Befehle) und FTPS (Dateien), siehe bambu.py.
    Konfiguration: host = IP, user = Seriennummer, password = Zugangscode."""
    kind = "bambu"
    caps = {"files": True, "camera": False, "light": True, "fans": False, "temps": True, "discover": False,
            "filaments": True, "untested": True}
    mqtt_port, ftp_port = bambu.MQTT_PORT, bambu.FTP_PORT  # für Tests änderbar

    def __init__(self, cfg: dict):
        self.raw: dict = {}
        self.modules: list = []
        self._mq: bambu.Mqtt | None = None
        self._seq = 0
        self._waiters: dict = {}
        self._last_push = 0.0
        self._last_rx = 0.0
        self._ams_count: dict = {}
        self._signer: bambu_sign.Signer | None = None
        self._sign_error = ""
        super().__init__(cfg)
        self._init_signer()

    def _init_signer(self):
        """Optionales Signatur-Modul: nur aktiv, wenn der Nutzer per „sign_dir" Schlüssel hinterlegt hat.
        Erlaubt Drucken bei neuer Firmware OHNE Entwicklermodus – die Cloud/Companion-App bleibt nutzbar."""
        d = (self.cfg.get("sign_dir") or "").strip()
        if not d:
            return
        if not bambu_sign.available():
            self._sign_error = "Signatur nicht möglich: Krypto-Bibliothek fehlt im Image."
            return
        try:
            self._signer = bambu_sign.Signer(d)
        except Exception as ex:  # noqa: BLE001
            self._sign_error = str(ex)

    @property
    def serial(self) -> str:
        return (self.cfg.get("user") or "").strip().upper()

    def _check_cfg(self):
        if not self.ip or not self.serial or not self.cfg.get("password"):
            raise RuntimeError("Bitte IP, Seriennummer und Zugangscode eintragen.")

    async def _prepare(self):
        """Vor jedem Verbindungsversuch (Standard: nichts). Der Cloud-Drucker holt hier die uid nach."""
        pass

    def _new_mqtt(self) -> bambu.Mqtt:
        return bambu.Mqtt(self.ip, self.mqtt_port, self.cfg.get("password") or "", self.serial)

    # ---------- Verbindung
    async def _loop(self):
        wait = 5
        while True:
            mq = None
            try:
                await self._prepare()
                self._check_cfg()
                mq = self._new_mqtt()
                await mq.connect()
                log.info("%s: MQTT verbunden (%s:%s, Serie %s)", self.kind, mq.host, mq.port, self.serial)
                if self._signer and not self._signer.has_device_key() and mq.peer_cert:
                    self._signer.set_device_key(mq.peer_cert)
                self._mq, wait = mq, 5
                self._last_rx = time.time()
                await self._push(force=True)
                await self._request({"info": {"command": "get_version"}}, wait=False)
                pinger = asyncio.create_task(self._pinger(mq))
                try:
                    async for msg in mq.messages():
                        self._handle(msg)
                finally:
                    pinger.cancel()
                raise RuntimeError("Verbindung vom Drucker getrennt")
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001
                self.connected = False
                self.last_error = str(ex) or type(ex).__name__
                if isinstance(ex, (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError)):
                    self.last_error = f"Drucker nicht erreichbar ({type(ex).__name__}). {bambu.HINT}"
                log.warning("%s: Verbindung getrennt/fehlgeschlagen: %s", self.kind, self.last_error)
            finally:
                if mq:
                    mq.close()
                self._mq = None
            await asyncio.sleep(wait)
            wait = min(wait * 2, getattr(self, "_max_wait", 60))

    async def _pinger(self, mq):
        while True:
            await asyncio.sleep(30)
            if time.time() - self._last_rx > 120:  # nichts mehr gehört → neu verbinden
                mq.close()
                return
            await mq.ping()

    def close(self):
        super().close()
        if self._mq:
            self._mq.close()

    def _handle(self, msg: dict):
        self._last_rx = self.updated = time.time()
        self.connected, self.last_error = True, ""
        msg = fit(msg, BAMBU_SHAPE)
        for key in ("print", "info", "system"):
            part = msg.get(key)
            if not isinstance(part, dict):
                continue
            seq = str(part.get("sequence_id", ""))
            w = self._waiters.pop(seq, None)
            if w and not w.done():
                w.set_result(part)
            if key == "info" and part.get("command") == "get_version":
                self.modules = part.get("module") or []
            if key == "print":
                _ms = {k: v for k, v in part.items() if k not in ("command", "sequence_id", "result", "reason", "param", "msg")}
                bambu._merge(self.raw, _ms)
        self._update()

    def _update(self):
        p = self.raw
        state = str(p.get("gcode_state") or "").upper()
        if state:
            self._set_code(bambu.STATE_MAP.get(state, 0))
        pct = p.get("mc_percent")
        rem = p.get("mc_remaining_time")
        elapsed = total = None
        try:
            rem_s = float(rem) * 60 if rem is not None else None
            start = float(p.get("gcode_start_time") or 0)
            if self.code in (13, 6, 16) and rem_s is not None:
                if start > 1e9:
                    elapsed = max(0, time.time() - start)
                elif pct and 0 < float(pct) < 100:
                    elapsed = rem_s * float(pct) / (100 - float(pct))
                total = (elapsed or 0) + rem_s
        except (TypeError, ValueError):
            pass
        name = str(p.get("subtask_name") or p.get("gcode_file") or "")
        self.data.update(
            name=("Bambu Lab " + bambu.model_of(self.serial)).strip(),
            firmware=next((m.get("sw_ver") for m in self.modules if m.get("name") == "ota"), None),
            filename=name.split("/")[-1] or None, progress=pct, layer=p.get("layer_num"), layers=p.get("total_layer_num"),
            elapsed=elapsed, total=total, speed_pct=p.get("spd_mag"),
            nozzle=p.get("nozzle_temper"), nozzle_target=p.get("nozzle_target_temper"),
            bed=p.get("bed_temper"), bed_target=p.get("bed_target_temper"), chamber=p.get("chamber_temper"))

    def summary(self) -> dict:
        d = super().summary()
        lights = self.raw.get("lights_report") or []
        ch = next((x for x in lights if x.get("node") == "chamber_light"), None)
        if ch:
            d["light"] = ch.get("mode") == "on"
        st = self._sign_status()
        if st:  # Signatur-Modul eingerichtet → Status mitschicken, damit die App ihn gut sichtbar zeigt
            d["sign"] = st
            d["sign_ok"] = not self._sign_error and bool(self._signer and self._signer.has_device_key())
        return d

    async def _request(self, payload: dict, wait: bool = True, timeout: float = 6) -> dict | None:
        """Befehl schicken. Antwortet der Drucker mit „failed“, gibt es einen verständlichen Fehler."""
        mq = self._mq
        if not mq:
            raise RuntimeError("Keine Verbindung zum Bambu-Drucker. " + (self.last_error or bambu.HINT))
        self._seq += 1
        seq = str(self._seq)
        key = next(iter(payload))
        payload[key]["sequence_id"] = seq
        fut = asyncio.get_running_loop().create_future() if wait else None
        if fut:
            self._waiters[seq] = fut
        await mq.publish(payload)
        if not fut:
            return None
        try:
            res = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            self._waiters.pop(seq, None)
            return None  # nicht jede Firmware bestätigt – kein Fehler
        if str(res.get("result", "")).lower() in ("fail", "failed", "error"):
            why = res.get("reason") or res.get("err_code") or "unbekannt"
            raise RuntimeError(f"Drucker hat abgelehnt ({why}). Ist der Entwicklermodus an?")
        return res

    async def _push(self, force=False):
        # Komplettstand anfordern – bei P1/A1 nicht zu oft (macht den Drucker träge)
        if force or time.time() - self._last_push > 60:
            self._last_push = time.time()
            await self._request({"pushing": {"command": "pushall", "version": 1, "push_target": 1}}, wait=False)

    async def poll(self):
        """Für „Verbindung testen“: kurz verbinden, Komplettstand holen, wieder trennen."""
        if getattr(self, "_mq", None):
            await self._push()
            return
        for k, v in {"raw": {}, "modules": [], "_seq": 0, "_waiters": {}, "_last_push": 0.0, "_ams_count": {}}.items():
            if not hasattr(self, k):
                setattr(self, k, v)
        self._check_cfg()
        mq = self._new_mqtt()
        try:
            await mq.connect()
            await mq.publish({"pushing": {"sequence_id": "1", "command": "pushall", "version": 1, "push_target": 1}})

            async def first():
                async for msg in mq.messages():
                    self._handle(msg)
                    if self.raw.get("gcode_state"):
                        return
            try:
                await asyncio.wait_for(first(), 10)
            except asyncio.TimeoutError:
                raise RuntimeError("Verbunden, aber keine Statusmeldung. Seriennummer prüfen.") from None
        except (OSError, asyncio.IncompleteReadError) as ex:
            raise RuntimeError(f"Drucker nicht erreichbar ({type(ex).__name__}). {bambu.HINT}") from ex
        finally:
            mq.close()

    # ---------- Dateien (FTPS)
    def _ftp(self) -> bambu.ImplicitFTPS:
        self._check_cfg()
        ftp = bambu.ImplicitFTPS(context=bambu.tls_context())
        try:
            ftp.connect(self.ip, self.ftp_port, timeout=20)
            ftp.login(bambu.USER, self.cfg.get("password") or "")
        except ftplib.error_perm as ex:
            ftp.close()
            raise RuntimeError("Dateizugriff abgelehnt (Zugangscode?). " + bambu.HINT) from ex
        except (OSError, ssl.SSLError) as ex:
            ftp.close()
            raise RuntimeError(f"Dateizugriff (FTPS, Port {self.ftp_port}) nicht möglich: {ex}. {bambu.HINT}") from ex
        ftp.prot_p()
        return ftp

    async def upload(self, path: Path, filename: str, progress=None):
        name = bambu.threemf_name(filename)
        # Schlanke Eigenverpackung (bambu.wrap_file) – das ist der Weg, der bei René nachweislich am
        # Drucker ankam (0.8.7/beta.28). Orcas echte --export-3mf (seit beta.67 hier probeweise bevorzugt)
        # kam bei ihm NICHT an (nichts auf dem Drucker, trotz „erfolgreich gesendet“) – ungetestet und
        # darum wieder zurückgenommen für den Live-Druckweg. Die echte .gcode.3mf bleibt für „Aufs NAS“/
        # Herunterladen weiter verfügbar (dort unkritisch, da kein Live-Upload zum Drucker).
        data, size, self._ams_count[name] = await asyncio.to_thread(bambu.wrap_file, path)

        legacy = (self.serial or "")[:3].upper() in bambu.LEGACY_SERIAL  # X1/P1/A1: MicroSD; H2/P2: USB-Stick
        medium = "MicroSD-Karte" if legacy else "USB-Stick (FAT32/exFAT)"

        def run():
            data.seek(0)
            ftp = self._ftp()
            try:
                ftp.store(name, data, size, progress)
            except ftplib.error_perm as ex:
                # 553/550: Drucker kann die Datei nicht ablegen – fast immer fehlt/klemmt der Speicher
                if str(ex)[:3] in ("553", "550"):
                    raise RuntimeError(
                        f"Der Drucker konnte die Datei nicht speichern ({str(ex).split(' ', 1)[0]}). "
                        f"Steckt im Drucker ein{'e' if legacy else ''} {medium} mit freiem Platz, nicht gesperrt "
                        "und richtig formatiert? Danach den Drucker einmal neu starten und erneut senden.") from ex
                raise
            finally:
                try:
                    ftp.quit()
                except Exception:  # noqa: BLE001
                    ftp.close()
        try:
            for again in (True, False):   # bricht die Leitung ab, einmal neu versuchen (überschreibt nur dieselbe Datei)
                try:
                    await asyncio.to_thread(run)
                    break
                except (EOFError, OSError) as ex:
                    log.warning("%s: Hochladen abgebrochen (%s: %s)", self.kind, type(ex).__name__, ex)
                    if not again:
                        raise RuntimeError("Der Drucker hat die Verbindung beim Hochladen abgebrochen. "
                                           "WLAN-Empfang und Speicher am Drucker prüfen, dann erneut senden.") from ex
        finally:
            data.close()
        if progress:
            progress(1.0)

    def _ams_loaded(self) -> bool:
        ams = self.raw.get("ams") or {}
        return any((a.get("tray") or []) for a in ams.get("ams") or []) and str(ams.get("ams_exist_bits", "1")) != "0"

    def _project_file_cmd(self, name: str, url: str, leveling: bool, timelapse: bool) -> dict:
        """Druckbefehl „project_file" (gleich für LAN und Cloud; nur die url unterscheidet sich)."""
        n = self._ams_count.get(name, 1)
        use_ams = self._ams_loaded()
        cmd = {"print": {
            "command": "project_file", "param": "Metadata/plate_1.gcode", "url": url,
            "file": name, "subtask_name": re.sub(r"\.gcode\.3mf$|\.3mf$", "", name), "md5": "",
            "bed_type": "auto", "timelapse": bool(timelapse),
            "bed_leveling": bool(leveling), "auto_bed_leveling": 1 if leveling else 0,
            "flow_cali": False, "extrude_cali_flag": 0, "vibration_cali": False, "layer_inspect": False,
            "use_ams": use_ams,
            "profile_id": "0", "project_id": "0", "subtask_id": "0", "task_id": "0"}}
        if use_ams:  # Filament 1 → AMS-Fach 1, Filament 2 → Fach 2 …
            cmd["print"]["ams_mapping"] = list(range(n))
        return cmd

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        name = bambu.threemf_name(filename)
        cmd = self._project_file_cmd(name, bambu.print_url(self.serial, name), leveling, timelapse)
        if self._signer:  # Signatur-Modul aktiv: Befehl signieren (Drucken ohne Entwicklermodus)
            if not self._signer.has_device_key():
                raise RuntimeError("Signatur aktiv, aber der öffentliche Schlüssel des Druckers fehlt. "
                                   "device.pem in den Signatur-Ordner legen oder Verbindung neu aufbauen.")
            cmd["print"] = self._signer.wrap_print(cmd["print"])
        prev, self.code = self.code, 16  # vorher setzen: die Statusmeldung „RUNNING“ kann schon vor der Antwort kommen
        try:
            await self._request(cmd)
        except Exception as ex:
            self.code = prev
            if self._signer:
                # SICHERHEIT: Manche Bambu-Firmware startet trotz abgelehnter Signatur einen Rohdruck
                # (ohne Nivellierung/Flusskalibrierung/AMS). Sofort Stopp senden, damit nichts
                # unbeaufsichtigt losläuft, und klar melden, dass NICHT regulär gedruckt wird.
                await self._safety_stop()
                raise RuntimeError(
                    f"Druckbefehl abgelehnt ({ex}). Sicherheitshalber wurde sofort ein STOPP an den Drucker "
                    "gesendet – bitte am Drucker prüfen, dass nichts druckt. Die Signatur wurde nicht akzeptiert; "
                    "bitte das Add-on-Protokoll schicken, damit das Signaturformat angepasst werden kann.") from ex
            raise

    async def _safety_stop(self):
        """Best-effort-Stopp, falls der Drucker trotz abgelehntem Druckbefehl losläuft. Fehler werden geschluckt."""
        for _ in range(2):
            try:
                await self._request({"print": {"command": "stop", "param": ""}}, wait=False)
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.3)

    async def files(self) -> list[dict]:
        def run():
            ftp = self._ftp()
            lines: list[str] = []
            try:
                ftp.retrlines("LIST", lines.append)
            finally:
                try:
                    ftp.quit()
                except Exception:  # noqa: BLE001
                    ftp.close()
            out = []
            for ln in lines:
                parts = ln.split(None, 8)
                if len(parts) == 9 and not parts[0].startswith("d") and re.search(r"\.(3mf|gcode)$", parts[8], re.I):
                    out.append({"name": parts[8], "usedSize": int(parts[4]) if parts[4].isdigit() else None,
                                "CreateTime": None})
            return out
        return await asyncio.to_thread(run)

    async def delete_files(self, names: list[str]):
        def run():
            ftp = self._ftp()
            try:
                for n in names:
                    ftp.delete(n.lstrip("/"))
            finally:
                try:
                    ftp.quit()
                except Exception:  # noqa: BLE001
                    ftp.close()
        await asyncio.to_thread(run)

    async def video_url(self) -> str:
        raise RuntimeError("Die Bambu-Kamera wird noch nicht unterstützt.")

    # ---------- Befehle
    async def pause(self):
        await self._request({"print": {"command": "pause", "param": ""}})

    async def resume(self):
        await self._request({"print": {"command": "resume", "param": ""}})

    async def stop(self):
        await self._request({"print": {"command": "stop", "param": ""}})

    async def action(self, action: str, body: dict):
        if action == "refresh":
            await self._push()
            return {"ok": True}
        if action == "light":
            mode = "on" if body.get("on", True) else "off"
            await self._request({"system": {"command": "ledctrl", "led_node": "chamber_light", "led_mode": mode,
                                            "led_on_time": 500, "led_off_time": 500, "loop_times": 0, "interval_time": 0}})
            return {"ok": True}
        return await super().action(action, body)

    async def filaments(self) -> dict:
        """AMS-Fächer (Fach 1 = Index 0 …) und die externe Spule."""
        slots = []
        for a in (self.raw.get("ams") or {}).get("ams") or []:
            for t in a.get("tray") or []:
                if not t.get("tray_type"):
                    continue
                idx = int(a.get("id", 0)) * 4 + int(t.get("id", 0))
                slots.append(_empty(idx) | {"type": t.get("tray_type") or "", "sub": t.get("tray_sub_brands") or "",
                                            "color": _hex(t.get("tray_color")), "name": t.get("tray_sub_brands") or ""})
        if slots:
            return {"source": "AMS", "slots": slots}
        vt = self.raw.get("vt_tray") or {}
        if vt.get("tray_type"):
            slots.append(_empty(0) | {"type": vt.get("tray_type"), "color": _hex(vt.get("tray_color"))})
        return {"source": "Externe Spule", "slots": slots}

    def _sign_status(self) -> str | None:
        """Text für die Details: Zustand des optionalen Signatur-Moduls."""
        if self._sign_error:
            return f"Fehler: {self._sign_error}"
        if not self._signer:
            return None  # nicht eingerichtet → Zeile fällt weg
        return "aktiv (Druckerschlüssel vorhanden)" if self._signer.has_device_key() \
            else "aktiv, warte auf Druckerschlüssel"

    async def details(self) -> dict:
        p = self.raw
        temp = lambda a, b: (f"{_num(p.get(a), '°C', 1)}" + (f" / {_num(p.get(b), '°C')}" if p.get(b) else "")) if p.get(a) is not None else None  # noqa: E731
        ams_rows = []
        for a in (p.get("ams") or {}).get("ams") or []:
            for t in a.get("tray") or []:
                if t.get("tray_type"):
                    ams_rows.append([f"AMS {int(a.get('id', 0)) + 1} Fach {int(t.get('id', 0)) + 1}",
                                     f"{t.get('tray_sub_brands') or t.get('tray_type')} #{str(t.get('tray_color') or '')[:6]}"
                                     + (f", {t['remain']} %" if isinstance(t.get("remain"), int) and t["remain"] >= 0 else "")])
        sections = _secs(
            _sec("Drucker", [["Modell", bambu.model_of(self.serial)], ["Seriennummer", self.serial], ["IP", self.ip],
                             ["WLAN-Signal", p.get("wifi_signal")], ["Signatur (Secure-Firmware)", self._sign_status()],
                             ["Hinweis", "Bambu-Anbindung ist noch ungetestet"]]),
            _sec("Firmware", [[m.get("name"), m.get("sw_ver")] for m in self.modules if m.get("sw_ver")]),
            _sec("Status", [["Zustand", p.get("gcode_state")], ["Fortschritt", _num(p.get("mc_percent"), "%")],
                            ["Restzeit", _num(p.get("mc_remaining_time"), "min")],
                            ["Schicht", f"{p.get('layer_num')} / {p.get('total_layer_num')}" if p.get("total_layer_num") else None],
                            ["Düse", temp("nozzle_temper", "nozzle_target_temper")], ["Bett", temp("bed_temper", "bed_target_temper")],
                            ["Bauraum", temp("chamber_temper", None)], ["Tempostufe", p.get("spd_lvl")],
                            ["Datei", p.get("subtask_name") or p.get("gcode_file")], ["Fehlercode", p.get("print_error") or None]]),
            _sec("AMS", ams_rows))
        return {"sections": sections, "raw": {"print": self.raw, "version": self.modules}}


class BambuCloud(Bambu):
    """Bambu-Drucker über die Bambu-CLOUD (Konto-Login statt LAN-Zugangscode).

    Der Drucker bleibt im normalen Cloud-Modus – KEIN Entwicklermodus, die Companion-App läuft weiter.
    Status und Befehle laufen über die Cloud-MQTT (us/cn.mqtt.bambulab.com), Anmeldung per Bambu-Konto
    (siehe bambu_cloud.py). cfg: user = Geräte-Seriennummer (dev_id), password = Konto-Token (Secret),
    cloud_user = „u_<id>", region = global/china. Druckstart: 3MF in die Cloud laden + project_file über die
    Cloud-MQTT (Bambu signiert selbst). „Nie automatisch drucken" (plate_checked) wird zentral erzwungen.
    EXPERIMENTELL/ungetestet am echten Drucker."""
    kind = "bambu_cloud"
    caps = {"files": False, "camera": False, "light": True, "fans": False, "temps": True, "discover": False,
            "filaments": True, "untested": True, "cloud": True}

    @property
    def cloud_user(self) -> str:
        return (self.cfg.get("cloud_user") or "").strip()

    @property
    def region(self) -> str:
        return (self.cfg.get("region") or "global").strip().lower()

    @property
    def cloud_host(self) -> str:
        return bambu.CLOUD_MQTT.get(self.region, bambu.CLOUD_MQTT["global"])

    # Cloud schonend behandeln: scheitert der Login, NICHT im Minutentakt neu verbinden (sonst stuft Bambus
    # Cloudflare die Anfragen womöglich als Bot ein und blockt). Wartezeit zwischen Versuchen bis zu 5 Minuten.
    _max_wait = 300

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self._cloud_file: dict = {}  # zuletzt hochgeladene Datei {name, url}
        self._uid_tried_at = 0.0     # letzte uid-Abfrage (drosselt die Cloud-Abfragen)
        self._uid_hint = ""          # Klartext-Grund, falls die Benutzer-ID fehlt (für die Anzeige)
        # Der Sendeweg verlangt eine „ip"; im Cloud-Modus gibt es keine – Cloud-Host als Platzhalter,
        # damit der Druckstart nicht mit „Kein Drucker eingerichtet" abbricht.
        if not self.ip:
            self.ip = self.cloud_host
        # WICHTIG: Die Basis startet die Verbindungsschleife nur, wenn beim super().__init__ schon eine „ip"
        # steht – die haben wir aber erst oben gesetzt. Also hier nachholen, sonst bleibt der Cloud-Drucker
        # dauerhaft „getrennt" (Status-MQTT läuft nie an).
        if self.ip and not self._task:
            self._task = asyncio.create_task(self._loop())

    def _init_signer(self):
        pass  # Cloud braucht keine eigene Signatur – Bambus Cloud signiert selbst.

    async def _prepare(self):
        """Benutzer-ID (MQTT-Login „u_<id>") sicherstellen. Ältere Drucker haben keinen gespeicherten
        cloud_user (die uid ließ sich beim Anmelden nicht aus dem Token lesen) – hier aus Token/Konto
        nachholen, damit der Cloud-MQTT-Login gelingt. Kein erneutes Anmelden nötig.
        Die Abfrage ist gedrosselt (höchstens alle 15 Min), damit wiederholte Fehlversuche die Bambu-Cloud
        nicht mit Anfragen überhäufen und dort als Bot auffallen."""
        if self.cloud_user or not self.cfg.get("password"):
            return
        now = time.time()
        if now - self._uid_tried_at < 900:  # vor <15 Min schon probiert – nicht erneut die Cloud fragen
            return
        self._uid_tried_at = now
        try:
            c = bambu_cloud.BambuCloud("", self.region, token=self.cfg.get("password") or "")
            uid = await c.ensure_uid()
            if uid:
                self.cfg["cloud_user"], self._uid_hint = uid, ""  # für diese Sitzung übernehmen
                log.info("%s: Benutzer-ID aus Token/Konto ermittelt (%s)", self.kind, uid)
            else:
                self._uid_hint = c.uid_error or "Token nicht lesbar"
                log.warning("%s: keine Benutzer-ID ermittelbar – %s", self.kind, self._uid_hint)
        except Exception as ex:  # noqa: BLE001
            self._uid_hint = str(ex)
            log.warning("%s: Benutzer-ID konnte nicht ermittelt werden: %s", self.kind, ex)

    def _check_cfg(self):
        # Je nachdem, WAS fehlt, eine eigene Meldung – damit in der App (Fehlerzeile / Drucker-Details → Status)
        # und im Protokoll sofort klar ist, woran es hakt, statt immer nur „Bitte am Bambu-Konto anmelden".
        if not self.serial:
            raise RuntimeError("Kein Drucker gewählt – unter „Verbindung“ einen Drucker aus dem Bambu-Konto auswählen.")
        if not self.cfg.get("password"):
            raise RuntimeError("Kein Zugang gespeichert – bitte erneut am Bambu-Konto anmelden "
                               "(Verbindung → „Anderes Konto / neu anmelden“). Hinweis: Beim Umbenennen/Neu-Anlegen "
                               "eines Cloud-Druckers muss man sich einmal neu anmelden.")
        if not self.cloud_user:
            extra = f" [{self._uid_hint}]" if self._uid_hint else ""
            raise RuntimeError("Benutzer-ID fehlt – bitte erneut am Bambu-Konto anmelden." + extra)

    def _new_mqtt(self) -> bambu.Mqtt:
        return bambu.Mqtt(self.cloud_host, self.mqtt_port, self.cfg.get("password") or "", self.serial,
                          user=self.cloud_user, ssl_ctx=bambu.cloud_tls_context())

    def _cloud_client(self) -> "bambu_cloud.BambuCloud":
        """Cloud-REST-Client aus den gespeicherten Konto-Daten (Token als „password", Region)."""
        self._check_cfg()
        c = bambu_cloud.BambuCloud("", self.region, token=self.cfg.get("password") or "")
        c.username = self.cloud_user  # aus der Konfig, spart einen Abruf
        return c

    async def upload(self, path: Path, filename: str, progress=None):
        """G-Code als schlanke .3mf verpacken und in die Bambu-Cloud laden (kein Entwicklermodus nötig)."""
        name = bambu.threemf_name(filename)
        data, _, self._ams_count[name] = await asyncio.to_thread(bambu.wrap_file, path)
        if progress:
            progress(0.1)
        with data:   # verpackt nur noch ein Bruchteil des G-Codes, die Cloud bekommt sie am Stück
            packed = await asyncio.to_thread(data.read)
        self._cloud_file = await self._cloud_client().upload(name, packed)
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        """Druck über Bambus CLOUD-REST-Schnittstelle starten (POST /v1/iot-service/api/user/print).
        Bambus Server signiert den Druckbefehl selbst und schickt ihn an den Drucker – so macht es Bambu Handy,
        kein Entwicklermodus/keine eigene Signatur. (Der frühere Weg, project_file direkt per Cloud-MQTT zu
        senden, wurde vom Drucker als unsigniert abgelehnt – „Überprüfung des MQTT-Befehls fehlgeschlagen".)"""
        name = bambu.threemf_name(filename)
        if not self._cloud_file or self._cloud_file.get("name") != name:
            raise RuntimeError("Die Datei wurde noch nicht in die Cloud geladen. Bitte erneut senden.")
        use_ams = self._ams_loaded()
        n = self._ams_count.get(name, 1)
        prev, self.code = self.code, 16  # „RUNNING" kann schon vor der Antwort kommen
        try:
            await self._cloud_client().start_print(
                self.serial, name, self._cloud_file["url"],
                ams_mapping=list(range(n)) if use_ams else None, use_ams=use_ams,
                leveling=leveling, timelapse=timelapse)
        except Exception as ex:
            self.code = prev
            raise RuntimeError(f"Cloud-Druckstart fehlgeschlagen: {ex}") from ex

    async def files(self) -> list[dict]:
        return []


# ---------------------------------------------------------------- Kein Drucker
class NoPrinter:
    kind = "none"
    ip = None
    connected = False
    caps = {"files": False, "camera": False, "light": False, "fans": False, "temps": False, "discover": False}

    def close(self):
        pass

    def summary(self) -> dict:
        return {"ip": None, "connected": False, "error": "", "updated": 0, "type": "none", "caps": self.caps,
                "name": "Kein Drucker", "state": "Nur slicen", "state_code": None, "current_status": [0]}

    async def _no(self, *a, **k):
        raise RuntimeError("Kein Drucker eingerichtet – G-Code in der Vorschau herunterladen.")

    upload = start_print = files = delete_files = video_url = action = _no


# ---------------------------------------------------------------- Elegoo (SDCP) mit gleicher Schnittstelle
class Elegoo(sdcp.Printer):
    kind = "sdcp"
    caps = {"files": True, "camera": True, "light": True, "fans": True, "temps": True, "discover": True,
            "history": True, "timelapse": True, "extra": True, "control": True, "filaments": True, "move": True, "bed_z": True,
            "heat": True}

    @staticmethod
    def _canvas_slots(info: dict | None) -> list[dict]:
        """Canvas-Fächer → Slots (Canvas 1 Fach 1 = Index 0 …). Leere Fächer (kein Typ) fallen weg."""
        out = []
        for box in (info or {}).get("canvas_list") or []:
            if box.get("connected") in (0, False):
                continue
            for t in box.get("tray_list") or []:
                typ = str(t.get("filament_type") or "").strip()
                if not typ or typ == "?" or t.get("status") == 0:
                    continue
                clean = lambda v: "" if str(v or "").startswith(("—", "-")) else str(v or "").strip()  # noqa: E731
                name, vendor = clean(t.get("filament_name")), clean(t.get("brand"))
                # „PLA Matte“ → Untertyp „Matte“, „PLA“/„PLA Basic“ → Basic bzw. leer
                sub = name[len(typ):].strip() if name.lower().startswith(typ.lower()) else ""
                idx = int(box.get("canvas_id") or 0) * 4 + int(t.get("tray_id") or 0)
                out.append(_empty(idx) | {"type": typ, "sub": sub, "vendor": vendor, "color": _hex(t.get("filament_color")),
                                          "name": name, "temp": [t.get("min_nozzle_temp"), t.get("max_nozzle_temp")]})
        return sorted(out, key=lambda x: x["index"])

    async def filaments(self) -> dict:
        """Was steckt in welchem Canvas-Fach (Befehl 324, Daten vom RFID-Etikett bzw. am Drucker eingestellt)."""
        info = await self.canvas()
        if not info:
            raise RuntimeError("Kein Canvas erkannt – ist es angeschlossen und die Drucker-Firmware aktuell (ab 1.4.x)?")
        return {"source": "Canvas", "slots": self._canvas_slots(info)}

    async def details(self) -> dict:
        d = self._device_info()
        info = await self.canvas()
        rows = []
        for x in self._canvas_slots(info):
            t = x.get("temp") or [None, None]
            rows.append([f"Fach {x['index'] + 1}", " ".join(v for v in (x["vendor"], x["name"] or x["type"]) if v)
                         + (f" {x['color']}" if x["color"] else "") + (f", {t[0]}–{t[1]} °C" if t[0] and t[1] else "")])
        if info:
            act = info.get("active_tray_id")
            rows.append(["Aktives Fach", int(act) + 1 if isinstance(act, int) and act >= 0 else "keins"])
            rows.append(["Automatisch nachfüllen", "an" if info.get("auto_refill") else "aus"])
        a = self.attributes or {}
        mem = d.get("memory")
        sections = _secs(
            _sec("Geräteinfo", [["Name", d["name"]], ["Modell", d["model"]], ["Hersteller", d["brand"]], ["Firmware", d["firmware"]],
                                ["Protokoll", d["protocol"]], ["IP", d["ip"]], ["MAC", d["mac"]], ["Mainboard", d["mainboard"]],
                                ["Bauraum", d["size"]], ["Kamera", d["camera"]], ["Kamera-Zuschauer", d["video"]],
                                ["Cloud-Verbindungen", d["cloud"]], ["USB-Stick", d["usb"]],
                                ["Freier Speicher", f"{mem / 1e9:.1f} GB" if isinstance(mem, (int, float)) and mem > 1e6 else mem],
                                ["Netzwerk", d["network"]], ["Fähigkeiten", a.get("Capabilities")]]),
            _sec("Bauteile", list(d["parts"].items())),
            _sec("Canvas", rows))
        return {"sections": sections, "raw": {"status": self.status, "attributes": a, "canvas": info}}

    def __init__(self, cfg: dict):
        super().__init__()
        self.set_ip(cfg.get("host"))

    def close(self):
        self.set_ip(None)

    def summary(self) -> dict:
        return super().summary() | {"type": self.kind, "caps": self.caps}

    async def action(self, action: str, body: dict):
        if action == "pause":
            return await self.command(sdcp.CMD_PAUSE)
        if action == "resume":
            return await self.command(sdcp.CMD_RESUME)
        if action == "stop":
            return await self.command(sdcp.CMD_STOP)
        if action == "light":
            return await self.set_light(bool(body.get("on", True)))
        if action == "control":
            # Die Oberfläche sagt TargetTemp…, der Drucker kennt TempTarget… (wie in seinem Status)
            body = {{"TargetTempNozzle": "TempTargetNozzle", "TargetTempHotbed": "TempTargetHotbed"}.get(k, k): v for k, v in body.items()}
            return await self.command(sdcp.CMD_CONTROL, body)
        if action == "refresh":
            return await self.command(sdcp.CMD_STATUS, wait=False)
        if action == "timelapse":
            return await self.command(sdcp.CMD_TIMELAPSE, {"Enable": int(bool(body.get("on", True)))})
        if action == "skip_preheat":
            return await self.command(sdcp.CMD_SKIP_PREHEAT, retry=False)
        if action == "feed_stop":
            return await self.command(sdcp.CMD_FEED_STOP, retry=False)
        if action == "rename":
            name = str(body.get("name") or "").strip()[:40]
            if not name:
                raise RuntimeError("Bitte einen Namen eingeben")
            r = await self.command(sdcp.CMD_RENAME, {"Name": name})
            await self.command(sdcp.CMD_ATTR, wait=False)
            return r
        raise RuntimeError("Unbekannte Aktion")


BAMBU_SHAPE = {"print": {"ams": {"ams": [{"tray": [{}]}]}, "vt_tray": {}, "lights_report": [{}], "gcode_state": VALUE,
                         "subtask_name": VALUE, "gcode_file": VALUE},
               "info": {"module": [{}]}, "system": {}}

CLASSES = {"sdcp": Elegoo, "moonraker": Moonraker, "octoprint": OctoPrint, "prusalink": PrusaLink, "bambu": Bambu,
           "bambu_cloud": BambuCloud, "none": NoPrinter}


def slug(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", (name or "drucker").lower()).strip("-") or "drucker"


class PrinterHub:
    """Hält alle eingerichteten Drucker (jeder mit eigener Verbindung) und den aktiven Drucker der App.
    Alle Zugriffe ohne Drucker-ID gehen an den aktiven Drucker."""

    def __init__(self):
        self.cfgs: dict[str, dict] = {}
        self.devices: dict[str, object] = {}
        self.active: str | None = None

    def configure(self, printers: list[dict], active: str | None = None):
        """printers: [{id, name, type, host, api_key, user, password, …}] – nur geänderte Verbindungen werden neu aufgebaut."""
        new = {}
        for p in printers:
            pid = p.get("id") or slug(p.get("name"))
            conn = {k: str(p.get(k) or "") for k in ("type", "host", "api_key", "user", "password", "sign_dir", "region", "cloud_user")}
            conn["type"] = conn["type"] or "sdcp"
            new[pid] = conn
        for pid in list(self.devices):
            if pid not in new or new[pid] != self.cfgs.get(pid):
                self.devices.pop(pid).close()
                self.cfgs.pop(pid, None)
        for pid, conn in new.items():
            if pid not in self.devices:
                cls = CLASSES.get(conn["type"], NoPrinter)
                try:
                    self.devices[pid] = cls() if cls is NoPrinter else cls(conn)
                except Exception as ex:  # noqa: BLE001 – ein falsch eingetragener Drucker darf nicht den ganzen Server verhindern
                    log.error("Drucker „%s“ konnte nicht eingerichtet werden: %s", pid, ex)
                    self.devices[pid] = NoPrinter()
                self.cfgs[pid] = conn
        self.active = active if active in self.devices else next(iter(self.devices), None)

    def get(self, pid: str | None = None):
        return self.devices.get(pid or self.active) or NoPrinter()

    @property
    def dev(self):
        return self.get()

    def __getattr__(self, name):
        if name in ("cfgs", "devices", "active"):
            raise AttributeError(name)
        return getattr(self.get(), name)
