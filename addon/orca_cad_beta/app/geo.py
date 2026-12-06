"""Geometrie für Orca CAD: Formen, Körper/Loch-Verrechnung und STL – alles mit manifold3d.

Eine Form ist ein dict: {kind, hole, color, pos:[x,y,z], rot:[rx,ry,rz] (Grad), p:{Maße}}.
Jede Form liegt um ihren Bezugspunkt (meist die Mitte), pos verschiebt sie, rot dreht sie wie three.js (Euler XYZ).
Gruppen: {kind: "group", hole, color (0 = Farben der Teile behalten), pos, rot, children: [...]} – Teile relativ zur Gruppe.
Wie bei Tinkercad: Löcher schneiden alle Körper ihrer Ebene (oben: das ganze Modell, in Gruppen: nur die Gruppe)."""
from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

import manifold3d as m3

SEG = 72
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
FONTS = {"sans": "DejaVuSans.ttf", "sans-bold": "DejaVuSans-Bold.ttf", "serif": "DejaVuSerif.ttf",
         "serif-bold": "DejaVuSerif-Bold.ttf", "mono": "DejaVuSansMono.ttf", "condensed": "DejaVuSansCondensed-Bold.ttf"}
KINDS = ("box", "cylinder", "cone", "sphere", "tube", "torus", "wedge", "pyramid", "polygon", "arc", "text", "sketch", "mesh",
         "image", "gear", "gridfinity", "halfsphere", "star", "heart", "slot", "shell", "countersink", "arrow")
MAX_SHAPES = 400
MAX_DIM = 1000.0


class ShapeError(ValueError):
    """Verständlicher Fehler zu einer Form (→ 400)."""


def _num(p: dict, k: str, d: float, lo: float = 0.2, hi: float = MAX_DIM) -> float:
    try:
        v = float(p.get(k, d))
    except (TypeError, ValueError):
        raise ShapeError(f"Maß „{k}“ ist keine Zahl") from None
    if not math.isfinite(v):
        raise ShapeError(f"Maß „{k}“ ist ungültig")
    return min(hi, max(lo, v))


def _dims(p: dict, dx=20.0, dy=20.0, dz=20.0):
    return _num(p, "sx", dx), _num(p, "sy", dy), _num(p, "sz", dz)


# ---------------------------------------------------------------- Formen
def _rounded_rect(sx: float, sy: float, r: float):
    r = min(r, sx / 2 - 0.05, sy / 2 - 0.05)
    if r <= 0.05:
        return m3.CrossSection.square([sx, sy], True)
    return m3.CrossSection.square([sx - 2 * r, sy - 2 * r], True).offset(r, m3.JoinType.Round, 2.0, 48)


def _extrude_centered(cs, h: float):
    return m3.Manifold.extrude(cs, h).translate([0, 0, -h / 2])


def _text_cs(txt: str, height: float, font: str):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont
    txt = (txt or "").strip()[:80]
    if not txt:
        raise ShapeError("Bitte einen Text eingeben.")
    tt = TTFont(FONT_DIR + FONTS.get(font, FONTS["sans-bold"]))
    gs, cmap = tt.getGlyphSet(), tt.getBestCmap()
    upm = tt["head"].unitsPerEm
    scale = height / (upm * 0.72)  # Großbuchstaben ≈ gewünschte Höhe
    polys, y_off = [], 0.0
    for line in txt.split("\n"):
        x0 = 0.0
        for ch in line:
            gname = cmap.get(ord(ch))
            if not gname:
                x0 += upm * 0.5
                continue
            g = gs[gname]
            pen = DecomposingRecordingPen(gs)
            g.draw(pen)
            cur = []
            for op, args in pen.value:
                if op == "moveTo":
                    cur = [args[0]]
                elif op == "lineTo":
                    cur.append(args[0])
                elif op == "qCurveTo":
                    p0 = cur[-1] if cur else (0, 0)
                    ctrl, end = list(args[:-1]), args[-1]
                    prev = p0
                    for k, c in enumerate(ctrl):
                        nxt = end if k == len(ctrl) - 1 else ((c[0] + ctrl[k + 1][0]) / 2, (c[1] + ctrl[k + 1][1]) / 2)
                        for t in np.linspace(0, 1, 8)[1:]:
                            cur.append(((1 - t) ** 2 * prev[0] + 2 * (1 - t) * t * c[0] + t * t * nxt[0],
                                        (1 - t) ** 2 * prev[1] + 2 * (1 - t) * t * c[1] + t * t * nxt[1]))
                        prev = nxt
                elif op == "curveTo":
                    a = np.array(cur[-1] if cur else (0, 0), dtype=float)
                    c1, c2, b = (np.array(x, dtype=float) for x in args[-3:])
                    for t in np.linspace(0, 1, 10)[1:]:
                        cur.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t * t * c2 + t ** 3 * b))
                elif op in ("closePath", "endPath"):
                    if len(cur) >= 3:
                        polys.append([((px + x0) * scale, py * scale - y_off) for px, py in cur])
                    cur = []
            x0 += g.width
        y_off += height * 1.35
    if not polys:
        raise ShapeError("Für diesen Text gibt es keine Zeichen in der Schrift.")
    return m3.CrossSection(polys, m3.FillRule.NonZero)


