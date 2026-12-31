#!/usr/bin/env python3
"""Simulierter Centauri Carbon (SDCP) für lokale Tests: WebSocket + Upload auf Port 3030, UDP 3000."""
import asyncio
import hashlib
import json
import socket
import time

from aiohttp import web

STATE = {"files": {}, "status": 0, "file": "", "uploads": {}, "ready": {}, "pos": [120.5, 98.0, 1.2]}
HOME = [0.0, 0.0, 0.0]
CHECK_DELAY = 1.5  # wie der echte CC: nach dem Upload ist die Datei kurz „in Prüfung“ und lässt sich nicht starten


def visible():
    return {n: b for n, b in STATE["files"].items() if STATE["ready"].get(n, 0) <= time.time()}
MB = "mock000000000000000000000000mb"


def status_msg():
    return {"Status": {"CurrentStatus": [1 if STATE["status"] == 13 else 0],
                       "PrintInfo": {"Status": STATE["status"], "CurrentLayer": STATE.get("layer", 5), "TotalLayer": 20,
                                     "Filename": STATE["file"], "Progress": 25, "CurrentTicks": 100, "TotalTicks": 400,
                                     "PrintSpeedPct": 100, "TaskId": STATE.get("task", ""), "ErrorNumber": 0},
                       "ZOffset": 0.02, "CurrenCoord": ",".join(f"{v:g}" for v in STATE["pos"]), "TempTargetBox": 0,
                       "TempOfNozzle": 215.3, "TempTargetNozzle": STATE.get("tnoz", 220), "TempOfHotbed": 59.8, "TempTargetHotbed": STATE.get("tbed", 60),
                       "TempOfBox": 31, "CurrentFanSpeed": {"ModelFan": 100, "AuxiliaryFan": 0, "BoxFan": 20},
                       "LightStatus": {"SecondLight": STATE.get("light", 1)}},
            "MainboardID": MB, "TimeStamp": int(time.time()), "Topic": f"sdcp/status/{MB}"}


HISTORY = [
    {"TaskId": "task-ok-1", "TaskName": "Benchy.gcode", "BeginTime": 1796600000, "EndTime": 1796603600, "TaskStatus": 1,
     "AlreadyPrintLayer": 240, "ErrorStatusReason": 0, "TimeLapseVideoStatus": 1,
     "TimeLapseVideoUrl": "http://127.0.0.1:3031/timelapse/task-ok-1.mp4", "Thumbnail": "http://127.0.0.1:3031/thumb/task-ok-1.png"},
    {"TaskId": "task-err-2", "TaskName": "Vase.gcode", "BeginTime": 1796610000, "EndTime": 1796611000, "TaskStatus": 2,
     "AlreadyPrintLayer": 37, "ErrorStatusReason": 3, "TimeLapseVideoStatus": 0, "TimeLapseVideoUrl": "", "Thumbnail": ""},
]


CANVAS = {"active_canvas_id": 0, "active_tray_id": 1, "auto_refill": 1, "canvas_list": [{"canvas_id": 0, "connected": 1, "tray_list": [
    {"tray_id": 0, "brand": "ELEGOO", "filament_type": "PLA", "filament_name": "PLA Basic", "filament_code": "0x0000",
     "filament_color": "#2850DF", "min_nozzle_temp": 190, "max_nozzle_temp": 230, "status": 1},
    {"tray_id": 1, "brand": "ELEGOO", "filament_type": "PLA", "filament_name": "PLA Matte", "filament_code": "0x0001",
     "filament_color": "FFFFFF", "min_nozzle_temp": 190, "max_nozzle_temp": 230, "status": 1},
    {"tray_id": 2, "brand": "—", "filament_type": "?", "filament_name": "—", "filament_color": "", "status": 0},
    {"tray_id": 3, "brand": "Generic", "filament_type": "PETG", "filament_name": "PETG", "filament_color": "#202020",
     "min_nozzle_temp": 230, "max_nozzle_temp": 260, "status": 1}]}]}


