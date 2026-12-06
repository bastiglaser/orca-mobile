"""G-Code auswerten: Linien je Schicht/Typ für die Vorschau + Statistik aus dem Orca-Footer."""
from __future__ import annotations

import math
import re
import struct
from array import array
from pathlib import Path

import numpy as np

# Reihenfolge = Farbindex in der App (Orca-Farben)
TYPES = ["Outer wall", "Inner wall", "Overhang wall", "Sparse infill", "Internal solid infill",
         "Top surface", "Bottom surface", "Bridge", "Internal Bridge", "Gap infill", "Skirt", "Brim",
         "Support", "Support interface", "Support transition", "Prime tower", "Ironing", "Custom", "Travel"]
TYPE_IDX = {t.lower(): i for i, t in enumerate(TYPES)}
TRAVEL = TYPES.index("Travel")
CUSTOM = TYPES.index("Custom")

_word = re.compile(r"([XYZEIJ])(-?\d*\.?\d+)")


def parse(path: Path, out_bin: Path, with_travel: bool = False) -> dict:
    x = y = z = e = 0.0
    abs_xyz, abs_e = True, False
    cur_type = CUSTOM
    tool = 0
    # Kompakte Puffer statt Python-Listen mit Tupeln: 4 Byte je Wert statt ~30 Byte je Python-Zahl.
    # Bei vollen, bunten Platten (mehrere Mio. Linienstücke) spart das über 1 GB RAM (wichtig für Raspberry Pi).
    segs = array("f")    # je Linienstück x0, y0, x1, y1, z
    typ = array("B")     # Linientyp
    tools = array("B")   # Werkzeug/Filament
    layer = -1
    layer_z: list[float] = []
    layer_start: list[int] = []
    stats: dict = {}
    # für die Vorschau-Farben wie in Orca: je Linienstück Geschwindigkeit, Breite, Höhe, Lüfter, Temperatur
    feed = 0.0            # mm/min
    width = height = 0.0  # aus ;WIDTH: / ;HEIGHT:
    fan = 0.0             # %
    temp = 0.0            # °C
    ext = array("f")      # je Linienstück 5 Werte (Geschw., Breite, Höhe, Lüfter, Temperatur)

    def new_layer(zv):
        nonlocal layer
        layer += 1
        layer_z.append(zv)
        layer_start.append(len(typ))

    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for raw in fh:
            if raw.startswith(";"):
                c = raw[1:].strip()
                if c.startswith("TYPE:"):
                    cur_type = TYPE_IDX.get(c[5:].strip().lower(), CUSTOM)
                elif c.startswith("WIDTH:"):
                    try:
                        width = float(c[6:])
                    except ValueError:
                        pass
                elif c.startswith("HEIGHT:"):
                    try:
                        height = float(c[7:])
                    except ValueError:
                        pass
                elif c == "LAYER_CHANGE":
                    pass
                elif c.startswith("Z:"):
                    try:
                        new_layer(float(c[2:]))
                    except ValueError:
                        pass
                elif "=" in c:
                    k, _, v = c.partition("=")
                    k = k.strip()
                    if k in ("estimated printing time (normal mode)", "total filament used [g]", "filament used [g]",
                             "filament used [mm]", "total layers count", "filament used [cm3]", "total filament weight [g]",
                             "model printing time", "total estimated time"):
                        stats[k] = v.strip()
                continue
            line = raw.split(";", 1)[0].strip()
            if not line:
                continue
            cmd = line.split(None, 1)[0].upper()
            if len(cmd) >= 2 and cmd[0] == "T" and cmd[1:].isdigit():
                tool = int(cmd[1:])
                continue
            if cmd in ("M106", "M107"):
                m = re.search(r"S(\d*\.?\d+)", line)
                if cmd == "M107":
                    fan = 0.0
                elif m:
                    v = float(m.group(1))
                    fan = v / 255 * 100 if v > 1.0 else v * 100
                continue
            if cmd in ("M104", "M109"):
                m = re.search(r"S(\d*\.?\d+)", line)
                if m and not re.search(r"\bT[1-9]", line):
                    temp = float(m.group(1))
                continue
            if cmd == "G90":
                abs_xyz = True
            elif cmd == "G91":
                abs_xyz = False
            elif cmd == "M82":
                abs_e = True
            elif cmd == "M83":
                abs_e = False
            elif cmd == "G92":
                for k, v in _word.findall(line):
                    if k == "E":
                        e = float(v)
            elif cmd in ("G0", "G1", "G2", "G3"):
                w = {k: float(v) for k, v in _word.findall(line)}
                mf = re.search(r"F(\d*\.?\d+)", line)
                if mf:
                    feed = float(mf.group(1))
                nx = (w["X"] if abs_xyz else x + w["X"]) if "X" in w else x
                ny = (w["Y"] if abs_xyz else y + w["Y"]) if "Y" in w else y
                nz = (w["Z"] if abs_xyz else z + w["Z"]) if "Z" in w else z
                extr = False
                if "E" in w:
                    de = w["E"] - e if abs_e else w["E"]
                    e = w["E"] if abs_e else e + w["E"]
                    extr = de > 1e-6
                if layer < 0 and extr:
                    new_layer(nz)
                moved = (nx != x or ny != y)
                if moved and (extr or with_travel) and layer >= 0:
                    t = cur_type if extr else TRAVEL
                    if cmd in ("G2", "G3") and ("I" in w or "J" in w):
                        cx, cy = x + w.get("I", 0.0), y + w.get("J", 0.0)
                        a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                        r = math.hypot(x - cx, y - cy)
                        if cmd == "G2" and a1 >= a0:
                            a1 -= 2 * math.pi
                        if cmd == "G3" and a1 <= a0:
                            a1 += 2 * math.pi
                        n = max(2, min(32, int(abs(a1 - a0) * r / 1.0)))
                        px, py = x, y
                        for i in range(1, n + 1):
                            a = a0 + (a1 - a0) * i / n
                            qx, qy = (cx + r * math.cos(a), cy + r * math.sin(a)) if i < n else (nx, ny)
                            segs.extend((px, py, qx, qy, nz))
                            typ.append(t)
                            tools.append(tool)
                            ext.extend((feed / 60, width, height, fan, temp))
                            px, py = qx, qy
                    else:
                        segs.extend((x, y, nx, ny, nz))
                        typ.append(t)
                        tools.append(tool)
                        ext.extend((feed / 60, width, height, fan, temp))
                x, y, z = nx, ny, nz

    n_seg = len(typ)
    with open(out_bin, "wb") as fh:
        fh.write(struct.pack("<II", n_seg, len(layer_start)))
        fh.write(np.array(layer_start, dtype=np.uint32).tobytes())
        fh.write(np.array(layer_z, dtype=np.float32).tobytes())
        fh.write(segs.tobytes())
        fh.write(typ.tobytes())
        fh.write(tools.tobytes())
        # Erweiterung (ab 0.6): Kennung + je Größe ein float32-Block (Geschw. mm/s, Breite, Höhe, Lüfter %, Temperatur)
        fh.write(b"EXT1")
        ea = np.frombuffer(ext, dtype=np.float32).reshape(-1, 5)
        for k in range(5):
            fh.write(np.ascontiguousarray(ea[:, k]).tobytes())
    del segs, ext
    used = sorted(set(typ))
    return {"segments": n_seg, "layers": len(layer_start), "types": TYPES, "used_types": used,
            "used_tools": sorted(set(tools)),
            "max_z": max(layer_z) if layer_z else 0, "stats": stats}