def _center_xy(man):
    x0, y0, _z0, x1, y1, _z1 = man.bounding_box()
    return man.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, 0])


def load_stl(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    """STL (binär oder ASCII) → zusammengefasste Punkte und Dreiecke."""
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + n * 50 == len(data) and n > 0:
            rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
            tri = rec["v"].astype(np.float64)
            return _merge(tri)
    txt = data.decode("utf-8", "ignore")
    vals = [list(map(float, ln.split()[1:4])) for ln in txt.splitlines() if ln.strip().startswith("vertex")]
    if len(vals) < 3:
        raise ShapeError("Die Datei enthält keine Dreiecke.")
    return _merge(np.array(vals[: len(vals) // 3 * 3], dtype=np.float64).reshape(-1, 3, 3))


def _merge(tri: np.ndarray):
    v, inv = np.unique(np.round(tri.reshape(-1, 3), 4), axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    return v, f[ok]


def mesh_manifold(v: np.ndarray, f: np.ndarray):
    man = m3.Manifold(m3.Mesh(vert_properties=np.ascontiguousarray(v, dtype=np.float32),
                              tri_verts=np.ascontiguousarray(f, dtype=np.uint32)))
    if man.status() != m3.Error.NoError or man.is_empty():
        raise ShapeError("Das Modell ist nicht geschlossen (Löcher im Netz). Bitte erst in Orca „Netz reparieren“ und neu übernehmen.")
    return man


def shape_manifold(s: dict, mesh_dir: Path | None = None):
    """Eine Form (ohne Lage) als Manifold um ihren Bezugspunkt."""
    kind, p = s.get("kind"), s.get("p") or {}
    if kind not in KINDS:
        raise ShapeError(f"Unbekannte Form: {kind}")
    if kind == "box":
        sx, sy, sz = _dims(p)
        return _extrude_centered(_rounded_rect(sx, sy, _num(p, "r", 0, 0)), sz)
    if kind == "cylinder":
        sx, sy, sz = _dims(p)
        return m3.Manifold.cylinder(sz, 1, 1, SEG, True).scale([sx / 2, sy / 2, 1])
    if kind == "cone":
        sx, sy, sz = _dims(p)
        top = _num(p, "top", 0, 0, 0.98)
        return m3.Manifold.cylinder(sz, 1, top, SEG, True).scale([sx / 2, sy / 2, 1])
    if kind == "sphere":
        sx, sy, sz = _dims(p)
        return m3.Manifold.sphere(1, SEG).scale([sx / 2, sy / 2, sz / 2])
    if kind == "tube":
        sx, sy, sz = _dims(p)
        w = min(_num(p, "wall", 2), min(sx, sy) / 2 - 0.1)
        if w <= 0.1:
            raise ShapeError("Rohr: Wand zu dick für den Durchmesser")
        outer = m3.Manifold.cylinder(sz, 1, 1, SEG, True).scale([sx / 2, sy / 2, 1])
        inner = m3.Manifold.cylinder(sz + 2, 1, 1, SEG, True).scale([sx / 2 - w, sy / 2 - w, 1])
        return outer - inner
    if kind == "torus":
        sx, sy, sz = _dims(p, 30, 30, 6)
        rt = min(sz / 2, sx / 2 - 0.1)
        circle = m3.CrossSection.circle(rt, SEG // 2).translate([sx / 2 - rt, 0])
        return m3.Manifold.revolve(circle, SEG).scale([1, sy / sx, 1])
    if kind in ("wedge", "pyramid"):
        sx, sy, sz = _dims(p)
        x, y, z = sx / 2, sy / 2, sz / 2
        base = [[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z]]
        top = [[-x, -y, z], [-x, y, z]] if kind == "wedge" else [[0, 0, z]]
        return m3.Manifold.hull_points(np.array(base + top, dtype=float))
    if kind == "polygon":
        sx, sy, sz = _dims(p)
        n = int(_num(p, "n", 6, 3, 64))
        cs = m3.CrossSection.circle(1, n).rotate(90 - 180 / n if n % 2 == 0 else 90)
        return _extrude_centered(cs, sz).scale([sx / 2, sy / 2, 1])
    if kind == "arc":
        d = _num(p, "sx", 30, 1)
        w = min(_num(p, "wall", 3), d / 2 - 0.1)
        h = _num(p, "sz", 10)
        ang = _num(p, "angle", 180, 5, 360)
        ring = m3.CrossSection.circle(d / 2, SEG * 2) - m3.CrossSection.circle(d / 2 - w, SEG * 2)
        if ang < 359.9:
            R = d
            pts = [(0.0, 0.0)] + [(R * math.cos(math.radians(a)), R * math.sin(math.radians(a)))
                                  for a in np.linspace(0, ang, max(3, int(ang / 5) + 1))]
            ring = ring ^ m3.CrossSection([pts])
        return _extrude_centered(ring, h)
    if kind == "text":
        cs = _text_cs(str(p.get("text", "")), _num(p, "h", 10, 1, 300), str(p.get("font", "sans-bold")))
        return _center_xy(_extrude_centered(cs, _num(p, "sz", 2)))
    if kind == "sketch":
        pts = p.get("pts") or []
        try:
            poly = [(float(a), float(b)) for a, b in pts][:2000]
        except (TypeError, ValueError):
            raise ShapeError("Umriss: ungültige Punkte") from None
        if len(poly) < 3:
            raise ShapeError("Umriss: mindestens 3 Punkte zeichnen")
        cs = m3.CrossSection([poly], m3.FillRule.NonZero)
        if cs.area() < 0.5:
            raise ShapeError("Umriss: Fläche zu klein")
        return _extrude_centered(cs, _num(p, "sz", 10))
    if kind == "image":  # Bild/Logo als Relief (Breite sx, Dicke sz)
        from . import images
        cs = images.cross_section(str(p.get("ref", "")), int(_num(p, "layer", -1, -1, 15)), bool(p.get("inv")),
                                  _num(p, "sx", 40, 2), image_dir(mesh_dir))
        return _extrude_centered(cs, _num(p, "sz", 1.5))
    if kind == "gear":
        return _extrude_centered(gear_cs(int(_num(p, "n", 20, 6, 120)), _num(p, "m", 1.5, 0.3, 10), _num(p, "bore", 5, 0, 200)),
                                 _num(p, "sz", 6))
    if kind == "gridfinity":
        return gridfinity(int(_num(p, "ux", 2, 1, 8)), int(_num(p, "uy", 1, 1, 8)), int(_num(p, "uh", 3, 1, 20)),
                          _num(p, "wall", 1.2, 0.8, 4), int(_num(p, "div", 1, 1, 12, )))
    if kind == "halfsphere":  # flache Seite unten
        sx, sy, sz = _dims(p, 20, 20, 10)
        half = m3.Manifold.sphere(1, SEG) ^ m3.Manifold.cube([2.2, 2.2, 1.1]).translate([-1.1, -1.1, 0])
        return half.scale([sx / 2, sy / 2, sz]).translate([0, 0, -sz / 2])
    if kind == "star":
        sx, sy, sz = _dims(p, 30, 30, 5)
        n, ri = int(_num(p, "n", 5, 3, 24)), _num(p, "ri", 0.45, 0.1, 0.95)
        pts = [((1 if k % 2 == 0 else ri) * math.cos(math.pi / 2 + k * math.pi / n),
                (1 if k % 2 == 0 else ri) * math.sin(math.pi / 2 + k * math.pi / n)) for k in range(2 * n)]
        return _fit_xy(m3.CrossSection([pts], m3.FillRule.NonZero), sx, sy, sz)
    if kind == "heart":
        sx, sy, sz = _dims(p, 30, 27, 5)
        t = np.linspace(0, 2 * math.pi, 121)[:-1]
        pts = list(zip(16 * np.sin(t) ** 3, 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)))
        return _fit_xy(m3.CrossSection([pts], m3.FillRule.NonZero), sx, sy, sz)
    if kind == "slot":  # Langloch: Rechteck mit halbrunden Enden
        sx, sy, sz = _dims(p, 30, 8, 10)
        return _extrude_centered(_rounded_rect(sx, sy, min(sx, sy) / 2), sz)
    if kind == "shell":  # Schale: oben offene Box mit Wand und Boden
        sx, sy, sz = _dims(p, 40, 30, 20)
        w, r = _num(p, "wall", 2, 0.4, 50), _num(p, "r", 2, 0, 100)
        if w * 2 >= min(sx, sy) - 0.4 or w >= sz - 0.2:
            raise ShapeError("Schale: Wand zu dick für die Größe")
        outer = _extrude_centered(_rounded_rect(sx, sy, r), sz)
        inner = m3.Manifold.extrude(_rounded_rect(sx - 2 * w, sy - 2 * w, max(0, r - w)), sz).translate([0, 0, -sz / 2 + w])
        return outer - inner
    if kind == "countersink":  # Senkbohrung (als Loch gedacht): Schaft + 90°-Senkung oben
        d, dk, sz = _num(p, "d", 3.5, 0.5, 100), _num(p, "dk", 7, 0.6, 200), _num(p, "sz", 20)
        dk = max(dk, d + 0.2)
        h = min((dk - d) / 2, sz - 0.2)
        shaft = m3.Manifold.cylinder(sz, d / 2, d / 2, SEG, True)
        cone = m3.Manifold.cylinder(h, d / 2, d / 2 + h, SEG).translate([0, 0, sz / 2 - h])
        return shaft + cone
    if kind == "arrow":  # Pfeil nach +X
        sx, sy, sz = _dims(p, 40, 20, 3)
        hl = min(sx * 0.45, sy)
        sw = sy * _num(p, "shaft", 0.4, 0.1, 0.9)
        pts = [(-sx / 2, -sw / 2), (sx / 2 - hl, -sw / 2), (sx / 2 - hl, -sy / 2), (sx / 2, 0),
               (sx / 2 - hl, sy / 2), (sx / 2 - hl, sw / 2), (-sx / 2, sw / 2)]
        return _extrude_centered(m3.CrossSection([pts]), sz)
    # mesh: hochgeladenes/übernommenes Modell, auf sx/sy/sz skaliert
    ref = str(p.get("ref", ""))
    if not ref.isalnum() or mesh_dir is None or not (mesh_dir / f"{ref}.stl").exists():
        raise ShapeError("Das übernommene Modell fehlt auf dem Server")
    v, f = load_stl((mesh_dir / f"{ref}.stl").read_bytes())
    man = mesh_manifold(v, f)
    x0, y0, z0, x1, y1, z1 = man.bounding_box()
    man = man.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, -(z0 + z1) / 2])
    sx, sy, sz = _dims(p, x1 - x0, y1 - y0, z1 - z0)
    return man.scale([sx / max(x1 - x0, 1e-6), sy / max(y1 - y0, 1e-6), sz / max(z1 - z0, 1e-6)])


def _fit_xy(cs, sx: float, sy: float, sz: float):
    """Umriss auf Breite sx × Tiefe sy bringen, mittig, Höhe sz."""
    x0, y0, x1, y1 = cs.bounds()
    cs = cs.translate([-(x0 + x1) / 2, -(y0 + y1) / 2]).scale([sx / max(x1 - x0, 1e-6), sy / max(y1 - y0, 1e-6)])
    return _extrude_centered(cs, sz)


def image_dir(mesh_dir: Path | None) -> Path | None:
    return mesh_dir.parent / "images" if mesh_dir is not None else None


def gear_cs(n: int, m: float, bore: float):
    """Stirnrad mit Evolventen-Zähnen (Eingriffswinkel 20°), Mitte im Ursprung."""
    r, ra, rf = m * n / 2, m * n / 2 + m, max(m * n / 2 - 1.25 * m, 0.5)
    rb = r * math.cos(math.radians(20))
    inv = lambda rr: math.tan(math.acos(min(1.0, rb / rr))) - math.acos(min(1.0, rb / rr))  # noqa: E731
    half = math.pi / (2 * n) + inv(r)  # halbe Zahndicke als Winkel am Grundkreis-Bezug
    radii = np.linspace(max(rb, rf), ra, 8)
    pts = []
    for i in range(n):
        th = 2 * math.pi * i / n
        if rf < rb:
            pts.append((rf * math.cos(th - half), rf * math.sin(th - half)))
        for rr in radii:
            a = th - (half - inv(rr))
            pts.append((rr * math.cos(a), rr * math.sin(a)))
        for rr in radii[::-1]:
            a = th + (half - inv(rr))
            pts.append((rr * math.cos(a), rr * math.sin(a)))
        if rf < rb:
            pts.append((rf * math.cos(th + half), rf * math.sin(th + half)))
    cs = m3.CrossSection([pts], m3.FillRule.NonZero)
    if bore > 0:
        if bore >= 2 * rf - 1:
            raise ShapeError("Zahnrad: Bohrung zu groß")
        cs = cs - m3.CrossSection.circle(bore / 2, 64)
    return cs


def gridfinity(ux: int, uy: int, uh: int, wall: float, div: int):
    """Box im Gridfinity-Raster (42 mm, Höheneinheit 7 mm), vereinfacht: ohne Stapelrand und Magnetlöcher.
    Fuß je Rasterfeld mit dem üblichen Profil 0,8 / 1,8 / 2,15 mm, Boden bei z=0."""
    def slab(w, r, z, h=0.01):
        return m3.Manifold.extrude(_rounded_rect(w, w, r), h).translate([0, 0, z])
    foot = m3.Manifold.batch_hull([slab(35.6, 0.8, 0), slab(37.2, 1.6, 0.8)]) + \
        m3.Manifold.extrude(_rounded_rect(37.2, 37.2, 1.6), 1.8).translate([0, 0, 0.8]) + \
        m3.Manifold.batch_hull([slab(37.2, 1.6, 2.6), slab(41.5, 3.75, 4.74)])
    feet = [foot.translate([(i - (ux - 1) / 2) * 42, (j - (uy - 1) / 2) * 42, 0]) for i in range(ux) for j in range(uy)]
    W, D, H = 42 * ux - 0.5, 42 * uy - 0.5, 7 * uh
    body = m3.Manifold.extrude(_rounded_rect(W, D, 3.75), H - 4.75).translate([0, 0, 4.75])
    out = m3.Manifold.batch_boolean(feet + [body], m3.OpType.Add)
    floor = 4.75 + 1.2
    if H - floor > 1:
        iw, idp = W - 2 * wall, D - 2 * wall
        cell = (iw - (div - 1) * wall) / div
        if cell < 3:
            raise ShapeError("Gridfinity: zu viele Fächer für diese Breite")
        pockets = [m3.Manifold.extrude(_rounded_rect(cell, idp, max(0.6, 3.75 - wall)), H).translate(
            [-iw / 2 + cell / 2 + k * (cell + wall), 0, floor]) for k in range(div)]
        out = out - m3.Manifold.batch_boolean(pockets, m3.OpType.Add)
    return out.translate([0, 0, -H / 2])  # Mitte wie alle Formen


def matrix(s: dict) -> np.ndarray:
    """3×4-Lage wie three.js: R = Rx·Ry·Rz (Euler XYZ), dann verschieben."""
    pos = [float(x) for x in (s.get("pos") or [0, 0, 0])[:3]]
    rx, ry, rz = (math.radians(float(x)) for x in (s.get("rot") or [0, 0, 0])[:3])
    cx, sx_, cy, sy_, cz, sz_ = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx_], [0, sx_, cx]])
    Ry = np.array([[cy, 0, sy_], [0, 1, 0], [-sy_, 0, cy]])
    Rz = np.array([[cz, -sz_, 0], [sz_, cz, 0], [0, 0, 1]])
    return np.c_[Rx @ Ry @ Rz, pos]


