#!/usr/bin/env python3
"""Warnung bei doppelter Extrusion (Arachne-Fehler): zwei fast deckungsgleiche Bahnen derselben Schicht müssen
auffallen, normale Linien (Nachbarn 0,45 mm, Kreuzungen, Ecken) nicht. Ohne Netz: python3 tests/double_extrusion_test.py"""
import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app import gcode  # noqa: E402

tmp = Path(tempfile.mkdtemp())


def make(dup: bool, cross: bool = False) -> Path:
    o = ["M83", "G90", ";LAYER_CHANGE", ";Z:0.2", "G1 Z0.2 F600", ";TYPE:Inner wall", ";WIDTH:0.42", ";HEIGHT:0.2"]
    def line(x0, y0, x1, y1):
        return [f"G1 X{x0:.3f} Y{y0:.3f} F9000", f"G1 X{x1:.3f} Y{y1:.3f} E0.5 F1800"]
    for i in range(40):                       # normale Bahnen im Abstand 0,45 mm, je 100 mm lang
        o += line(10, 10 + i * 0.45, 110, 10 + i * 0.45)
    if cross:                                 # Kreuzungen (Gitterfüllung) dürfen nicht zählen
        for i in range(40):
            o += line(10 + i * 2.5, 5, 10 + i * 2.5 + 1, 40)
    if dup:                                   # 56 mm fast deckungsgleich (0,02 mm Versatz), wie im Fehlerbericht
        o += line(20, 10.02, 76, 10.02)
    o += [";LAYER_CHANGE", ";Z:0.4", "G1 Z0.4 F600"] + line(10, 10, 110, 10)
    p = tmp / f"t{dup}{cross}.gcode"
    p.write_text("\n".join(o) + "\n")
    return p


ok = True
for dup, cross, expect in ((False, False, 0), (False, True, 0), (True, False, 1), (True, True, 1)):
    info = gcode.parse(make(dup, cross), tmp / "p.bin")
    d = info["double_extrusion"]
    good = len(d) == expect and (not expect or 45 <= d[0]["mm"] <= 80)
    print("OK " if good else "FEHLER", f"dup={dup} cross={cross} -> {d}")
    ok &= good
sys.exit(0 if ok else 1)
