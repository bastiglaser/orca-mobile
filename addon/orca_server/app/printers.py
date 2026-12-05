"""Drucker-Anbindungen. Alle liefern dieselbe Schnittstelle wie sdcp.Printer (Elegoo):
summary(), upload(), start_print(), files(), delete_files(), video_url(), action(), connected, ip.

Zustandscodes wie beim Elegoo-SDCP, damit Warteschlange und Fertig-Erkennung für alle gleich arbeiten:
0 Bereit · 13 Druckt · 6 Pausiert · 9 Fertig · 8 Abgebrochen/Gestoppt · 16 Heizt auf
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from . import sdcp

STATE_TEXT = {0: "Bereit", 6: "Pausiert", 8: "Abgebrochen", 9: "Fertig", 13: "Druckt", 16: "Heizt auf", -1: "Fehler"}

TYPES = {
    "sdcp": {"name": "Elegoo (Centauri Carbon, SDCP)", "fields": ["host"], "discover": True},
    "moonraker": {"name": "Klipper / Moonraker (Voron, Creality K1/K2, Sovol, Qidi …)", "fields": ["host", "api_key"]},
    "octoprint": {"name": "OctoPrint", "fields": ["host", "api_key"]},
    "prusalink": {"name": "PrusaLink (Prusa MK4/MK3.9/XL/Mini/Core One)", "fields": ["host", "user", "password"]},
    "none": {"name": "Kein Drucker – nur slicen und G-Code herunterladen", "fields": []},
}


def base_url(host: str, default_port: int | None = None) -> str:
    h = (host or "").strip().rstrip("/")
    if not h:
        return ""
    if not h.startswith("http"):
        h = "http://" + h
    if default_port and h.count(":") == 1:  # kein Port angegeben
        h += f":{default_port}"
    return h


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
        return httpx.AsyncClient(timeout=timeout, headers=self.headers(), auth=self.auth())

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
                "bed": d.get("bed"), "bed_target": d.get("bed_target"), "chamber": d.get("chamber"),
                "fans": None, "light": None, "z_offset": None, "coord": None, "raw": {}}

    async def video_url(self) -> str:
        raise RuntimeError("Für diesen Drucker ist keine Kamera eingerichtet.")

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


# ---------------------------------------------------------------- Klipper / Moonraker
class Moonraker(_HttpPrinter):
    kind = "moonraker"
    caps = {"files": True, "camera": True, "light": False, "fans": False, "temps": True, "discover": False}
    MAP = {"standby": 0, "printing": 13, "paused": 6, "complete": 9, "cancelled": 8, "error": -1}

    @property
    def url(self):
        return base_url(self.cfg.get("host"), 7125)

    def headers(self):
        return {"X-Api-Key": self.cfg["api_key"]} if self.cfg.get("api_key") else {}

    async def poll(self):
        async with self.client() as c:
            r = await c.get(f"{self.url}/printer/objects/query",
                            params={"print_stats": "", "virtual_sdcard": "", "extruder": "", "heater_bed": "", "display_status": "", "gcode_move": ""})
            r.raise_for_status()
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
        self.data.update(filename=ps.get("filename"), progress=round(prog * 100), layer=info.get("current_layer"),
                         layers=info.get("total_layer"), elapsed=dur, total=(dur / prog) if prog > 0.01 else None,
                         speed_pct=round((st.get("gcode_move", {}).get("speed_factor") or 1) * 100),
                         nozzle=ex.get("temperature"), nozzle_target=ex.get("target"),
                         bed=bed.get("temperature"), bed_target=bed.get("target"))

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            r = await c.post(f"{self.url}/server/files/upload", data={"root": "gcodes"},
                             files={"file": (filename, path.read_bytes(), "application/octet-stream")})
            r.raise_for_status()
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        async with self.client() as c:
            r = await c.post(f"{self.url}/printer/print/start", params={"filename": filename})
            if r.status_code >= 400:
                raise RuntimeError(f"Drucker hat Start abgelehnt: {r.text[:200]}")
        self.code = 13

    async def _post(self, path, **params):
        async with self.client() as c:
            r = await c.post(f"{self.url}{path}", params=params)
            r.raise_for_status()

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
            r.raise_for_status()
        return [{"name": f["path"], "usedSize": f.get("size"), "CreateTime": f.get("modified")}
                for f in sorted(r.json()["result"], key=lambda f: -(f.get("modified") or 0))]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                (await c.delete(f"{self.url}/server/files/gcodes/{quote(n.lstrip('/'))}")).raise_for_status()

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
    caps = {"files": True, "camera": True, "light": False, "fans": False, "temps": True, "discover": False}

    @property
    def url(self):
        return base_url(self.cfg.get("host"))

    def headers(self):
        return {"X-Api-Key": self.cfg.get("api_key") or ""}

    async def poll(self):
        async with self.client() as c:
            job = await c.get(f"{self.url}/api/job")
            job.raise_for_status()
            j = job.json()
            pr = await c.get(f"{self.url}/api/printer")
            temps = pr.json().get("temperature", {}) if pr.status_code == 200 else {}
        state = (j.get("state") or "").lower()
        comp = (j.get("progress") or {}).get("completion")
        if state.startswith("printing"):
            new = 13
        elif state.startswith("paus"):
            new = 6
        elif state.startswith("cancel"):
            new = 8
        elif state.startswith("error") or state.startswith("offline"):
            new = -1
        else:  # Operational
            new = 0
            if self.code in (13, 6):
                new = 9 if (self.data.get("progress") or 0) >= 99 else 8
        self._set_code(new)
        t0, bed = temps.get("tool0", {}), temps.get("bed", {})
        self.data.update(filename=(j.get("job") or {}).get("file", {}).get("name"),
                         progress=round(comp) if comp is not None else self.data.get("progress"),
                         elapsed=(j.get("progress") or {}).get("printTime"),
                         total=(j.get("job") or {}).get("estimatedPrintTime"),
                         nozzle=t0.get("actual"), nozzle_target=t0.get("target"), bed=bed.get("actual"), bed_target=bed.get("target"))

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            r = await c.post(f"{self.url}/api/files/local", data={"select": "false", "print": "false"},
                             files={"file": (filename, path.read_bytes(), "application/octet-stream")})
            r.raise_for_status()
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        async with self.client() as c:
            r = await c.post(f"{self.url}/api/files/local/{quote(filename)}", json={"command": "select", "print": True})
            if r.status_code >= 400:
                raise RuntimeError(f"OctoPrint hat Start abgelehnt: {r.text[:200]}")
        self.code, self.data["progress"] = 13, 0

    async def _job(self, payload):
        async with self.client() as c:
            (await c.post(f"{self.url}/api/job", json=payload)).raise_for_status()

    async def pause(self):
        await self._job({"command": "pause", "action": "pause"})

    async def resume(self):
        await self._job({"command": "pause", "action": "resume"})

    async def stop(self):
        await self._job({"command": "cancel"})

    async def control(self, body: dict):
        async with self.client() as c:
            if "TargetTempNozzle" in body:
                await c.post(f"{self.url}/api/printer/tool", json={"command": "target", "targets": {"tool0": int(body["TargetTempNozzle"])}})
            if "TargetTempHotbed" in body:
                await c.post(f"{self.url}/api/printer/bed", json={"command": "target", "target": int(body["TargetTempHotbed"])})
            if "PrintSpeedPct" in body:
                await c.post(f"{self.url}/api/printer/printhead", json={"command": "feedrate", "factor": int(body["PrintSpeedPct"])})
        return {"ok": True}

    async def files(self) -> list[dict]:
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/files/local")
            r.raise_for_status()
        fl = [f for f in r.json().get("files", []) if f.get("type") == "machinecode"]
        return [{"name": f["name"], "usedSize": f.get("size"), "CreateTime": f.get("date")} for f in sorted(fl, key=lambda f: -(f.get("date") or 0))]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                (await c.delete(f"{self.url}/api/files/local/{quote(n.lstrip('/'))}")).raise_for_status()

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
    MAP = {"IDLE": 0, "READY": 0, "BUSY": 13, "PRINTING": 13, "PAUSED": 6, "FINISHED": 9, "STOPPED": 8, "ERROR": -1, "ATTENTION": 6}

    @property
    def url(self):
        return base_url(self.cfg.get("host"))

    def auth(self):
        return httpx.DigestAuth(self.cfg.get("user") or "maker", self.cfg.get("password") or "")

    async def poll(self):
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/v1/status")
            r.raise_for_status()
            d = r.json()
        p, job = d.get("printer", {}), d.get("job") or {}
        self._set_code(self.MAP.get(p.get("state"), 0))
        self.job_id = job.get("id")
        self.data.update(progress=job.get("progress"), elapsed=job.get("time_printing"),
                         total=(job.get("time_printing") or 0) + (job.get("time_remaining") or 0) if job else None,
                         nozzle=p.get("temp_nozzle"), nozzle_target=p.get("target_nozzle"),
                         bed=p.get("temp_bed"), bed_target=p.get("target_bed"), speed_pct=p.get("speed"))

    async def upload(self, path: Path, filename: str, progress=None):
        async with self.client(timeout=300) as c:
            r = await c.put(f"{self.url}/api/v1/files/usb/{quote(filename)}", content=path.read_bytes(),
                            headers={"Content-Type": "text/x.gcode", "Overwrite": "?1", "Print-After-Upload": "?0"})
            r.raise_for_status()
        if progress:
            progress(1.0)

    async def start_print(self, filename: str, leveling: bool = False, timelapse: bool = False, bed_pc: bool = False):
        async with self.client() as c:
            r = await c.post(f"{self.url}/api/v1/files/usb/{quote(filename)}")
            if r.status_code >= 400:
                raise RuntimeError(f"Drucker hat Start abgelehnt: {r.text[:200]}")
        self.code = 13

    async def _job(self, method: str, suffix: str = ""):
        jid = getattr(self, "job_id", None)
        if not jid:
            raise RuntimeError("Kein laufender Druck.")
        async with self.client() as c:
            (await c.request(method, f"{self.url}/api/v1/job/{jid}{suffix}")).raise_for_status()

    async def pause(self):
        await self._job("PUT", "/pause")

    async def resume(self):
        await self._job("PUT", "/resume")

    async def stop(self):
        await self._job("DELETE")

    async def files(self) -> list[dict]:
        async with self.client() as c:
            r = await c.get(f"{self.url}/api/v1/files/usb")
            r.raise_for_status()
        ch = [f for f in r.json().get("children", []) if f.get("type") == "PRINT_FILE"]
        return [{"name": f.get("name"), "usedSize": f.get("size"), "CreateTime": f.get("m_timestamp")} for f in ch]

    async def delete_files(self, names: list[str]):
        async with self.client() as c:
            for n in names:
                (await c.delete(f"{self.url}/api/v1/files/usb/{quote(n.lstrip('/'))}")).raise_for_status()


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
    caps = {"files": True, "camera": True, "light": True, "fans": True, "temps": True, "discover": True}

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
            on = bool(body.get("on", True))
            return await self.command(sdcp.CMD_CONTROL, {"LightStatus": {"SecondLight": on, "RgbLight": [0, 0, 0]}})
        if action == "control":
            return await self.command(sdcp.CMD_CONTROL, body)
        if action == "refresh":
            return await self.command(sdcp.CMD_STATUS, wait=False)
        raise RuntimeError("Unbekannte Aktion")


CLASSES = {"sdcp": Elegoo, "moonraker": Moonraker, "octoprint": OctoPrint, "prusalink": PrusaLink, "none": NoPrinter}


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
            conn = {k: str(p.get(k) or "") for k in ("type", "host", "api_key", "user", "password")}
            conn["type"] = conn["type"] or "sdcp"
            new[pid] = conn
        for pid in list(self.devices):
            if pid not in new or new[pid] != self.cfgs.get(pid):
                self.devices.pop(pid).close()
                self.cfgs.pop(pid, None)
        for pid, conn in new.items():
            if pid not in self.devices:
                cls = CLASSES.get(conn["type"], NoPrinter)
                self.devices[pid] = cls() if cls is NoPrinter else cls(conn)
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
