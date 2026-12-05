#!/usr/bin/env python3
"""Ersatz für die Orca-CLI in lokalen Tests: schreibt einen einfachen G-Code (Würfel-Wände)."""
import json
import math
import sys
from pathlib import Path

args = sys.argv[1:]
out = Path(args[args.index("--outputdir") + 1])
settings = args[args.index("--load-settings") + 1].split(";")
proc = json.loads(Path(settings[1]).read_text())
for s in settings:
    json.loads(Path(s).read_text())  # muss gültiges JSON sein
lh = float(proc.get("layer_height", 0.2))
lines = [";FLAVOR:Klipper", "M83", "G90"]
for i in range(20):
    z = round(lh * (i + 1), 3)
    lines += [";LAYER_CHANGE", f";Z:{z}", f"G1 Z{z} F600", ";TYPE:Outer wall", "G1 X100 Y100"]
    for k, (x, y) in enumerate([(120, 100), (120, 120), (100, 120), (100, 100)]):
        lines.append(f"G1 X{x} Y{y} E0.5")
    lines += [";TYPE:Sparse infill", "G1 X102 Y102", "G1 X118 Y118 E0.8", ";TYPE:Inner wall",
              "G1 X110 Y105", "G3 X110 Y115 I0 J5 E0.4"]
lines += ["; estimated printing time (normal mode) = 12m 3s", "; total filament used [g] = 3.21",
          "; filament used [mm] = 1077.2", "; total layers count = 20"]
(out / "plate_1.gcode").write_text("\n".join(lines) + "\n")
print("fake orca ok", " ".join(args))
