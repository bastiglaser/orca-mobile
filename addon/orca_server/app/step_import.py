"""STEP/STP (CAD-Format) in ein Dreiecksnetz umwandeln.

Die Orca-CLI liest STEP nicht direkt in unseren Ablauf (wir brauchen das Netz selbst für Vorschau, Bemalen,
Anordnen). Deshalb wandelt das Add-on STEP mit OpenCASCADE (Python-Paket ``cascadio``, dieselbe Bibliothek, die
OrcaSlicer für STEP nutzt) in GLB um und liest daraus die Dreiecke.

Die Umwandlung läuft in einem **eigenen Prozess**:
- ein Absturz in OpenCASCADE (kaputte Datei) reißt nicht den ganzen Server mit,
- der Speicher von OpenCASCADE wird danach sofort wieder frei (wichtig auf dem Raspberry Pi),
- eine Zeitgrenze verhindert, dass eine riesige Datei ewig rechnet.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys

import numpy as np

# Feinheit: max. Abweichung von der echten Fläche (mm) und Winkel (rad). 0,05 mm liegt weit unter Düse/Schicht,
# hält aber RAM und Dreiecke klein (gemessen: Platte 200×200 mit 81 verrundeten Bohrungen → 0,5 Mio. Dreiecke,
# 0,4 GB RAM, 3 s; mit 0,01 mm wären es 1,2 Mio. und 1 GB).
TOL_LINEAR = float(os.environ.get("STEP_TOL_LINEAR", "0.05"))
TOL_ANGULAR = float(os.environ.get("STEP_TOL_ANGULAR", "0.5"))
TIMEOUT = int(os.environ.get("STEP_TIMEOUT", "300"))

_CHILD = r"""
import sys
try:
    import cascadio
except ImportError:
    sys.stderr.write("NOMODULE"); sys.exit(3)
data = sys.stdin.buffer.read()
glb = cascadio.to_glb_bytes(data, cascadio.FileType.STEP, tol_linear=float(sys.argv[1]),
                            tol_angular=float(sys.argv[2]), tol_relative=False, merge_primitives=True)
if not glb:
    sys.stderr.write("EMPTY"); sys.exit(4)
sys.stdout.buffer.write(glb)
"""


def step_to_glb(data: bytes) -> bytes:
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _CHILD, str(TOL_LINEAR), str(TOL_ANGULAR)],
                           input=data, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as ex:
        raise ValueError(f"STEP-Umwandlung dauerte länger als {TIMEOUT} s – Datei zu groß/zu komplex. "
                         "Tipp: im CAD-Programm als STL exportieren") from ex
    if r.returncode == 3 and b"NOMODULE" in r.stderr:
        raise ValueError("STEP-Unterstützung fehlt im Add-on (Paket cascadio) – bitte Add-on neu bauen/aktualisieren")
    if r.returncode == 4 and b"EMPTY" in r.stderr:
        raise ValueError("Keine gültige STEP-Datei (oder sie enthält keine Körper)")
    if r.returncode != 0 or len(r.stdout) < 20:
        if r.returncode < 0:
            hint = "Umwandlung abgestürzt (zu wenig Arbeitsspeicher oder beschädigte Datei)"
        else:
            hint = (r.stderr.decode("utf-8", "ignore").strip().splitlines() or ["unbekannter Fehler"])[-1][:200]
        raise ValueError(f"STEP-Datei konnte nicht umgewandelt werden: {hint}")
    return r.stdout


# ---------------------------------------------------------------- GLB lesen (nur was OpenCASCADE schreibt)
_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _node_matrix(n: dict) -> np.ndarray:
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    if "scale" in n:
        m = np.diag(list(n["scale"]) + [1.0]) @ m
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        rm = np.eye(4)
        rm[:3, :3] = r
        m = rm @ m
    if "translation" in n:
        t = np.eye(4)
        t[:3, 3] = n["translation"]
        m = t @ m
    return m


def glb_triangles(glb: bytes) -> np.ndarray:
    """Alle Dreiecke aller Teile (mit Platzierung) als (N,3,3) in Millimetern."""
    if glb[:4] != b"glTF":
        raise ValueError("STEP-Umwandlung lieferte kein gültiges Ergebnis")
    off, js, binc = 12, None, b""
    while off + 8 <= len(glb):
        ln, typ = struct.unpack("<II", glb[off:off + 8])
        chunk = glb[off + 8:off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(chunk)
        elif typ == 0x004E4942:
            binc = chunk
        off += 8 + ln
    if not js:
        raise ValueError("STEP-Umwandlung lieferte kein gültiges Ergebnis")
    views, accs = js.get("bufferViews", []), js.get("accessors", [])

    def acc(i: int) -> np.ndarray:
        a = accs[i]
        bv = views[a["bufferView"]]
        dt, nc = np.dtype(_CT[a["componentType"]]), _NC[a["type"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride") or dt.itemsize * nc
        if stride == dt.itemsize * nc:
            arr = np.frombuffer(binc, dtype=dt, count=a["count"] * nc, offset=start)
        else:
            raw = np.frombuffer(binc, dtype=np.uint8, count=stride * (a["count"] - 1) + dt.itemsize * nc, offset=start)
            arr = np.lib.stride_tricks.as_strided(raw, (a["count"], dt.itemsize * nc), (stride, 1)).copy().view(dt)
        return arr.reshape(a["count"], nc) if nc > 1 else arr

    out: list[np.ndarray] = []
    nodes, meshes = js.get("nodes", []), js.get("meshes", [])

    def walk(i: int, parent: np.ndarray, depth: int = 0):
        if depth > 64:
            return
        n = nodes[i]
        m = parent @ _node_matrix(n)
        if "mesh" in n:
            for p in meshes[n["mesh"]].get("primitives", []):
                if p.get("mode", 4) != 4 or "POSITION" not in p.get("attributes", {}):
                    continue
                v = acc(p["attributes"]["POSITION"]).astype(np.float64)
                idx = acc(p["indices"]).astype(np.int64) if "indices" in p else np.arange(len(v))
                v = v @ m[:3, :3].T + m[:3, 3]
                out.append(v[idx.reshape(-1, 3)])
        for c in n.get("children", []):
            walk(c, m)

    scene = js.get("scenes", [{}])[js.get("scene", 0)] if js.get("scenes") else {"nodes": range(len(nodes))}
    for i in scene.get("nodes", []):
        walk(i, np.eye(4))
    if not out:
        raise ValueError("Die STEP-Datei enthält keine Körper (nur Linien/Flächen ohne Volumen?)")
    return np.concatenate(out) * 1000.0  # GLB rechnet in Metern, Orca in mm
