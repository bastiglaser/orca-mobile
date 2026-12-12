#!/usr/bin/env python3
"""Sperrzonen-Prüfung im G-Code: Bögen (G2/G3) genau prüfen – keine Fehlalarme bei großen Radien (Basti 12.12.)."""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app.slicer import _arc_segments, keepout_check  # noqa: E402

ZONE = [{"x0": 50, "y0": 10, "x1": 150, "y1": 60, "h": 30}]


def run(g):
    p = Path(tempfile.mktemp(suffix=".gcode"))
    p.write_text(g)
    try:
        return keepout_check(p, ZONE)["hits"]
    finally:
        p.unlink()


# fast gerader Bogen (Radius ~500 mm) weit über der Zone → kein Treffer (alt: Zone um Radius vergrößert → Fehlalarm)
assert run(";LAYER_CHANGE\nG1 X60 Y150 Z0.2\nG2 X100 Y150 I20 J-500 E1\n") == []
# Halbkreis r=15 um (100,75): G3 (gegen Uhrzeiger) läuft unten durch y=60 → Treffer, G2 oben herum → frei
assert run(";LAYER_CHANGE\nG1 X85 Y75 Z0.2\nG3 X115 Y75 I15 J0 E1\n")[0]["zone"] == 1
assert run(";LAYER_CHANGE\nG1 X85 Y75 Z0.2\nG2 X115 Y75 I15 J0 E1\n") == []
# gerade Strecke durch die Zone → Treffer; über Zonenhöhe → frei
assert run(";LAYER_CHANGE\nG1 X0 Y30 Z0.2\nG1 X200 Y30 E5\n")
assert run(";LAYER_CHANGE\nG1 X0 Y30 Z31\nG1 X200 Y30 E5\n") == []
# Vollkreis wird ganz zerlegt
seg = _arc_segments(10, 0, 10, 0, -10, 0, False)
assert len(seg) > 30 and abs(seg[len(seg) // 2][0][0] + 10) < 0.5
print("Sperrzone/Bögen: OK")