async def ws_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    STATE.setdefault("conns", set()).add(ws)
    async for msg in ws:
        if ws in STATE.get("frozen", ()):  # simuliert eine tote Verbindung (z. B. nach WLAN-Wechsel): keine Antwort
            continue
        if msg.data == "ping":
            await ws.send_str("pong")
            continue
        d = json.loads(msg.data)["Data"]
        cmd, data, rid = d["Cmd"], d["Data"], d["RequestID"]
        resp = {"Ack": 0}
        if cmd == 0:
            await ws.send_str(json.dumps(status_msg()))
        elif cmd == 1:
            await ws.send_str(json.dumps({"Attributes": {"Name": STATE.get("name", "Centauri Carbon (Mock)"), "MachineName": "Centauri Carbon",
                                                         "BrandName": "ELEGOO", "FirmwareVersion": "V1.1.40", "ProtocolVersion": "V3.0.0",
                                                         "MainboardIP": "127.0.0.1", "MainboardMAC": "00:11:22:33:44:55", "XYZsize": "256x256x256",
                                                         "NumberOfVideoStreamConnected": STATE.get("streams", 0), "MaximumVideoStreamAllowed": 1,
                                                         "UsbDiskStatus": 0, "RemainingMemory": 5800000000, "CameraStatus": 1,
                                                         "DevicesStatus": {"XMotorStatus": 1, "YMotorStatus": 1, "ZMotorStatus": 1, "ExtruderMotorStatus": 1}},
                                          "MainboardID": MB}))
        elif cmd == 128:
            fn = data["Filename"].split("/")[-1]
            if fn not in visible():
                resp = {"Ack": 2}
            else:
                STATE["status"], STATE["file"] = 13, fn
                new_task(fn)
        elif cmd == 129:
            STATE["status"] = 6
        elif cmd == 131:
            STATE["status"] = 13
        elif cmd == 130:
            STATE["status"] = 8
        elif cmd == 258:
            resp = {"Ack": 0, "FileList": [{"name": f"/local/{n}", "usedSize": len(b), "type": 1} for n, b in visible().items()]}
        elif cmd == 259:
            for n in data["FileList"]:
                STATE["files"].pop(n.split("/")[-1], None)
        elif cmd == 320:
            resp = {"Ack": 0, "HistoryData": [t["TaskId"] for t in HISTORY]}
        elif cmd == 321:
            resp = {"Ack": 0, "HistoryDetailList": [t for t in HISTORY if t["TaskId"] in data.get("Id", [])]}
        elif cmd == 387:
            STATE["timelapse"] = data.get("Enable")
        elif cmd in (132, 133):
            STATE.setdefault("cmds", []).append(cmd)
        elif cmd == 192:
            STATE["name"] = data.get("Name")
        elif cmd == 386:
            resp = {"Ack": 1} if STATE.get("video") == "full" else {"Ack": 0, "VideoUrl": "127.0.0.1:3031/video"}
        elif cmd == 324:  # Canvas (Format wie CC1-Firmware 1.4.49); canvas=off → kein Canvas
            if STATE.get("canvas") == "off":
                resp = {"Ack": 1}
            else:
                resp = {"Ack": 0, **CANVAS}
        elif cmd == 401:  # Bewegen: wie vermutet {"Axis": "X", "Step": mm}; move=distance → nur {"Distance"} gilt
            key = "Distance" if STATE.get("move") == "distance" else "Step"
            ax = "XYZ".find(str(data.get("Axis")))
            if STATE.get("move") == "reject3":   # CC1 nicht referenziert: „Step“ → Code 3, „Distance“ → Code 2
                resp = {"Ack": 3 if "Step" in data else 2}
            elif STATE.get("move") == "reject":   # wie der CC1 bei Basti: Code 2 bei beiden Formaten
                resp = {"Ack": 2}
            elif key not in data or ax < 0 or STATE["status"] == 13:
                resp = {"Ack": 1}
            elif STATE.get("move") == "ignore":
                pass
            else:
                STATE["pos"][ax] = round(STATE["pos"][ax] + float(data[key]), 3)
                STATE.setdefault("moves", []).append(dict(data))
        elif cmd == 402:  # Referenzfahrt
            for a in str(data.get("Axis")):
                STATE["pos"]["XYZ".index(a)] = HOME["XYZ".index(a)]
            STATE.setdefault("homes", []).append(data.get("Axis"))
        elif cmd == 403 and ("TempTargetNozzle" in data or "TempTargetHotbed" in data):
            if STATE.get("temps") != "ignore":   # temps=ignore: quittiert, übernimmt aber nichts
                STATE["tnoz"] = data.get("TempTargetNozzle", STATE.get("tnoz", 220))
                STATE["tbed"] = data.get("TempTargetHotbed", STATE.get("tbed", 60))
        elif cmd == 403 and "LightStatus" in data:
            v = data["LightStatus"].get("SecondLight")
            # Firmware 1.4.x (Modus light=int): true/false wird quittiert, aber ignoriert – nur 1/0 schaltet
            if not (STATE.get("light_mode") == "int" and isinstance(v, bool)):
                STATE["light"] = int(bool(v))
        await ws.send_str(json.dumps({"Id": "x", "Data": {"Cmd": cmd, "Data": resp, "RequestID": rid, "MainboardID": MB},
                                      "Topic": f"sdcp/response/{MB}"}))
    return ws


