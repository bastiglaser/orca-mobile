#!/usr/bin/env python3
"""Schnelle G-Code-Auswertung (Blöcke mit numpy) muss exakt dasselbe liefern wie Zeile für Zeile,
und die klein gepackte Vorschau dieselben Linien. Ohne Netz und ohne Orca: python3 tests/gcode_fast_test.py"""
import gzip, random, re, struct, sys, tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app import gcode  # noqa: E402

rnd = random.Random(7)
tmp = Path(tempfile.mkdtemp())


def sample(absolute_e: bool) -> str:
    e, o = 0.0, ["M82" if absolute_e else "M83", "G90", "M104 S215", "T0"]
    def ex(v):
        nonlocal e
        e += v
        return f"E{e:.5f}" if absolute_e else f"E{v:.5f}"
    for layer in range(12):
        o += [";LAYER_CHANGE", f";Z:{layer * .2 + .2:.2f}", f"G1 Z{layer * .2 + .2:.2f} F600", f"M106 S{layer * 20}"]
        for t, n in (("Outer wall", 80), ("Sparse infill", 4), ("Inner wall", 25)):
            o += [f";TYPE:{t}", ";WIDTH:0.42", ";HEIGHT:0.2", f"G1 X{rnd.uniform(0, 200):.3f} Y5 F9000"]
            for k in range(n):
                x, y = rnd.uniform(-5, 200), rnd.uniform(0, 200)
                o.append(f"G1 X{x:.3f} Y{y:.3f} {ex(rnd.choice([.02, .5, 0, -.1]))}")
                if k == 40:
                    o.append(o[-1])  # gleiche Stelle noch einmal: keine Bewegung
        o += [f"G3 X50 Y50 I3 J4 {ex(.4)}", "T1" if layer % 2 else "T0"]
        if layer == 5:
            o += ["G91"] + [f"G1 X.1 Y-.2 {ex(.02)}"] * 10 + ["G90"]
    return "\n".join(o + ["; filament used [g] = 3.2", "; Größe = ü"]) + "\n"


def run(text: str, fast: bool, travel: bool, nl="\n"):
    g, b = tmp / "a.gcode", tmp / f"{fast}.bin"
    g.write_bytes(text.replace("\n", nl).encode())
    keep = gcode._run
    if not fast:
        gcode._run = re.compile(rb"(?!)")  # nie ein Block → nur Zeile für Zeile
    try:
        seen = []
        info = gcode.parse(g, b, travel, seen.append)
    finally:
        gcode._run = keep
    assert seen and seen == sorted(seen) and seen[-1] <= 1
    return info, b.read_bytes()


for absolute in (False, True):
    text = sample(absolute)
    for travel in (False, True):
        a, b = run(text, True, travel), run(text, False, travel)
        assert a == b, f"Block ≠ Zeile (abs_e={absolute}, travel={travel})"
        assert run(text, True, travel, "\r\n") == b, "Windows-Zeilenenden"
        assert a[0]["segments"] > 500
print("OK  Block-Auswertung = Zeile für Zeile (E absolut/relativ, Leerfahrten, G91, CRLF)")

# gepackte Vorschau entpacken (wie preview.js) und vergleichen
raw = run(sample(False), True, False)[1]
src = tmp / "True.bin"
gcode.compact(src, tmp / "p.gz")
d = gzip.decompress((tmp / "p.gz").read_bytes())
n, nl = struct.unpack_from("<II", raw)
assert d[:4] == b"OMP2" and struct.unpack_from("<III", d, 4) == (n, nl, 10)
assert d[16:16 + nl * 8 + 0] == raw[8:8 + nl * 8]
o = 16 + nl * 8
assert d[o:o + 2 * n] == raw[8 + nl * 8 + n * 20:8 + nl * 8 + n * 22], "Typen/Werkzeuge"
o += 2 * n
c = np.frombuffer(d, np.uint8, offset=o).reshape(10, 4, n).transpose(0, 2, 1).copy().view("<u4")[:, :, 0]
zz = ((c[:5] >> 1).astype(np.int64)) ^ -(c[:5] & 1).astype(np.int64)
x = np.cumsum(np.stack([zz[0], zz[2]], 1).ravel()).reshape(-1, 2) / 1000
y = np.cumsum(np.stack([zz[1], zz[3]], 1).ravel()).reshape(-1, 2) / 1000
got = np.stack([x[:, 0], y[:, 0], x[:, 1], y[:, 1], np.cumsum(zz[4]) / 1000], 1)
want = np.frombuffer(raw, "<f4", n * 5, 8 + nl * 8).reshape(n, 5)
assert np.abs(got - want).max() < 0.00055, "Koordinaten"
ext = np.cumsum(c[5:], axis=1, dtype=np.uint32).tobytes()
assert ext == raw[-n * 20:], "Geschwindigkeit/Breite/Höhe/Lüfter/Temperatur"
print(f"OK  gepackte Vorschau: {n} Linien gleich, {len(raw) // 1024} KB → {(tmp / 'p.gz').stat().st_size // 1024} KB")
