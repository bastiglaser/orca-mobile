#!/usr/bin/env python3
"""Alle Druckertypen simuliert, alle Funktionen durch die echte App-Schnittstelle:  python3 tests/all_printers_test.py [typ …]
Startet Server, Mini-Profile, fake_orca und alle nachgestellten Drucker selbst (kein Docker, kein echter Drucker).
Geprüft je Typ: Verbindungstest (richtig/falsch/nicht erreichbar), Hochladen, Start nur mit „Platte leer“, Zuordnung zum Auftrag,
Pause/Weiter/Stopp, Warteschlange, Verlauf, Spulenabzug, Dateien, Temperaturen, Vorheizen, Trocknen, Bewegen, Licht, Kamera, Filamente."""
import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ALL = ["cc", "klipper", "u1", "octo", "prusa", "prusapi", "bambu", "cloud"]
want = [a for a in sys.argv[1:] if a in ALL]
ROOT = Path(__file__).resolve().parent.parent
if len(want) != 1:   # je Typ ein eigener Prozess (eigener Server), alle gleichzeitig
    runs = [(k, subprocess.Popen([sys.executable, __file__, k], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for k in want or ALL]
    bad = 0
    import signal
    signal.signal(signal.SIGTERM, lambda *a: ([p.terminate() for _, p in runs], sys.exit(1)))
    open_ = dict(runs)
    out = {k: [] for k in open_}
    for k, p in runs:   # laufend mitlesen, damit kein Puffer vollläuft
        threading.Thread(target=lambda k=k, p=p: out[k].extend(p.stdout), daemon=True).start()
    while open_:
        for k, p in list(open_.items()):
            if p.poll() is not None:
                time.sleep(.2)
                print("".join(out[k]).strip(), flush=True)
                bad += p.returncode != 0
                del open_[k]
        time.sleep(.3)
    print(f"\n{len(runs) - bad} von {len(runs)} Druckertypen ohne Fehler")
    sys.exit(1 if bad else 0)
KIND = want[0]
T0 = time.time()
VERBOSE = "-v" in sys.argv
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "addon/orca_server_beta")]
import testprofiles as tp  # noqa: E402

T = tp.T
tp.profiles()
orca = T / "orca"
orca.write_text(f'#!/bin/sh\nexec {sys.executable} {ROOT}/tests/fake_orca.py "$@"\n')
orca.chmod(0o755)
(T / "data").mkdir()
os.environ.update(DATA_DIR=str(T / "data"), ORCA_PROFILES=str(T / "prof"), ORCA_BIN=str(orca), OPTIONS_FILE=str(T / "none.json"))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
import mock_bambu  # noqa: E402
from app import bambu, bambu_cloud, main, printers  # noqa: E402

PORT = 8790 + ALL.index(KIND)
c = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=60)
fails: list[str] = []
SER_CLOUD = mock_bambu.SERIAL
procs = []
CAM = 3040 + ALL.index(KIND)


def mock(name, port, **env):
    procs.append(subprocess.Popen([sys.executable, str(ROOT / "tests" / name)], env={**os.environ, "MOCK_PORT": str(port), "MOCK_CAM": f"http://127.0.0.1:{CAM}/video", **env}, stdout=subprocess.DEVNULL))


if KIND == "cc":
    mock("mock_printer.py", 3030)
if KIND == "octo":
    mock("mock_octoprint.py", 5005)
if KIND in ("klipper", "u1"):
    mock("mock_moonraker.py", {"klipper": 7125, "u1": 7126}[KIND], MOCK_DUR="60", MOCK_U1="1" if KIND == "u1" else "0")
if KIND in ("prusa", "prusapi"):
    mock("mock_prusalink.py", {"prusa": 5006, "prusapi": 5007}[KIND], MOCK_STORAGE="usb" if KIND == "prusa" else "local")

# ---- Bambu (LAN, LAN ohne Entwicklermodus, Cloud) laufen in einem eigenen Faden
BL, BC = mock_bambu.MockBambu(), mock_bambu.MockBambu()
BC.logins = {("u_42", "tok")}
bloop = asyncio.new_event_loop()


async def _bstart():
    if KIND == "bambu":
        await BL.start(18883, 19990)
    if KIND == "cloud":
        await BC.start(18884, 19991)

threading.Thread(target=bloop.run_forever, daemon=True).start()
asyncio.run_coroutine_threadsafe(_bstart(), bloop).result(10)
printers.Bambu.mqtt_port, printers.Bambu.ftp_port = 18883, 19990
printers.BambuCloud.mqtt_port = 18884
bambu.CLOUD_MQTT.update({"global": "127.0.0.1"})
bambu.cloud_tls_context = bambu.tls_context
CLOUD_FILES: dict = {}


