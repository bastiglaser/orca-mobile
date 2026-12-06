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
         "image", "gear", "gridfinity", "halfsphere", "star", "heart", "slot", "shell", "countersink", "arrow", "gfbase", "screw", "revolve")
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
        r = _num(p, "r", 0, 0)
        return _edged(lambda a: _rounded_rect(sx - 2 * a, sy - 2 * a, max(0.0, r - a)), sx, sy, sz, p)
    if kind == "cylinder":
        sx, sy, sz = _dims(p)
        return _edged(lambda a: m3.CrossSection.circle(1, SEG).scale([max(0.05, sx / 2 - a), max(0.05, sy / 2 - a)]), sx, sy, sz, p)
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
        flag = lambda k: bool(_num(p, k, 0, 0, 1) >= 0.5)  # noqa: E731
        return gridfinity(int(_num(p, "ux", 2, 1, 8)), int(_num(p, "uy", 1, 1, 8)), int(_num(p, "uh", 3, 1, 20)),
                          _num(p, "wall", 1.2, 0.8, 4), int(_num(p, "div", 1, 1, 12)), int(_num(p, "divy", 1, 1, 12)),
                          flag("lip"), flag("magnets"), flag("screws"), flag("label"), flag("scoop"), flag("solid"))
    if kind == "gfbase":
        return gridfinity_base(int(_num(p, "ux", 3, 1, 12)), int(_num(p, "uy", 3, 1, 12)), bool(_num(p, "magnets", 0, 0, 1) >= 0.5))
    if kind == "screw":  # Normloch für Schrauben (als Loch gedacht), Kopfseite oben
        return screw_hole(p)
    if kind == "revolve":  # Drehkörper: Profil (x = Abstand zur Achse, y = Höhe) um die Z-Achse gedreht
        try:
            poly = [(max(0.0, float(a)), float(b)) for a, b in (p.get("pts") or [])][:500]
        except (TypeError, ValueError):
            raise ShapeError("Drehkörper: ungültige Punkte") from None
        if len(poly) < 3:
            raise ShapeError("Drehkörper: mindestens 3 Punkte")
        cs = m3.CrossSection([poly], m3.FillRule.NonZero)
        if cs.area() < 0.5:
            raise ShapeError("Drehkörper: Fläche zu klein")
        man = m3.Manifold.revolve(cs, SEG, _num(p, "angle", 360, 5, 360))
        if man.is_empty():
            raise ShapeError("Drehkörper: Profil ergibt keinen Körper")
        x0, y0, z0, x1, y1, z1 = man.bounding_box()
        return man.translate([0, 0, -(z0 + z1) / 2])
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


def _edged(section, sx: float, sy: float, sz: float, p: dict):
    """Prisma aus einem (konvexen) Querschnitt mit optionaler Rundung oder Fase an der oberen/unteren Kante.
    section(a) liefert den Querschnitt um a mm nach innen versetzt."""
    top, bot = _num(p, "et", 0, 0), _num(p, "eb", 0, 0)
    lim = min(sx, sy) / 2 - 0.3
    top, bot = min(top, lim, sz / 2 - 0.05), min(bot, lim, sz / 2 - 0.05)
    if top <= 0.05 and bot <= 0.05:
        return _extrude_centered(section(0), sz)
    fillet = int(_num(p, "ek", 0, 0, 1)) == 0  # 0 = Rundung, 1 = Fase
    steps = 8 if fillet else 1
    def layer(a, z):
        return m3.Manifold.extrude(section(a), 0.01).translate([0, 0, z])
    lay = []
    for e, sign in ((bot, -1), (top, 1)):
        zc = sign * sz / 2
        if e <= 0.05:
            lay.append(layer(0, zc - (0.01 if sign > 0 else 0)))
            continue
        for k in range(steps + 1):
            t = k / steps * math.pi / 2
            a, dz = (e * (1 - math.cos(t)), e * (1 - math.sin(t))) if fillet else ((e, 0) if k == 0 else (0, e))
            z = zc - sign * dz
            lay.append(layer(a, z - (0.01 if sign > 0 else 0)))
    return m3.Manifold.batch_hull(lay)


