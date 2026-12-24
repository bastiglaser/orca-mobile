#!/usr/bin/env python3
"""Simulierter Bambu-Lab-Drucker im LAN-Modus (nur für Tests, kein echter Drucker nötig).

- MQTT über TLS (wie der Drucker auf 8883): Benutzer bblp, Passwort = Zugangscode, schickt wie P1/A1 nur Änderungen
- FTPS mit implizitem TLS (wie der Drucker auf 990): USER/PASS/PBSZ/PROT/TYPE/PASV/STOR/LIST/DELE/QUIT
- „project_file“ startet nur, wenn die .3mf wirklich hochgeladen ist und Metadata/plate_1.gcode enthält
- dev_mode=False: Befehle werden wie bei neuer Firmware ohne Entwicklermodus abgelehnt

Start: python3 tests/mock_bambu.py [mqtt_port] [ftp_port]  (Standard 18883 / 19990)
"""
import asyncio
import io
import json
import ssl
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SERIAL = "01P00A000000001"   # P1S
CODE = "12345678"


def make_ssl() -> ssl.SSLContext:
    d = Path(tempfile.mkdtemp())
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=bambu-mock",
                    "-keyout", str(d / "k.pem"), "-out", str(d / "c.pem")], check=True, capture_output=True)
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(d / "c.pem", d / "k.pem")
    return ctx


def _pkt(t, body):
    n, rl = len(body), bytearray()
    while True:
        d, n = n % 128, n // 128
        rl.append(d | (0x80 if n else 0))
        if not n:
            break
    return bytes([t]) + bytes(rl) + body


async def _read(r):
    h = (await r.readexactly(1))[0]
    m, n = 1, 0
    while True:
        d = (await r.readexactly(1))[0]
        n += (d & 0x7F) * m
        m *= 128
        if not d & 0x80:
            break
    return h, (await r.readexactly(n)) if n else b""


