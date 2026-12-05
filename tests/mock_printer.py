#!/usr/bin/env python3
"""Simulierter Centauri Carbon (SDCP) für lokale Tests: WebSocket + Upload auf Port 3030, UDP 3000."""
import asyncio
import hashlib
import json
import socket
import time

from aiohttp import web

STATE = {"files": {}, "status": 0, "file": "", "uploads": {}}
MB = "mock000000000000000000000000mb"


def status_msg():
    return {"Status": {"CurrentStatus": [1 if STATE["status"] == 13 else 0],
                       "PrintInfo": {"Status": STATE["status"], "CurrentLayer": 5, "TotalLayer": 20,
                                     "Filename": STATE["file"], "Progress": 25, "CurrentTicks": 100, "TotalTicks": 400,
                                     "PrintSpeedPct": 100},
                       "TempOfNozzle": 215.3, "TempTargetNozzle": 220, "TempOfHotbed": 59.8, "TempTargetHotbed": 60,
                       "TempOfBox": 31, "CurrentFanSpeed": {"ModelFan": 100, "AuxiliaryFan": 0, "BoxFan": 20},
                       "LightStatus": {"SecondLight": True}},
            "MainboardID": MB, "TimeStamp": int(time.time()), "Topic": f"sdcp/status/{MB}"}


async def ws_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    async for msg in ws:
        if msg.data == "ping":
            await ws.send_str("pong")
            continue
        d = json.loads(msg.data)["Data"]
        cmd, data, rid = d["Cmd"], d["Data"], d["RequestID"]
        resp = {"Ack": 0}
        if cmd == 0:
            await ws.send_str(json.dumps(status_msg()))
        elif cmd == 1:
            await ws.send_str(json.dumps({"Attributes": {"Name": "Centauri Carbon (Mock)", "MachineName": "Centauri Carbon",
                                                         "FirmwareVersion": "V1.1.40"}, "MainboardID": MB}))
        elif cmd == 128:
            fn = data["Filename"].split("/")[-1]
            if fn not in STATE["files"]:
                resp = {"Ack": 2}
            else:
                STATE["status"], STATE["file"] = 13, fn
        elif cmd == 129:
            STATE["status"] = 6
        elif cmd == 131:
            STATE["status"] = 13
        elif cmd == 130:
            STATE["status"] = 8
        elif cmd == 258:
            resp = {"Ack": 0, "FileList": [{"name": f"/local/{n}", "usedSize": len(b), "type": 1} for n, b in STATE["files"].items()]}
        elif cmd == 259:
            for n in data["FileList"]:
                STATE["files"].pop(n.split("/")[-1], None)
        elif cmd == 386:
            resp = {"Ack": 0, "VideoUrl": "127.0.0.1:3031/video"}
        await ws.send_str(json.dumps({"Id": "x", "Data": {"Cmd": cmd, "Data": resp, "RequestID": rid, "MainboardID": MB},
                                      "Topic": f"sdcp/response/{MB}"}))
    return ws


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
        print("Upload fertig:", f.filename, total, "Bytes")
    return web.json_response({"code": "000000", "messages": None, "data": None, "success": True})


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
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 3030).start()
    loop = asyncio.get_running_loop()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 3000))
    await loop.create_datagram_endpoint(Disc, sock=s)
    print("Mock-Drucker läuft")
    await asyncio.Event().wait()


asyncio.run(main())