def _union(parts: list):
    parts = [x for x in parts if x is not None and not x.is_empty()]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else m3.Manifold.batch_boolean(parts, m3.OpType.Add)


def _count(shapes, depth=0) -> int:
    if depth > 12:
        raise ShapeError("Gruppen zu tief verschachtelt")
    n = 0
    for s in shapes:
        n += 1 + (_count(s.get("children") or [], depth + 1) if s.get("kind") == "group" else 0)
    return n


def build(shapes: list, mesh_dir: Path | None = None, _top=True) -> dict[int, object]:
    """Formen verrechnen → {Farbe: Manifold}. Löcher schneiden alles auf ihrer Ebene."""
    if _top and _count(shapes) > MAX_SHAPES:
        raise ShapeError(f"Zu viele Formen (höchstens {MAX_SHAPES})")
    solids: dict[int, list] = {}
    holes = []
    for s in shapes:
        if not isinstance(s, dict):
            raise ShapeError("Ungültige Form")
        color = max(1, min(16, int(s.get("color") or 1)))
        if s.get("kind") == "group":  # Teile in Gruppen-Koordinaten, die Gruppe hat eine eigene Lage
            M = matrix(s)
            sub = {c: m.transform(M) for c, m in build(s.get("children") or [], mesh_dir, False).items()}
            if s.get("hole"):
                holes.append(_union(list(sub.values())))
            elif s.get("color"):
                solids.setdefault(color, []).append(_union(list(sub.values())))
            else:
                for c, m in sub.items():
                    solids.setdefault(c, []).append(m)
            continue
        m = shape_manifold(s, mesh_dir).transform(matrix(s))
        (holes if s.get("hole") else solids.setdefault(color, [])).append(m)
    H = _union(holes)
    out, taken = {}, None
    for c in sorted(solids):  # überlappen sich Farben, gewinnt die kleinere Nummer
        m = _union(solids[c])
        if m is None:
            continue
        if H is not None:
            m = m - H
        if taken is not None:
            m = m - taken
        if not m.is_empty():
            out[c] = m
            taken = m if taken is None else taken + m
    return out


