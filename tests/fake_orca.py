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
lines = [";FLAVOR:Klipper", "M83", "G90", "M104 S215", "M106 S0"]
for i in range(20):
    z = round(lh * (i + 1), 3)
    lines += [";LAYER_CHANGE", f";Z:{z}", f"G1 Z{z} F600", f"M106 S{min(255, i * 40)}", ";TYPE:Outer wall", ";WIDTH:0.45", f";HEIGHT:{lh}", "G1 X100 Y100 F3000"]
    for k, (x, y) in enumerate([(120, 100), (120, 120), (100, 120), (100, 100)]):
        lines.append(f"G1 X{x} Y{y} E0.5")
    lines += [";TYPE:Sparse infill", ";WIDTH:0.5", "G1 X102 Y102", "G1 X118 Y118 E0.8 F12000", ";TYPE:Inner wall", ";WIDTH:0.45",
              "G1 X110 Y105", "G3 X110 Y115 I0 J5 E0.4 F6000"]
lines += ["; estimated printing time (normal mode) = 12m 3s", "; total filament used [g] = 3.21",
          "; filament used [g] = 3.21", "; filament used [mm] = 1077.2", "; total layers count = 20"]
end = json.loads(Path(settings[0]).read_text()).get("machine_end_gcode") or ""
lines += [end[0] if isinstance(end, list) and end else end or ""]
(out / "plate_1.gcode").write_text("\n".join(lines) + "\n")

# Wie die echte CLI: Fortschritt über --pipe, Warnungen in result.json
import time, zipfile
warn = []
try:
    with zipfile.ZipFile(args[-1]) as z:
        if b"float" in z.read("3D/3dmodel.model"):
            warn = ["It seems object float has floating regions. Please re-orient the object or enable support generation."]
except Exception:
    pass
if "--pipe" in args:
    import os
    fd = os.open(args[args.index("--pipe") + 1], os.O_WRONLY | os.O_NONBLOCK)
    for pct, msg in ((5, "Slicing begins"), (20, "Slicing mesh"), (40, "Generating walls"), (60, "Generating infill toolpath"),
                     (75, "Generating support"), (90, "Generating G-code")):
        os.write(fd, (json.dumps({"plate_index": 1, "plate_count": 1, "plate_percent": pct, "total_percent": pct, "message": msg}) + "\n").encode())
        time.sleep(0.15)
    for w in warn:
        os.write(fd, (json.dumps({"plate_index": 1, "plate_count": 1, "plate_percent": 90, "total_percent": 90, "warning": w}) + "\n").encode())
    os.close(fd)
(out / "result.json").write_text(json.dumps({"return_code": 0, "error_string": "Success.", "sliced_plates": [{"id": 1, "warning_message": warn[0] if warn else ""}],
                                             "warnings": [{"class": "slicing_warning_non_critical", "plate_id": 1, "text": w} for w in warn]}))
try:
    _m = zipfile.ZipFile(args[-1]).read("3D/3dmodel.model")
    print("attrs:", "paint_supports" if b"paint_supports" in _m else "", "paint_seam" if b"paint_seam" in _m else "")
except Exception:
    pass
print("fake orca ok", " ".join(args))
