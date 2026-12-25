#!/usr/bin/env python3
"""Test der Bambu-Lab-Anbindung (LAN-Modus) gegen tests/mock_bambu.py – läuft ohne echten Drucker.

Prüft: Verbindung testen, falscher Zugangscode, Status (auch Teil-Meldungen wie bei P1/A1), Upload als .gcode.3mf,
Druckstart mit AMS-Zuordnung, Pause/Weiter/Stopp, Licht, Dateiliste/Löschen, Fertig-Erkennung, AMS-Filamente,
und dass ohne Entwicklermodus eine verständliche Fehlermeldung kommt.
"""
import asyncio
import hashlib
import io
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addon" / "orca_server_beta"))
sys.path.insert(0, str(ROOT / "tests"))
from app import bambu, printers  # noqa: E402
import mock_bambu  # noqa: E402

MQ, FT = 18883, 19990
printers.Bambu.mqtt_port, printers.Bambu.ftp_port = MQ, FT


async def until(cond, t=8):
    for _ in range(int(t * 20)):
        if cond():
            return True
        await asyncio.sleep(0.05)
    raise AssertionError("Zeitüberschreitung")


def probe(cfg):
    dev = printers.Bambu.__new__(printers.Bambu)   # so wie /api/printer/test
    dev.cfg, dev.ip, dev.data, dev.code, dev._task = cfg, cfg.get("host"), {}, 0, None
    dev.connected, dev.last_error, dev.updated = False, "", 0
    return dev