async def cloud_send(self, method, path, body=None):
    """Bambu-Cloud: Upload-Adresse und Druckstart (der Server schickt den Befehl an den Drucker)."""
    if self.token != "tok":
        return bambu_cloud._Resp(401, "{}")
    if "/user/upload" in path:
        fn = re.search(r"filename=([^&]+)", path).group(1)
        return bambu_cloud._Resp(200, json.dumps({"upload_url": f"https://cloud.test/{fn}?sig=1"}))
    if path.endswith("/user/print"):
        if body["dev_id"] != SER_CLOUD or body["url"] not in CLOUD_FILES:
            return bambu_cloud._Resp(200, json.dumps({"code": 5, "message": "file not found"}))
        BC.state.update(gcode_state="RUNNING", subtask_name=body["subtask_name"], mc_percent=1, layer_num=1, total_layer_num=50, mc_remaining_time=30)
        asyncio.run_coroutine_threadsafe(BC.broadcast({"print": dict(BC.state)}), bloop)
        return bambu_cloud._Resp(200, json.dumps({"code": 0, "message": "success"}))
    return bambu_cloud._Resp(404, "{}")


async def cloud_put(self, url, data, content_type=None):
    CLOUD_FILES[url.split("?")[0]] = data

bambu_cloud.BambuCloud._send, bambu_cloud.BambuCloud._put = cloud_send, cloud_put

srv = uvicorn.Server(uvicorn.Config(main.app, port=PORT, log_level="error"))
threading.Thread(target=srv.run, daemon=True).start()


