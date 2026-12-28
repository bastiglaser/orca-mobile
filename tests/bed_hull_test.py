#!/usr/bin/env python3
"""Sperrfläche gegen die echte Grundfläche (konvexe Hülle) prüfen, nicht gegen das Umriss-Rechteck (Centauri Carbon, große Platten)."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app.meshes import Mesh  # noqa: E402
from app.slicer import bed_check, bed_points, in_area, xy_hull  # noqa: E402

CC = {"printable_area": ["0x0", "256x0", "256x256", "0x256"], "printable_height": "250",
      "bed_exclude_area": ["246x0", "256x0", "256x20", "246x20"]}


def prism(poly, h=130.0, name="Teil"):
    pts = np.array([(x, y, z) for z in (0.0, h) for x, y in poly], float)
    return Mesh(name, pts, np.zeros((0, 3), int))


def part(poly, cx, cy, scale=1.0):
    m = prism(poly)
    v = m.vertices
    mid = (v[:, :2].min(axis=0) + v[:, :2].max(axis=0)) / 2
    mat = np.eye(4)
    mat[:3, :3] *= scale
    mat[0, 3], mat[1, 3] = cx - mid[0] * scale, cy - mid[1] * scale
    return {"mesh": m, "matrix": mat}


def fails(parts, machine=CC):
    try:
        bed_check(parts, machine)
        return None
    except ValueError as e:
        return str(e)


W, D = 248.0, 249.3
square = [(0, 0), (W, 0), (W, D), (0, D)]
# Ecke vorne rechts weggeschnitten (großzügig: Dreieck 20 × 25 mm), Teil mittig auf der 256er Platte
cut = [(0, 0), (W - 20, 0), (W, 25), (W, D), (0, D)]
mid = (128.0, 128.0)
assert fails([part(cut, *mid)]) is None, "Teil mit abgeschnittener Ecke, mittig: darf kein Fehler sein"
assert "gesperrten Bereich" in (fails([part(square, *mid)]) or ""), "Dasselbe Teil ohne Aussparung muss weiter Fehler sein"
# Würfel mitten in der Sperrfläche
assert "gesperrten Bereich" in (fails([part([(0, 0), (10, 0), (10, 10), (0, 10)], 250, 8)]) or "")
# nur 1,3 mm Abstand: kein Fehler; 0,5 mm hinein: Fehler (Toleranz 0,3 mm wie bisher)
cube = [(0, 0), (10, 0), (10, 10), (0, 10)]
assert fails([part(cube, 246 - 1.3 - 5, 10)]) is None
assert fails([part(cube, 246 + 0.5 - 5, 10)]) is not None
# schräg gestelltes Teil: Hülle, nicht Rechteck
rot = [(0, 0), (20, 0), (30, 10), (30, 20), (10, 20), (0, 10)]
assert fails([part(rot, 230, 10)]) is None
# Rahmen und Streifen wie bisher (Kobra 3)
frame = bed_points(["0x0", "255x0", "255x255", "0x255", "0x0", "2x2", "2x253", "253x253", "253x2", "2x2"])
assert not in_area(frame, (100, 100), (150, 150)) and in_area(frame, (1, 100), (40, 150)) and in_area(frame, (230, 230), (254.5, 254))
# Hülle einer Ecke: Dreieck in der Rechteck-Ecke trifft nur, wenn die Hülle wirklich hineinragt
tri = [(0, 0), (10, 0), (0, 10)]
ex = bed_points(CC["bed_exclude_area"])
assert in_area(ex, (240, 10), (250, 20)) and not in_area(ex, (240, 10), (250, 20), hull=[(240, 10), (240, 20), (245, 20)])
# Hülle von vielen Punkten stimmt (Quadrat mit Innenpunkten)
h = xy_hull(np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [5, 5, 0], [3, 4, 9]]))
assert sorted(h) == [(0, 0), (0, 10), (10, 0), (10, 10)], h
print("Hüllen-Prüfung: OK")