async def main():
    m = await mock_bambu.MockBambu().start(MQ, FT)
    cfg = {"type": "bambu", "host": "127.0.0.1", "user": mock_bambu.SERIAL.lower(), "password": mock_bambu.CODE}

    # Hilfsfunktionen
    assert bambu.print_url("01P123", "a.gcode.3mf") == "file:///sdcard/a.gcode.3mf"
    assert bambu.print_url("094123", "a.gcode.3mf") == "ftp:///a.gcode.3mf"
    with tempfile.TemporaryDirectory() as d:   # stückweise verpacken: gleicher Inhalt, auch wenn „T2“ auf einer Blockgrenze liegt
        for text, n in ((b"G28\nT0\nG1 X1\nT2\n", 3), (b"G28\n", 1), (b"G1 X1 E.2\n" * 90 + b"T3", 4), (b"", 1)):
            for block in (1, 7, 1 << 20):
                g = Path(d) / "a.gcode"
                g.write_bytes(text)
                f, size, count = bambu.wrap_file(g, block)
                with f, zipfile.ZipFile(f) as z:
                    assert z.testzip() is None and z.read("Metadata/plate_1.gcode") == text and count == n, (text[:20], block, count)
                    assert z.read("Metadata/plate_1.gcode.md5").decode() == hashlib.md5(text).hexdigest().upper()
                    assert size == f.seek(0, 2)
    print("0) Hilfsfunktionen: OK")

    # 1) Verbindung testen
    dev = probe(cfg)
    await dev.poll()
    assert dev.code == 0 and dev.data["name"] == "Bambu Lab P1S", dev.data
    bad = probe(cfg | {"password": "falsch"})
    try:
        await bad.poll()
        raise AssertionError("falscher Code nicht erkannt")
    except RuntimeError as ex:
        assert "Zugangscode" in str(ex), ex
    print("1) Verbindung testen + falscher Zugangscode: OK")

    # 2) Dauerverbindung
    p = printers.Bambu(cfg)
    await until(lambda: p.connected and p.raw.get("gcode_state"))
    await until(lambda: p.modules)
    s = p.summary()
    assert s["state"] == "Bereit" and s["nozzle"] == 24.5 and s["firmware"] == "01.08.00.00" and s["light"] is False, s
    print("2) Status über MQTT: OK")

    # 3) Upload + Start (mit Mehrfarb-G-Code → AMS-Fächer 1 und 2)
    f = Path(tempfile.mkdtemp()) / "result.gcode"
    f.write_bytes(b"; HEADER_BLOCK_START\nG28\nT0\nG1 X10\nT1\nG1 X20\n" * 2000)
    prog = []
    await p.upload(f, "Teil_PLA.gcode", prog.append)
    assert "Teil_PLA.gcode.3mf" in m.files and prog[-1] == 1.0
    z = zipfile.ZipFile(io.BytesIO(m.files["Teil_PLA.gcode.3mf"]))
    assert z.read("Metadata/plate_1.gcode") == f.read_bytes()
    await p.start_print("Teil_PLA.gcode", leveling=True, timelapse=False)
    cmd = [c for c in m.commands if "print" in c and c["print"].get("command") == "project_file"][-1]["print"]
    assert cmd["url"] == "file:///sdcard/Teil_PLA.gcode.3mf" and cmd["use_ams"] and cmd["ams_mapping"] == [0, 1], cmd
    assert cmd["bed_leveling"] is True and cmd["subtask_name"] == "Teil_PLA"
    await until(lambda: p.code == 13)
    assert p.summary()["filename"] == "Teil_PLA"
    print("3) Upload als .gcode.3mf + Druckstart: OK")

    # 4) Pause / Weiter / Licht
    await p.action("pause", {})
    await until(lambda: p.code == 6)
    await p.action("resume", {})
    await until(lambda: p.code == 13)
    await p.action("light", {"on": True})
    await until(lambda: p.summary()["light"] is True)
    print("4) Pause, Weiter, Licht: OK")

    # 5) Fertig bleibt stehen (Warteschlange braucht den Übergang)
    await m.finish()
    await until(lambda: p.code == 9)
    print("5) Fertig-Erkennung: OK")

    # 6) Dateien
    lst = await p.files()
    assert [x["name"] for x in lst] == ["Teil_PLA.gcode.3mf"] and lst[0]["usedSize"] > 0, lst
    await p.delete_files(["/Teil_PLA.gcode.3mf"])
    assert not m.files
    print("6) Dateiliste + Löschen: OK")

    # 7) AMS-Filamente + Details
    fil = await p.filaments()
    assert fil["source"] == "AMS" and [(x["index"], x["type"], x["color"]) for x in fil["slots"]] == \
        [(0, "PLA", "#ff0000"), (1, "PETG", "#00ff00")], fil
    det = await p.details()
    assert any(sec["title"] == "AMS" for sec in det["sections"])
    print("7) AMS-Filamente + Details: OK")

    # 8) Ohne Entwicklermodus: verständlicher Fehler statt Stille
    m.dev_mode = False
    try:
        await p.action("pause", {})
        raise AssertionError("Ablehnung nicht erkannt")
    except RuntimeError as ex:
        assert "Entwicklermodus" in str(ex), ex
    m.dev_mode = True
    print("8) Ablehnung ohne Entwicklermodus: OK")

    # 9) Verbindung bricht ab → baut selbst neu auf
    for w in list(m.clients):
        w.close()
    await until(lambda: not p.connected, 5)
    await until(lambda: p.connected, 15)
    print("9) Wiederverbinden: OK")
    p.close()

    # 10) Cloud-Drucker: Druckbefehl-Aufbau + „erst hochladen"-Schutz (ohne echtes Netz/MQTT)
    cdev = printers.BambuCloud({"user": "00M00A2B0803759", "password": "tok", "cloud_user": "u_42", "region": "global"})
    cdev.raw = {}  # kein AMS geladen
    try:
        await cdev.start_print("teil.gcode.3mf")
        raise AssertionError("ohne Upload sollte start_print scheitern")
    except RuntimeError as ex:
        assert "hochgeladen" in str(ex) or "Cloud geladen" in str(ex), ex
    cdev._cloud_file = {"name": "teil.gcode.3mf", "url": "https://cloud/teil.3mf"}
    cdev._ams_count["teil.gcode.3mf"] = 1
    import json as _json
    from app import bambu_cloud as _bc
    # Druckstart läuft jetzt über die Cloud-REST-Schnittstelle (POST /v1/iot-service/api/user/print),
    # nicht mehr per Cloud-MQTT. _send ersetzen, um den Aufruf ohne echtes Netz zu prüfen.
    sent = {}
    async def _fake_send(self, method, path, body=None):
        sent.update(method=method, path=path, body=body)
        return _bc._Resp(200, _json.dumps({"code": 0, "message": "success"}))
    orig_send = _bc.BambuCloud._send
    _bc.BambuCloud._send = _fake_send
    try:
        await cdev.start_print("teil.gcode.3mf", leveling=True, timelapse=False)
        assert sent["method"] == "POST" and sent["path"] == "/v1/iot-service/api/user/print", sent
        assert sent["body"]["url"] == "https://cloud/teil.3mf"       # Cloud-URL
        assert sent["body"]["dev_id"] == "00M00A2B0803759"           # Seriennummer des Druckers
        assert sent["body"]["bed_leveling"] is True
        # Abgelehnter Druckstart (code != 0) muss klar scheitern – KEIN „gestartet" vortäuschen
        async def _reject(self, method, path, body=None):
            return _bc._Resp(200, _json.dumps({"code": 1, "message": "device busy"}))
        _bc.BambuCloud._send = _reject
        try:
            await cdev.start_print("teil.gcode.3mf", leveling=True)
            raise AssertionError("abgelehnter Druckstart hätte scheitern müssen")
        except RuntimeError as ex:
            assert "device busy" in str(ex) or "abgelehnt" in str(ex), ex
    finally:
        _bc.BambuCloud._send = orig_send
    assert cdev.ip  # „ip" gesetzt (Cloud-Host), damit der Sendeweg nicht blockt
    assert cdev._task is not None  # Verbindungsschleife wurde gestartet (sonst bliebe er „getrennt")
    cdev.close()
    print("10) Cloud-Drucker: REST-Druckstart + Upload-Schutz + Ablehnung + Verbindungsstart: OK")

    # 11) Cloud schonend: uid-Abfrage gedrosselt (nicht bei jedem Verbindungsversuch die Cloud fragen)
    from app import bambu_cloud as _bc
    calls = {"n": 0}
    async def _fake_uid(self):
        calls["n"] += 1
        return ""  # uid bleibt unauffindbar
    orig_uid = _bc.BambuCloud.ensure_uid
    _bc.BambuCloud.ensure_uid = _fake_uid
    try:
        c2 = printers.BambuCloud.__new__(printers.BambuCloud)
        c2.cfg = {"user": "00M00", "password": "tok", "cloud_user": "", "region": "global"}
        c2.ip = None; c2._task = None; c2._cloud_file = {}; c2._uid_tried_at = 0.0
        await c2._prepare(); await c2._prepare()  # zweiter Aufruf sofort danach → gedrosselt
        assert calls["n"] == 1, f"uid-Abfrage nicht gedrosselt ({calls['n']})"
        import time as _t
        c2._uid_tried_at = _t.time() - 901  # Fenster (15 Min) abgelaufen
        await c2._prepare()
        assert calls["n"] == 2
        assert printers.BambuCloud._max_wait >= 300  # bei Fehlversuch längere Wartezeit
    finally:
        _bc.BambuCloud.ensure_uid = orig_uid
    print("11) Cloud: uid-Abfrage gedrosselt + längere Wartezeit: OK")
    print("Alle Bambu-Tests bestanden.")


if __name__ == "__main__":
    asyncio.run(main())