# ---------------------------------------------------------------- Ausgabe
def to_arrays(parts: dict[int, object]):
    """{Farbe: Manifold} → Punkte, Dreiecke, Farbe je Dreieck."""
    vs, fs, cs, off = [], [], [], 0
    for c, man in parts.items():
        mesh = man.to_mesh()
        v = np.asarray(mesh.vert_properties)[:, :3].astype(np.float64)
        f = np.asarray(mesh.tri_verts).astype(np.int64) + off
        vs.append(v)
        fs.append(f)
        cs.append(np.full(len(f), c, dtype=np.uint8))
        off += len(v)
    if not vs:
        raise ShapeError("Es bleibt nichts übrig – nur Löcher oder alles weggeschnitten.")
    return np.vstack(vs), np.vstack(fs), np.concatenate(cs)


def stl_bytes(v: np.ndarray, f: np.ndarray, colors: np.ndarray | None = None, name: str = "Orca CAD") -> bytes:
    """Binäres STL. Die Farbe je Dreieck steht im (sonst unbenutzten) Attribut-Feld."""
    tri = v[f].astype(np.float32)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = (n / np.where(ln == 0, 1, ln)).astype(np.float32)
    rec = np.zeros(len(f), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tri
    if colors is not None:
        rec["a"] = colors
    head = name.encode("ascii", "replace")[:80].ljust(80, b" ")
    return head + struct.pack("<I", len(f)) + rec.tobytes()


def manifold_stl(man) -> bytes:
    mesh = man.to_mesh()
    return stl_bytes(np.asarray(mesh.vert_properties)[:, :3].astype(np.float64), np.asarray(mesh.tri_verts).astype(np.int64))