# ---------------------------------------------------------------- Kamera (MJPEG) für Klipper/OctoPrint
def camera():
    import io
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (64, 48), "#446688").save(b, "JPEG")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(b.getvalue()) + b.getvalue() + b"\r\n")
                    time.sleep(.2)
            except OSError:
                pass
    s = ThreadingHTTPServer(("127.0.0.1", CAM), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()


if KIND != "cc":
    camera()


# ---------------------------------------------------------------- Hilfen
def until(fn, t=25, step=.2):
    end = time.time() + t
    while time.time() < end:
        try:
            v = fn()
        except httpx.HTTPError:
            v = None
        if v:
            return v
        time.sleep(step)
    return None


def st():
    return c.get("/api/printer/status").json()


class Watch:
    """Zeichnet alle Zustände auf, die die App zwischendurch zeigt."""
    def __enter__(self):
        self.seen, self.run = [], True

        def loop():
            with httpx.Client(base_url=c.base_url, timeout=10) as k:
                while self.run:
                    try:
                        s = k.get("/api/printer/status").json()["state_code"]
                        if self.seen[-1:] != [s]:
                            self.seen.append(s)
                    except (httpx.HTTPError, KeyError):
                        pass
                    time.sleep(.15)
        self.t = threading.Thread(target=loop)
        self.t.start()
        return self

    def __exit__(self, *a):
        self.run = False
        self.t.join()


ENGL = re.compile(r"client error|server error|for url|traceback|all connection attempts|errno|expecting value|NoneType|KeyError", re.I)


def germ(r):
    t = r.json().get("detail") if r.status_code >= 400 else r.json().get("text", "")
    return bool(t) and not ENGL.search(str(t))


def fin_http(port):
    return lambda: httpx.post(f"http://127.0.0.1:{port}/mock/finish")


def fin_bambu(m):
    return lambda: asyncio.run_coroutine_threadsafe(m.finish(), bloop).result(5)


def cc_finish():
    httpx.get("http://127.0.0.1:3030/mock/status?code=9")


TYPES = {
    "cc": ({"name": "Centauri Carbon", "type": "sdcp", "host": "127.0.0.1"}, None, cc_finish),
    "klipper": ({"name": "Voron", "type": "moonraker", "host": "127.0.0.1:7125"}, None, fin_http(7125)),
    "u1": ({"name": "Snapmaker U1", "type": "moonraker", "host": "127.0.0.1:7126"}, None, fin_http(7126)),
    "octo": ({"name": "Ender OctoPrint", "type": "octoprint", "host": "127.0.0.1:5005", "api_key": "OCTOKEY"}, {"api_key": "falsch"}, fin_http(5005)),
    "prusa": ({"name": "Prusa MK4", "type": "prusalink", "host": "127.0.0.1:5006", "user": "maker", "password": "geheim"}, {"password": "falsch"}, fin_http(5006)),
    "prusapi": ({"name": "Prusa MK3 Pi", "type": "prusalink", "host": "127.0.0.1:5007", "user": "maker", "password": "geheim"}, {"password": "falsch"}, fin_http(5007)),
    "bambu": ({"name": "Bambu P1S", "type": "bambu", "host": "127.0.0.1", "user": mock_bambu.SERIAL, "password": mock_bambu.CODE}, {"password": "falsch"}, fin_bambu(BL)),
    "cloud": ({"name": "Bambu Cloud", "type": "bambu_cloud", "host": "", "user": SER_CLOUD, "password": "tok", "cloud_user": "u_42", "region": "global"},
              {"password": "falsch"}, fin_bambu(BC)),
}
RESULT: dict = {}


def run(kind, cfg, bad, finish, job):
    row = RESULT[kind] = {}

    def ck(name, cond, info=""):
        row[name] = bool(cond)
        if VERBOSE:
            print(f"   {time.time() - T0:5.0f} s  {name}", flush=True)
        if not cond:
            fails.append(f"{cfg['name']}: {name} {info}")
            print(f"   FEHLER {name} {str(info)[:260]}", flush=True)
        return cond
    print(f"— {cfg['name']}", flush=True)
    t = cfg["type"]

    def test(**kw):
        r = c.post("/api/printer/test", json={**cfg, **kw})
        return r
    r = test()
    ck("Verbindungstest", r.json()["ok"], r.text)
    if bad:
        r = test(**bad)
        ck("Falscher Zugang", not r.json()["ok"] and germ(r), r.text)
    if t not in ("sdcp", "bambu_cloud"):
        r = test(host="127.0.0.1:9") if t != "bambu" else None
        if r:
            ck("Nicht erreichbar", not r.json()["ok"] and germ(r), r.text)
    c.put("/api/state", json={"active_printer": kind}).raise_for_status()
    ck("Verbunden", until(lambda: st()["connected"]), st())
    s = st()
    caps = s["caps"]
    act = lambda a, b=None: c.post(f"/api/printer/action/{a}", json=b or {})  # noqa: E731
    fname = f"{job['name']}.gcode"

    # --- Start nur mit „Platte leer“
    r = c.post(f"/api/printer/send/{job['id']}", json={"start": True})
    ck("Kein Start ohne „Platte leer“", r.status_code == 400 and "Druckplatte leer" in r.text and st()["state_code"] not in (13, 16), r.text)
    sp = c.post("/api/spools", json={"name": f"PLA {kind}", "type": "PLA", "left": 500, "in": {"printer": kind, "slot": 0}})
    sid = sp.json().get("id") or next(x["id"] for x in c.get("/api/spools").json()["spools"] if x["name"] == f"PLA {kind}")
    with Watch() as w:
        r = c.post(f"/api/printer/send/{job['id']}", json={"start": True, "plate_checked": True})
        if not ck("Senden + Start", r.status_code == 200, r.text):
            return
        ck("Zeigt „Druckt“", until(lambda: st()["state_code"] in (13, 16), 20), st())
        time.sleep(8)
        if t == "sdcp":
            httpx.get("http://127.0.0.1:3030/mock/status?code=13")
        ck("Druckt weiter", until(lambda: st()["state_code"] == 13), st())
        ck("Start ohne Fehlzustand", not {8, 9, -1} & set(w.seen[1:]), w.seen)
    s = st()
    ck("Dateiname", re.sub(r"\.gcode.*$", "", str(s["filename"])) == job["name"], s["filename"])
    j = c.get("/api/printer/job").json()
    ck("Auftragsbild", j["job"] == job["id"], j)
    main.queue.history[-1]["started"] -= 4000   # nach der ersten Zeit zählt nur noch der Dateiname
    j = c.get("/api/printer/job").json()
    ck("Auftragsbild (später)", j["job"] == job["id"], j)
    ck("Werte beim Druck", s["nozzle"] is not None and s["bed"] is not None and s["progress"] is not None, s)
    # während des Drucks gesperrt
    r = c.post("/api/printer/move", json={"axis": "X", "dist": 1})
    ck("Bewegen gesperrt im Druck", r.status_code in (400, 409) and germ(r), r.text)
    r = c.post("/api/printer/preheat", json={"minutes": 10})
    ck("Vorheizen gesperrt im Druck", r.status_code in (400, 409) and germ(r), r.text)
    r = c.post(f"/api/printer/send/{job['id']}", json={"start": True, "plate_checked": True})
    ck("Zweiter Start abgelehnt", r.status_code == 400 and germ(r), r.text)
    ck("Druck läuft danach noch", until(lambda: st()["state_code"] == 13, 6), st())
    if caps.get("heat"):
        r = c.post("/api/printer/temps", json={"nozzle": 215, "bed": 62, "live": True})
        ck("Temperatur im Druck", r.status_code == 200 and until(lambda: st()["bed_target"] == 62, 8), r.text)
    # --- Pause / Weiter / Stopp
    with Watch() as w:
        r = act("pause")
        ck("Pause", r.status_code == 200 and until(lambda: st()["state_code"] == 6), (r.text, st()["state_code"]))
        time.sleep(4)
        r = act("resume")
        ck("Weiter", r.status_code == 200 and until(lambda: st()["state_code"] == 13), (r.text, st()["state_code"]))
        time.sleep(7)
        ck("Pause/Weiter ohne Fehlzustand", not {8, 9, -1, 0} & set(w.seen), w.seen)
    r = act("stop")
    ck("Stopp", r.status_code == 200 and until(lambda: st()["state_code"] == 8), (r.text, st()["state_code"]))
    h = until(lambda: next((x for x in c.get("/api/stats").json()["history"] if x["printer"] == kind and x["result"] == "abgebrochen"), None), 10)
    ck("Verlauf „abgebrochen“", h)
    ck("„Platte abräumen“", c.get("/api/queue").json()["awaiting_clear"])

    # --- Warteschlange, fertig, Spule
    left = lambda: next(x for x in c.get("/api/spools").json()["spools"] if x["id"] == sid)["left"]  # noqa: E731
    before = left()
    c.post("/api/queue", json={"jobs": [job["id"]]}).raise_for_status()
    r = c.post("/api/queue/confirm", json={})
    ck("Warteschlange fragt nach Platte", r.status_code == 400 and "leer" in r.text, r.text)
    r = c.post("/api/queue/confirm", json={"plate_checked": True})
    ck("Warteschlange startet", r.status_code == 200 and until(lambda: st()["state_code"] in (13, 16)), r.text)
    time.sleep(9)
    if t == "sdcp":
        httpx.get("http://127.0.0.1:3030/mock/status?code=13")
        time.sleep(5)
    finish()
    ck("Erkennt „Fertig“", until(lambda: st()["state_code"] == 9, 15), st()["state_code"])
    q = until(lambda: next((i for i in c.get("/api/queue").json()["items"] if i["status"] == "fertig"), None), 10)
    ck("Warteschlange „fertig“", q, c.get("/api/queue").json()["items"])
    ck("Spule abgezogen", abs(before - left() - 3.21) < .1, (before, left()))

    # --- Dateien
    if caps.get("files"):
        r = c.get("/api/printer/files")
        fl = r.json() if r.status_code == 200 else []
        hit = next((f["name"] for f in fl if job["name"] in f["name"].replace("_", " ")), None)   # OctoPrint: „Halter_klein_2“
        ck("Dateiliste", hit, r.text)
        if hit:
            r = c.post("/api/printer/files/print", json={"name": hit})
            ck("Datei: kein Start ohne „Platte leer“", r.status_code == 400 and "leer" in r.text, r.text)
            r = c.post("/api/printer/files/print", json={"name": hit, "plate_checked": True})
            ck("Datei drucken", r.status_code == 200 and until(lambda: st()["state_code"] in (13, 16)), r.text)
            time.sleep(8)
            ck("Datei druckt", until(lambda: st()["state_code"] in (13, 16), 3), st()["state_code"])
            ck("Stopp (2)", act("stop").status_code == 200 and until(lambda: st()["state_code"] in (8, 0)), st()["state_code"])
            time.sleep(4)
            r = c.post("/api/printer/files/delete", json={"names": [hit]})
            ck("Datei löschen", r.status_code == 200 and not [f for f in c.get("/api/printer/files").json() if f["name"] == hit], r.text)
            r = c.post("/api/printer/files/print", json={"name": "gibtsnicht.gcode", "plate_checked": True})
            ck("Fehlende Datei: Klartext", r.status_code == 400 and germ(r), r.text)
    if t == "sdcp":
        httpx.get("http://127.0.0.1:3030/mock/status?code=0")
        time.sleep(3)

    # --- Heizen / Bewegen
    if caps.get("heat"):
        r = c.post("/api/printer/temps", json={"nozzle": 200, "bed": 55})
        ck("Temperatur setzen", r.status_code == 200 and until(lambda: st()["bed_target"] == 55 and st()["nozzle_target"] == 200, 8), r.text)
        ck("Zu heiß abgelehnt", c.post("/api/printer/temps", json={"nozzle": 400}).status_code == 400)
        r = c.post("/api/printer/preheat", json={"minutes": 10})
        ck("Vorheizen", r.status_code == 200 and until(lambda: st()["bed_target"] == 100 and st()["preheat"], 8), r.text)
        r = c.post("/api/printer/preheat/off")
        ck("Vorheizen aus", r.status_code == 200 and until(lambda: st()["bed_target"] == 0 and not st()["preheat"], 8), r.text)
        r = c.post("/api/printer/dry", json={"bed": 50, "hours": 1, "label": "PLA"})
        ck("Trocknen", r.status_code == 200 and until(lambda: st()["bed_target"] == 50, 8), r.text)
        c.post("/api/printer/preheat/off")
    else:
        r = c.post("/api/printer/temps", json={"bed": 50})
        ck("Heizen: klare Absage", r.status_code == 400 and germ(r), r.text)
    r = c.post("/api/printer/home", json={"axes": "XY"})
    r2 = c.post("/api/printer/move", json={"axis": "X", "dist": 10})
    if caps.get("move"):
        ck("Referenzfahrt + Bewegen", r.status_code == 200 and r2.status_code == 200, (r.text, r2.text))
    else:
        ck("Bewegen: klare Absage", r2.status_code == 400 and germ(r2), r2.text)
    # --- Licht, Kamera, Filamente, Details, Verlauf
    if caps.get("light"):
        ck("Licht", act("light", {"on": True}).status_code == 200 and until(lambda: st()["light"], 8)
           and act("light", {"on": False}).status_code == 200 and until(lambda: st()["light"] is False or st()["light"] == 0, 8), st()["light"])
    r = c.get("/api/printer/plate-check")
    if caps.get("camera"):
        r2 = c.get("/api/printer/snapshot")
        ck("Kamerabild", r2.status_code == 200 and r2.content[:2] == b"\xff\xd8", r2.text[:200])
        ck("Leere-Platte-Bild", c.post("/api/printer/reference").status_code == 200 and c.get("/api/printer/plate-check").status_code == 200)
    else:
        ck("Ohne Kamera kein Fehler", r.status_code == 200 and r.json().get("no_camera"), r.text)
    r = c.get("/api/printer/filaments")
    if caps.get("filaments"):
        ck("Eingelegte Filamente", r.status_code == 200 and "slots" in r.json() and (kind == "klipper" or r.json()["slots"]), r.text)
    else:
        ck("Filamente: klare Absage", r.status_code == 400 and germ(r), r.text)
    r = c.get("/api/printer/details")
    ck("Drucker-Details", r.status_code == 200 and r.json()["sections"], r.text)
    r = c.get("/api/printer/history")
    ck("Verlauf vom Drucker", r.status_code == 200 and (r.json() or not caps.get("history")), r.text)
    if caps.get("control"):
        r = act("control", {"PrintSpeedPct": 90})
        ck("Tempo", r.status_code == 200, r.text)


def main_():
    if not until(lambda: c.get("/api/info").status_code == 200, 40):
        raise SystemExit("Server startet nicht")
    todo = {k: v for k, v in TYPES.items() if k == KIND}
    c.put("/api/state", json={"setup_done": True, "active_printer": next(iter(todo)),
                              "printers": [{"id": k, **v[0]} for k, v in todo.items()]}).raise_for_status()
    m = c.post("/api/models/primitive", json={"kind": "cube", "x": 20, "y": 20, "z": 20}).json()
    j = c.post("/api/slice", json={"objects": [{"id": m["id"], "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 128, 128, 0, 1]}], "machine": tp.M,
                                   "process": "0.20mm Standard @Elegoo CC 0.4 nozzle", "filament": "Elegoo PLA @ECC", "name": "Halter klein 2",
                                   "bed_type": "Textured PEI Plate"}).json()
    j = until(lambda: (lambda x: x if x["status"] in ("fertig", "fehler") else None)(c.get(f"/api/jobs/{j['id']}").json()), 60)
    assert j and j["status"] == "fertig", j
    for k, v in todo.items():
        t0 = time.time()
        try:
            run(k, *v, j)
        except Exception as ex:  # noqa: BLE001
            fails.append(f"{k}: Abbruch {type(ex).__name__}: {ex}")
            print("   ABBRUCH", type(ex).__name__, ex, flush=True)
        print(f"   {sum(RESULT[k].values())}/{len(RESULT[k])} ok, {time.time() - t0:.0f} s", flush=True)
    (T / "ergebnis.json").write_text(json.dumps(RESULT, ensure_ascii=False))


import signal  # noqa: E402
signal.signal(signal.SIGTERM, lambda *a: ([p.terminate() for p in procs], os._exit(1)))
try:
    main_()
finally:
    for p in procs:
        p.terminate()
sys.stdout.flush()
os._exit(1 if fails else 0)
