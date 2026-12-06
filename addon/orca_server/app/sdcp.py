"""Elegoo Centauri Carbon über SDCP (lokal, per IP) – wie OrcaSlicers "ElegooLink".

- WebSocket  ws://IP:3030/websocket   Status, Befehle (Start 128, Pause 129, Stop 130, Weiter 131 ...)
- HTTP POST  http://IP:3030/uploadFile/upload   Datei-Upload in 1-MB-Stücken (MD5, Offset, Uuid)
- UDP 3000   "M99999" als Broadcast zur Drucker-Suche
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import socket
import time
import uuid
from pathlib import Path

import httpx
import websockets

CHUNK = 1024 * 1024

CMD_STATUS, CMD_ATTR = 0, 1
CMD_START, CMD_PAUSE, CMD_STOP, CMD_RESUME = 128, 129, 130, 131
CMD_FILES, CMD_DELETE = 258, 259
CMD_VIDEO, CMD_CONTROL = 386, 403

PRINT_STATUS = {0: "Bereit", 1: "Referenzfahrt", 2: "Absenken", 5: "Wird pausiert", 6: "Pausiert",
                7: "Wird gestoppt", 8: "Gestoppt", 9: "Fertig", 10: "Datei wird geprüft", 13: "Druckt",
                16: "Heizt auf", 18: "Nivelliert", 19: "Nivelliert", 20: "Nivelliert", 21: "Lädt Filament"}
START_ACK = {0: "OK", 1: "Drucker ist beschäftigt", 2: "Datei nicht gefunden", 3: "MD5-Prüfung fehlgeschlagen",
             4: "Datei konnte nicht gelesen werden", 5: "Auflösung passt nicht", 6: "Unbekanntes Dateiformat",
             7: "Datei passt nicht zum Druckermodell"}


async def discover(timeout: float = 2.5) -> list[dict]:
    """Elegoo-Drucker per UDP-Broadcast suchen. Über ein Datagramm-Protokoll statt loop.sock_recvfrom –
    das kennt uvloop (läuft im Add-on über uvicorn[standard]) nicht."""
    loop = asyncio.get_running_loop()
    found: dict[str, dict] = {}

    class _Proto(asyncio.DatagramProtocol):
        def datagram_received(self, data, addr):
            try:
                d = json.loads(data.decode("utf-8", errors="ignore")).get("Data", {})
            except ValueError:
                return
            if not isinstance(d, dict):
                return
            ip = d.get("MainboardIP") or addr[0]
            found[ip] = {"ip": ip, "name": d.get("Name") or d.get("MachineName"), "model": d.get("MachineName"),
                         "id": d.get("MainboardID"), "firmware": d.get("FirmwareVersion")}

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setblocking(False)
    sock.bind(("", 0))
    transport, _ = await loop.create_datagram_endpoint(_Proto, sock=sock)
    try:
        transport.sendto(b"M99999", ("255.255.255.255", 3000))
        await asyncio.sleep(timeout)
    except OSError:
        pass  # kein Netz / Broadcast nicht erlaubt: einfach nichts gefunden
    finally:
        transport.close()
    return list(found.values())


class Printer:
    def __init__(self):
        self.ip: str | None = None
        self.mainboard = ""
        self.status: dict = {}
        self.attributes: dict = {}
        self.connected = False
        self.last_error = ""
        self.updated = 0.0
        self._ws = None
        self._task: asyncio.Task | None = None
        self._pending: dict[str, asyncio.Future] = {}

    # ------------------------------------------------------------ Verbindung
    def set_ip(self, ip: str | None):
        ip = (ip or "").strip() or None
        if ip == self.ip and self._task and not self._task.done():
            return
        self.ip = ip
        self.connected, self.status, self.attributes, self.mainboard = False, {}, {}, ""
        if self._task:
            self._task.cancel()
        if ip:
            self._task = asyncio.create_task(self._loop())

    async def _loop(self):
        while True:
            try:
                async with websockets.connect(f"ws://{self.ip}:3030/websocket", open_timeout=6,
                                              ping_interval=None, max_size=8 * 1024 * 1024) as ws:
                    self._ws, self.connected, self.last_error = ws, True, ""
                    await self._send_raw(CMD_ATTR, {})
                    await self._send_raw(CMD_STATUS, {})
                    pinger = asyncio.create_task(self._ping(ws))
                    try:
                        async for msg in ws:
                            self._handle(msg)
                    finally:
                        pinger.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001
                self.last_error = f"{type(ex).__name__}: {ex}"
            self._ws, self.connected = None, False
            await asyncio.sleep(5)

    async def _ping(self, ws):
        while True:
            await asyncio.sleep(10)
            await ws.send("ping")
            await self._send_raw(CMD_STATUS, {})

    def _handle(self, msg):
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", errors="ignore")
        if msg == "pong":
            return
        try:
            d = json.loads(msg)
        except ValueError:
            return
        self.mainboard = d.get("MainboardID") or d.get("Data", {}).get("MainboardID") or self.mainboard
        if "Status" in d:
            self.status = d["Status"]
            self.updated = time.time()
        if "Attributes" in d:
            self.attributes = d["Attributes"]
        data = d.get("Data")
        if isinstance(data, dict) and data.get("RequestID") in self._pending:
            fut = self._pending.pop(data["RequestID"])
            if not fut.done():
                fut.set_result(data.get("Data", {}))

    async def _send_raw(self, cmd: int, data: dict, wait: bool = False, timeout: float = 15):
        if not self._ws:
            raise RuntimeError("Drucker nicht verbunden")
        rid = uuid.uuid4().hex
        msg = {"Id": "", "Data": {"Cmd": cmd, "Data": data, "RequestID": rid, "MainboardID": self.mainboard,
                                  "TimeStamp": int(time.time() * 1000), "From": 1},
               "Topic": f"sdcp/request/{self.mainboard}"}
        fut = None
        if wait:
            fut = asyncio.get_running_loop().create_future()
            self._pending[rid] = fut
        await self._ws.send(json.dumps(msg))
        if fut:
            try:
                return await asyncio.wait_for(fut, timeout)
            finally:
                self._pending.pop(rid, None)
        return None

    # ------------------------------------------------------------ Befehle
    async def command(self, cmd: int, data: dict | None = None, wait=True):
        return await self._send_raw(cmd, data or {}, wait=wait)

    async def start_print(self, filename: str, leveling: bool, timelapse: bool, bed_pc: bool = False):
        ack = await self.command(CMD_START, {"Filename": f"/local/{filename}", "StartLayer": 0,
                                             "Calibration_switch": int(leveling), "PrintPlatformType": int(bed_pc),
                                             "Tlp_Switch": int(timelapse)})
        code = (ack or {}).get("Ack", -1)
        if code != 0:
            raise RuntimeError(f"Drucker hat Start abgelehnt: {START_ACK.get(code, code)}")

    async def files(self) -> list[dict]:
        r = await self.command(CMD_FILES, {"Url": "/local/"})
        return (r or {}).get("FileList", [])

    async def delete_files(self, names: list[str]):
        await self.command(CMD_DELETE, {"FileList": [f"/local/{n}" if not n.startswith("/") else n for n in names],
                                        "FolderList": []})

    async def video_url(self) -> str:
        r = await self.command(CMD_VIDEO, {"Enable": 1})
        url = (r or {}).get("VideoUrl") or f"{self.ip}:3031/video"
        return url if url.startswith("http") else f"http://{url}"

    async def upload(self, path: Path, filename: str, progress=None):
        data = path.read_bytes()
        md5 = hashlib.md5(data).hexdigest()
        uid = uuid.uuid4().hex
        total = len(data)
        async with httpx.AsyncClient(timeout=120) as client:
            for off in range(0, total, CHUNK):
                chunk = data[off:off + CHUNK]
                r = await client.post(f"http://{self.ip}:3030/uploadFile/upload",
                                      data={"Check": "1", "S-File-MD5": md5, "Offset": str(off), "Uuid": uid,
                                            "TotalSize": str(total)},
                                      files={"File": (filename, chunk, "application/octet-stream")})
                r.raise_for_status()
                body = r.json()
                if str(body.get("code")) != "000000":
                    msgs = "; ".join(f"{m.get('field')}: {m.get('message')}" for m in body.get("messages") or [])
                    raise RuntimeError(f"Upload-Fehler {body.get('code')} {msgs}")
                if progress:
                    progress(min(total, off + len(chunk)) / total)

    def summary(self) -> dict:
        s = self.status or {}
        pi = s.get("PrintInfo") or {}
        st = pi.get("Status")
        return {"ip": self.ip, "connected": self.connected, "error": self.last_error, "updated": self.updated,
                "name": self.attributes.get("Name") or self.attributes.get("MachineName"),
                "firmware": self.attributes.get("FirmwareVersion"),
                "state": PRINT_STATUS.get(st, f"Status {st}" if st is not None else "–"),
                "state_code": st, "current_status": s.get("CurrentStatus"),
                "filename": pi.get("Filename"), "progress": pi.get("Progress"),
                "layer": pi.get("CurrentLayer"), "layers": pi.get("TotalLayer"),
                "ticks": pi.get("CurrentTicks"), "total_ticks": pi.get("TotalTicks"),
                "speed_pct": pi.get("PrintSpeedPct"),
                "nozzle": s.get("TempOfNozzle"), "nozzle_target": s.get("TempTargetNozzle"),
                "bed": s.get("TempOfHotbed"), "bed_target": s.get("TempTargetHotbed"),
                "chamber": s.get("TempOfBox"), "fans": s.get("CurrentFanSpeed"),
                "light": (s.get("LightStatus") or {}).get("SecondLight"),
                "z_offset": s.get("ZOffset"), "coord": s.get("CurrenCoord"), "raw": s}
