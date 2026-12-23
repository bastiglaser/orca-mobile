#!/usr/bin/env python3
"""Erzeugt ein kleines Vorlagen-Modell (Vase, STL) für die Erklärvideos – ohne Fremddateien/Rechte."""
import math
import struct
import sys

N = 72
W = 1.6  # Wandstärke
outer = [(22, 0), (26, 8), (30, 22), (31, 34), (27, 48), (21, 60), (19, 70), (21, 80)]  # (Radius, Höhe)
inner = [(max(r - W, 0.5), z) for r, z in outer[1:]]
inner[0] = (outer[0][0] - W, 1.2)
# geschlossener Querschnitt (Radius, Höhe), gegen den Uhrzeigersinn → Normalen nach außen
poly = [(0, 0)] + outer + [(inner[-1][0], inner[-1][1])] + inner[::-1] + [(0, 1.2)]
# Hinweis: inner[0] hat Höhe 1.2; letzte Polygonpunkte: (inner0) → (0,1.2) → zurück zu (0,0)


def pt(r, z, i):
    a = 2 * math.pi * i / N
    return (r * math.cos(a), r * math.sin(a), z)


tris = []
for (r1, z1), (r2, z2) in zip(poly, poly[1:] + poly[:1]):
    for i in range(N):
        j = i + 1
        a, b = pt(r1, z1, i), pt(r1, z1, j)
        c, d = pt(r2, z2, j), pt(r2, z2, i)
        if r1 == 0 and r2 == 0:
            continue
        if r1 == 0:
            tris.append((a, c, d))
        elif r2 == 0:
            tris.append((a, b, c))
        else:
            tris.extend([(a, b, c), (a, c, d)])
data = b"\0" * 80 + struct.pack("<I", len(tris))
for t in tris:
    data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *v) for v in t) + b"\0\0"
open(sys.argv[1], "wb").write(data)
print(sys.argv[1], len(tris), "Dreiecke")
