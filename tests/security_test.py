#!/usr/bin/env python3
"""Sicherheit und Ausfallsicherheit, ohne Docker und Drucker:  python3 tests/security_test.py
Startet den Server mit genau den Startwerten aus dem Dockerfile. Geprüft: Zugangs-Token, fremde Webseiten, bösartige Modelle,
beschädigte Dateien nach Stromausfall, hängende Orca-Prozesse, doppelter Druckstart, verpasstes Druckende."""
import asyncio
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRV = ROOT / "addon/orca_server_beta"
sys.path[:0] = [str(ROOT / "tests"), str(SRV)]
import testprofiles as tp  # noqa: E402

T = tp.T
tp.profiles()
orca = T / "orca"
orca.write_text(f'#!/bin/sh\nexec {sys.executable} {ROOT}/tests/fake_orca.py "$@"\n')
orca.chmod(0o755)
(T / "data").mkdir()
os.environ.update(DATA_DIR=str(T / "data"), ORCA_PROFILES=str(T / "prof"), ORCA_BIN=str(orca))
import httpx  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("OK    " if ok else "FEHLER"), name, "" if ok else info, flush=True)
    if not ok:
        fails.append(name)


def cmd(addon, port, data):
    """Start wie im Container: CMD aus dem Dockerfile, nur Port und Python getauscht."""
    a = json.loads(re.search(r"^CMD (\[.*\])", (ROOT / f"addon/{addon}/Dockerfile").read_text(), re.M)[1])[1:]
    a[a.index("--port") + 1] = str(port)
    a[a.index("--host") + 1] = "127.0.0.1"
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", *a], cwd=ROOT / "addon" / addon, env={**os.environ, "DATA_DIR": str(data)},
                         stdout=open(Path(data) / "log", "ab"), stderr=subprocess.STDOUT)
    for _ in range(150):
        if p.poll() is not None:
            return None
        try:
            httpx.get(f"http://127.0.0.1:{port}/api/info", timeout=2)
            return p
        except httpx.HTTPError:
            time.sleep(.1)
    p.kill()
    return None


NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
MESH = ('<mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="9" y="0" z="0"/><vertex x="0" y="9" z="0"/><vertex x="0" y="0" z="9"/></vertices>'
        '<triangles><triangle v1="0" v2="2" v3="1"/><triangle v1="0" v2="1" v3="3"/><triangle v1="0" v2="3" v3="2"/><triangle v1="1" v2="2" v3="3"/></triangles></mesh>')


def mf(model):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", model)
    return b.getvalue()