# Normmaße (mm): Durchgangsloch mittel, Senkkopf DIN 7991, Zylinderkopf DIN 912 (Kopf-Ø/Höhe), Mutter ISO 4032 (SW/Höhe),
# Einschmelzmutter (Loch-Ø/Tiefe, übliche Werte)
SCREWS = {2: (2.4, 4.0, 3.8, 2.0, 4.0, 1.6, 3.2, 4.0), 2.5: (2.9, 5.0, 4.5, 2.5, 5.0, 2.0, 3.6, 5.7),
          3: (3.4, 6.0, 5.5, 3.0, 5.5, 2.4, 4.0, 5.7), 4: (4.5, 8.0, 7.0, 4.0, 7.0, 3.2, 5.6, 8.1),
          5: (5.5, 10.0, 8.5, 5.0, 8.0, 4.7, 6.4, 9.5), 6: (6.6, 12.0, 10.0, 6.0, 10.0, 5.2, 8.0, 12.7),
          8: (9.0, 16.0, 13.0, 8.0, 13.0, 6.8, 9.7, 12.7)}
SCREW_TYPES = ("Durchgang", "Senkkopf", "Zylinderkopf", "Mutterfalle", "Einschmelzmutter")


def screw_hole(p: dict):
    """Loch für M2–M8. Art: 0 Durchgang, 1 Senkkopf, 2 Zylinderkopf (versenkt), 3 Mutterfalle (Sechskant oben),
    4 Einschmelzmutter. c = Druckspiel (wird auf alle Durchmesser addiert). Kopfseite zeigt nach +Z."""
    m = float(p.get("m", 3) or 3)
    m = min(SCREWS, key=lambda k: abs(k - m))
    d, dk_s, dk_z, k_z, sw, mh, ins_d, ins_t = SCREWS[m]
    typ = int(_num(p, "type", 0, 0, 4))
    c = _num(p, "c", 0.2, 0, 2)
    L = _num(p, "sz", 20, 1)
    top = L / 2
    def cyl(h, dd, z0):
        return m3.Manifold.cylinder(h, (dd + c) / 2, (dd + c) / 2, 48).translate([0, 0, z0])
    if typ == 4:  # Einschmelzmutter: Loch in Normtiefe (+0,5 mm) von der Oberseite, die Länge spielt keine Rolle
        h = ins_t + 0.5
        return cyl(h, ins_d, top - h)
    parts = [cyl(L, d, -top)]
    if typ == 1:
        h = min((dk_s - d) / 2, L - 0.2)
        r0, r1 = (d + c) / 2, (d + c) / 2 + h
        parts.append(m3.Manifold.cylinder(h + 0.01, r0, r1, 48).translate([0, 0, top - h]))
    elif typ == 2:
        h = min(k_z + 0.3, L - 0.2)
        parts.append(cyl(h, dk_z + 0.6, top - h))
    elif typ == 3:
        h = min(mh + 0.2, L - 0.2)
        r = (sw + c) / 2 / math.cos(math.pi / 6)  # Eckmaß aus Schlüsselweite
        parts.append(m3.Manifold.extrude(m3.CrossSection.circle(r, 6).rotate(30), h).translate([0, 0, top - h]))
    return m3.Manifold.batch_boolean(parts, m3.OpType.Add)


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


GF_LIP = 4.4  # Stapelrand: 0,7 + 1,8 + 1,9 mm (wie der Fuß, damit eine Box auf der anderen sitzt)
GF_HOLES = (-13.0, 13.0)  # Magnet-/Schraublöcher je Rasterfeld: 26 mm Abstand, 8 mm vom Rand


def _slab(w: float, d: float, r: float, z: float, h: float = 0.01):
    return m3.Manifold.extrude(_rounded_rect(w, d, max(0.1, r)), h).translate([0, 0, z])