async def mode(request):
    """Verhalten umstellen: light=int (nur Zahl 1/0 schaltet), video=empty (Port 3031 liefert 200 ohne Daten),
    video=full (zusätzlich meldet Befehl 386 „alle Plätze belegt“), video=ok, canvas=off (kein Canvas),
    move=distance (Bewegen nur mit {"Distance"}), move=ignore (quittiert, bewegt sich aber nicht), move=step."""
    for k, key in (("light", "light_mode"), ("video", "video"), ("canvas", "canvas"), ("move", "move"), ("temps", "temps")):
        if k in request.query:
            STATE[key] = request.query[k]
    return web.json_response({"light_mode": STATE.get("light_mode"), "video": STATE.get("video"), "light": STATE.get("light", 1)})


def new_task(fn: str, thumb: bool = True):
    """Wie der echte CC: jeder Druckstart bekommt eine TaskId, die Auftragsdetails (321) enthalten die Bild-URL."""
    tid = f"task-run-{len(HISTORY) + 1}"
    STATE["task"] = tid
    HISTORY.append({"TaskId": tid, "TaskName": fn, "BeginTime": int(time.time()), "EndTime": 0, "TaskStatus": 0,
                    "AlreadyPrintLayer": 0, "ErrorStatusReason": 0, "TimeLapseVideoStatus": 0, "TimeLapseVideoUrl": "",
                    "Thumbnail": f"http://127.0.0.1:3031/thumb/{tid}.png" if thumb else ""})


async def display_start(request):
    """Druck „am Display“ starten (ohne Orca): /mock/start?file=X.gcode[&thumb=0]."""
    STATE["status"], STATE["file"] = 13, request.query.get("file", "Display.gcode")
    new_task(STATE["file"], request.query.get("thumb", "1") == "1")
    return web.json_response({"task": STATE["task"]})


async def status(request):
    """Zustand von Hand setzen: /mock/status?code=6[&reason=6] (reason = ErrorStatusReason im laufenden Auftrag)."""
    STATE["status"] = int(request.query["code"])
    if "layer" in request.query:
        STATE["layer"] = int(request.query["layer"])
    if "reason" in request.query:
        next(t for t in HISTORY if t["TaskId"] == STATE["task"])["ErrorStatusReason"] = int(request.query["reason"])
    return web.json_response({"status": STATE["status"]})


async def freeze(request):
    """Alle jetzt offenen Verbindungen „einfrieren“ – neue Verbindungen funktionieren wieder normal."""
    STATE["frozen"] = set(STATE.get("conns", ())) if request.query.get("on", "1") == "1" else set()
    return web.json_response({"frozen": len(STATE["frozen"])})


async def local_file(request):
    """Wie CC V1.4.49: gibt Dateien nur im Ruhezustand her, Bereich nur als „von-bis“ (sonst ganze Datei)."""
    data = STATE["files"].get(request.match_info["name"])
    if data is None or STATE["status"] not in (0, 8, 9):
        return web.Response(status=404)
    a, _, b = request.headers.get("Range", "").removeprefix("bytes=").partition("-")
    if not a or not b:
        return web.Response(body=data)
    a, b = int(a), min(int(b), len(data) - 1)
    return web.Response(status=206, body=data[a:b + 1], headers={"Content-Range": f"bytes {a}-{b}/{len(data)}"})