class MockBambu:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.dev_mode = True
        self.logins = {("bblp", CODE)}   # für die Cloud zusätzlich („u_<id>“, Token)
        self.state = {"gcode_state": "IDLE", "mc_percent": 0, "mc_remaining_time": 0, "layer_num": 0, "total_layer_num": 0,
                      "nozzle_temper": 24.5, "nozzle_target_temper": 0, "bed_temper": 23.0, "bed_target_temper": 0,
                      "chamber_temper": 22, "spd_mag": 100, "spd_lvl": 2, "wifi_signal": "-48dBm", "subtask_name": "",
                      "lights_report": [{"node": "chamber_light", "mode": "off"}],
                      "ams": {"ams_exist_bits": "1", "ams": [{"id": "0", "tray": [
                          {"id": "0", "tray_type": "PLA", "tray_sub_brands": "PLA Basic", "tray_color": "FF0000FF", "remain": 80},
                          {"id": "1", "tray_type": "PETG", "tray_sub_brands": "PETG HF", "tray_color": "00FF00FF", "remain": 40},
                          {"id": "2"}, {"id": "3"}]}]}}
        self.commands: list[dict] = []
        self.clients: list = []

    # ---------------- MQTT
    async def send(self, w, obj):
        topic = f"device/{SERIAL}/report".encode()
        w.write(_pkt(0x30, struct.pack("!H", len(topic)) + topic + json.dumps(obj).encode()))
        await w.drain()

    async def broadcast(self, obj):
        for w in list(self.clients):
            try:
                await self.send(w, obj)
            except Exception:  # noqa: BLE001
                self.clients.remove(w)

    async def mqtt(self, r, w):
        try:
            h, body = await _read(r)
            pos = 2 + struct.unpack("!H", body[:2])[0] + 4   # Protokollname, Level, Flags, Keepalive
            fields = []
            while pos < len(body):
                ln = struct.unpack("!H", body[pos:pos + 2])[0]
                fields.append(body[pos + 2:pos + 2 + ln].decode())
                pos += 2 + ln
            _cid, user, pw = (fields + ["", "", ""])[:3]
            ok = (user, pw) in self.logins
            w.write(b"\x20\x02\x00" + (b"\x00" if ok else b"\x05"))
            await w.drain()
            if not ok:
                return w.close()
            self.clients.append(w)
            while True:
                h, body = await _read(r)
                t = h >> 4
                if t == 8:   # SUBSCRIBE
                    w.write(b"\x90\x03" + body[:2] + b"\x00")
                elif t == 12:  # PINGREQ
                    w.write(b"\xd0\x00")
                elif t == 3:
                    tl = struct.unpack("!H", body[:2])[0]
                    assert body[2:2 + tl].decode() == f"device/{SERIAL}/request"
                    await self.on_request(w, json.loads(body[2 + tl:]))
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            if w in self.clients:
                self.clients.remove(w)

    async def on_request(self, w, msg):
        self.commands.append(msg)
        if "pushing" in msg:
            return await self.send(w, {"print": dict(self.state, command="push_status", msg=0, sequence_id="0")})
        if "info" in msg:
            return await self.send(w, {"info": {"command": "get_version", "sequence_id": msg["info"]["sequence_id"],
                                                "module": [{"name": "ota", "sw_ver": "01.08.00.00"}]}})
        key = next(iter(msg))
        p = msg[key]
        cmd, seq = p.get("command"), p.get("sequence_id")
        reply = {"command": cmd, "sequence_id": seq, "result": "success"}
        if not self.dev_mode:
            reply.update(result="failed", reason="permission denied")
        elif cmd == "project_file":
            name = p["url"].split("/")[-1]
            data = self.files.get(name)
            try:
                z = zipfile.ZipFile(io.BytesIO(data or b""))
                gcode = z.read(p["param"])
            except (zipfile.BadZipFile, KeyError):
                gcode = None
            if gcode is None:
                reply.update(result="failed", reason=f"file not found: {name}")
            else:
                self.state.update(gcode_state="RUNNING", subtask_name=p["subtask_name"], mc_percent=1, mc_remaining_time=30,
                                  total_layer_num=50, layer_num=1, nozzle_target_temper=220, bed_target_temper=60)
        elif cmd == "pause":
            self.state["gcode_state"] = "PAUSE"
        elif cmd == "resume":
            self.state["gcode_state"] = "RUNNING"
        elif cmd == "stop":
            self.state["gcode_state"] = "FAILED"
        elif cmd == "ledctrl":
            self.state["lights_report"] = [{"node": p["led_node"], "mode": p["led_mode"]}]
        await self.send(w, {key: reply})
        # nur die Änderung hinterher (wie P1/A1)
        await self.broadcast({"print": {k: self.state[k] for k in ("gcode_state", "mc_percent", "subtask_name", "lights_report")}})

    async def finish(self):
        self.state.update(gcode_state="FINISH", mc_percent=100, mc_remaining_time=0)
        await self.broadcast({"print": {"gcode_state": "FINISH", "mc_percent": 100, "mc_remaining_time": 0}})

    # ---------------- FTPS (implizit)
    async def ftp(self, r, w):
        async def say(s):
            w.write((s + "\r\n").encode())
            await w.drain()
        await say("220 Bambu mock")
        authed, user, data_srv, data_q = False, "", None, None
        try:
            while line := (await r.readline()).decode().strip():
                cmd, _, arg = line.partition(" ")
                cmd = cmd.upper()
                if cmd == "USER":
                    user = arg
                    await say("331 password")
                elif cmd == "PASS":
                    authed = user == "bblp" and arg == CODE
                    await say("230 ok" if authed else "530 login incorrect")
                elif not authed:
                    await say("530 not logged in")
                elif cmd in ("PBSZ", "PROT", "TYPE"):
                    await say("200 ok")
                elif cmd == "PASV":
                    data_q = asyncio.Queue()

                    async def on_data(dr, dw, q=data_q):
                        await q.put((dr, dw))
                    data_srv = await asyncio.start_server(on_data, "127.0.0.1", 0, ssl=self.ctx)
                    port = data_srv.sockets[0].getsockname()[1]
                    await say(f"227 Entering Passive Mode (127,0,0,1,{port >> 8},{port & 255})")
                elif cmd in ("STOR", "LIST", "NLST"):
                    await say("150 opening")
                    dr, dw = await asyncio.wait_for(data_q.get(), 10)
                    if cmd == "STOR":
                        self.files[arg.lstrip("/")] = await dr.read()
                    else:
                        txt = "".join(f"-rw-rw-rw- 1 root root {len(v)} Dec 08 12:00 {k}\r\n" for k, v in self.files.items())
                        dw.write(txt.encode())
                        await dw.drain()
                    dw.close()
                    data_srv.close()
                    await say("226 done")
                elif cmd == "DELE":
                    ok = self.files.pop(arg.lstrip("/"), None) is not None
                    await say("250 deleted" if ok else "550 not found")
                elif cmd == "QUIT":
                    await say("221 bye")
                    break
                else:
                    await say("502 not implemented")
        except (ConnectionError, ssl.SSLError, asyncio.TimeoutError):
            pass
        w.close()

    async def start(self, mqtt_port=18883, ftp_port=19990):
        self.ctx = make_ssl()
        self.s1 = await asyncio.start_server(self.mqtt, "127.0.0.1", mqtt_port, ssl=self.ctx)
        self.s2 = await asyncio.start_server(self.ftp, "127.0.0.1", ftp_port, ssl=self.ctx)
        return self


async def _main():
    m = await MockBambu().start(*(int(x) for x in sys.argv[1:3]))
    print(f"Bambu-Mock läuft – Seriennummer {SERIAL}, Zugangscode {CODE}")
    await asyncio.gather(m.s1.serve_forever(), m.s2.serve_forever())


if __name__ == "__main__":
    asyncio.run(_main())
