"""Slice-Jobs mit der echten OrcaSlicer-CLI."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import os
import shutil
import signal
import time
import uuid
from pathlib import Path

import numpy as np

from . import gcode, meshes, safefile

log = logging.getLogger("orca")
TIMEOUT = int(os.environ.get("SLICE_TIMEOUT", "1800"))   # s, danach wird Orca beendet
MIN_FREE = 200 * 1024 * 1024   # Byte: so viel muss zum Slicen auf der Platte frei sein

ORCA_BIN = os.environ.get("ORCA_BIN", "/opt/orca/AppRun")

# Rückgabecodes der Orca-CLI (src/libslic3r/Utils.hpp) -> verständliche Meldung
CLI_ERRORS = {
    -2: "Ungültige Parameter für den Slicer.",
    -3: "Eingabedatei nicht gefunden.",
    -5: "Ein Profil ist ungültig und konnte nicht gelesen werden.",
    -6: "Das Modell konnte nicht gelesen werden.",
    -14: "Zu wenig Arbeitsspeicher beim Slicen – Modell vereinfachen.",
    -21: "Fehler beim automatischen Anordnen.",
    -22: "Fehler bei der Auto-Ausrichtung.",
    -50: "Nichts zu slicen: Kein Objekt liegt vollständig auf der Druckplatte.",
    -51: "Einige Slice-Einstellungen sind ungültig bzw. passen nicht zusammen.",
    -52: "Ein Objekt ragt über den Rand der Druckplatte.",
    -61: "Das Filament passt nicht zur gewählten Druckplatte (Betttemperatur für diese Platte ist 0).",
    -62: "Die Temperaturen der Filamente liegen zu weit auseinander.",
    -63: "Objektkollision bei „Objekt für Objekt“: Die Teile stehen zu nah beieinander oder sind höher als der "
         "Freiraum des Extruders. Objekte weiter auseinanderschieben oder unter Prozess › Sonstiges › "
         "Druckreihenfolge wieder „Nach Ebene“ wählen.",
    -64: "Objekte überschneiden sich – bitte auseinanderschieben.",
    -65: "Einige Einstellungen sind im Vasenmodus nicht erlaubt.",
    -100: "Das Slicen ist fehlgeschlagen (Modell oder Einstellungen prüfen).",
    -101: "Druckwege verschiedener Teile kommen sich in die Quere – meist überlappen sich zwei Teile oder stehen "
          "zu dicht beieinander. Bei Baumstützen wandern die Stützen auch zur Seite und brauchen mehr Platz. "
          "„Anordnen“ tippen (hält bei Baumstützen genug Abstand) oder Teile auseinanderschieben.",
}


def safe_filename(name: str) -> str:
    """Dateiname, den jeder Drucker versteht: Umlaute umschreiben, Sonderzeichen ersetzen, max. 80 Zeichen."""
    t = str(name).translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "°": "", "³": "3", "²": "2"}))
    t = re.sub(r"[^A-Za-z0-9 _.+-]+", "_", t)
    t = re.sub(r"\s*_[\s_]*", "_", re.sub(r"\s{2,}", " ", t)).strip(" ._")
    return t[:80].rstrip(" ._") or "druck"


def auto_name(base: str, slots: list, stats: dict, store) -> str:
    """Sprechender Name wie in OrcaSlicer ({Modell}_{Filamenttyp}_{Druckzeit}) – wird zum Dateinamen am Drucker."""
    types = []
    for x in slots:
        try:
            t = store.resolve("filament", x["name"]).get("filament_type", [""])
            t = (t[0] if isinstance(t, list) else t) or ""
        except KeyError:
            t = ""
        if t and t not in types:
            types.append(t)
    tm = re.sub(r"\s*\d+s$", "", str(stats.get("estimated printing time (normal mode)", "")).strip()).replace(" ", "")
    parts = [base, "+".join(types[:3])]
    if len(slots) > 1:
        parts.append(f"{len(slots)}farbig")
    if tm:
        parts.append(tm)
    return "_".join(p for p in parts if p)[:80]


def bed_points(v, least: int = 3) -> list[tuple[float, float]]:
    """Eckpunkte aus „0x0“-Listen; manche Hersteller (Creality) schreiben sie als einen Text „0x0,260x0,…“."""
    if isinstance(v, str):
        v = v.split(",")
    pts = [tuple(float(c) for c in str(p_).split("x")) for p_ in v or [] if "x" in str(p_)]
    return pts if len(pts) >= least else []


def area_rects(poly: list) -> list[tuple[float, float, float, float]]:
    """Sperrfläche in Rechtecke (x0, y0, x1, y1) zerlegen – gleiche Rechnung wie areaRects() in plate.js.
    Die Fläche darf ein Rahmen sein (Anycubic Kobra 3: gesperrt ist nur der Rand) oder aus mehreren Streifen bestehen
    (Kobra 3 Max, Qidi X-Plus 4); das Rechteck um alles herum wäre dann die ganze Platte."""
    if len(poly) < 3:
        return []
    ys = sorted({p[1] for p in poly})
    rects: list[list[float]] = []
    for y0, y1 in zip(ys, ys[1:]):
        y, xs = (y0 + y1) / 2, []
        for k, p in enumerate(poly):
            q = poly[(k + 1) % len(poly)]
            if (p[1] > y) != (q[1] > y):
                xs.append(p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            if xs[k + 1] - xs[k] > 0.05:
                last = next((r for r in rects if abs(r[0] - xs[k]) < 1e-6 and abs(r[2] - xs[k + 1]) < 1e-6 and abs(r[3] - y0) < 1e-6), None)
                if last:
                    last[3] = y1   # gleiche Spalte, direkt darüber: zu einem Rechteck verschmelzen
                else:
                    rects.append([xs[k], y0, xs[k + 1], y1])
    return [tuple(r) for r in rects]


def convex_hull(pts) -> list[tuple[float, float]]:
    """Konvexe Hülle (Monotone Chain), gegen den Uhrzeigersinn."""
    pts = sorted(set(map(tuple, pts)))
    if len(pts) < 3:
        return pts
    def half(seq):
        h: list = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return half(pts) + half(pts[::-1])


def xy_hull(v, res: float = 0.05) -> list[tuple[float, float]]:
    """Konvexe Hülle der Grundfläche (XY) eines Netzes. Vorab je 0,05-mm-Spalte nur der unterste und oberste Punkt
    (die Hülle liegt dann höchstens 0,05 mm innen), damit auch Millionen Eckpunkte schnell gehen."""
    xy = np.asarray(v, float)[:, :2]
    xy = xy[np.isfinite(xy).all(axis=1)]
    if len(xy) == 0:
        return []
    col = ((xy[:, 0] - xy[:, 0].min()) / res).astype(np.int64)
    order = np.lexsort((xy[:, 1], col))
    xy, col = xy[order], col[order]
    first = np.r_[0, np.flatnonzero(np.diff(col)) + 1]
    last = np.r_[first[1:] - 1, len(col) - 1]
    return convex_hull(xy[np.r_[first, last]].tolist())


def hull_depth(hull: list, rect: tuple, floor: float = -1e9) -> float:
    """Eindringtiefe einer konvexen Hülle in ein Rechteck (Trennachsen-Satz). Positiv = überlappt so tief, negativ = Abstand
    (mindestens). Rechnet nur bis „floor“: ist schon klar, dass es kleiner ist, kommt früh ein Wert ≤ floor zurück.
    Gleiche Rechnung wie exclDepth() in plate.js."""
    rx0, ry0, rx1, ry1 = rect
    xs, ys = [p[0] for p in hull], [p[1] for p in hull]
    d = min(min(max(xs), rx1) - max(min(xs), rx0), min(max(ys), ry1) - max(min(ys), ry0))
    if d <= floor or len(hull) < 3:
        return d
    corners = ((rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1))
    for (ax, ay), (bx, by) in zip(hull, hull[1:] + hull[:1]):
        n = math.hypot(bx - ax, by - ay)
        if n < 1e-9:
            continue
        nx, ny = (by - ay) / n, (ax - bx) / n          # nach außen (Hülle gegen den Uhrzeigersinn)
        h1 = nx * ax + ny * ay                         # Hülle liegt auf der Innenseite dieser Kante
        r0 = min(nx * x + ny * y for x, y in corners)
        d = min(d, h1 - r0)
        if d <= floor:
            return d
    return d


def in_area(poly: list, mn, mx, tol: float = 0.3, hull: list | None = None) -> bool:
    """Ragt die Grundfläche (konvexe Hülle; ohne Angabe das Rechteck mn…mx) in die Sperrfläche? Mehr als „tol“ mm tief = ja."""
    if hull is None:
        hull = [(mn[0], mn[1]), (mx[0], mn[1]), (mx[0], mx[1]), (mn[0], mx[1])]
    return any(hull_depth(hull, r, tol) > tol for r in area_rects(poly))


def bed_check(parts: list, machine: dict, zones: list | None = None):
    """Vor dem Slicen: Liegt jedes Teil auf der Platte und passt in die Höhe? Nennt das betroffene Teil beim Namen."""
    try:
        pts = bed_points(machine.get("printable_area"))
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        ex = bed_points(machine.get("bed_exclude_area"))
        hv = machine.get("printable_height")
        zmax = float(hv[0] if isinstance(hv, list) else hv or 0) or None
    except (ValueError, TypeError):
        return
    for prt in parts:
        m, mat = prt["mesh"], prt["matrix"]
        if not np.all(np.isfinite(mat)) or abs(np.linalg.det(mat[:3, :3])) < 1e-9:
            raise ValueError(f"„{m.name}“ hat eine ungültige Größe/Drehung – bitte Größe zurücksetzen.")
        v = m.vertices @ mat[:3, :3].T + mat[:3, 3]
        mn, mx = v.min(axis=0), v.max(axis=0)
        size = mx - mn
        if size[0] > x1 - x0 + 0.5 or size[1] > y1 - y0 + 0.5:
            raise ValueError(f"„{m.name}“ ist mit {size[0]:.0f} × {size[1]:.0f} mm größer als die Druckplatte "
                             f"({x1 - x0:.0f} × {y1 - y0:.0f} mm). Bitte verkleinern oder drehen.")
        if zmax and size[2] > zmax + 0.5:
            raise ValueError(f"„{m.name}“ ist {size[2]:.0f} mm hoch, der Drucker schafft {zmax:.0f} mm. Bitte verkleinern oder hinlegen.")
        if mn[0] < x0 - 0.5 or mx[0] > x1 + 0.5 or mn[1] < y0 - 0.5 or mx[1] > y1 + 0.5:
            raise ValueError(f"„{m.name}“ ragt über den Rand der Druckplatte. Bitte verschieben oder „Anordnen“ tippen.")
        if ex and in_area(ex, mn, mx) and in_area(ex, mn, mx, hull=xy_hull(v)):   # Rechteck nur als schnelle Vorprüfung, entscheidet die echte Grundfläche
            raise ValueError(f"„{m.name}“ liegt im gesperrten Bereich der Platte (in der Ansicht rot markiert). "
                             "Bitte verschieben oder um 90° drehen (nicht „Anordnen“, wenn das Teil fast so groß wie die Platte ist).")
        for k, z in enumerate(zones or [], 1):
            g = KEEPOUT_MARGIN
            if mn[0] < z["x1"] + g and mx[0] > z["x0"] - g and mn[1] < z["y1"] + g and mx[1] > z["y0"] - g:
                raise ValueError(f"„{m.name}“ liegt in der Sperrzone {k} oder näher als {g:.0f} mm daran. "
                                 "Bitte verschieben oder „Anordnen“ tippen (hält die Sperrzone frei).")


# ---------------------------------------------------------------- Sperrzonen (Teil liegt noch auf der Platte)
KEEPOUT_MARGIN = 5.0   # mm Sicherheitsabstand rund um eine Sperrzone (Düse/Heizblock): Orca leitet außen herum, Prüfung mit 0,5 mm Luft
KEEPOUT_ZMARGIN = 2.0  # mm über der angegebenen Höhe
KEEPOUT_MAX = 10


def keepout_zones(req: dict) -> list[dict]:
    """Sperrzonen aus dem Auftrag prüfen: Rechtecke in Plattenkoordinaten, h = Höhe des liegenden Teils (0 = ganz hoch)."""
    out = []
    for z in (req.get("keepout") or [])[:KEEPOUT_MAX]:
        try:
            x0, y0, x1, y1 = (float(z[k]) for k in ("x0", "y0", "x1", "y1"))
            h = float(z.get("h") or 0)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError("Sperrzone ungültig – bitte neu einzeichnen.") from None
        if not all(np.isfinite([x0, y0, x1, y1, h])):
            raise ValueError("Sperrzone ungültig – bitte neu einzeichnen.")
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        out.append({"x0": round(x0, 2), "y0": round(y0, 2), "x1": round(x1, 2), "y1": round(y1, 2), "h": round(max(0.0, h), 2)})
    return out


def keepout_spec(zones: list[dict]) -> str:
    """Orca 2.5.3 „Kollisionsvolumen“ (bed_exclude_volumes): „ZMIN..ZMAX;XxY, …“, mehrere mit „|“.
    Orca hält damit Teile/Rand fern und leitet Leerfahrten außen herum."""
    f = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")
    specs = []
    for z in zones:
        m = KEEPOUT_MARGIN
        a, b, c, d = z["x0"] - m, z["y0"] - m, z["x1"] + m, z["y1"] + m
        poly = f"{f(a)}x{f(b)}, {f(c)}x{f(b)}, {f(c)}x{f(d)}, {f(a)}x{f(d)}"
        specs.append(f"0..{f(z['h'] + KEEPOUT_ZMARGIN)};{poly}" if z["h"] > 0 else poly)
    return "|".join(specs)


_MOVE = re.compile(r"^(G[0-3])(?:\s|$)")
_LEVEL = re.compile(r"^(G29|BED_MESH_CALIBRATE)\b", re.I)


def _arc_segments(x, y, nx, ny, i, j, cw, step=1.0):
    """G2/G3-Bogen (Mittelpunkt x+I, y+J) als Folge kurzer Strecken (Sehne ≤ step mm, höchstens 720 Stücke)."""
    cx, cy = x + i, y + j
    r = math.hypot(i, j)
    if r < 1e-6:
        return [((x, y), (nx, ny))]
    a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
    sweep = (a0 - a1) if cw else (a1 - a0)
    sweep %= 2 * math.pi
    if sweep < 1e-9:  # Start = Ende → Vollkreis
        sweep = 2 * math.pi
    n = max(1, min(720, math.ceil(r * sweep / step)))
    sgn = -1 if cw else 1
    pts = [(cx + r * math.cos(a0 + sgn * sweep * t / n), cy + r * math.sin(a0 + sgn * sweep * t / n)) for t in range(n + 1)]
    pts[-1] = (nx, ny)
    return list(zip(pts, pts[1:]))


def keepout_check(path: Path, zones: list[dict]) -> dict:
    """Fertigen G-Code gegen die Sperrzonen prüfen (unabhängig von Orca): Welche Bewegung fährt unterhalb der
    Zonenhöhe durch eine Zone? Getrennt nach Startcode, Druck und Endcode. Z ist nach G28 unbekannt → als 0 gewertet."""
    g = KEEPOUT_MARGIN - 0.5
    boxes = [(z["x0"] - g, z["y0"] - g, z["x1"] + g, z["y1"] + g, z["h"] or 1e9) for z in zones]

    def hits(ax, ay, bx, by, z):
        for k, (x0, y0, x1, y1, h) in enumerate(boxes):
            if z > h:
                continue
            t0, t1, dx, dy = 0.0, 1.0, bx - ax, by - ay
            ok = True
            for p_, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
                if p_ == 0:
                    if q < 0:
                        ok = False
                        break
                else:
                    r = q / p_
                    if p_ < 0:
                        t0 = max(t0, r)
                    else:
                        t1 = min(t1, r)
            if ok and t0 <= t1:
                return k
        return None

    x = y = None
    z = 0.0
    rel = False
    sec = "start"
    found, last_extr, level = [], 0, []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for n, line in enumerate(fh, 1):
            if line[0] == ";":
                if sec == "start" and line.startswith(";LAYER_CHANGE"):
                    sec = "print"
                continue
            code = line.split(";", 1)[0].strip()
            if not code:
                continue
            if sec == "start" and _LEVEL.match(code):
                level.append(code.split()[0])
            m = _MOVE.match(code)
            if not m:
                c0 = code.split()[0].upper()
                if c0 == "G91":
                    rel = True
                elif c0 == "G90":
                    rel = False
                elif c0 == "G28":
                    x = y = None
                    z = 0.0
                continue
            d = {}
            for w in code.split()[1:]:
                k = w[:1].upper()
                if k in "XYZEIJ":
                    try:
                        d[k] = float(w[1:])
                    except ValueError:
                        pass
            if rel:
                nx = None if x is None else x + d.get("X", 0)
                ny = None if y is None else y + d.get("Y", 0)
                z += d.get("Z", 0)
            else:
                nx, ny = d.get("X", x), d.get("Y", y)
                z = d.get("Z", z)
            extr = d.get("E", 0) > 0
            if extr and sec != "start":
                last_extr = n
            if x is not None and y is not None and nx is not None and ny is not None:
                if m.group(1) in ("G2", "G3") and ("I" in d or "J" in d) and not rel:
                    # Bogen in kurze Stücke zerlegen und die prüfen. Früher wurde die Zone um den ganzen Radius
                    # vergrößert – bei fast geraden Bögen (Radius oft > 100 mm) gab das Fehlalarme weit weg von der Zone.
                    k = None
                    for (ax, ay), (bx, by) in _arc_segments(x, y, nx, ny, d.get("I", 0), d.get("J", 0), m.group(1) == "G2"):
                        k = hits(ax, ay, bx, by, z)
                        if k is not None:
                            break
                else:
                    k = hits(x, y, nx, ny, z)
                if k is not None and len(found) < 2000:
                    found.append({"line": n, "sec": sec, "zone": k + 1, "extrude": extr, "z": round(z, 2), "code": code[:60]})
            x, y = nx, ny
    for f_ in found:
        if f_["sec"] == "print" and f_["line"] > last_extr:
            f_["sec"] = "end"
    return {"hits": found, "leveling": sorted(set(level))}


def keepout_error(res: dict) -> str | None:
    """Klartext, wenn der G-Code durch eine Sperrzone fährt (sonst None)."""
    hs = res.get("hits") or []
    if not hs:
        return None
    first = lambda sec, ex=None: next((h for h in hs if h["sec"] == sec and (ex is None or h["extrude"] == ex)), None)
    parts = []
    h = first("print", True)
    if h:
        parts.append(f"• Es würde in Sperrzone {h['zone']} gedruckt (z. B. Skirt, Rand oder Reinigungsturm; Zeile {h['line']}). "
                     "Skirt/Rand ausschalten oder den Reinigungsturm verschieben.")
    h = first("print", False)
    if h:
        parts.append(f"• Der Druckkopf müsste durch Sperrzone {h['zone']} fahren (Höhe {str(h['z']).replace('.', ',')} mm, Zeile {h['line']}) – "
                     "Orca findet keinen Weg außen herum, z. B. weil die Zone die Platte teilt. Zone kleiner zeichnen oder "
                     "die Teile auf eine Seite der Zone legen.")
    h = first("start")
    if h:
        parts.append(f"• Der Startcode des Druckers ({'Spüllinie' if h['extrude'] else 'Anfahrt'}, Zeile {h['line']}: {h['code']}) "
                     f"läuft durch Sperrzone {h['zone']}. Das kann Orca nicht umleiten – das liegende Teil dort wegschieben.")
    h = first("end")
    if h:
        parts.append(f"• Der Endcode des Druckers fährt durch Sperrzone {h['zone']} (Höhe {str(h['z']).replace('.', ',')} mm, Zeile {h['line']}). "
                     "Höhe der Zone prüfen oder das Teil wegschieben.")
    return "Sperrzone wird nicht eingehalten – nicht gedruckt:\n" + "\n".join(parts)


DOUBLE_NOTE = ("Möglicherweise doppelte Extrusion in {n} Schicht(en) (Schicht {layers}, bis {mm} mm): Bekannter Fehler im Wandgenerator "
               "Arachne (Orca, Bambu Studio, PrusaSlicer). Die Füllung kann dort Material doppelt auf dieselbe Stelle legen. "
               "Schichtvorschau prüfen; Abhilfe: Wandgenerator „Klassisch“ oder Teil leicht drehen/verschieben und neu slicen.")
PAUSE_RE = re.compile(rb"^[ \t]*(M600|M601|M25|PAUSE)\b", re.I | re.M)


def pause_commands(gpath) -> list[str]:
    """Pause-Befehle im G-Code (Filamentwechsel M600/M601, M25, PAUSE) – ohne sie hält der Drucker nie von selbst an, außer die Firmware tut es."""
    try:
        data = Path(gpath).read_bytes()
    except OSError:
        return []
    return sorted({m.group(1).decode().upper() for m in PAUSE_RE.finditer(data)})


KEEPOUT_NOTE = ("Sperrzone aktiv: Orca leitet Leerfahrten außen herum, die Auto-Nivellierung wird für diesen Druck "
                "ausgeschaltet. Bewegungen, die der Drucker selbst macht (Referenzfahrt, Düsenreinigung, Filamentwechsel), "
                "stehen nicht im G-Code – beim ersten Druck zuschauen.")


def _rgb(hexcol: str):
    h = hexcol.lstrip("#")[:6].ljust(6, "0")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def flush_matrix(colors: list[str], factor: float = 1.0) -> list[str]:
    """Spülmengen (mm³) zwischen den Filamenten – angelehnt an Orcas Farbheuristik:
    von dunkel nach hell braucht es deutlich mehr Material als umgekehrt."""
    n = len(colors)
    out = []
    for i in range(n):
        for j in range(n):
            if i == j:
                out.append("0")
                continue
            a, b = _rgb(colors[i]), _rgb(colors[j])
            la = 0.299 * a[0] + 0.587 * a[1] + 0.114 * a[2]
            lb = 0.299 * b[0] + 0.587 * b[1] + 0.114 * b[2]
            dist = sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 / 3 ** 0.5
            vol = 140 + 380 * max(0.0, lb - la) + 160 * dist
            out.append(str(int(round(min(800, vol) * factor))))
    return out


class OrcaKilled(RuntimeError):
    """Orca wurde vom System beendet (meist Arbeitsspeicher). gyroid: Gyroid-Füllung war im Spiel."""

    def __init__(self, msg: str, gyroid: bool):
        super().__init__(msg)
        self.gyroid = gyroid


GYROID_NOTE = ("Gyroid-Füllung braucht in OrcaSlicer 2.5.3 bei großen Teilen extrem viel Arbeitsspeicher (zig Millionen "
               "Mini-Linien) – Orca wurde deshalb abgebrochen. Automatisch neu gesliced mit Füllmuster „Kubisch“ "
               "(gleiche Dichte, ähnlich stabil).")


def _uses_gyroid(process: dict, req: dict) -> bool:
    if str(process.get("sparse_infill_pattern")) == "gyroid":
        return True
    for o in req.get("objects") or []:
        sets = [o.get("settings") or {}] + [m.get("settings") or {} for m in o.get("modifiers") or []] + \
               [r.get("settings") or {} for r in o.get("ranges") or []]
        if any(str(st.get("sparse_infill_pattern")) == "gyroid" for st in sets):
            return True
    return False


def _without_gyroid(req: dict) -> dict:
    """Kopie des Auftrags, in der jede Gyroid-Füllung durch „Kubisch“ ersetzt ist (Profil, Objekte, Modifier, Höhenbereiche)."""
    r = json.loads(json.dumps(req))
    ov = r.setdefault("overrides", {})
    ov["process"] = {**(ov.get("process") or {}), "sparse_infill_pattern": "cubic"}
    for o in r.get("objects") or []:
        for st in [o.get("settings")] + [m.get("settings") for m in o.get("modifiers") or []] + \
                  [g.get("settings") for g in o.get("ranges") or []]:
            if isinstance(st, dict) and str(st.get("sparse_infill_pattern")) == "gyroid":
                st["sparse_infill_pattern"] = "cubic"
    return r


def cli_error(code: int) -> str:
    if code in (-9, 137, -119):  # SIGKILL: meist vom System beendet, weil der Arbeitsspeicher nicht reicht
        return ("Orca wurde beim Slicen beendet – vermutlich reicht der Arbeitsspeicher nicht. Tipp: weniger Teile pro Platte, "
                "„Normale“ statt Baum-Stützen oder anderen Programmen auf dem Home-Assistant-Rechner Speicher freigeben.")
    neg = code - 256 if code > 127 else code
    return CLI_ERRORS.get(neg, f"Orca-CLI fehlgeschlagen (Code {code} / {neg}).")


# Arbeitsschritte, die die Orca-CLI über --pipe meldet (englisch) -> deutsche Anzeige
STEP_DE = [
    ("slicing begins", "Slicen startet"), ("slicing mesh", "Modell in Schichten schneiden"),
    ("perimeter", "Wände erzeugen"), ("overhang", "Überhänge erkennen"), ("ironing", "Glätten berechnen"),
    ("infill", "Füllung erzeugen"), ("support", "Stützen erzeugen"), ("skirt", "Skirt & Rand erzeugen"),
    ("brim", "Skirt & Rand erzeugen"), ("wipe tower", "Reinigungsturm"), ("prime tower", "Reinigungsturm"),
    ("seam", "Naht berechnen"), ("optimiz", "Wege optimieren"), ("g-code", "G-Code schreiben"),
    ("gcode", "G-Code schreiben"), ("export", "G-Code schreiben"), ("slicing", "Modell in Schichten schneiden"),
    ("done", "Fertig"), ("finish", "Fertig"),
]


_MSG: dict | None = None
_MSG_RX: list | None = None
_PH = re.compile(r"%(\d+)%|%[sd]|%\.\d+f|%%")


def _messages():
    """Deutsche Texte aus OrcaSlicer_de.po (tools/extract_messages.py), Vorlagen mit Platzhaltern als Regex."""
    global _MSG, _MSG_RX
    if _MSG is None:
        try:
            _MSG = json.loads((Path(__file__).parent / "data" / "orca_messages_de.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _MSG = {}
        _MSG_RX = []
        for en, de in _MSG.items():
            if not _PH.search(en):
                continue
            order, pat, pos, seq = [], "", 0, 0
            for m in _PH.finditer(en):
                pat += re.escape(en[pos:m.start()])
                if m.group(0) == "%%":
                    pat += "%"
                else:
                    pat += "(.+?)"
                    seq += 1
                    order.append(int(m.group(1)) if m.group(1) else seq)
                pos = m.end()
            pat += re.escape(en[pos:])
            try:
                _MSG_RX.append((re.compile("^" + pat + "$", re.S), de, order))
            except re.error:
                pass
    return _MSG, _MSG_RX


def orca_de(text: str) -> str:
    """Übersetzt eine englische Orca-Meldung ins Deutsche (wie in der Orca-Oberfläche); sonst unverändert."""
    t = (text or "").strip()
    if not t:
        return t
    msg, rx = _messages()
    if t in msg:
        return msg[t]
    for r, de, order in rx:
        m = r.match(t)
        if not m:
            continue
        vals = dict(zip(order, m.groups()))
        seq = iter(m.groups())

        def sub(mm):
            if mm.group(0) == "%%":
                return "%"
            if mm.group(1):
                return vals.get(int(mm.group(1)), "")
            return next(seq, "")
        return _PH.sub(sub, de)
    return t


def step_de(text: str) -> str:
    de = orca_de(text)
    if de != (text or "").strip():
        return de
    t = (text or "").lower()
    for k, v in STEP_DE:
        if k in t:
            return v
    return text or "Slice läuft"


async def watch_pipe(fd: int, job: "Job", stop: asyncio.Event):
    """Liest die JSON-Zeilen der Orca-CLI (--pipe) und aktualisiert job.progress."""
    buf = b""
    tick, real = time.monotonic(), 0
    while True:
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            data = b""
        except OSError:
            return
        if data:
            buf += data
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                try:
                    m = json.loads(ln.decode("utf-8", errors="replace"))
                except ValueError:
                    continue
                job.pipe_events += 1
                if "warning" in m:
                    w = orca_de(str(m["warning"]))
                    if w and w not in job.warnings:
                        job.warnings.append(w)
                    continue
                pct = m.get("total_percent", m.get("plate_percent"))
                if isinstance(pct, (int, float)) and pct >= 0:
                    # 0–95 % für Orca, der Rest für G-Code-Auswertung und Vorschau
                    real = min(95, int(pct * 0.95))
                    tick = time.monotonic()
                    job.progress = {"percent": max(job.progress["percent"], min(95, int(pct * 0.95))),
                                    "text": step_de(m.get("message", ""))}
        elif stop.is_set():
            return
        else:
            await asyncio.sleep(0.25)
            # Orca meldet nur grobe Sprünge: zwischen zwei Meldungen alle 4 s 1 % weiterzählen (höchstens 4 % über dem
            # letzten echten Wert, nie über 94 %), damit man sieht, dass etwas läuft
            now = time.monotonic()
            if now - tick >= 4 and job.progress["percent"] < min(94, real + 4) and job.progress["percent"] >= 1:
                job.progress = {"percent": job.progress["percent"] + 1, "text": job.progress["text"]}
                tick = now


_OPTS: dict | None = None
_NUM_TYPES = {"float", "floats", "percent", "percents", "floatorpercent", "int", "ints"}


def _options() -> dict:
    global _OPTS
    if _OPTS is None:
        try:
            _OPTS = json.loads((Path(__file__).parent / "data" / "settings_meta.json").read_text(encoding="utf-8"))["options"]
        except (OSError, ValueError, KeyError):
            _OPTS = {}
    return _OPTS


def _num(x: str) -> str:
    return ("%.4f" % x).rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def fill_missing(fils: list[dict]) -> list[int]:
    """Mehrere Filamente: Fehlt einem Profil eine Ganzzahl, die ein anderes setzt, trägt die Orca-CLI dafür „nil“ ein und lehnt
    ihren eigenen Wert dann ab („additional_cooling_fan_speed: 32765 not in range“, Code 238/-18, z. B. PETG vor PLA).
    Deshalb überall Orcas Standardwert einsetzen. Liefert, welche Profile ergänzt wurden."""
    done = set()
    for k in {k for fd in fils for k in fd}:
        od = _options().get(k) or {}
        dflt = od.get("default")
        dflt = dflt[0] if isinstance(dflt, list) and dflt else dflt
        if od.get("type") not in ("int", "ints") or dflt in (None, "", []):
            continue
        for i, fd in enumerate(fils):
            if k not in fd:
                fd[k] = [str(dflt).split(",")[0]]
                done.add(i)
    return sorted(done)


def cli_safe(cfg: dict, warnings: list, nozzles: list | None = None, collect: list | None = None) -> dict:
    """Werte, die die Orca-CLI vor dem Slicen ablehnt („Invalid parameter value(s) included in the 3mf file“, Code 238/-18),
    in den erlaubten Bereich holen – wie OrcaSlicers Prüfung (PrintConfig.cpp validate / ConfigOptionDef::is_value_valid).
    Betrifft v. a. fehlerhafte Herstellerprofile (z. B. Anycubic Kobra 3 V2/S1 Max, Creality K2), die die Orca-Oberfläche
    durchgehen lässt, die CLI aber nicht. Geänderte Werte werden als Hinweis gemeldet (Issue #57)."""
    opts = _options()
    changed = []
    for k, v in list(cfg.items()):
        od = opts.get(k)
        if not od or od.get("type") not in _NUM_TYPES:
            continue
        lo, hi = od.get("min"), od.get("max")
        is_int = od.get("type") in ("int", "ints")
        dflt = od.get("default")
        dflt = (dflt[0] if isinstance(dflt, list) and dflt else dflt)
        dflt = str(dflt).split(",")[0] if dflt not in (None, "") else None
        vals = v if isinstance(v, list) else [v]
        out, touched = [], False
        for x in vals:
            parts = str(x).split(",") if not isinstance(x, list) else [str(y) for y in x]
            new = []
            for raw in parts:
                t = raw.strip()
                if t == "nil":
                    # nil ist nur bei „nullable“-Gleitkommawerten erlaubt; bei Ganzzahlen ist es intern INT_MAX -> außerhalb
                    if (is_int or not od.get("nullable")) and dflt is not None:
                        new.append(dflt); touched = True
                        continue
                    new.append(raw); continue
                try:
                    n = float(t.rstrip("%"))
                except ValueError:
                    new.append(raw); continue
                pct = t.endswith("%")
                m = n
                if lo is not None and (n < lo or (lo == 0 and n < 0)) and abs(n - lo) > 1e-4:
                    m = lo
                if hi is not None and n > hi and abs(n - hi) > 1e-4:
                    m = hi
                if m != n:
                    touched = True
                    new.append((str(int(m)) if is_int else _num(float(m))) + ("%" if pct else ""))
                else:
                    new.append(raw)
            out.append(",".join(new) if not isinstance(x, list) else new)
        if touched:
            cfg[k] = out if isinstance(v, list) else out[0]
            changed.append(k)
    # Brücken-Linienbreite darf nicht breiter sein als die kleinste Düse (bei Druckern mit verschiedenen Düsen)
    try:
        nd = [float(x) for x in (nozzles or [])]
        bw = cfg.get("bridge_line_width", opts.get("bridge_line_width", {}).get("default", "100%") if "layer_height" in cfg else "")
        bw = str((bw or [""])[0] if isinstance(bw, list) else bw or "")
        if nd and bw:
            absw = float(bw.rstrip("%")) / 100 * max(nd) if bw.endswith("%") else float(bw)
            if absw > min(nd) + 1e-6:
                cfg["bridge_line_width"] = _num(min(nd))
                changed.append("bridge_line_width")
    except ValueError:
        pass
    if collect is not None:
        collect.extend(changed)
        return cfg
    if changed:
        names = ", ".join(dict.fromkeys(opts.get(k, {}).get("label_de") or k for k in changed))
        note = f"Ungültige oder fehlende Profilwerte für Orca korrigiert: {names}."
        if note not in warnings:
            warnings.append(note)
    return cfg


def repair_profiles(machine: dict, process: dict, filaments: list[dict]) -> list[str]:
    """Lücken in Herstellerprofilen schließen, an denen die Orca-CLI scheitert (geprüft mit allen 1201 Druckern).
    Ändert nur, was sonst sicher abbricht. Gibt die Namen der Einstellungen zurück, die der Nutzer kennen sollte."""
    one = lambda v: str(v[0] if isinstance(v, list) and v else v or "")  # noqa: E731
    on = lambda v: one(v).lower() in ("1", "true")  # noqa: E731
    told = []
    if not machine.get("bed_exclude_area"):   # fehlt sie, verwirft Orca bei Delta-Druckern (Mitte = 0/0) alle Teile
        machine["bed_exclude_area"] = ["0x0"]
    for fd in filaments:                      # leerer Wert statt Liste → Absturz „Assigning from an empty vector“ (Cubicon)
        if "default_filament_colour" in fd and fd["default_filament_colour"] in ([], "", None):
            fd["default_filament_colour"] = [""]
    reset = re.compile(r"^[ \t]*G92[ \t]+E0(\.0*)?[ \t]*(;.*)?$\n?", re.I | re.M)
    keys = ("before_layer_change_gcode", "layer_change_gcode")
    has = any(reset.search(one(machine.get(k))) for k in keys)
    rel = on(machine.get("use_relative_e_distances", "1"))
    if rel and not has and one(machine.get("gcode_flavor")).startswith("marlin") and not one(machine.get("printer_model")).startswith("Bambu"):
        old = machine.get("layer_change_gcode")   # relative Extrusion: Orca verlangt das Nullsetzen je Schicht
        new = (one(old).rstrip() + "\nG92 E0").lstrip()
        machine["layer_change_gcode"] = [new] if isinstance(old, list) else new
        told.append("layer_change_gcode")
    elif not rel and has:                         # absolute Extrusion: dort darf es gerade nicht stehen (Dremel)
        for k in keys:
            old = machine.get(k)
            if reset.search(one(old)):
                new = reset.sub("", one(old))
                machine[k] = [new] if isinstance(old, list) else new
                told.append(k)
    if on(machine.get("use_firmware_retraction")):   # Rückzug durch die Firmware verträgt sich nicht mit „Wischen“ (E3NG, VIRTU)
        for d in (machine, *filaments):
            for k in ("wipe", "filament_wipe"):
                v = d.get(k)
                if v and any(str(x).lower() in ("1", "true") for x in (v if isinstance(v, list) else [v])):
                    d[k] = ["0"] * len(v) if isinstance(v, list) else "0"
                    told.append(k)
    return told


def project_config(machine: dict, process: dict, filaments: list[dict], req: dict) -> dict:
    """Projekteinstellungen wie in einem Orca-3MF: Drucker + Prozess + Filamente (Filamentwerte als Liste je Slot)."""
    cfg = {}
    skip = {"type", "from", "inherits", "name", "compatible_printers", "compatible_printers_condition",
            "compatible_prints", "compatible_prints_condition", "instantiation"}
    for d in (machine, process):
        cfg.update({k: v for k, v in d.items() if k not in skip})
    keys = set().union(*[fd.keys() for fd in filaments]) - skip if filaments else set()
    for k in keys:
        vals = []
        for fd in filaments:
            v = fd.get(k, "")
            vals += v if isinstance(v, list) else [v]
        cfg[k] = vals
    cfg.update({"from": "project", "name": "project_settings", "version": "2.5.4.0",
                "printer_settings_id": req.get("machine"), "print_settings_id": req.get("process"),
                "filament_settings_id": [s_.get("name") if isinstance(s_, dict) else s_ for s_ in (req.get("filaments") or [{"name": req.get("filament")}])]})
    return cfg


def gcode_settings(path: Path) -> dict:
    """Einstellungsblock am Ende eines Orca-/Bambu-/Prusa-G-Codes lesen („; key = value“), nur die letzten 512 kB."""
    out: dict = {}
    try:
        with open(path, "rb") as fh:
            fh.seek(max(0, path.stat().st_size - 512 * 1024))
            tail = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return out
    for line in tail.splitlines():
        if line.startswith(";") and " = " in line:
            k, _, v = line[1:].partition(" = ")
            k = k.strip()
            if k in ("printer_settings_id", "print_settings_id", "filament_settings_id", "filament_colour", "printer_model"):
                out[k] = v.strip().strip('"')
    return out


def save_settings_snapshot(folder: Path, req: dict, prep: dict, name: str):
    """Genau die Werte dieses Slice + Kennzahlen der Teile merken (für „Einstellungen dieses Slice als Text“).
    Klein und gepackt (~20 KB), bleibt nach dem Aufräumen des Auftrags erhalten."""
    import gzip
    from . import settings_text
    try:
        infos = []
        for prt, o in zip(prep["parts"], req["objects"]):
            try:
                infos.append(settings_text.part_info(prt["mesh"], prt["matrix"], {**o, "extruder": prt.get("extruder")}))
            except Exception:  # noqa: BLE001
                infos.append({"name": prt["mesh"].name, "size": [0, 0, 0], "volume_cm3": 0, "bed_contact_mm2": 0,
                              "overhang_mm2": 0, "overhang_pct": 0})
        snap = {"sel": {"machine": req["machine"], "process": req["process"], "filament": req.get("filament"),
                        "filaments": [{"name": x["name"], "color": x.get("color", "")} for x in prep["slots"]],
                        "bed_type": req.get("bed_type", ""), "quick": req.get("quick") or ""},
                "values": {"machine": prep["machine"], "process": prep["process"], "filaments": prep["fil_dicts"]},
                "parts": infos}
        (folder / "settings.json.gz").write_bytes(gzip.compress(json.dumps(snap, ensure_ascii=False).encode("utf-8")))
    except Exception as ex:  # noqa: BLE001 – nur Zusatzinfo, darf das Slicen nie stören
        import logging
        logging.getLogger("orca").warning("Einstellungen des Slice nicht gespeichert: %s", ex)


PLATE_KEYS = {"Cool Plate": "cool_plate_temp", "Engineering Plate": "eng_plate_temp", "High Temp Plate": "hot_plate_temp",
              "Textured PEI Plate": "textured_plate_temp", "Textured Cool Plate": "textured_cool_plate_temp", "Supertack Plate": "supertack_plate_temp"}
COOL_END = 40   # °C: darunter löst sich das Teil ohnehin, dann Bett aus
COOL_WAIT = 10  # s je Wartebefehl: kurz, damit „Stopp“ am Drucker sofort greift


# Vorsichtiger Materialfluss (mm³/s) für Profile ohne Angabe
FLOW = {"PLA": 12, "PETG": 8, "PET": 8, "ABS": 12, "ASA": 12, "TPU": 3, "PA": 8, "PC": 8}


def flow_reserve(fil: dict, share) -> None:
    """„Max. Speed“ mit Reserve: Orca bremst jede Linie so, dass höchstens dieser Anteil des Materialflusses gebraucht wird,
    den das Filamentprofil nennt. Am Limit gefahren kommt sonst leicht zu wenig Material (Unterextrusion)."""
    try:
        share = float(share or 1)
    except (TypeError, ValueError):
        return
    if not 0.3 <= share < 1:
        return
    old = fil.get("filament_max_volumetric_speed")
    vals = old if isinstance(old, list) and old else [old]
    kind = fil.get("filament_type")
    kind = str(kind[0] if isinstance(kind, list) and kind else kind or "").upper()
    spare = next((v for k, v in FLOW.items() if kind.startswith(k)), 10)
    out = []
    for v in vals:
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = 0.0
        out.append(f"{(v if 0 < v < 1000 else spare / 0.8) * share:.1f}".rstrip("0").rstrip("."))
    fil["filament_max_volumetric_speed"] = out if isinstance(old, list) or old is None else out[0]


def cooldown_gcode(minutes, bed: float, bambu: bool = False) -> str:
    """Bett nach dem Druck in 5-°C-Schritten über „minutes“ absenken und dann ausschalten. Läuft als Teil des
    Druckprogramms im Drucker selbst: Fällt Server oder WLAN aus, geht das Bett trotzdem aus. Düse und Lüfter bleiben aus."""
    try:
        minutes = int(minutes or 0)
    except (TypeError, ValueError):
        return ""
    if not 5 <= minutes <= 120 or not COOL_END + 10 <= bed <= 130:
        return ""
    temps = list(range(int(bed) - 5, COOL_END - 1, -5))
    waits = max(1, round(minutes * 60 / len(temps) / COOL_WAIT))
    wait = f"M400 S{COOL_WAIT}" if bambu else f"G4 P{COOL_WAIT * 1000}"
    out = [f"; Orca Mobile: Bett kühlt langsam ab ({minutes} min)", "M104 S0"]
    for t in temps:
        out += [f"M140 S{t}", *[wait] * waits]
    return "\n".join([*out, "M140 S0", "; Orca Mobile: Abkühlen fertig"])


def clean_used(u) -> dict | None:
    """„Das gilt für diesen Slice“ aus der App: nur kurze Texte übernehmen (reine Anzeige in der Vorschau)."""
    if not isinstance(u, dict):
        return None
    texts = lambda k: [str(x)[:200] for x in u[k][:40]] if isinstance(u.get(k), list) else []  # noqa: E731
    return {"text": str(u.get("text") or "")[:300], "rows": texts("rows"), "checks": texts("checks")}


class Job:
    def __init__(self, jid: str, folder: Path, name: str):
        self.id, self.folder, self.name = jid, folder, name
        self.status = "wartend"
        self.log = ""
        self.error = ""
        self.code = 0  # Fehlercode der Orca-CLI (negativ) – die Oberfläche bietet dazu den passenden Lösungsknopf an
        self.created = time.time()
        self.result: dict = {}
        self.progress = {"percent": 0, "text": "Wartet"}
        self.warnings: list[str] = []
        self.pipe_events = 0  # Anzahl Fortschrittsmeldungen von Orca (--pipe)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "status": self.status, "error": self.error, "code": self.code, "progress": self.progress,
                "created": self.created, "result": self.result, "log": self.log[-6000:], "file": safe_filename(self.name) + ".gcode",
                "reopenable": (self.folder / "restore.json").exists()}

    def save(self):
        try:
            safefile.write_json(self.folder / "job.json", self.to_dict())
        except OSError as ex:   # Platte voll: der Auftrag darf deshalb nicht hängen bleiben
            log.error("Auftrag %s nicht gespeichert: %s", self.id, ex)


