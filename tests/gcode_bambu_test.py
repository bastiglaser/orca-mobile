#!/usr/bin/env python3
"""Vorschau-Parser liest auch den G-Code-Kopf von Bambu-Druckern (; CHANGE_LAYER, ; FEATURE, total estimated time).
Läuft ohne Orca: python3 tests/gcode_bambu_test.py"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app import gcode  # noqa: E402

G = """; HEADER_BLOCK_START
; model printing time: 10m 49s; total estimated time: 11m 9s
; total layer number: 2
; HEADER_BLOCK_END
G90
M83
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; LAYER_HEIGHT: 0.2
; FEATURE: Outer wall
; LINE_WIDTH: 0.42
G1 X10 Y10 F3000
G1 X20 Y10 E1.0
G1 X20 Y20 E1.0
; CHANGE_LAYER
; Z_HEIGHT: 0.4
; LAYER_HEIGHT: 0.2
; FEATURE: Sparse infill
G1 X10 Y20 E1.0
G1 X10 Y10 E1.0
; filament used [g] = 3.84
"""
d = Path(tempfile.mkdtemp())
(d / "a.gcode").write_text(G)
r = gcode.parse(d / "a.gcode", d / "a.bin")
assert r["layers"] >= 2 and abs(r["max_z"] - 0.4) < 1e-6, r
assert r["stats"]["estimated printing time (normal mode)"] == "11m 9s", r["stats"]
assert r["stats"]["filament used [g]"] == "3.84", r["stats"]
print("ok")