def _gf_cells(ux: int, uy: int):
    return [((i - (ux - 1) / 2) * 42, (j - (uy - 1) / 2) * 42) for i in range(ux) for j in range(uy)]


def gridfinity(ux: int, uy: int, uh: int, wall: float = 1.2, div: int = 1, divy: int = 1, lip: bool = False,
               magnets: bool = False, screws: bool = False, label: bool = False, scoop: bool = False, solid: bool = False):
    """Box im Gridfinity-Raster (42 mm, Höheneinheit 7 mm, Boden bei z=0, Mitte wie alle Formen).
    Fuß je Rasterfeld mit dem üblichen Profil 0,8 / 1,8 / 2,15 mm. Optional: Stapelrand, Magnet- (6,5 × 2,4 mm) und
    Schraublöcher (M3), Beschriftungslasche hinten, Griffmulde vorne, Fächer in X und Y, oder voll (für Werkzeughalter)."""
    foot = m3.Manifold.batch_hull([_slab(35.6, 35.6, 0.8, 0), _slab(37.2, 37.2, 1.6, 0.8)]) + \
        m3.Manifold.extrude(_rounded_rect(37.2, 37.2, 1.6), 1.8).translate([0, 0, 0.8]) + \
        m3.Manifold.batch_hull([_slab(37.2, 37.2, 1.6, 2.6), _slab(41.5, 41.5, 3.75, 4.74)])
    cells = _gf_cells(ux, uy)
    feet = [foot.translate([x, y, 0]) for x, y in cells]
    W, D, H = 42 * ux - 0.5, 42 * uy - 0.5, 7 * uh
    top = H + (GF_LIP if lip else 0)
    body = m3.Manifold.extrude(_rounded_rect(W, D, 3.75), top - 4.75).translate([0, 0, 4.75])
    out = m3.Manifold.batch_boolean(feet + [body], m3.OpType.Add)
    # Löcher von unten in jeden Fuß
    holes = []
    for x, y in cells:
        for dx in GF_HOLES:
            for dy in GF_HOLES:
                if magnets:
                    holes.append(m3.Manifold.cylinder(2.4, 3.25, 3.25, 48).translate([x + dx, y + dy, -0.01]))
                if screws:
                    holes.append(m3.Manifold.cylinder(5.4, 1.5, 1.5, 32).translate([x + dx, y + dy, -0.01]))
    if holes:
        out = out - m3.Manifold.batch_boolean(holes, m3.OpType.Add)
    floor = 4.75 + 1.2
    iw, idp = W - 2 * wall, D - 2 * wall
    # Oberkante der Fächer: mit Stapelrand liegt darunter eine 45°-Stütze für den Rand
    under = 2.85 - wall
    hc = H - max(0.0, under) if lip else H
    cut = []
    if not solid and hc - floor > 1:
        cw, cd = (iw - (div - 1) * wall) / div, (idp - (divy - 1) * wall) / divy
        if cw < 3 or cd < 3:
            raise ShapeError("Gridfinity: zu viele Fächer für diese Größe")
        r = max(0.6, 3.75 - wall)
        for k in range(div):
            for m in range(divy):
                cut.append(m3.Manifold.extrude(_rounded_rect(cw, cd, r), hc - floor + 0.01).translate(
                    [-iw / 2 + cw / 2 + k * (cw + wall), -idp / 2 + cd / 2 + m * (cd + wall), floor]))
    if lip:  # Hohlraum des Stapelrands (von innen): Stütze, 0,7-Schräge, 1,8 senkrecht, 1,9-Schräge bis fast zur Außenkante
        def ins(a, z):
            return _slab(W - 2 * a, D - 2 * a, 3.75 - a, z)
        prof = [(wall, hc), (2.85, H), (2.15, H + 0.7), (2.15, H + 2.5), (0.25, top + 0.02)]
        if solid:
            prof = prof[1:]
        cut += [m3.Manifold.batch_hull([ins(*a), ins(*b)]) for a, b in zip(prof, prof[1:])]
    if cut:
        out = out - m3.Manifold.batch_boolean(cut, m3.OpType.Add)
    if not solid and hc - floor > 6:
        adds = []
        if label:  # Lasche hinten zum Beschriften, 45° Unterseite (druckt ohne Stütze)
            t = min(12.0, idp / 3)
            yb = idp / 2 + 0.01
            pts = [[x, y, z] for x in (-iw / 2, iw / 2) for y, z in ((yb, hc), (yb - t, hc), (yb, hc - t))]
            adds.append(m3.Manifold.hull_points(np.array(pts, dtype=float)))
        if scoop:  # Griffmulde vorne: Rundung vom Boden zur Vorderwand
            rs = min(15.0, (hc - floor) * 0.6, idp / 3)
            y0 = -idp / 2 - 0.01
            blk = m3.Manifold.cube([iw, rs, rs]).translate([-iw / 2, y0, floor - 0.01])
            cyl = m3.Manifold.cylinder(iw + 2, rs, rs, 64, True).rotate([0, 90, 0]).translate([0, y0 + rs, floor + rs])
            adds.append(blk - cyl)
        if adds:
            out = m3.Manifold.batch_boolean([out] + adds, m3.OpType.Add)
    return out.translate([0, 0, -top / 2])