def access(addon, port, private):
    """Token und fremde Webseiten – gleich für Orca Server und Orca CAD."""
    d = Path(tempfile.mkdtemp())
    (d / "options.json").write_text(json.dumps({"access_token": "geheim"}))
    p = cmd(addon, port, d)
    check(f"{addon} startet", p)
    if not p:
        print((d / "log").read_text()[-1500:])
        return
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60) as c:
            tok = {"X-Orca-Token": "geheim"}
            for ip in ("172.30.32.2", "127.0.0.1", "192.168.1.5, 172.30.32.2", "::1"):
                r = c.get(private, headers={"X-Forwarded-For": ip})
                check(f"{addon}: Token lässt sich nicht mit vorgetäuschter Adresse {ip} umgehen", r.status_code == 401, r.status_code)
            check(f"{addon}: falscher Token abgelehnt", c.get(private, headers={"X-Forwarded-For": "1.1.1.1", "X-Orca-Token": "geheiM"}).status_code == 401)
            check(f"{addon}: richtiger Token geht", c.get(private, headers=tok).status_code == 200)
            path = "/api/projects" if addon == "orca_server_beta" else "/api/designs"
            for name, h, want in (("fremde Seite", {"Origin": "http://boese.example"}, 403), ("fremde Seite ohne Origin", {"Sec-Fetch-Site": "cross-site"}, 403),
                                  ("abgeschottete Seite", {"Origin": "null"}, 403), ("eigene Seite", {"Origin": f"http://127.0.0.1:{port}"}, 200),
                                  ("App ohne Angabe", {}, 200), ("Proxy mit eigenem Namen", {"Origin": "https://orca.example", "Sec-Fetch-Site": "same-origin"}, 200),
                                  ("Proxy im Heimnetz", {"Origin": "http://orca.fritz.box"}, 200), ("Proxy per IP", {"Origin": "http://192.168.1.2"}, 200)):
                r = c.post(path, json={"name": "x"}, headers={**tok, **h})
                check(f"{addon}: schreiben, {name} → {want}", r.status_code == want, f"{r.status_code} {r.text[:100]}")
            if addon != "orca_server_beta":
                r = c.post(path, json={"shapes": ["x"]}, headers=tok)
                check("CAD: unsinniger Entwurf abgelehnt", r.status_code == 400, r.status_code)
                n = len(c.get(path, headers=tok).json())
                (d / "designs/abcdef123456.json").write_text('{"id": "abcdef123456", "shapes": [5]}')
                (d / "designs/abcdef123457.json").write_text("[1]")
                r = c.get(path, headers=tok)
                check("CAD: kaputter Entwurf versteckt die anderen nicht", r.status_code == 200 and len(r.json()) >= n, r.text[:100])
                (d / "options.json").write_text('{"access_tok')
                check("CAD: Einstellungen kurz nicht lesbar, Token gilt weiter", c.get(private, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 401 and c.get(private, headers=tok).status_code == 200)
                return
            c.get("/api/state?token=geheim")
            time.sleep(.3)
            check("Token steht nicht im Protokoll", "geheim" not in (d / "log").read_text() and "token=***" in (d / "log").read_text())
            r = c.put("/api/state", headers=tok, json={"connection": {"type": "none", "api_key": "SCHLUESSEL"}, "printers": [{"name": "A", "type": "none", "password": "PASSWORT"}]})
            check("Zugangsdaten verlassen den Server nicht", r.status_code == 200 and "SCHLUESSEL" not in r.text and "PASSWORT" not in r.text, r.text[:200])
            before = c.get("/api/state", headers=tok).json()
            for k, v in (("vendors", [{"a": 1}]), ("connection", [1]), ("printers", [{"id": [1], "name": "x"}]), ("plate", [1]), ("plate", [{"id": {}}]),
                         ("printer_sel", {"x": 1}), ("humidity", {"boxes": [3]}), ("energy", {"printers": {"a": 5}}), ("flush_factor", float("nan"))):
                r = c.put("/api/state", headers={**tok, "Content-Type": "application/json"}, content=json.dumps({k: v}))
                check(f"unsinnige Einstellung {k} abgelehnt", r.status_code == 400, f"{r.status_code} {r.text[:100]}")
            check("Einstellungen danach unverändert", c.get("/api/state", headers=tok).json() == before)
            for b in ({"TargetTempNozzle": 900}, {"TargetTempHotbed": 200}, {"PrintSpeedPct": "x"}):
                check(f"Steuerung lehnt {b} ab", c.post("/api/printer/action/control", headers=tok, json=b).status_code == 400)
            check("zu langer Name: klare Meldung", c.put("/api/presets/process/" + "a" * 400, headers=tok, json={"values": {}}).status_code in (400, 404))
            csp = c.get("/", headers=tok).headers.get("content-security-policy", "")
            check("Oberfläche erlaubt nur eigene Skripte", "script-src 'self' 'sha256-" in csp and "unsafe" not in csp, csp)

            def up(data, fn="a.3mf"):
                t = time.time()
                r = c.post("/api/models", headers=tok, files={"file": (fn, data)}, timeout=40)
                return r.status_code, r.text[:200], time.time() - t
            obj = f'<object id="0">{MESH}</object>' + "".join(f'<object id="{i}"><components>{f"<component objectid=%s/>" % json.dumps(str(i - 1)) * 2}</components></object>' for i in range(1, 30))
            for name, data, fn in (("ZIP-Bombe", mf(" " * 150_000_000), "a.3mf"), ("endlos verschachtelte Baugruppe", mf(f'<model xmlns="{NS}"><resources>{obj}</resources><build><item objectid="29"/></build></model>'), "a.3mf"),
                                   ("Dreieck ohne Punkt", b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\n", "a.obj"), ("ungültige Zahl", b"v nan 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "a.obj")):
                s, txt, dt = up(data, fn)
                check(f"{name}: klare Absage statt Hänger", s == 400 and dt < 20, f"{s} {txt} {dt:.0f}s")
            check("normales 3MF geht weiter", up(mf(f'<model xmlns="{NS}"><resources><object id="1">{MESH}</object></resources><build><item objectid="1"/></build></model>'))[0] == 200)
            check("Export „..“ → 404", c.get("/api/exports/%2e%2e", headers=tok).status_code == 404)
    finally:
        p.kill()


# lesbar, aber unsinniger Inhalt: gilt als Standardwert, die Datei bleibt
ODD = ['{"vendors": [{"a": 1}]}', '{"active_printer": {}, "connection": [1], "plate": [NaN], "machine": 5}', '{"printers": [{"id": {"a": 1}, "name": "x"}]}']


def broken(job):
    """Datei beschädigt (Stromausfall): Der Server muss trotzdem starten und die Datei zur Seite legen."""
    k, (name, bad) = job
    d = Path(tempfile.mkdtemp())
    (d / name).write_text(bad)
    p = cmd("orca_server_beta", 8860 + k, d)
    try:
        ok = p and all(httpx.get(f"http://127.0.0.1:{8860 + k}{u}", timeout=20).status_code == 200 for u in ("/api/state", "/api/queue", "/api/stats", "/api/cloud/status", "/api/spools"))
        return name, bad, ok and (bad in ODD or any(".kaputt-" in f.name for f in d.iterdir()))
    finally:
        if p:
            p.kill()


async def inside():
    import numpy as np
    from app import gcode, main as m, meshes, printqueue, safefile, shape, slicer
    # HA-Seitenleiste ohne Token, auch wenn der Supervisor die Browser-Adresse mitschickt
    m.OPTIONS_FILE.write_text(json.dumps({"access_token": "geheim"}))
    for ip, h, want in (("172.30.32.2", {"X-Forwarded-For": "192.168.1.5"}, 200), ("192.168.1.5", {}, 401)):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(m.app, client=(ip, 1)), base_url="http://x") as c:
            check(f"Zugriff von {ip} mit gesetztem Token → {want}", (await c.get("/api/meta", headers=h)).status_code == want)
            if want == 200:
                r = await c.post("/api/projects", json={"name": "x"}, headers={"Origin": "https://abc.ui.nabu.casa"})
                check("Seitenleiste über Nabu Casa darf schreiben", r.status_code == 200, r.text)
    m.OPTIONS_FILE.write_text('{"access')
    check("Einstellungen kurz nicht lesbar: Token gilt weiter", m._token() == "geheim")
    m.OPTIONS_FILE.unlink()

    # Sicherung
    f = T / "x.json"
    safefile.write_json(f, {"a": 1})
    safefile.backup(f)
    f.write_text("")
    check("beschädigte Datei kommt aus der Sicherung zurück", safefile.read_json(f) == {"a": 1} and json.loads(f.read_text()) == {"a": 1})

    # Orca hängt → beenden, samt Unterprozessen
    pidf = T / "pid"
    slow = T / "slow"
    slow.write_text(f"#!/bin/sh\nsleep 300 & echo $! > {pidf}; wait\n")
    slow.chmod(0o755)
    stl = m.meshes.Mesh("W", [[0, 0, 0], [9, 0, 0], [0, 9, 0], [0, 0, 9]], [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    mid = m.store_model(stl)["id"]
    req = lambda: {"objects": [{"id": mid, "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 99, 99, 0, 1]}], "machine": tp.M,  # noqa: E731
                   "process": "0.20mm Standard @Elegoo CC 0.4 nozzle", "filament": "Elegoo PLA @ECC"}

    async def wait(j):
        for _ in range(300):
            if j.status in ("fertig", "fehler"):
                return
            await asyncio.sleep(.1)
    good, slicer.ORCA_BIN, slicer.TIMEOUT = slicer.ORCA_BIN, str(slow), 2
    j = m.slicer.start(req(), m.models)
    await wait(j)
    child = int(pidf.read_text())

    def alive(pid):
        try:
            return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] not in ("Z", "X")
        except OSError:
            return False
    await asyncio.sleep(.2)
    check("hängende Orca wird mit Klartext-Meldung beendet", j.status == "fehler" and "beendet" in j.error and not alive(child), (j.status, j.error, alive(child)))
    slicer.ORCA_BIN, slicer.TIMEOUT = good, 60
    free, slicer.MIN_FREE = slicer.MIN_FREE, 1 << 62
    j = m.slicer.start(req(), m.models)
    await wait(j)
    check("Platte voll: verständliche Meldung", j.status == "fehler" and "Speicher" in j.error, j.error)
    slicer.MIN_FREE = free
    j = m.slicer.start(req(), m.models)
    await wait(j)
    check("danach slict es normal weiter", j.status == "fertig", j.error)

    # Doppelter Start
    class Dev:
        kind, ip, connected, caps = "test", "1", True, {}
        ups, starts, s = 0, 0, {"connected": True, "state_code": 0, "current_status": [0], "filename": ""}

        def summary(self):
            return self.s

        async def upload(self, *a):
            self.ups += 1
            await asyncio.sleep(.3)

        async def start_print(self, *a):
            self.starts += 1

        def close(self):
            pass
    d, other = Dev(), Dev()
    m.printer.devices, m.printer.active = {"p": d, "q": other}, "p"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(m.app), base_url="http://x") as c:
        await c.post("/api/queue", json={"jobs": [j.id, j.id]})
        r = await asyncio.gather(*(c.post("/api/queue/confirm", json={"plate_checked": True}) for _ in range(3)))
        check("Doppeltipp startet nur EINEN Druck", sorted(x.status_code for x in r) == [200, 400, 400] and d.starts == 1, [x.text[:80] for x in r])
        await asyncio.sleep(.1)

        async def swap():
            await asyncio.sleep(.1)
            m.printer.active = "q"
        d.starts = 0
        m.queue._recent.clear()   # der erste Start ist hier lange vorbei
        r = await asyncio.gather(c.post(f"/api/printer/send/{j.id}", json={"plate_checked": True}), swap())
        check("Druckerwechsel beim Hochladen startet nicht den falschen", r[0].status_code == 200 and (d.starts, other.starts) == (1, 0), (r[0].text, d.starts, other.starts))
    m.printer.active = "p"

    # Druckstart nur mit echter Bestätigung, kein zweiter Start und kein Bewegen, solange der erste anläuft
    def fresh():
        nd = Dev()
        nd.starts, nd.s = 0, dict(Dev.s)
        m.printer.devices = {"p": nd}
        m.queue.items, m.queue.pst = [], {}
        m.queue._recent.clear()
        return nd
    async with httpx.AsyncClient(transport=httpx.ASGITransport(m.app), base_url="http://x") as c:
        d, r = fresh(), []
        for v in ("false", "nein", 1, [1], None):
            r.append((await c.post(f"/api/printer/send/{j.id}", json={"plate_checked": v})).status_code)
        check("Platten-Bestätigung gilt nur als echtes Ja", d.starts == 0 and set(r) == {400}, r)
        r = [(await c.post(f"/api/printer/send/{j.id}", json={"plate_checked": True})).status_code for _ in range(2)]
        check("Zweiter Start direkt danach wird abgewiesen", d.starts == 1 and r[1] >= 400, r)
        r = await c.post("/api/printer/move", json={"axis": "X", "dist": 10})
        check("Bewegen direkt nach dem Start gesperrt", r.status_code >= 400, r.text)
        d = fresh()

        async def foreign():
            await asyncio.sleep(.1)
            d.s.update(state_code=13)
        r = await asyncio.gather(c.post(f"/api/printer/send/{j.id}", json={"plate_checked": True}), foreign())
        check("Fremder Druck beim Hochladen: kein Start", d.starts == 0 and r[0].status_code == 400, r[0].text)

        # Unsinn vom Drucker darf Status und Anzeige nicht lahmlegen
        d = fresh()
        d.s.update(progress=float("nan"), nozzle=float("inf"))
        r = await c.get("/api/printer/status")
        check("NaN vom Drucker → leer statt Fehler", r.status_code == 200 and "NaN" not in r.text, r.text[:120])
        check("Statusfelder mit falschem Aufbau fallen weg", shape.fit({"a": 5, "l": [1, {"x": 2}], "n": 1}, {"a": {}, "l": [{}]}) == {"a": {}, "l": [{"x": 2}], "n": 1})

        # Beschädigte Dateien: verständliche Meldung
        for n, b in (("a.3mf", b"PK kaputt"), ("a.obj", b"v 0 0 0\nf 99999999999999999999 1 1"), ("a.stl", b"")):
            r = await c.post("/api/models", files={"file": (n, b)})
            check(f"Beschädigte {n} → Klartext", r.status_code == 400 and not re.search(r"not a zip|int too|invalid", r.text), r.text)
        for b in (b"[1]", b"5"):
            r = await c.post("/api/profiles/import", files={"file": ("a.json", b)})
            check("Profil mit falschem Aufbau → Klartext", r.status_code == 400 and "Profiltyp" in r.text, r.text)
        g = Path(tempfile.mkdtemp()) / "a.gcode"
        g.write_text("G1 Z.2\nT999999999999\nG1 X10 E1\nT1\nG1 X20 E1\n")
        check("Werkzeugnummer über 255 stört die Vorschau nicht", gcode.parse(g, g.with_suffix(".bin"))["used_tools"] == [0, 1])
        check("Adaptive Höhe rechnet bei Unsinnsgröße nicht ewig", meshes.adaptive_profile(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 1e8]], float), np.array([[0, 1, 2]]), .08, .3) == [])

        # Projekte: anderer Name darf keines ersetzen, eines beschädigt verdeckt die anderen nicht
        ids = [(await c.post("/api/projects", json={"name": n})).json()["id"] for n in ("Teil Ä", "Teil Ö", "Teil Ä")]
        check("Projekt „Teil Ö“ ersetzt nicht „Teil Ä“", ids[0] == ids[2] != ids[1], ids)
        (m.PROJECTS / "kaputt.json").write_text("[1]")
        r = await c.get("/api/projects")
        check("Beschädigtes Projekt verdeckt die anderen nicht", r.status_code == 200 and {"Teil Ä", "Teil Ö"} <= {p["name"] for p in r.json()}, r.text)
        check("Beschädigtes Projekt öffnen → Meldung", (await c.post("/api/projects/kaputt/open")).status_code == 400)
        full, m._store_files = m._store_files, lambda mm, mid: ((m.MODELS / f"{mid}.stl").write_bytes(b"x"), (_ for _ in ()).throw(OSError(28, "voll")))
        n0 = len(list(m.MODELS.iterdir()))
        r = await c.post("/api/models/primitive", json={"kind": "cube", "x": 9, "y": 9, "z": 9})
        m._store_files = full
        check("Volle Platte: keine halben Dateien", r.status_code == 500 and "voll" in r.text and len(list(m.MODELS.iterdir())) == n0, r.text)
    m.printer.devices, m.printer.active = {"p": Dev(), "q": other}, "p"
    m.queue.items, m.queue.pst = [], {}

    # Neustart: Druck war beim Beenden noch unterwegs
    async def quiet(*a, **k):
        pass
    for code, file, want in ((9, "Teil_1.gcode", "fertig"), (8, "Teil 1.gcode", "abgebrochen"), (0, "", "Ende nicht gesehen"), (9, "anderes.gcode", "Ende nicht gesehen")):
        dd = Path(tempfile.mkdtemp())
        (dd / "queue.json").write_text(json.dumps({"items": [{"id": "a", "job": "j", "name": "T", "printer": "p", "status": "druckt", "started": 5},
                                                             {"id": "b", "job": "j", "name": "T", "printer": "p", "status": "startet"}], "printers": {"p": {"current": "a"}}}))
        (dd / "history.json").write_text(json.dumps([{"job": "j", "name": "T", "printer": "p", "started": 5, "result": "druckt", "file": "Teil 1.gcode"}]))
        q = printqueue.PrintQueue(dd, m.printer, m.slicer, m.OPTIONS_FILE)
        q.notify = quiet
        await q._missed_end("p", code, {**Dev.s, "state_code": code, "filename": file})
        check(f"Druckende während des Neustarts ({code}, „{file}“) → {want}", q.history[0]["result"] == want and q.items[0]["status"] == want
              and q.items[1]["status"] == "wartet" and q.pst["p"]["current"] is None, (q.history, q.items))

    # Im Betrieb: Druck endete so früh, dass nie „druckt“ zu sehen war. Kurz nach dem Start gilt „bereit“ noch als normal.
    for age, code, want in ((10, 8, "druckt"), (300, 8, "abgebrochen"), (300, 9, "Ende nicht gesehen"), (300, 0, "Ende nicht gesehen")):
        q = printqueue.PrintQueue(Path(tempfile.mkdtemp()), m.printer, m.slicer, m.OPTIONS_FILE)
        q.notify, q._boot = quiet, time.time() - 9999
        q.history = [{"job": "j", "name": "T", "printer": "p", "started": time.time() - age, "result": "druckt", "file": "Teil.gcode"}]
        await q._missed_end("p", code, {**Dev.s, "state_code": code, "filename": "Teil.gcode"}, False)
        check(f"Verpasstes Druckende nach {age} s ({code}) → {want}", q.history[0]["result"] == want, q.history)


if __name__ == "__main__":
    bad = [(n, b) for n in ("state.json", "queue.json", "history.json", "preheat.json", "orca_cloud.json", "energy.json", "spools.json") for b in ("", '{"a":', "null")]
    bad += [("state.json", b) for b in ODD]
    with ThreadPoolExecutor(6) as ex:
        a = [ex.submit(access, "orca_server_beta", 8851, "/api/state"), ex.submit(access, "orca_cad_beta", 8852, "/api/designs")]
        for n, b, ok in ex.map(broken, enumerate(bad)):
            check(f"startet trotz beschädigter {n} ({b or 'leer'})", ok)
        [x.result() for x in a]
    asyncio.run(inside())
    print(f"\n{len(fails)} Fehler" if fails else "\nAlles OK")
    sys.exit(1 if fails else 0)
