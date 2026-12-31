"""Elegoo Centauri Carbon über SDCP (lokal, per IP) – wie OrcaSlicers "ElegooLink".

- WebSocket  ws://IP:3030/websocket   Status, Befehle (Start 128, Pause 129, Stop 130, Weiter 131 ...)
- HTTP POST  http://IP:3030/uploadFile/upload   Datei-Upload in 1-MB-Stücken (MD5, Offset, Uuid)
- UDP 3000   "M99999" als Broadcast zur Drucker-Suche
"""
from __future__ import annotations

import asyncio
from collections import deque
import hashlib
import json
import logging
import re
import socket
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import httpx
import websockets

from .shape import VALUE, fit

CHUNK = 1024 * 1024
STATUS_SHAPE = {"PrintInfo": {"Status": VALUE, "TaskId": VALUE, "Filename": VALUE}, "LightStatus": {}, "CurrentFanSpeed": {}}
ATTR_SHAPE = {"DevicesStatus": {}, "UsbDiskStatus": VALUE, "CameraStatus": VALUE}

CMD_STATUS, CMD_ATTR = 0, 1
CMD_START, CMD_PAUSE, CMD_STOP, CMD_RESUME = 128, 129, 130, 131
CMD_FEED_STOP, CMD_SKIP_PREHEAT = 132, 133
CMD_RENAME = 192
CMD_FILES, CMD_DELETE = 258, 259
CMD_HISTORY, CMD_TASK = 320, 321
GCODE_TAIL = 512 * 1024   # so viel vom Dateiende lesen (dort stehen Verbrauch und Einstellungen)
CMD_VIDEO, CMD_TIMELAPSE, CMD_CONTROL = 386, 387, 403
CMD_CANVAS = 324  # Canvas-Fächer (CC1 mit Canvas, Firmware 1.4.x)
# Achsen von Hand: 402 Referenzfahrt {"Axis": "X"|"Y"|"Z"|"XYZ"} nutzt auch die HA-Integration elegoo-homeassistant
# beim CC1. 401 Bewegen ist dort nur als Nummer bekannt – das Datenformat ist (noch) nicht dokumentiert, darum
# prüft move() an der gemeldeten Kopfposition, ob sich wirklich etwas bewegt hat.
CMD_MOVE, CMD_HOME = 401, 402

log = logging.getLogger("orca")

# Bedeutung laut Elegoos eigenem Code (ELEGOO-3D/elegoo-link, elegoo_fdm_cc_message_adapter.cpp). 18–22 sind
# Zwischenschritte beim Start und beim Weiterdrucken nach einer Pause, dort wird nicht (mehr) nivelliert.
PRINT_STATUS = {0: "Bereit", 1: "Referenzfahrt", 2: "Absenken", 5: "Wird pausiert", 6: "Pausiert",
                7: "Wird gestoppt", 8: "Gestoppt", 9: "Fertig", 10: "Datei wird geprüft", 11: "Drucker wird geprüft",
                12: "Wird fortgesetzt", 13: "Druckt", 14: "Fehler", 15: "Nivelliert", 16: "Heizt auf",
                17: "Resonanztest", 18: "Druck startet", 19: "Nivellieren fertig", 20: "Aufheizen fertig",
                21: "Referenzfahrt fertig", 22: "Resonanztest fertig", 23: "Lädt Filament", 24: "Entlädt Filament",
                25: "Filament entladen gestört", 26: "Filament entladen pausiert"}
# Grund für Abbruch/Pause (ErrorStatusReason in den Auftragsdetails), laut OpenCentauri-Doku
ERROR_REASON = {0: "", 1: "Übertemperatur (Düse oder Bett)", 3: "Filament leer", 6: "Filament verklemmt/verstopft",
                7: "Automatisches Nivellieren fehlgeschlagen", 12: "USB-Stick während des Drucks entfernt",
                13: "Referenzfahrt X fehlgeschlagen", 14: "Referenzfahrt Z fehlgeschlagen", 17: "Referenzfahrt fehlgeschlagen",
                18: "Druck hat sich vom Bett gelöst", 19: "Allgemeiner Druckfehler", 20: "Motor bewegt sich nicht richtig",
                23: "Referenzfahrt Y fehlgeschlagen", 24: "Fehler in der G-Code-Datei", 25: "Kamera-Verbindungsfehler",
                26: "Netzwerkfehler", 27: "Server-Verbindung fehlgeschlagen", 28: "App-Verbindung während des Drucks getrennt",
                33: "Temperaturfühler Düse ausgefallen", 34: "Temperaturfühler Bett ausgefallen"}
START_STEPS = {10, 11, 15, 16, 17, 18, 19, 20, 21, 22}  # Schritte vor dem eigentlichen Drucken
UPLOAD_BLOCK = {5, 6, 7}  # Wird pausiert, Pausiert, Wird gestoppt
TASK_STATUS = {0: "Sonstiges", 1: "Fertig", 2: "Fehler", 3: "Gestoppt"}
TIMELAPSE_STATUS = {0: "", 1: "vorhanden", 2: "gelöscht", 3: "wird erstellt", 4: "fehlgeschlagen"}
MACHINE_STATUS = {0: "Bereit", 1: "Druckt", 2: "Datei wird übertragen", 3: "Kalibriert", 4: "Gerätetest"}

