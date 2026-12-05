"""Kalibrierungstests (wie in OrcaSlicer): Testmodelle + G-Code-Nachbearbeitung.

- Temperatur:  Turm aus Segmenten, je Segment eine Düsentemperatur (M104)
- Fluss:       Plättchen nebeneinander, je Plättchen ein Flussfaktor (Extrusion skaliert)
- Pressure Advance: Hohler Turm, PA steigt je Millimeter (SET_PRESSURE_ADVANCE, Klipper)
- Rückzug:     Zwei Säulen, Rückzugslänge steigt alle 4 mm
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .meshes import Mesh


def box(x0, y0, z0, x1, y1, z1):
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], dtype=float)
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
    return v, f


def join(parts, name):
    vs, fs, n = [], [], 0
    for v, f in parts:
        vs.append(v)
        fs.append(f + n)
        n += len(v)
    return Mesh(name, np.vstack(vs), np.vstack(fs))


def plan(kind: str, filament: dict, params: dict | None = None) -> dict:
    """Liefert Objekte (Name, Mesh, Position), Prozess-Anpassungen und die Nachbearbeitung."""
    p = params or {}
    first = lambda k, d: float((filament.get(k) or [d])[0] if isinstance(filament.get(k), list) else filament.get(k) or d)
    common = {"exclude_object": "1", "gcode_label_objects": "1", "enable_support": "0", "brim_type": "no_brim",
              "skirt_loops": "1", "sparse_infill_density": "15%"}
    if kind == "temp":
        hi = int(p.get("start", first("nozzle_temperature_range_high", 240)))
        lo = int(p.get("end", first("nozzle_temperature_range_low", 190)))
        step = int(p.get("step", 5))
        temps = list(range(hi, lo - 1, -step))[:10]
        seg = 8.0
        parts = []
        for k in range(len(temps)):
            z = k * seg
            parts.append(box(0, 0, z, 40, 12, z + seg - 1))          # Block
            parts.append(box(2, 2, z + seg - 1, 38, 10, z + seg))    # Rille zur Trennung
        objs = [{"name": "Temperaturturm", "mesh": join(parts, "Temperaturturm"), "x": 0, "y": 0}]
        return {"objects": objs, "process": {**common, "wall_loops": "2"},
                "post": {"kind": "temp", "temps": temps, "seg": seg},
                "legend": [f"Segment {k + 1} (von unten): {t} °C" for k, t in enumerate(temps)],
                "ask": "Welches Segment sieht am besten aus (sauber, keine Fäden, gute Brücken)?",
                "apply": {"key": "nozzle_temperature", "values": temps}}
    if kind == "flow":
        mods = [int(x) for x in p.get("mods", [-15, -10, -5, 0, 5, 10, 15])]
        objs = []
        for k, m in enumerate(mods):
            name = f"Fluss_{'p' if m >= 0 else 'm'}{abs(m):02d}"
            objs.append({"name": name, "mesh": join([box(0, 0, 0, 24, 24, 2.4)], name),
                         "x": (k % 4) * 32, "y": (k // 4) * 32})
        base = first("filament_flow_ratio", 1.0)
        return {"objects": objs, "process": {**common, "top_surface_pattern": "monotonic", "top_shell_layers": "5",
                                              "wall_loops": "2", "ironing_type": "no ironing"},
                "post": {"kind": "flow", "mods": {o["name"].lower(): 1 + m / 100 for o, m in zip(objs, mods)}},
                "legend": [f"Plättchen {k + 1} ({'oben links' if k == 0 else ''}{o['name']}): {m:+d} %" for k, (o, m) in enumerate(zip(objs, mods))],
                "ask": "Welches Plättchen hat die glatteste Oberseite ohne Rillen oder Lücken?",
                "apply": {"key": "filament_flow_ratio", "values": [round(base * (1 + m / 100), 3) for m in mods]}}
    if kind == "pa":
        start, end = float(p.get("start", 0.0)), float(p.get("end", 0.08))
        height = 40.0
        w, t = 50.0, 1.6
        parts = [box(0, 0, 0, w, t, height), box(0, w - t, 0, w, w, height),
                 box(0, t, 0, t, w - t, height), box(w - t, t, 0, w, w - t, height)]
        objs = [{"name": "PA_Turm", "mesh": join(parts, "PA_Turm"), "x": 0, "y": 0}]
        return {"objects": objs, "process": {**common, "wall_loops": "1", "sparse_infill_density": "0%",
                                              "top_shell_layers": "0", "outer_wall_speed": "200", "inner_wall_speed": "200"},
                "post": {"kind": "pa", "start": start, "step": (end - start) / height},
                "legend": [f"Unten {start:.3f}, oben {end:.3f} – je Millimeter +{(end - start) / height:.4f}"],
                "ask": "Miss die Höhe (mm), bei der die Ecken am saubersten sind.",
                "apply": {"key": "pressure_advance", "formula": {"start": start, "step": (end - start) / height}}}
    if kind == "retract":
        start, step = float(p.get("start", 0.2)), float(p.get("step", 0.2))
        height, band = 40.0, 4.0
        parts = [box(0, 0, 0, 10, 10, height), box(60, 0, 0, 70, 10, height)]
        objs = [{"name": "Rueckzugstest", "mesh": join(parts, "Rueckzugstest"), "x": 0, "y": 0}]
        vals = [round(start + step * k, 2) for k in range(int(height / band))]
        return {"objects": objs, "process": {**common, "wall_loops": "2"},
                "machine": {"wipe": ["0"], "z_hop": ["0"]},
                "post": {"kind": "retract", "values": vals, "band": band},
                "legend": [f"{k * band:.0f}–{(k + 1) * band:.0f} mm: {v} mm Rückzug" for k, v in enumerate(vals)],
                "ask": "Ab welchem Abschnitt (von unten) sind keine Fäden mehr zwischen den Säulen?",
                "apply": {"key": "filament_retraction_length", "values": vals}}
    raise ValueError("Unbekannter Test")


_E = re.compile(r"E(-?\d*\.?\d+)")


def postprocess(path: Path, spec: dict):
    kind = spec["kind"]
    lines = Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
    out = []
    z = 0.0
    obj = None
    band_done = set()
    for line in lines:
        if line.startswith(";Z:"):
            try:
                z = float(line[3:])
            except ValueError:
                pass
            if kind == "temp":
                k = min(int(z // spec["seg"]), len(spec["temps"]) - 1)
                if k not in band_done and z > 0.3:
                    band_done.add(k)
                    out.append(line)
                    out.append(f"M104 S{spec['temps'][k]} ; Kalibrierung Segment {k + 1}")
                    continue
            if kind == "pa":
                mm = int(z)
                if mm not in band_done:
                    band_done.add(mm)
                    out.append(line)
                    out.append(f"SET_PRESSURE_ADVANCE ADVANCE={spec['start'] + spec['step'] * z:.4f} ; Kalibrierung")
                    continue
        if kind == "flow":
            u = line.upper()
            if u.startswith("EXCLUDE_OBJECT_START") or line.startswith("; printing object"):
                name = line.lower()
                obj = next((f for n, f in spec["mods"].items() if n in name), None)
            elif u.startswith("EXCLUDE_OBJECT_END") or line.startswith("; stop printing object"):
                obj = None
            elif obj and line.startswith(("G1", "G2", "G3")) and ("X" in line or "Y" in line):
                m = _E.search(line)
                if m and float(m.group(1)) > 0:
                    line = line[:m.start()] + f"E{float(m.group(1)) * obj:.5f}" + line[m.end():]
        if kind == "retract" and line.startswith("G1") and " E" in line and not re.search(r"[XYZ]-?\d", line):
            m = _E.search(line)
            if m:
                k = min(int(z // spec["band"]), len(spec["values"]) - 1)
                L = spec["values"][k]
                v = float(m.group(1))
                line = line[:m.start()] + f"E{-L if v < 0 else L:.4f}" + line[m.end():]
        out.append(line)
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")