class Slicer:
    def __init__(self, store, jobs_dir: Path):
        self.store = store
        self.jobs_dir = Path(jobs_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._lock = asyncio.Lock()
        self._tasks: set = set()   # laufende Aufträge festhalten (sonst räumt Python sie evtl. mittendrin weg)
        for f in sorted(self.jobs_dir.glob("*/job.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                j = Job(d["id"], f.parent, d["name"])
                j.code = d.get("code", 0)
                j.status, j.error, j.created, j.result, j.log = d["status"], d.get("error", ""), d["created"], d.get("result", {}), d.get("log", "")
                if j.status in ("wartend", "slicen"):
                    j.status, j.error = "fehler", "Server wurde neu gestartet"
                self.jobs[j.id] = j
            except Exception:
                pass

    def list(self):
        return [j.to_dict() | {"log": ""} for j in sorted(self.jobs.values(), key=lambda j: -j.created)]

    def next_name(self, name: str) -> str:
        """Gleicher Name mit hochgezählter Nummer am Ende („Teil“ → „Teil 1“, „Teil 1“ → „Teil 2“), der noch frei ist."""
        base = re.sub(r"\s+\d+$", "", name).strip() or name
        used = {j.name for j in self.jobs.values()}
        n = 1
        m = re.search(r"\s(\d+)$", name)
        if m:
            n = int(m.group(1)) + 1
        while f"{base} {n}" in used:
            n += 1
        return f"{base} {n}"[:80]

    def delete(self, jid: str):
        j = self.jobs.pop(jid)
        shutil.rmtree(j.folder, ignore_errors=True)

    def start(self, req: dict, models: dict) -> Job:
        jid = uuid.uuid4().hex[:12]
        folder = self.jobs_dir / jid
        folder.mkdir()
        names = [models[o["id"]].name for o in req["objects"]]
        custom = str(req.get("name") or "").strip()[:80]
        name = custom or (names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}")
        if not custom and int(req.get("plates") or 1) > 1 and req.get("plate") is not None:
            name += f" P{int(req['plate']) + 1}"
        req["_auto_name"] = not custom
        restore = req.pop("restore", None)  # Platte + Auswahl der App, damit der Auftrag später neu bearbeitet werden kann
        if isinstance(restore, dict):
            try:
                (folder / "restore.json").write_text(json.dumps(restore, ensure_ascii=False), encoding="utf-8")
            except (OSError, TypeError, ValueError):
                pass
        job = Job(jid, folder, name)
        self.jobs[jid] = job
        job.save()
        t = asyncio.create_task(self._run(job, req, models))
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return job

    def import_gcode(self, src: Path, name: str) -> Job:
        """Fertigen G-Code (z. B. vom NAS) als Auftrag übernehmen: Vorschau, Senden und Warteschlange wie nach dem Slicen.
        Gestartet wird nichts – das geht nur über die bekannten Knöpfe mit Bestätigung „Platte leer“."""
        jid = uuid.uuid4().hex[:12]
        folder = self.jobs_dir / jid
        folder.mkdir()
        job = Job(jid, folder, (str(name).strip() or "G-Code")[:80])
        try:
            gpath = folder / "result.gcode"
            shutil.copyfile(src, gpath)
            info = gcode.parse(gpath, folder / "preview.bin")
            if not info.get("segments"):
                raise RuntimeError("Keine Druckbewegungen gefunden – ist das wirklich ein G-Code?")
            meta = gcode_settings(gpath)
            info["size"] = gpath.stat().st_size
            info["machine"] = meta.get("printer_settings_id", "")
            info["process"] = meta.get("print_settings_id") or "Fertiger G-Code (nicht hier gesliced)"
            names = [x.strip().strip('"') for x in meta.get("filament_settings_id", "").split(";") if x.strip()]
            colors = [x.strip() for x in meta.get("filament_colour", "").split(";") if x.strip()]
            used = info.get("used_tools") or []
            info["filaments"] = [{"name": names[i] if i < len(names) else f"Filament {i + 1}",
                                  "color": colors[i] if i < len(colors) else ""} for i in range(max(used, default=0) + 1)] if (names or colors) else []
            info["warnings"] = []
            info["imported"] = True
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        job.status, job.result = "fertig", info
        job.progress = {"percent": 100, "text": "Fertig"}
        job.save()
        self.jobs[jid] = job
        return job

    async def _run(self, job: Job, req: dict, models: dict):
        async with self._lock:  # immer nur ein Slice gleichzeitig (CPU/RAM vom NUC)
            job.status = "slicen"
            job.save()
            try:
                if shutil.disk_usage(self.jobs_dir).free < MIN_FREE:
                    raise RuntimeError("Der Speicher auf dem Home-Assistant-Gerät ist fast voll. Bitte erst aufräumen (Aufträge → Speicher), dann neu slicen.")
                try:
                    await self._slice(job, req, models)
                except OrcaKilled as ex:
                    if not ex.gyroid:
                        raise
                    # Bekanntes Problem von Orca 2.5.3: Gyroid erzeugt bei großen Teilen Millionen Mini-Linien
                    # und sprengt den Arbeitsspeicher. Einmal automatisch mit „Kubisch“ neu slicen.
                    job.warnings.append(GYROID_NOTE)
                    job.progress = {"percent": 1, "text": "Neuer Versuch mit Füllung „Kubisch“"}
                    job.code = 0
                    await self._slice(job, _without_gyroid(req), models)
                job.status = "fertig"
            except MemoryError:
                job.status, job.error = "fehler", "Zu wenig Arbeitsspeicher für diese Platte. Bitte weniger oder einfachere Teile auf einmal slicen."
            except Exception as ex:  # noqa: BLE001
                job.status, job.error = "fehler", str(ex) or type(ex).__name__
            from .housekeeping import release_memory, slim_job
            slim_job(job.folder)   # auch nach Fehlern: Zwischendateien sind groß
            job.save()
            release_memory()

    def prepare(self, req: dict, models: dict, f: Path, warnings: list, for_export: bool = False) -> dict:
        """Teile, Profile und 3MF vorbereiten (fürs Slicen oder als Projekt-Export für OrcaSlicer am PC)."""
        from . import mesh_ops
        ov = req.get("overrides", {})
        machine = self.store.flattened("machine", req["machine"], ov.get("machine"))
        process = self.store.flattened("process", req["process"], ov.get("process"))
        first = lambda v: v[0] if isinstance(v, list) and v else v
        try:
            min_h = float(first(machine.get("min_layer_height")) or 0.08)
            max_h = float(first(machine.get("max_layer_height")) or 0.28)
        except (TypeError, ValueError):
            min_h, max_h = 0.08, 0.28
        parts = []
        for o in req["objects"]:
            mat = np.array(o["matrix"], dtype=np.float64).reshape(4, 4).T  # three.js: column-major
            prt = {"mesh": models[o["id"]], "matrix": mat, "extruder": o.get("extruder"), "settings": o.get("settings") or {}}
            # Modifier: Quader/Zylinder/Kugel mit eigenen Einstellungen (Mitte + Größe in Plattenkoordinaten)
            mods = []
            for md in o.get("modifiers") or []:
                mm = mesh_ops.primitive(md.get("shape", "cube"), *[float(x) for x in md.get("size", [10, 10, 10])])
                mm.vertices = mm.vertices + np.array([float(x) for x in md.get("center", [0, 0, 0])])
                mods.append({"mesh": mm, "settings": md.get("settings") or {}, "name": md.get("name")})
            prt["modifiers"] = mods
            prt["ranges"] = [r for r in (o.get("ranges") or []) if float(r.get("max_z", 0)) > float(r.get("min_z", 0))]
            if o.get("variable_layer"):
                try:
                    first_h = float(first(process.get("initial_layer_print_height")) or 0.2)
                except (TypeError, ValueError):
                    first_h = 0.2
                vl = {"min": min_h, "max": max_h, "quality": float(o["variable_layer"].get("quality", 0.5)), "first": first_h}
                if o["variable_layer"].get("auto"):
                    # „Max. Qualität“: nur feiner als die gewählte Schichthöhe, nie gröber
                    try:
                        vl["max"] = min(max_h, float(prt["settings"].get("layer_height") or first(process.get("layer_height")) or max_h))
                    except (TypeError, ValueError):
                        pass
                if vl["max"] - vl["min"] > 0.005 or not o["variable_layer"].get("auto"):
                    prt["variable_layer"] = vl
            if prt.get("variable_layer") or any("layer_height" in (r.get("settings") or {}) for r in prt["ranges"]):
                # Organische Baumstützen (Orcas Standard) lehnt Orca bei wechselnder Schichthöhe ab (Code -51) → Hybrid
                pick = lambda k, d="": str(first(prt["settings"].get(k, process.get(k))) or d)
                if pick("support_type").startswith("tree") and pick("support_style", "default") in ("default", "organic"):
                    prt["settings"] = {**prt["settings"], "support_style": "tree_hybrid"}
            parts.append(prt)
        zones = keepout_zones(req)
        if zones:
            # Sperrzonen als Orca-Kollisionsvolumen: Orca hält Teile/Rand fern und leitet Leerfahrten außen herum
            prev = str(machine.get("bed_exclude_volumes") or "").strip()
            machine["bed_exclude_volumes"] = f"{prev}|{keepout_spec(zones)}" if prev else keepout_spec(zones)
            machine["bed_exclude_volume_mode"] = "shared"
        if not for_export:
            bed_check(parts, machine, zones)
        shift = (0.0, 0.0)  # Projekteinstellungen im 3MF: Orca übernimmt die Platzierung direkt
        # Gemalte Stützen gelten in Orca nur bei eingeschalteten Stützen. Sind sie aus, bekommt das Teil
        # Stützen vom Typ „manuell“ – also nur an den gemalten Stellen (wie Orcas Nachfrage im Programm).
        off = lambda v: str(v[0] if isinstance(v, list) and v else v).lower() in ("0", "false", "")
        for prt in parts:
            m = prt["mesh"]
            st = prt.get("settings") or {}
            if m.supports and any(meshes.paint_extruder(c) == 1 for c in m.supports) and off(st.get("enable_support", process.get("enable_support", "0"))):
                base = str(st.get("support_type") or process.get("support_type") or "")
                prt["settings"] = {**st, "enable_support": "1", "support_type": "tree(manual)" if base.startswith("tree") else "normal(manual)"}
                note = f"„{m.name}“: Stützen nur an den gemalten Stellen (Stützentyp manuell)."
                if note not in warnings:
                    warnings.append(note)
        # Organische Baumstützen sind an der Spitze 0,8 mm dünn. Mit großer Düse (ab etwa 0,8 mm) lehnt Orca das ab (Code -51) → Hybrid
        try:
            big = max(float(x) for x in str(machine.get("nozzle_diameter")).strip("[]").replace("'", "").replace(";", ",").split(",")) >= 0.7
        except ValueError:
            big = False
        if big:
            organic = lambda d: str(first(d.get("support_type")) or "").startswith("tree") and str(first(d.get("support_style")) or "default") in ("default", "organic")
            if organic(process):
                process["support_style"] = "tree_hybrid"
            for prt in parts:
                if organic({**{k: process.get(k) for k in ("support_type", "support_style")}, **(prt.get("settings") or {})}):
                    prt["settings"] = {**(prt.get("settings") or {}), "support_style": "tree_hybrid"}
        # Filament-Slots (Canvas: bis zu 4). Je Slot Profil + Farbe; Änderungen aus der App gelten für alle Slots desselben Profils
        slots = req.get("filaments") or [{"name": req["filament"]}]
        slots = [x if isinstance(x, dict) else {"name": x} for x in slots]
        for prt in parts:
            try:
                e = int(prt.get("extruder") or getattr(prt["mesh"], "extruder", None) or 1)
            except (TypeError, ValueError):
                e = 1
            if not 1 <= e <= len(slots):
                warnings.append(f"„{prt['mesh'].name}“ war Filament {e} zugeordnet, das es nicht gibt – nutzt jetzt Filament 1.")
                e = 1
            prt["extruder"] = e
        fil_files, fil_dicts = [], []
        for k, slot in enumerate(slots):
            fo = dict(ov.get("filament") or {}) if slot["name"] == req.get("filament") else dict(slot["set"]) if isinstance(slot.get("set"), dict) else {}
            if slot.get("color"):
                fo["filament_colour"] = [slot["color"]]
            fd = self.store.flattened("filament", slot["name"], fo)
            if "filament_max_volumetric_speed" not in fo:
                flow_reserve(fd, req.get("flow"))
            fil_dicts.append(fd)
            p = f / f"filament_{k + 1}.json"
            p.write_text(json.dumps(fd, ensure_ascii=False, indent=1), encoding="utf-8")
            fil_files.append(str(p))
        if len(slots) > 1:
            process["flush_volumes_matrix"] = flush_matrix([s_.get("color") or "#808080" for s_ in slots],
                                                           float(req.get("flush_factor") or 1.0))
            process["flush_multiplier"] = "1"
        if req.get("bed_type"):
            process["curr_bed_type"] = req["bed_type"]
        if req.get("cooldown") and not for_export:
            key = PLATE_KEYS.get(str(process.get("curr_bed_type") or ""), "hot_plate_temp")
            used = {p_["extruder"] - 1 for p_ in parts}
            temps = []
            for k_ in used:
                try:
                    temps.append(float(first(fil_dicts[k_].get(key)) or 0))
                except (TypeError, ValueError):
                    pass
            cool = cooldown_gcode(req["cooldown"], max(temps, default=0), "bambu" in str(req.get("machine")).lower())
            if cool:
                end = machine.get("machine_end_gcode") or ""
                one = str(end[0] if isinstance(end, list) and end else end or "")
                machine["machine_end_gcode"] = [f"{one}\n{cool}"] if isinstance(end, list) else f"{one}\n{cool}"
        # Werte außerhalb des erlaubten Bereichs (fehlerhafte Herstellerprofile) korrigieren, sonst bricht die CLI mit -18 ab
        noz = machine.get("nozzle_diameter")
        noz = noz if isinstance(noz, list) else str(noz or "").split(",")
        before = [json.dumps(fd, sort_keys=True) for fd in fil_dicts]
        fixed: list = repair_profiles(machine, process, fil_dicts)
        fill_missing(fil_dicts)
        for d in (machine, process):
            cli_safe(d, warnings, noz, fixed)
        for fd, p, was in zip(fil_dicts, fil_files, before):
            cli_safe(fd, warnings, None, fixed)
            if json.dumps(fd, sort_keys=True) != was:
                Path(p).write_text(json.dumps(fd, ensure_ascii=False, indent=1), encoding="utf-8")
        # Hinweis nur für Einstellungen, die man in Orca auch sieht (nicht für versteckte Entwickler-Optionen)
        fixed = [k for k in fixed if _options().get(k, {}).get("mode") != "develop"]
        if fixed:
            names = ", ".join(dict.fromkeys(_options().get(k, {}).get("label_de") or k for k in fixed))
            note = f"Ungültige oder fehlende Profilwerte für Orca korrigiert: {names}."
            if note not in warnings:
                warnings.append(note)
        for n, d in (("machine", machine), ("process", process)):
            (f / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        # Druckereinstellungen immer ins 3MF: dann platziert Orca die Teile direkt auf der echten Platte.
        # (Ohne sie nimmt Orca eine 200er-Standardplatte an und verliert Teile nah am linken/vorderen Rand.)
        project = project_config(machine, process, fil_dicts, req)
        if not for_export:
            # Die Orca-CLI bricht ab, sobald post_process in den Projekteinstellungen des 3MF nicht leer ist –
            # auch bei [""] (z. B. aus der Orca Cloud): „post_process is not supported under CLI.“ (Code 237).
            # Geprüft wird das fertige Projekt, denn der Wert kann aus jedem Profil stammen (auch aus Filamenten).
            # Skripte könnten hier ohnehin nicht laufen; beim Export für den PC bleiben sie erhalten.
            # (Fix von paeppi88, PR #1)
            pp = project.get("post_process")
            pp = pp if isinstance(pp, list) else [pp] if pp else []
            for d in (machine, *fil_dicts):   # aus dem Filamentprofil brachte der Eintrag Orca zum Absturz (Code 139)
                pp += [x for x in (d.get("post_process") if isinstance(d.get("post_process"), list) else [d.get("post_process")]) if x]
            if any(str(s_).strip() for s_ in pp):
                note = "Post-Processing-Skripte aus dem Profil werden auf dem Server nicht ausgeführt."
                if note not in warnings:
                    warnings.append(note)
            project["post_process"] = []
            process["post_process"] = []
            (f / "process.json").write_text(json.dumps(process, ensure_ascii=False, indent=1), encoding="utf-8")
            for d, p in ((machine, f / "machine.json"), *zip(fil_dicts, map(Path, fil_files))):
                if d.pop("post_process", None) is not None:
                    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        meshes.write_3mf(parts, shift, project, dest=f / "plate.3mf", level=None if for_export else 1)
        return {"machine": machine, "process": process, "fil_files": fil_files, "fil_dicts": fil_dicts, "slots": slots, "zones": zones,
                "parts": parts}

    async def _slice(self, job: Job, req: dict, models: dict):
        f = job.folder
        prep = await asyncio.to_thread(self.prepare, req, models, f, job.warnings)
        machine, process, fil_files, slots = prep["machine"], prep["process"], prep["fil_files"], prep["slots"]
        save_settings_snapshot(f, req, prep, job.name)

        out = f / "out"
        out.mkdir(exist_ok=True)
        # Niedrige CPU-/IO-Priorität: Home Assistant bleibt beim Slicen flüssig
        nice = (["nice", "-n", "10"] if shutil.which("nice") else []) + (["ionice", "-c", "2", "-n", "7"] if shutil.which("ionice") else [])
        cmd = nice + [ORCA_BIN, "--load-settings", f"{f / 'machine.json'};{f / 'process.json'}",
               "--load-filaments", ";".join(fil_files),
               "--orient", "1" if req.get("orient") else "0",
               "--arrange", "1" if req.get("arrange") else "0",
               "--slice", "0", "--outputdir", str(out),
               # Zusätzlich: Orcas Projektprüfung (lehnt u. a. post_process ab) ist für den Server nicht nötig
               "--normative-check=0"]
        # Bambu-Drucker: Orca schreibt zusätzlich die fertige .gcode.3mf (Vorschau, Einstellungen, Farben) – für „Aufs NAS“/Teilen
        if str(req.get("machine") or "").lower().startswith("bambu lab"):
            cmd += ["--export-3mf", "result.gcode.3mf"]  # relativ zu --outputdir
        # Fortschritt: Orca schreibt JSON-Zeilen in eine benannte Pipe (nur Linux). Lesende Seite vorher öffnen.
        fifo, pfd, stop, watcher = f / "progress.fifo", None, asyncio.Event(), None
        try:
            fifo.unlink(missing_ok=True)
            os.mkfifo(fifo)
            pfd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
            cmd += ["--pipe", str(fifo)]
            watcher = asyncio.create_task(watch_pipe(pfd, job, stop))
        except (OSError, AttributeError):
            pass
        cmd.append(str(f / "plate.3mf"))
        job.progress = {"percent": 1, "text": "Orca startet"}
        env = dict(os.environ)
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(f), env=env, start_new_session=True,
                                                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=TIMEOUT)
        except asyncio.TimeoutError:
            raise RuntimeError(f"Orca hat nach {TIMEOUT // 60} Minuten noch kein Ergebnis und wurde beendet. Das Teil ist für dieses Gerät "
                               "wohl zu fein oder zu groß. Tipp: gröbere Schichten, weniger Teile oder das Modell vereinfachen.") from None
        finally:
            if proc is not None and proc.returncode is None:
                # samt Unterprozessen (xvfb, Orca) beenden – sonst rechnet er neben dem nächsten Auftrag weiter und füllt den Speicher
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                await proc.wait()
            stop.set()
            if watcher:
                try:
                    await asyncio.wait_for(watcher, 2)
                except asyncio.TimeoutError:
                    watcher.cancel()
            if pfd is not None:
                os.close(pfd)
            fifo.unlink(missing_ok=True)
        job.log = stdout.decode("utf-8", errors="ignore")
        res = {}
        try:
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        for w in [x.get("text") for x in res.get("warnings", []) if isinstance(x, dict)] + \
                 [p_.get("warning_message") for p_ in res.get("sliced_plates", [])]:
            w = orca_de(str(w or ""))
            if w and w not in job.warnings:
                job.warnings.append(w)
        gfiles = sorted(out.glob("*.gcode"))
        if proc.returncode != 0 or not gfiles:
            rc = proc.returncode or 0
            job.code = rc - 256 if rc > 127 else rc
            msg = cli_error(rc)
            detail = orca_de(str(res.get("error_string") or ""))
            if "prime tower is only supported if all objects have the same" in job.log:
                msg, detail = ("Mehrere Filamente und unterschiedliche Schichthöhen (Höhenbereich oder variable Schichthöhe) gehen nicht zusammen mit "
                               "dem Reinigungsturm. Entweder allen Teilen dieselben Schichthöhen geben oder den Reinigungsturm ausschalten."), ""
            if detail and detail not in msg:
                msg += f"\nOrca: {detail}"
            # Bei ungültigen Werten (-18) nennt Orca die betroffenen Einstellungen nur im Protokoll – hier mit anzeigen
            bad = re.search(r"Param values in 3mf/config error:\s*\n(.*?)(?:\n\S*run found error|\Z)", job.log, re.S)
            if bad:
                opts = _options()
                lines = []
                for ln in bad.group(1).strip().splitlines()[:6]:
                    k, _, why = ln.partition(":")
                    lab = opts.get(k.strip(), {}).get("label_de")
                    lines.append(f"• {lab} ({k.strip()}):{why}" if lab else f"• {ln.strip()}")
                msg += "\nBetroffene Einstellungen:\n" + "\n".join(lines)
            if proc.returncode in (-9, 137, -119):
                raise OrcaKilled(msg, _uses_gyroid(process, req))
            raise RuntimeError(msg)
        gpath = f / "result.gcode"
        shutil.move(str(gfiles[0]), gpath)
        # Orcas fertige .gcode.3mf behalten (nur Bambu; bei nachträglich geändertem G-Code wäre sie veraltet → verwerfen)
        g3 = out / "result.gcode.3mf"
        if g3.is_file() and not req.get("calib"):
            shutil.move(str(g3), f / "result.gcode.3mf")
        zones = prep.get("zones") or []
        if zones:
            job.progress = {"percent": 95, "text": "Sperrzone prüfen"}
            ko = await asyncio.to_thread(keepout_check, gpath, zones)
            err = keepout_error(ko)
            if err:
                raise RuntimeError(err)
            # Orcas eigene Warnung dazu ist nach der eigenen Prüfung überholt (sie wertet auch Fahrten in großer Höhe)
            job.warnings = [w for w in job.warnings if "Kollisionsvolumen" not in w and "collision volume" not in w]
            if ko["leveling"]:
                job.warnings.append(f"Achtung: Der Startcode enthält eine Bett-Vermessung ({', '.join(ko['leveling'])}). Sie tastet "
                                    "evtl. die ganze Platte ab und kann das liegende Teil treffen – im Druckerprofil prüfen.")
            job.warnings.append(KEEPOUT_NOTE)
        if req.get("calib"):
            from . import calib
            await asyncio.to_thread(calib.postprocess, gpath, req["calib"])
        job.progress = {"percent": 96, "text": "Vorschau wird erstellt"}

        def _pp(frac: float):  # G-Code-Auswertung: 96 → 99 %, gleichmäßig nach Dateifortschritt
            job.progress = {"percent": max(job.progress["percent"], 96 + int(frac * 3)),
                            "text": f"Vorschau wird erstellt ({int(frac * 100)} %)"}
        info = await asyncio.to_thread(gcode.parse, gpath, f / "preview.bin", False, _pp)
        try:  # klein gepackt für schnelles Öffnen am Handy; fehlt sie, packt der Server beim ersten Öffnen
            await asyncio.to_thread(gcode.compact, f / "preview.bin", f / "preview.omp.gz")
        except Exception as e:  # noqa: BLE001
            job.log += f"\n[Vorschau packen: {e}]"
        job.progress = {"percent": 99, "text": "Vorschaubild wird eingefügt"}
        try:  # Orca-CLI liefert oft kein Vorschaubild → selbst einfügen (Drucker-Display, z. B. Centauri Carbon)
            await asyncio.to_thread(gcode.embed_thumbnails, gpath, f / "preview.bin", [x.get("color", "") for x in slots] or None)
        except Exception as e:  # nie den Slice-Auftrag daran scheitern lassen
            job.log += f"\n[Vorschaubild im G-Code: {e}]"
        info["size"] = gpath.stat().st_size
        info["gcode3mf"] = (f / "result.gcode.3mf").is_file()
        info["machine"], info["process"], info["filament"] = req["machine"], req["process"], req["filament"]
        def ratio(d, k):   # Flussverhältnis für „Volumenstrom“ in der Vorschau
            v = d.get(k)
            try:
                return float((v[0] if v else 1) if isinstance(v, list) else v or 1)
            except (TypeError, ValueError):
                return 1.0
        info["filaments"] = [{"name": x["name"], "color": x.get("color", ""),
                              "flow": round(ratio(d, "filament_flow_ratio") * ratio(process, "print_flow_ratio"), 4)} for x, d in zip(slots, prep["fil_dicts"])]
        info["plate"] = req.get("plate")
        info["bed_type"] = str(req.get("bed_type") or "")
        info["quick"] = req.get("quick") or ""
        info["used"] = clean_used(req.get("used"))
        pc = await asyncio.to_thread(pause_commands, gpath)
        log.info("G-Code-Prüfung %s: Pause-Befehle im G-Code: %s", job.name, ", ".join(pc) or "keine")
        if pc:
            job.warnings.append(f"Im G-Code stehen Pause-Befehle ({', '.join(pc)}): Der Drucker hält dort an und wartet auf „Weiter“.")
        dbl = info.get("double_extrusion") or []
        if dbl:
            ls = ", ".join(str(d["layer"] + 1) for d in dbl[:6]) + (" …" if len(dbl) > 6 else "")
            job.warnings.append(DOUBLE_NOTE.format(n=len(dbl), layers=ls, mm=max(d["mm"] for d in dbl)))
        info["warnings"] = job.warnings[:20]
        info["pipe_events"] = job.pipe_events
        info["calib"] = req.get("calib")
        info["keepout"] = zones
        # Kosten aus den Filamentprofilen (€/kg)
        try:
            grams = [float(x) for x in str(info["stats"].get("filament used [g]", "0")).split(",")]
            costs = []
            for k, x in enumerate(slots):
                c = self.store.resolve("filament", x["name"]).get("filament_cost", ["0"])
                costs.append(float(c[0] if isinstance(c, list) else c or 0))
            info["grams"] = [round(g, 2) for g in grams]
            info["cost"] = round(sum(g / 1000 * costs[min(k, len(costs) - 1)] for k, g in enumerate(grams)), 2)
        except (ValueError, KeyError):
            pass
        info["bed_type"] = req.get("bed_type", "")
        if req.get("_auto_name") and not req.get("calib"):
            used = [x for k, x in enumerate(slots) if (info.get("grams") or [1])[min(k, len(info.get("grams") or [1]) - 1)] > 0] or slots[:1]   # nur was wirklich gedruckt wird
            job.name = auto_name(job.name, used, info.get("stats") or {}, self.store)
        job.result = info
