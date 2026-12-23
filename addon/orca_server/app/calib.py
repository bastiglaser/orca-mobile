"""Kalibrierungstests (wie in OrcaSlicer): Testmodelle + G-Code-Nachbearbeitung.

- Temperatur:  Turm aus Segmenten, je Segment eine Düsentemperatur (M104)
- Fluss:       Plättchen nebeneinander, je Plättchen ein Flussfaktor (Extrusion skaliert)
- Pressure Advance: Hohler Turm, PA steigt je Millimeter (SET_PRESSURE_ADVANCE, Klipper)
- Rückzug:     Zwei Säulen, Rückzugslänge steigt alle 4 mm
- Max. Volumenstrom: Vase (Spiralmodus), Geschwindigkeit steigt mit der Höhe (mm³/s)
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


# Erlaubte Bereiche der Testparameter (Eingaben vom Handy werden hier begrenzt)
LIMITS = {"temp": {"start": (150, 320), "end": (150, 320), "step": (1, 20)},
          "pa": {"start": (0, 2), "end": (0.001, 2)},
          "retract": {"start": (0.05, 10), "step": (0.05, 2)},
          "maxflow": {"start": (1, 60), "end": (2, 80)}}


def _clean(kind: str, params: dict) -> dict:
    out = {}
    for k, v in params.items():
        if v in (None, ""):
            continue
        lim = LIMITS.get(kind, {}).get(k)
        if lim is None:
            continue  # unbekannte Parameter ignorieren
        try:
            f = float(v)
        except (TypeError, ValueError) as ex:
            raise ValueError(f"Parameter „{k}“ ist keine Zahl") from ex
        if not lim[0] <= f <= lim[1]:
            raise ValueError(f"Parameter „{k}“ muss zwischen {lim[0]} und {lim[1]} liegen")
        out[k] = f
    if kind == "temp" and out.get("start", 999) < out.get("end", 0):
        raise ValueError("Start-Temperatur muss höher als Ende sein")
    if kind in ("pa", "maxflow") and out.get("start", 0) >= out.get("end", 1e9):
        raise ValueError("Ende muss größer als Start sein")
    return out


def plan(kind: str, filament: dict, params: dict | None = None) -> dict:
    """Liefert Objekte (Name, Mesh, Position), Prozess-Anpassungen und die Nachbearbeitung."""
    p = _clean(kind, params or {})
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
                "legend": [f"Plättchen {k + 1} (Reihe {k // 4 + 1} von vorne, Platz {k % 4 + 1} von links): {m:+d} %" for k, m in enumerate(mods)],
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
    if kind == "maxflow":
        start, end = float(p.get("start", 5)), float(p.get("end", 30))
        height = 50.0
        objs = [{"name": "Volumenstrom_Vase", "mesh": join([box(0, 0, 0, 30, 30, height)], "Volumenstrom_Vase"), "x": 0, "y": 0}]
        step = (end - start) / height
        dia = first("filament_diameter", 1.75)
        return {"objects": objs, "process": {**common, "spiral_mode": "1", "wall_loops": "1", "top_shell_layers": "0",
                                              "bottom_shell_layers": "3", "sparse_infill_density": "0%", "skirt_loops": "2"},
                "post": {"kind": "maxflow", "start": start, "step": step, "dia": dia, "from_z": 1.0},
                "legend": [f"Unten {start:g} mm³/s, oben {end:g} mm³/s – je Millimeter +{step:.2f} mm³/s",
                           "Tipp: Für den Alltag etwa 10 % unter dem gemessenen Wert bleiben."],
                "ask": "Miss die Höhe (mm), ab der die Wand rau, löchrig oder matt wird.",
                "apply": {"key": "filament_max_volumetric_speed", "formula": {"start": start, "step": step}}}
    raise ValueError("Unbekannter Test")


_E = re.compile(r"E(-?\d*\.?\d+)")
_AX = re.compile(r"([XYZEF])(-?\d*\.?\d+)")


def _maxflow(lines: list[str], spec: dict) -> list[str]:
    """Setzt bei jeder Extrusionsbewegung den Vorschub so, dass der Ziel-Volumenstrom der Höhe erreicht wird."""
    area = 3.14159265 * (spec["dia"] / 2) ** 2
    rel = False
    x = y = z = e = 0.0
    recent: list[float] = []
    out = []
    for line in lines:
        code = line.split(";", 1)[0].strip()
        u = code.upper()
        if u.startswith("M83"):
            rel = True
        elif u.startswith("M82"):
            rel = False
        elif u.startswith("G92"):
            for a, v in _AX.findall(u):
                if a == "E":
                    e = float(v)
        elif u.startswith(("G0", "G1")) and not u.startswith(("G10", "G11")):
            ax = {a: float(v) for a, v in _AX.findall(u)}
            nx, ny = ax.get("X", x), ax.get("Y", y)
            z = ax.get("Z", z)
            de = 0.0
            if "E" in ax:
                de = ax["E"] if rel else ax["E"] - e
                e = e + ax["E"] if rel else ax["E"]
            dist = ((nx - x) ** 2 + (ny - y) ** 2) ** 0.5
            x, y = nx, ny
            if de > 0 and dist > 0.05 and z >= spec["from_z"]:
                q = spec["start"] + spec["step"] * z
                ratio = de / dist
                recent = (recent + [ratio])[-60:]
                typical = sorted(recent)[len(recent) // 2]
                # Spiral-Anfang/Ende extrudiert sehr dünn: dort mit üblicher Linienstärke rechnen
                ratio = max(ratio, typical * 0.7)
                feed = min(q / (ratio * area) * 60, 60000)
                body = re.sub(r"\s*F-?\d*\.?\d+", "", code, flags=re.I)
                line = f"{body} F{feed:.0f}"
        out.append(line)
    return out


def postprocess(path: Path, spec: dict):
    kind = spec["kind"]
    lines = Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
    if kind == "maxflow":
        Path(path).write_text("\n".join(_maxflow(lines, spec)) + "\n", encoding="utf-8")
        return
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
