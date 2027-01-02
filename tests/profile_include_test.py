#!/usr/bin/env python3
"""Profile mit „include“ (Issue 171: Bambu P2S ohne Start-G-Code).

Reihenfolge wie in Orca: Elternprofil, dann Vorlagen, dann eigene Werte.
Läuft ohne Orca und ohne Netz: python3 tests/profile_include_test.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app.profiles import ProfileStore  # noqa: E402


def main():
    tmp = Path(tempfile.mkdtemp())
    sysd = tmp / "system"
    profiles = [
        {"name": "common", "instantiation": "false", "machine_start_gcode": "ALLGEMEIN", "a": "common", "b": "common"},
        {"name": "P template machine_start_gcode", "instantiation": "false", "machine_start_gcode": "P2S START", "b": "vorlage"},
        {"name": "P", "inherits": "common", "instantiation": "true", "b": "common",
         "include": ["P template machine_start_gcode"]},
        {"name": "P eigen", "inherits": "P", "instantiation": "true", "a": "eigen"},
    ]
    entries = []
    for d in profiles:
        sub = f"machine/{d['name']}.json"
        (sysd / "Test" / "machine").mkdir(parents=True, exist_ok=True)
        (sysd / "Test" / sub).write_text(json.dumps(d), encoding="utf-8")
        entries.append({"name": d["name"], "sub_path": sub})
    (sysd / "Test.json").write_text(json.dumps({"name": "Test", "machine_list": entries}), encoding="utf-8")
    store = ProfileStore(sysd, tmp / "user", ["Test"])

    r = store.resolve("machine", "P")
    assert r["machine_start_gcode"] == "P2S START", r
    assert r["b"] == "common", "eigene Werte gehen vor der Vorlage"
    assert "include" not in r
    r = store.resolve("machine", "P eigen")
    assert r["machine_start_gcode"] == "P2S START" and r["a"] == "eigen", r
    store.save_user("machine", "Mein P", "P", {})
    assert store.resolve("machine", "Mein P")["machine_start_gcode"] == "P2S START"
    store.save_user("machine", "Mein G-Code", "P", {"machine_start_gcode": "SELBST"})
    assert store.resolve("machine", "Mein G-Code")["machine_start_gcode"] == "SELBST"
    print("include: OK")


if __name__ == "__main__":
    main()