def gridfinity_base(ux: int, uy: int, magnets: bool = False):
    """Gridfinity-Grundplatte: Raster mit dem Gegenprofil zum Fuß (2,15 / 1,8 / 0,7 mm). Dünn = nur Rahmen (offen unten),
    mit Magneten = 6,4 mm Boden mit Magnetlöchern 6,5 × 2,4 mm. Boden bei z=0, Mitte wie alle Formen."""
    fb = 6.4 if magnets else 0.0
    T = fb + 4.65
    W, D = 42 * ux, 42 * uy
    out = m3.Manifold.extrude(_rounded_rect(W, D, 4), T)
    def cs(w, z):
        return _slab(w, w, max(0.8, 4 - (41.6 - w) / 2), z)
    cav = []
    for x, y in _gf_cells(ux, uy):
        bot = fb if magnets else -0.5
        prof = [(35.9, bot), (35.9, fb + 0.7) if magnets else (35.9, 0.7), (37.3, fb + 0.7), (37.3, fb + 2.5), (41.6, T + 0.02)]
        cav += [m3.Manifold.batch_hull([cs(*a).translate([x, y, 0]), cs(*b).translate([x, y, 0])]) for a, b in zip(prof, prof[1:])]
        if magnets:
            for dx in GF_HOLES:
                for dy in GF_HOLES:
                    cav.append(m3.Manifold.cylinder(2.41, 3.25, 3.25, 48).translate([x + dx, y + dy, fb - 2.4]))
    out = out - m3.Manifold.batch_boolean(cav, m3.OpType.Add)
    return out.translate([0, 0, -T / 2])


def matrix(s: dict) -> np.ndarray:
    """3×4-Lage wie three.js: R = Rx·Ry·Rz (Euler XYZ), dann verschieben."""
    pos = [float(x) for x in (s.get("pos") or [0, 0, 0])[:3]]
    rx, ry, rz = (math.radians(float(x)) for x in (s.get("rot") or [0, 0, 0])[:3])
    cx, sx_, cy, sy_, cz, sz_ = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx_], [0, sx_, cx]])
    Ry = np.array([[cy, 0, sy_], [0, 1, 0], [-sy_, 0, cy]])
    Rz = np.array([[cz, -sz_, 0], [sz_, cz, 0], [0, 0, 1]])
    mir = [(-1.0 if float(x) < 0 else 1.0) for x in (s.get("mir") or [1, 1, 1])[:3]]  # gespiegelt (je Achse ±1)
    return np.c_[Rx @ Ry @ Rz @ np.diag(mir), pos]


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