async def upload(request):
    form = await request.post()
    f = form["File"]
    uid, off, total = form["Uuid"], int(form["Offset"]), int(form["TotalSize"])
    buf = STATE["uploads"].setdefault(uid, bytearray(total))
    chunk = f.file.read()
    buf[off:off + len(chunk)] = chunk
    if off + len(chunk) >= total:
        if hashlib.md5(bytes(buf)).hexdigest() != form["S-File-MD5"]:
            return web.json_response({"code": "111111", "messages": [{"field": "md5", "message": "mismatch"}]})
        STATE["files"][f.filename] = bytes(buf)
        STATE["ready"][f.filename] = time.time() + CHECK_DELAY
        print("Upload fertig:", f.filename, total, "Bytes")
    return web.json_response({"code": "000000", "messages": None, "data": None, "success": True})


JPG = bytes.fromhex(  # gültiges 16×16-JPEG
    "ffd8ffe000104a46494600010100000100010000ffdb004300100b0c0e0c0a100e0d0e1211101318281a181616183123251d"
    "283a333d3c3933383740485c4e404457453738506d51575f626768673e4d71797064785c656763ffdb004301111212181518"
    "2f1a1a2f63423842636363636363636363636363636363636363636363636363636363636363636363636363636363636363"
    "6363636363636363ffc00011080010001003012200021101031101ffc4001f00000105010101010101000000000000000001"
    "02030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114"
    "328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a53545556"
    "5758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5"
    "b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffc4001f010003"
    "0101010101010101010000000000000102030405060708090a0bffc400b51100020102040403040705040400010277000102"
    "031104052131061241510761711322328108144291a1b1c109233352f0156272d10a162434e125f11718191a262728292a35"
    "363738393a434445464748494a535455565758595a636465666768696a737475767778797a82838485868788898a92939495"
    "969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9ea"
    "f2f3f4f5f6f7f8f9faffda000c03010002110311003f00a3451457a07967ffd9"
)


import os  # noqa: E402
if os.environ.get("MOCK_CAM_JPG"):  # eigenes Kamerabild (z. B. für Erklärvideos)
    JPG = open(os.environ["MOCK_CAM_JPG"], "rb").read()


async def video(request):
    """MJPEG-Strom wie die CC-Kamera (Port 3031). Zählt offene Ströme, damit Tests hängende Ströme sehen."""
    if STATE.get("video") in ("empty", "full"):
        return web.Response(status=200, content_type="multipart/x-mixed-replace")
    resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame"})
    await resp.prepare(request)
    STATE["streams"] = STATE.get("streams", 0) + 1
    try:
        while True:
            await resp.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + JPG + b"\r\n")
            await asyncio.sleep(0.2)
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        STATE["streams"] -= 1
    return resp


async def timelapse(request):
    return web.Response(body=b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 1000, content_type="video/mp4")


async def thumb(request):
    return web.Response(body=JPG, content_type="image/jpeg")


async def streams(request):
    return web.json_response({"streams": STATE.get("streams", 0)})


class Disc(asyncio.DatagramProtocol):
    def connection_made(self, t):
        self.t = t

    def datagram_received(self, data, addr):
        if data == b"M99999":
            self.t.sendto(json.dumps({"Id": "x", "Data": {"Name": "CC Mock", "MachineName": "Centauri Carbon",
                                                          "MainboardIP": "127.0.0.1", "MainboardID": MB}}).encode(), addr)


async def main():
    app = web.Application(client_max_size=10 * 1024 * 1024)
    app.router.add_get("/websocket", ws_handler)
    app.router.add_post("/uploadFile/upload", upload)
    app.router.add_get("/mock/freeze", freeze)
    app.router.add_get("/local/{name}", local_file)
    app.router.add_get("/mock/mode", mode)
    app.router.add_get("/mock/start", display_start)
    app.router.add_get("/mock/status", status)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 3030).start()
    vapp = web.Application()
    vapp.router.add_get("/video", video)
    vapp.router.add_get("/streams", streams)
    vapp.router.add_get("/timelapse/{name}", timelapse)
    vapp.router.add_get("/thumb/{name}", thumb)
    vrunner = web.AppRunner(vapp)
    await vrunner.setup()
    await web.TCPSite(vrunner, "127.0.0.1", 3031).start()
    loop = asyncio.get_running_loop()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 3000))
    await loop.create_datagram_endpoint(Disc, sock=s)
    print("Mock-Drucker läuft")
    await asyncio.Event().wait()


asyncio.run(main())