VIDEO_ACK = {1: "alle Kamera-Plätze am Drucker sind belegt", 2: "Drucker hat keine Kamera", 3: "Kamera-Fehler im Drucker"}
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
        self._last_rx = 0.0          # letzte Nachricht vom Drucker (auch "pong") – erkennt tote Verbindungen
        self._up: asyncio.Event | None = None
        self._gen = 0                # Nummer der aktuellen Verbindungs-Schleife (alte stören die neue nicht)
        self._stopping_since = 0.0   # seit wann der Drucker „Wird gestoppt“ (7) meldet
        self._pause: dict | None = None  # letzte Pause des laufenden Auftrags (Anzahl, Zeit, Schicht, Grund)
        self._last_state: int | None = None
        self._pause_task: asyncio.Task | None = None
        self._stuck_since = 0.0      # seit wann „Bereit/Gestoppt“, aber Maschine noch „Druckt“
        self._pause_cmd_at = 0.0     # letzter bekannter Pause-Befehl (App oder anderes Programm, nie „von selbst“)
        self._sent: deque[str] = deque(maxlen=200)  # eigene Befehle, um fremde zu erkennen
        self._started_at = 0.0       # letzter Druckstart durch dieses Add-on
        self._auto_resumed: set[str] = set()  # Aufträge, bei denen schon einmal automatisch „Weiter“ gesendet wurde

    # ------------------------------------------------------------ Verbindung
    def set_ip(self, ip: str | None):
        ip = (ip or "").strip() or None
        if ip == self.ip and self._task and not self._task.done():
            return
        self.ip = ip
        self.connected, self.status, self.attributes, self.mainboard = False, {}, {}, ""
        self._pause, self._last_state = None, None
        if self._pause_task:
            self._pause_task.cancel()
        if self._task:
            self._task.cancel()
        self._drop("Drucker geändert")
        self._gen += 1
        if ip:
            self._task = asyncio.create_task(self._loop(self._gen))

    def reconnect(self):
        """Verbindung zum Drucker sofort neu aufbauen (z. B. wenn er nicht mehr antwortet)."""
        if not self.ip:
            return
        if self._task:
            self._task.cancel()
        self._drop("Verbindung wird neu aufgebaut")
        self._gen += 1
        self._task = asyncio.create_task(self._loop(self._gen))

    def _event(self) -> asyncio.Event:
        if self._up is None:
            self._up = asyncio.Event()
        return self._up

    async def wait_connected(self, timeout: float = 8) -> bool:
        if self._ws:
            return True
        try:
            await asyncio.wait_for(self._event().wait(), timeout)
        except asyncio.TimeoutError:
            pass
        return self._ws is not None

    def _fail_pending(self, why: str):
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError(why))
        self._pending.clear()

    async def _loop(self, gen: int):
        while gen == self._gen:
            try:
                async with websockets.connect(f"ws://{self.ip}:3030/websocket", open_timeout=6, close_timeout=2,
                                              ping_interval=None, max_size=8 * 1024 * 1024) as ws:
                    if gen != self._gen:
                        return
                    self._ws, self.connected, self.last_error = ws, True, ""
                    self._last_rx = time.time()
                    self._event().set()
                    await self._send_raw(CMD_ATTR, {})
                    await self._send_raw(CMD_STATUS, {})
                    tasks = {asyncio.create_task(self._reader(ws)), asyncio.create_task(self._ping(ws))}
                    try:
                        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    finally:
                        for t in tasks:
                            t.cancel()
                    for t in done:
                        t.result()  # Fehler (z. B. Watchdog) nach außen geben
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001
                if gen == self._gen:
                    self.last_error = f"{type(ex).__name__}: {ex}"
            if gen != self._gen:
                return
            self._drop("Verbindung zum Drucker getrennt")
            await asyncio.sleep(3)

    def _drop(self, why: str):
        self._ws, self.connected = None, False
        if self._up is not None:
            self._up.clear()
        self._fail_pending(why)

    async def _reader(self, ws):
        async for msg in ws:
            self._handle(msg)

    async def _ping(self, ws):
        """Alle 10 s ping + Status. Kommt 30 s lang nichts zurück, ist die Verbindung tot (z. B. nach WLAN-Wechsel
        oder Drucker-Neustart) – dann neu verbinden statt ewig auf einer hängenden Verbindung zu warten."""
        while True:
            await asyncio.sleep(10)
            if time.time() - self._last_rx > 30:
                raise TimeoutError("Drucker antwortet nicht mehr (30 s)")
            await asyncio.wait_for(ws.send("ping"), 5)
            await asyncio.wait_for(self._send_raw(CMD_STATUS, {}), 5)

    def _handle(self, msg):
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", errors="ignore")
        self._last_rx = time.time()
        if msg == "pong":
            return
        try:
            d = json.loads(msg)
        except ValueError:
            return
        if not isinstance(d, dict):
            return
        data = fit(d.get("Data"), {})
        board = d.get("MainboardID") or data.get("MainboardID")
        self.mainboard = board if isinstance(board, str) and board else self.mainboard
        if "Status" in d:
            self.status = fit(d["Status"], STATUS_SHAPE)
            cur = self.status.get("CurrentStatus")
            if cur is not None:
                self.status["CurrentStatus"] = [x for x in (cur if isinstance(cur, list) else [cur]) if isinstance(x, (int, float))]
            self.updated = time.time()
            self._track_pause()
        if "Attributes" in d:
            self.attributes = fit(d["Attributes"], ATTR_SHAPE)
        rid = str(data.get("RequestID"))
        if data.get("Cmd") in (CMD_START, CMD_PAUSE, CMD_STOP, CMD_RESUME) and rid not in self._sent:
            # Antwort auf einen Befehl, den nicht wir geschickt haben (HA-Integration, Elegoo-App, Slicer am PC …)
            log.warning("Fremder Befehl am Drucker: %s von einem anderen Programm (Antwort %s)",
                        {CMD_START: "Start", CMD_PAUSE: "Pause", CMD_STOP: "Stopp", CMD_RESUME: "Weiter"}[data["Cmd"]], data.get("Data"))
            if data["Cmd"] == CMD_PAUSE:
                self._pause_cmd_at = time.time()
        fut = self._pending.pop(rid, None)
        if fut and not fut.done():
            fut.set_result(fit(data.get("Data"), {}))

    def _track_pause(self):
        """Pausen des laufenden Auftrags merken. Der CC druckt manchmal nach kurzer Zeit von selbst weiter; dann
        wäre der Grund sonst schon wieder weg, bevor man hinschaut."""
        pi = (self.status or {}).get("PrintInfo") or {}
        st, tid = pi.get("Status"), pi.get("TaskId") or ""
        if st is None:
            return
        if self._pause and tid and self._pause["task"] and tid != self._pause["task"]:
            self._pause = None  # neuer Auftrag
        prev, self._last_state = self._last_state, st
        if st != prev:
            s = self.status
            log.info("Druckerzustand: %s → %s (Schicht %s, Ziel Düse/Bett %s/%s °C, Kopf %s)", PRINT_STATUS.get(prev, prev), PRINT_STATUS.get(st, st),
                     pi.get("CurrentLayer"), s.get("TempTargetNozzle"), s.get("TempTargetHotbed"), s.get("CurrenCoord"))
        if st not in (5, 6) or prev in (5, 6):
            return
        self._pause = {"task": tid, "count": (self._pause or {}).get("count", 0) + 1, "at": time.time(),
                       "layer": pi.get("CurrentLayer"), "reason": "",
                       # Diagnose: nach welchem Schritt (z. B. 19 = Nivellieren fertig) und mit welcher Fehlernummer pausiert wurde
                       "after": PRINT_STATUS.get(prev, f"Status {prev}") if prev is not None else "", "errno": pi.get("ErrorNumber"), "prev_code": prev,
                       "current": list((self.status or {}).get("CurrentStatus") or [])}
        if self._pause_task:
            self._pause_task.cancel()
        self._pause_task = asyncio.create_task(self._fetch_pause_reason(self._pause))

    async def _fetch_pause_reason(self, pause: dict):
        """Grund beim Drucker abfragen (nur lesen). Er steht evtl. erst kurz nach Beginn der Pause fest."""
        for wait in (0.5, 2, 4):
            await asyncio.sleep(wait)
            try:
                pause["reason"] = await self.task_reason(pause["task"], retry=False)
            except Exception as ex:  # noqa: BLE001 – reine Zusatzinfo, darf nie stören
                log.debug("Pausengrund nicht lesbar: %s", ex)
            if pause["reason"]:
                break
        log.info("Pause-Rohdaten (Status): %s", json.dumps(self.status, ensure_ascii=False)[:1500])  # für die spätere Ursachenanalyse
        await self._auto_resume(pause)
        log.info("Druck pausiert (Schicht %s, %s. Pause, davor: %s, Fehlernummer %s, Maschinenstatus %s): %s", pause["layer"], pause["count"],
                 pause.get("after"), pause.get("errno"), pause.get("current"), pause["reason"] or "kein Grund gemeldet")

    async def _auto_resume(self, pause: dict):
        """Der CC pausiert nach dem Nivellieren manchmal von selbst, ohne Grund und ohne Meldung (Basti 28.–31.12.).
        Dann EINMAL „Weiter“ senden – nur beim Start eines von diesem Add-on gestarteten Auftrags, in Schicht 0, ohne
        Grund und ohne Fehlernummer, in den ersten 10 Minuten, nicht
        kurz nach dem Pause-Knopf der App oder dem Pause-Befehl eines anderen Programms. Jede andere Pause bleibt unberührt.
        Nach der Referenzfahrt (1) läuft die Datei schon und der Kopf ist geparkt: echter PAUSE-Befehl, nicht übergehen."""
        tid = pause.get("task") or ""
        if (pause.get("reason") or pause.get("errno") or not tid or tid in self._auto_resumed or time.time() - self._started_at > 600
                or time.time() - self._pause_cmd_at < 60
                or pause.get("layer") not in (0, None) or pause.get("prev_code") not in START_STEPS or pause is not self._pause):
            return
        for _ in range(10):  # „Wird pausiert“ (5) erst abwarten, bis „Pausiert“ (6) da ist
            st = ((self.status or {}).get("PrintInfo") or {}).get("Status")
            if st == 6:
                break
            if st != 5:
                return
            await asyncio.sleep(0.5)
        self._auto_resumed.add(tid)
        log.warning("Pause direkt nach dem Start ohne Grund (davor: %s): sende einmalig Weiter", pause.get("after"))
        try:
            ack = (await self.command(CMD_RESUME, retry=False) or {}).get("Ack")
            pause["auto_resumed"] = ack == 0
            log.info("Automatisches Weiter: Antwort des Druckers %s (0 = angenommen)", ack)
        except Exception as ex:  # noqa: BLE001
            log.warning("Automatisches Weiter fehlgeschlagen: %s", ex)

    async def _send_raw(self, cmd: int, data: dict, wait: bool = False, timeout: float = 15):
        if not self._ws:
            raise RuntimeError("Drucker nicht verbunden")
        rid = uuid.uuid4().hex
        self._sent.append(rid)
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
    async def command(self, cmd: int, data: dict | None = None, wait=True, retry=True, timeout: float = 10):
        """Befehl senden. Antwortet der Drucker nicht, wird die Verbindung neu aufgebaut und der Befehl einmal
        wiederholt (nur bei Befehlen, die man gefahrlos doppelt senden darf – nie beim Druckstart)."""
        if cmd == CMD_PAUSE:
            self._pause_cmd_at = time.time()
        if not self._ws and self.ip:
            await self.wait_connected(8)
        try:
            return await self._send_raw(cmd, data or {}, wait=wait, timeout=timeout)
        except (asyncio.TimeoutError, ConnectionError, RuntimeError, websockets.ConnectionClosed) as ex:
            if not retry or not self.ip:
                raise RuntimeError("Drucker antwortet nicht – bitte gleich noch einmal versuchen") from ex
            self.reconnect()
            if not await self.wait_connected(10):
                raise RuntimeError(f"Drucker nicht erreichbar ({self.last_error or 'keine Verbindung'})") from ex
            return await self._send_raw(cmd, data or {}, wait=wait, timeout=timeout)

    async def wait_file(self, filename: str, timeout: float = 20) -> bool:
        """Nach dem Upload warten, bis der Drucker die Datei in seiner Liste führt. Der Centauri Carbon prüft
        die Datei nach dem letzten Stück noch kurz – ein sofortiger Start meldete dann „Datei nicht gefunden“."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                names = {str(f.get("name", "")).split("/")[-1] for f in await self.files()}
                if filename in names:
                    return True
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(1)
        return False

    async def start_print(self, filename: str, leveling: bool, timelapse: bool, bed_pc: bool = False):
        payload = {"Filename": f"/local/{filename}", "StartLayer": 0, "Calibration_switch": int(leveling),
                   "PrintPlatformType": int(bed_pc), "Tlp_Switch": int(timelapse)}
        code = -1
        for attempt in range(4):
            # kein automatischer Neuversuch bei fehlender Antwort: sonst könnte ein Druck doppelt starten
            ack = await self.command(CMD_START, payload, retry=False, timeout=15)
            code = (ack or {}).get("Ack", -1)
            if code != 2:  # nur „Datei nicht gefunden“ (Datei noch in Prüfung) kurz abwarten und erneut
                break
            await asyncio.sleep(2 + attempt)
        if code == 0:
            self._started_at = time.time()
        if code != 0:
            raise RuntimeError(f"Drucker hat Start abgelehnt: {START_ACK.get(code, code)}")

    async def files(self) -> list[dict]:
        r = await self.command(CMD_FILES, {"Url": "/local/"})
        return (r or {}).get("FileList", [])

    async def file_grams(self, filename: str) -> list[float] | None:
        """Verbrauch je Filament (g) aus einer Datei auf dem Drucker lesen, z. B. nach einem Start am Display.
        Der CC liefert Dateien unter /local/ aus, aber nur wenn er nicht druckt (Firmware 1.4.49, laut HA-Integration
        elegoo-homeassistant). Die Werte stehen am Dateiende, darum reicht das letzte Stück. None = nicht lesbar."""
        path = filename if filename.startswith("/") else f"/local/{filename}"
        if not self.ip or not path.startswith("/local/"):
            return None
        url = f"http://{self.ip}:3030" + quote(path)
        async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=5)) as c:
            async def end(rng: str) -> tuple[bytes, int]:
                """Letztes Stück der Antwort und Dateigröße (0 = keine Teilantwort)"""
                buf = b""
                async with c.stream("GET", url, headers={"Range": rng}) as r:
                    r.raise_for_status()
                    async for part in r.aiter_bytes(65536):
                        buf = (buf + part)[-GCODE_TAIL:]
                    size = r.headers.get("content-range", "").rpartition("/")[2] if r.status_code == 206 else ""
                return buf, int(size) if size.isdigit() else 0
            data, size = await end("bytes=0-1023")
            if size > 1024:
                data, _ = await end(f"bytes={max(size - GCODE_TAIL, 0)}-{size - 1}")
        m = re.search(rb"^; filament used \[g\]\s*=\s*([\d., ]+)", data, re.M)
        return [float(x) for x in m[1].decode().split(",") if x.strip()] if m else None

    async def delete_files(self, names: list[str]):
        await self.command(CMD_DELETE, {"FileList": [f"/local/{n}" if not n.startswith("/") else n for n in names],
                                        "FolderList": []})

    async def canvas(self) -> dict | None:
        """Canvas-Zustand (Befehl 324): {active_canvas_id, active_tray_id, auto_refill, canvas_list:[{canvas_id,
        connected, tray_list:[{tray_id, brand, filament_type, filament_name, filament_color, min/max_nozzle_temp,
        status}]}]}. None, wenn kein Canvas angeschlossen ist oder die Firmware den Befehl nicht kennt."""
        if (self.status or {}).get("AmsConnectStatus") == 0:
            return None
        try:
            r = await self.command(CMD_CANVAS, {}, retry=False, timeout=6)
        except RuntimeError:
            return None
        if not r or r.get("Ack", 0) != 0:
            return None
        info = r.get("canvas_info") if isinstance(r.get("canvas_info"), dict) else r
        return info if info.get("canvas_list") else None

    async def history(self, limit: int = 20) -> list[dict]:
        """Druckverlauf direkt vom Drucker (neueste zuerst)."""
        r = await self.command(CMD_HISTORY, {}, timeout=10)
        ids = [i for i in (r or {}).get("HistoryData") or [] if isinstance(i, str) and i]
        if not ids:
            return []
        ids = ids[-limit:] if len(ids) > limit else ids
        d = await self.command(CMD_TASK, {"Id": ids}, timeout=15)
        out = []
        for t in fit(d, {"HistoryDetailList": [{}]}).get("HistoryDetailList") or []:
            reason = t.get("ErrorStatusReason") or 0
            tl = t.get("TimeLapseVideoStatus") or 0
            out.append({"id": t.get("TaskId"), "name": t.get("TaskName"), "begin": t.get("BeginTime"), "end": t.get("EndTime"),
                        "status": TASK_STATUS.get(t.get("TaskStatus"), t.get("TaskStatus")), "status_code": t.get("TaskStatus"),
                        "reason_code": reason, "reason": ERROR_REASON.get(reason, f"Code {reason}" if reason else ""),
                        "layers": t.get("AlreadyPrintLayer"), "timelapse": TIMELAPSE_STATUS.get(tl, ""),
                        "has_video": tl == 1 and bool(t.get("TimeLapseVideoUrl")), "has_thumb": bool(t.get("Thumbnail")),
                        "video_url": t.get("TimeLapseVideoUrl"), "thumb_url": t.get("Thumbnail")})
        out.sort(key=lambda x: x.get("begin") or 0, reverse=True)
        return out

    _thumb: tuple = ("", "", None, "")  # (TaskId, URL, Bilddaten, Content-Type) des laufenden Auftrags

    async def current_thumb(self) -> tuple[str, bytes, str] | None:
        """Vorschaubild des laufenden Auftrags direkt vom Drucker – auch wenn am Display gestartet.
        Weg: Status.PrintInfo.TaskId → Befehl 321 (Auftragsdetails) → Feld „Thumbnail“ (URL am Drucker,
        beim CC2 auch data:-URI). Ergebnis: (TaskId, Bild, Content-Type) oder None. Je Auftrag nur einmal geholt."""
        tid = (self.status.get("PrintInfo") or {}).get("TaskId")
        if not tid:
            return None
        if self._thumb[0] == tid and self._thumb[2]:
            return tid, self._thumb[2], self._thumb[3]
        try:
            d = await self.command(CMD_TASK, {"Id": [tid]}, retry=False, timeout=8)
        except RuntimeError:
            return None
        lst = fit(d, {"HistoryDetailList": [{}]}).get("HistoryDetailList") or []
        url = str((lst[0].get("Thumbnail") if lst else "") or "")
        if not url:
            return None
        try:
            if url.startswith("data:"):
                import base64
                head, _, b64 = url.partition(",")
                data, ctype = base64.b64decode(b64), head[5:].split(";")[0] or "image/png"
            else:
                if not url.startswith("http"):
                    url = f"http://{self.ip}/{url.lstrip('/')}"
                async with httpx.AsyncClient(timeout=10) as client:
                    r = await client.get(url, follow_redirects=True)
                    r.raise_for_status()
                    data, ctype = r.content, r.headers.get("content-type", "image/png").split(";")[0]
        except Exception:  # noqa: BLE001 – Bild ist Komfort, nie ein Fehler
            return None
        if not data:
            return None
        self._thumb = (tid, url, data, ctype)
        return tid, data, ctype

    async def task_reason(self, task_id: str | None = None, retry: bool = True) -> str:
        """Fehlergrund des aktuellen (oder angegebenen) Auftrags im Klartext, leer wenn keiner."""
        tid = task_id or (self.status.get("PrintInfo") or {}).get("TaskId")
        if not tid:
            return ""
        d = await self.command(CMD_TASK, {"Id": [tid]}, retry=retry, timeout=8)
        lst = fit(d, {"HistoryDetailList": [{}]}).get("HistoryDetailList") or []
        code = (lst[0].get("ErrorStatusReason") if lst else 0) or 0
        return ERROR_REASON.get(code, f"Fehlercode {code}")

    def direct_video_url(self) -> str | None:
        """Kamera-Strom ohne vorherigen Befehl. Der CC liefert auf Port 3031 meist sofort Bilder – so belegt
        nicht jedes Öffnen der Kamera einen weiteren Zuschauer-Platz per Befehl 386."""
        return f"http://{self.ip}:3031/video" if self.ip else None

    def _video_slots(self) -> str:
        a = self.attributes or {}
        if a.get("MaximumVideoStreamAllowed") is None:
            return ""
        return f" (Zuschauer laut Drucker: {a.get('NumberOfVideoStreamConnected')}/{a.get('MaximumVideoStreamAllowed')})"

    async def video_url(self) -> str:
        r = await self.command(CMD_VIDEO, {"Enable": 1})
        ack = (r or {}).get("Ack", 0)
        url = (r or {}).get("VideoUrl")
        if ack and not url:
            await self.command(CMD_ATTR, wait=False)  # Zuschauerzahl auffrischen
            raise RuntimeError(f"Kamera: {VIDEO_ACK.get(ack, f'Drucker meldet Fehler {ack}')}{self._video_slots()}")
        url = url or f"{self.ip}:3031/video"
        return url if url.startswith("http") else f"http://{url}"

    def light_on(self) -> bool | None:
        ls = (self.status or {}).get("LightStatus")
        if not isinstance(ls, dict) or "SecondLight" not in ls:
            return None
        return bool(ls.get("SecondLight"))

    async def set_light(self, on: bool):
        """Licht schalten und prüfen, ob es wirklich geschaltet hat. Früher galt jede Antwort als Erfolg – mit
        Firmware 1.4.x quittierte der CC den Befehl, schaltete aber nicht. Darum: erst das Format, das mit
        Firmware 1.4.49 nachweislich geht (Zahl 1/0), danach das alte Format (true/false)."""
        variants = [{"SecondLight": int(on), "RgbLight": [255, 255, 255] if on else [0, 0, 0]},
                    {"SecondLight": bool(on), "RgbLight": [0, 0, 0]}]
        why = ""
        for v in variants:
            r = await self.command(CMD_CONTROL, {"LightStatus": v})
            ack = (r or {}).get("Ack", 0)
            if ack:
                why = f"Drucker lehnt ab (Code {ack})"
                continue
            if self.light_on() is None:  # Drucker meldet den Lichtzustand nicht → Quittung muss reichen
                return r
            end = time.time() + 4
            while time.time() < end:
                await self._send_raw(CMD_STATUS, {})
                await asyncio.sleep(0.5)
                if self.light_on() == on:
                    return r
            why = "Drucker hat den Befehl bestätigt, das Licht aber nicht geschaltet"
        raise RuntimeError(f"Licht: {why}")

    # ------------------------------------------------------------ Temperaturen
    async def set_temps(self, temps: dict):
        """Zieltemperaturen setzen (Befehl 403, Feldnamen laut OpenCentauri-Doku und HA-Integration) und prüfen, ob der
        Drucker sie übernommen hat. Der CC hat keine Bauraumheizung – „chamber“ wird hier bewusst ignoriert."""
        want = {}
        if "nozzle" in temps:
            want["TempTargetNozzle"] = temps["nozzle"]
        if "bed" in temps:
            want["TempTargetHotbed"] = temps["bed"]
        if not want:
            return
        # Jedes Ziel als eigener Befehl: Der CC nahm Düse+Bett in einem Befehl nicht an (Trocknen startete nicht),
        # während ein einzelnes Bett-Ziel funktioniert.
        for k, v in want.items():
            r = await self.command(CMD_CONTROL, {k: v})
            ack = (r or {}).get("Ack", 0)
            if ack:
                raise RuntimeError(f"Drucker lehnt die Temperatur ab ({k}, Code {ack})")
        end = time.time() + 5
        while time.time() < end:
            await self._send_raw(CMD_STATUS, {})
            await asyncio.sleep(0.5)
            st = self.status or {}
            if all(round(float(st.get(k) or 0)) == v for k, v in want.items()):
                return
        seen = {k: (self.status or {}).get(k) for k in want}
        log.warning("Temperatur gesetzt (Ack 0), Status meldet aber %s statt %s", seen, want)
        raise RuntimeError(f"Drucker hat bestätigt, meldet aber den alten Zielwert ({seen} statt {want}) – bitte am Display prüfen")

    # ------------------------------------------------------------ Achsen von Hand bewegen
    def xyz(self) -> list[float] | None:
        try:
            v = [float(x) for x in str((self.status or {}).get("CurrenCoord") or "").split(",")][:3]
        except ValueError:
            return None
        return v if len(v) == 3 else None

    async def _settle(self, before: list[float] | None, timeout: float = 6.0, need_change: bool = True) -> bool | None:
        """Position abfragen, bis sie sich geändert hat (need_change) bzw. zur Ruhe gekommen ist.
        None = Drucker meldet keine Position."""
        if before is None:
            return None
        t0 = time.time()
        end, last, moved = t0 + timeout, before, False
        while time.time() < end:
            if not need_change and not moved and time.time() - t0 > 4:
                return False  # stand schon am Ziel (z. B. Referenzpunkt) – nichts mehr abzuwarten
            await self._send_raw(CMD_STATUS, {})
            await asyncio.sleep(0.5)
            now = self.xyz()
            if not now:
                continue
            if any(abs(a - b) > 0.05 for a, b in zip(now, before)):
                moved = True
                if need_change:
                    return True
            if not need_change and moved and now == last:
                return True
            last = now
        return moved

    async def move(self, axis: str, dist: float):
        """Kopf/Bett relativ bewegen. Nie wiederholen (retry=False) – eine Bewegung darf nicht doppelt laufen.
        Lehnt der Drucker ein Format ab (Ack ≠ 0), hat er sich nicht bewegt → das zweite Format ist gefahrlos."""
        before = self.xyz()
        tries = []
        for name, data in (("Step", {"Axis": axis, "Step": dist}), ("Distance", {"Axis": axis, "Distance": dist})):
            r = await self.command(CMD_MOVE, data, retry=False)
            ack = (r or {}).get("Ack", 0)
            log.info("SDCP Bewegen %s → Antwort %s, Position vorher %s", data, r, before)
            if ack:
                tries.append(f"{name}: Code {ack}")
                continue
            moved = await self._settle(before)
            log.info("SDCP Bewegen: Position nachher %s (%s)", self.xyz(), "bewegt" if moved else "keine Änderung")
            if moved is False:
                raise RuntimeError("Drucker hat den Befehl bestätigt, meldet aber keine neue Position. "
                                   "Evtl. erst „🏠 X/Y“ (Referenzfahrt) tippen")
            return r
        pos = "Position unbekannt" if not before else "Position X %.1f Y %.1f Z %.1f" % tuple(before)
        hint = ("Der Drucker ist wohl nicht vollständig referenziert: erst „🏠“ (X/Y), dann „🏠 Z“ tippen"
                if tries and tries[0].endswith("Code 3") else
                "evtl. außerhalb des Fahrbereichs, nicht referenziert oder Befehl dieser Firmware unbekannt")
        raise RuntimeError(f"Drucker lehnt Bewegen {axis}{dist:+g} mm ab ({'; '.join(tries)}; {pos}) – {hint}")

    async def home(self, axes: str):
        """Referenzfahrt. X und Y nacheinander (der CC kennt nur X, Y, Z oder XYZ); vor der nächsten Achse warten,
        bis die Position zur Ruhe kommt."""
        for a in (["XYZ"] if axes == "XYZ" else list(axes)):
            before = self.xyz()
            r = await self.command(CMD_HOME, {"Axis": a}, retry=False, timeout=60)
            ack = (r or {}).get("Ack", 0)
            log.info("SDCP Referenzfahrt %s → Antwort %s", a, r)
            if ack:
                raise RuntimeError(f"Drucker lehnt Referenzfahrt {a} ab (Code {ack})")
            await self._settle(before, timeout=40 if "Z" in a else 20, need_change=False)

    async def upload(self, path: Path, filename: str, progress=None):
        # Pausiert/wird pausiert/wird gestoppt: der CC lehnt den Upload mit HTTP 500 ab (Basti 22.12.). Vorher klar warnen.
        sm = self.summary()
        if sm.get("connected") and sm.get("state_code") in UPLOAD_BLOCK:
            why = ""
            try:
                why = await self.task_reason()
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"Der Drucker ist {PRINT_STATUS.get(sm['state_code'], 'beschäftigt').lower()} – Hochladen geht so nicht. "
                               "Alten Auftrag am Drucker-Display stoppen (oder hier „Stopp“), dann erneut senden."
                               + (f" Grund der Pause: {why}." if why else ""))
        def digest():
            with open(path, "rb") as f:
                return hashlib.file_digest(f, "md5").hexdigest()
        md5 = await asyncio.to_thread(digest)
        uid = uuid.uuid4().hex
        total = path.stat().st_size
        # stückweise lesen: große Dateien füllen sonst den Speicher (Raspberry Pi)
        async with httpx.AsyncClient(timeout=120) as client:
            with open(path, "rb") as src:
                for off in range(0, total, CHUNK):
                    chunk = src.read(CHUNK)
                    r = await client.post(f"http://{self.ip}:3030/uploadFile/upload",
                                          data={"Check": "1", "S-File-MD5": md5, "Offset": str(off), "Uuid": uid,
                                                "TotalSize": str(total)},
                                          files={"File": (filename, chunk, "application/octet-stream")})
                    if r.status_code >= 400:
                        raise RuntimeError(f"Der Drucker hat den Upload abgelehnt (HTTP {r.status_code}). Er ist vermutlich noch mit einem "
                                           "Auftrag beschäftigt (z. B. pausiert) oder sein Speicher ist voll. Auftrag am Display stoppen, "
                                           "alte Dateien löschen (Gerät → Dateien) und erneut versuchen.")
                    body = r.json()
                    if str(body.get("code")) != "000000":
                        msgs = "; ".join(f"{m.get('field')}: {m.get('message')}" for m in body.get("messages") or [])
                        raise RuntimeError(f"Upload-Fehler {body.get('code')} {msgs}")
                    if progress:
                        progress(min(total, off + len(chunk)) / total)
        await self.wait_file(filename)

    def summary(self) -> dict:
        s = self.status or {}
        pi = s.get("PrintInfo") or {}
        st = pi.get("Status")
        connected = self.connected and time.time() - self._last_rx < 45
        cs = s.get("CurrentStatus")
        machine = (cs[0] if cs else None) if isinstance(cs, list) else cs
        # Nach einem Stopp behält der CC Schicht/Datei des alten Auftrags in PrintInfo. Gilt nur als „läuft“,
        # wenn der Zustand das sagt. Hängt er (Basti 12.12.: „Bereit“, aber Drucker meint, es läuft noch),
        # sagen wir das klar und lassen „Stopp“ erreichbar.
        if st == 7:
            self._stopping_since = self._stopping_since or time.time()
        else:
            self._stopping_since = 0.0
        stuck = st in (0, 8, 9) and machine == 1
        if stuck:
            self._stuck_since = self._stuck_since or time.time()
        else:
            self._stuck_since = 0.0
        hint = ""
        if st == 7 and time.time() - self._stopping_since > 90:
            hint = "Stoppt seit über 1 Minute – bitte am Drucker-Display prüfen/bestätigen, sonst Drucker aus- und einschalten."
        elif stuck and time.time() - self._stuck_since > 20:
            hint = "Druck ist beendet, der Drucker meldet aber noch „Druckt“ – bitte am Display bestätigen oder „Stopp“ erneut senden."
        return {"ip": self.ip, "connected": connected, "error": self.last_error, "updated": self.updated,
                "name": self.attributes.get("Name") or self.attributes.get("MachineName"),
                "firmware": self.attributes.get("FirmwareVersion"),
                "state": PRINT_STATUS.get(st, f"Status {st}" if st is not None else "–"),
                "state_code": st, "current_status": s.get("CurrentStatus"), "hint": hint,
                "pause": {k: self._pause.get(k) for k in ("count", "at", "layer", "reason", "after", "errno", "auto_resumed")} if self._pause else None,
                "machine_busy": machine == 1,
                "filename": pi.get("Filename"), "progress": pi.get("Progress"),
                "layer": pi.get("CurrentLayer"), "layers": pi.get("TotalLayer"),
                "ticks": pi.get("CurrentTicks"), "total_ticks": pi.get("TotalTicks"),
                "speed_pct": pi.get("PrintSpeedPct"),
                "nozzle": s.get("TempOfNozzle"), "nozzle_target": s.get("TempTargetNozzle"),
                "bed": s.get("TempOfHotbed"), "bed_target": s.get("TempTargetHotbed"),
                "chamber": s.get("TempOfBox"), "fans": s.get("CurrentFanSpeed"),
                "light": (s.get("LightStatus") or {}).get("SecondLight"),
                "z_offset": s.get("ZOffset"), "coord": s.get("CurrenCoord"),
                "machine_state": MACHINE_STATUS.get(machine, ""),
                "chamber_target": s.get("TempTargetBox"), "error_code": pi.get("ErrorNumber"), "task_id": pi.get("TaskId"),
                "device": self._device_info(), "raw": s}

    def _device_info(self) -> dict:
        a = self.attributes or {}
        dev = a.get("DevicesStatus") or {}
        names = {"XMotorStatus": "Motor X", "YMotorStatus": "Motor Y", "ZMotorStatus": "Motor Z", "ExtruderMotorStatus": "Extruder",
                 "TempSensorStatusOfNozzle": "Fühler Düse", "TempSensorStatusOfHotbed": "Fühler Bett"}
        return {"name": a.get("Name"), "model": a.get("MachineName"), "brand": a.get("BrandName"), "firmware": a.get("FirmwareVersion"),
                "protocol": a.get("ProtocolVersion"), "ip": a.get("MainboardIP") or self.ip, "mac": a.get("MainboardMAC"),
                "mainboard": a.get("MainboardID") or self.mainboard, "size": a.get("XYZsize"),
                "video": (f"{a.get('NumberOfVideoStreamConnected')} / {a.get('MaximumVideoStreamAllowed')}"
                          if a.get("MaximumVideoStreamAllowed") is not None else None),
                "cloud": (f"{a.get('NumberOfCloudSDCPServicesConnected')} / {a.get('MaximumCloudSDCPSercicesAllowed')}"
                          if a.get("MaximumCloudSDCPSercicesAllowed") is not None else None),
                "usb": {0: "nicht eingesteckt", 1: "eingesteckt"}.get(a.get("UsbDiskStatus"), a.get("UsbDiskStatus")),
                "memory": a.get("RemainingMemory"), "network": a.get("NetworkStatus"),
                "camera": {0: "nicht verbunden", 1: "verbunden"}.get(a.get("CameraStatus"), a.get("CameraStatus")),
                "parts": {names.get(k, k): {0: "getrennt", 1: "OK"}.get(v, v)
                          for k, v in dev.items() if not isinstance(v, (dict, list))}}
