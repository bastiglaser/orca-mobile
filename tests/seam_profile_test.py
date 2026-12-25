#!/usr/bin/env python3
"""Versteckte Naht: Eigene Profile mit eingestellter Naht werden erkannt und bleiben unangetastet. Ohne Orca: python3 tests/seam_profile_test.py"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app.profiles import ProfileStore  # noqa: E402

user = Path(tempfile.mkdtemp())
(user / "process").mkdir(parents=True)
cases = {"ohne": ({"layer_height": "0.16"}, False), "hinten": ({"seam_position": "back"}, True), "schräg ohne Länge": ({"seam_position": "back", "seam_slope_type": "external"}, False),
         "schräg": ({"seam_slope_type": "external", "seam_slope_min_length": "10"}, True)}
for n, (v, _) in cases.items():
    (user / "process" / f"{n}.json").write_text(json.dumps({"name": n, "inherits": "", **v}), encoding="utf-8")
got = {p["name"]: bool(p.get("seam")) for p in ProfileStore(Path(tempfile.mkdtemp()), user, []).list("process")}
assert got == {n: x for n, (_, x) in cases.items()}, got
print("Alle Tests OK")
