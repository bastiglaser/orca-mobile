"""Objekt-Werkzeuge wie in OrcaSlicer: Teilen, Boolesche Operationen, Grundformen, Text, Reparieren, Vereinfachen.
Rechnet mit manifold3d (robuste, geschlossene Netze)."""
from __future__ import annotations

import numpy as np

from .meshes import Mesh

try:
    import manifold3d as m3
except ImportError:  # pragma: no cover
    m3 = None

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
FONTS = {"sans": "DejaVuSans.ttf", "sans-bold": "DejaVuSans-Bold.ttf", "serif": "DejaVuSerif.ttf",
         "serif-bold": "DejaVuSerif-Bold.ttf", "mono": "DejaVuSansMono.ttf", "condensed": "DejaVuSansCondensed-Bold.ttf"}


# ---------------------------------------------------------------- Hilfen
def _clean(v: np.ndarray, f: np.ndarray):
    """Punkte zusammenfassen, entartete und doppelte Dreiecke entfernen."""
    uniq, inv = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    f = inv.reshape(-1)[f]
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    f = f[ok]
    _, idx = np.unique(np.sort(f, axis=1), axis=0, return_index=True)
    return uniq, f[np.sort(idx)]


def to_manifold(mesh: Mesh, matrix: np.ndarray | None = None):
    v = mesh.vertices if matrix is None else (np.c_[mesh.vertices, np.ones(len(mesh.vertices))] @ matrix.T)[:, :3]
    f = mesh.faces if matrix is None or np.linalg.det(matrix[:3, :3]) > 0 else mesh.faces[:, [0, 2, 1]]
    v, f = _clean(v, f)
    mm = m3.Mesh(vert_properties=v.astype(np.float32), tri_verts=f.astype(np.uint32))
    try:
        mm.merge()
    except Exception:  # noqa: BLE001
        pass
    man = m3.Manifold(mm)
    if man.status() != m3.Error.NoError or man.is_empty():
        raise ValueError("Das Modell ist kein geschlossenes Netz – bitte zuerst „Netz reparieren“.")
    return man


def from_manifold(man, name: str, extruder: int = 1) -> Mesh:
    me = man.to_mesh()
    v = np.asarray(me.vert_properties)[:, :3].astype(np.float64)
    f = np.asarray(me.tri_verts).astype(np.int64)
    if not len(f):
        raise ValueError("Das Ergebnis ist leer.")
    return Mesh(name, v, f, None, extruder)


def mesh_info(mesh: Mesh) -> dict:
    """Dreiecke, offene Kanten, Volumen – wie Orcas Objektinfo."""
    f = mesh.faces
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    open_edges = int((counts == 1).sum())
    bad_edges = int((counts > 2).sum())
    v = mesh.vertices[f]
    vol = float(np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6)
    return {"triangles": int(len(f)), "open_edges": open_edges, "non_manifold_edges": bad_edges,
            "closed": open_edges == 0 and bad_edges == 0, "volume_cm3": round(abs(vol) / 1000, 2)}


def _components(f: np.ndarray, nv: int) -> list[np.ndarray]:
    """Zusammenhängende Teile über gemeinsame Punkte (Union-Find)."""
    parent = np.arange(nv)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in f:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    roots = np.array([find(i) for i in range(nv)])
    lab = roots[f[:, 0]]
    return [np.where(lab == r)[0] for r in np.unique(lab)]


# ---------------------------------------------------------------- Operationen
def split(mesh: Mesh) -> list[Mesh]:
    """In einzelne Objekte teilen (getrennte Netzteile). Bemalung bleibt je Teil erhalten."""
    v, f = _clean(mesh.vertices, mesh.faces) if mesh.paint is None and mesh.supports is None and mesh.seam is None \
        else (mesh.vertices, mesh.faces)
    comps = _components(f, len(v))
    if len(comps) < 2:
        raise ValueError("Das Modell besteht nur aus einem Teil.")
    comps.sort(key=len, reverse=True)
    out = []
    for k, idx in enumerate(comps):
        sub = f[idx]
        used, newidx = np.unique(sub, return_inverse=True)
        m = Mesh(f"{mesh.name} ({k + 1})", v[used], newidx.reshape(-1, 3), None, mesh.extruder)
        for layer in ("paint", "supports", "seam"):
            lst = getattr(mesh, layer)
            if lst and len(lst) == len(f):
                part = [lst[i] for i in idx]
                setattr(m, layer, part if any(part) else None)
        out.append(m)
    return out


def boolean(a: Mesh, ma: np.ndarray, b: Mesh, mb: np.ndarray, op: str) -> Mesh:
    """Vereinigen / Abziehen / Schnittmenge zweier Objekte (in Plattenkoordinaten)."""
    A, B = to_manifold(a, ma), to_manifold(b, mb)
    if op == "union":
        r = A + B
    elif op == "difference":
        r = A - B
    elif op == "intersection":
        r = A ^ B
    else:
        raise ValueError("Unbekannte Operation")
    if r.is_empty():
        raise ValueError("Das Ergebnis ist leer – überlappen sich die Teile?")
    return from_manifold(r, a.name, a.extruder)


def primitive(kind: str, x: float = 20, y: float = 20, z: float = 20, segments: int = 96) -> Mesh:
    """Grundformen wie in Orca (Würfel, Zylinder, Kugel, Kegel, Rohr, Torus, Scheibe)."""
    x, y, z = max(0.2, float(x)), max(0.2, float(y)), max(0.2, float(z))
    if kind == "cube":
        man = m3.Manifold.cube([x, y, z], True)
    elif kind == "cylinder":
        man = m3.Manifold.cylinder(z, x / 2, x / 2, segments, True).scale([1, y / x, 1])
    elif kind == "cone":
        man = m3.Manifold.cylinder(z, x / 2, 0.0, segments, True).scale([1, y / x, 1])
    elif kind == "sphere":
        man = m3.Manifold.sphere(1.0, segments).scale([x / 2, y / 2, z / 2])
    elif kind == "tube":
        wall = min(x, y) * 0.15
        outer = m3.Manifold.cylinder(z, x / 2, x / 2, segments, True)
        inner = m3.Manifold.cylinder(z + 2, x / 2 - wall, x / 2 - wall, segments, True)
        man = (outer - inner).scale([1, y / x, 1])
    elif kind == "torus":
        r_tube = z / 2
        circle = m3.CrossSection.circle(r_tube, segments // 2).translate([x / 2 - r_tube, 0])
        man = m3.Manifold.revolve(circle, segments).scale([1, y / x, 1])
    elif kind == "disc":
        man = m3.Manifold.cylinder(min(z, 2.0), x / 2, x / 2, segments, True).scale([1, y / x, 1])
    else:
        raise ValueError("Unbekannte Form")
    names = {"cube": "Würfel", "cylinder": "Zylinder", "cone": "Kegel", "sphere": "Kugel", "tube": "Rohr", "torus": "Torus", "disc": "Scheibe"}
    return from_manifold(man, names[kind])


def text(txt: str, height: float = 10, depth: float = 2, font: str = "sans-bold", spacing: float = 0.0) -> Mesh:
    """Text als 3D-Objekt (Prägen): Umrisse der Schrift → Fläche → extrudieren."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont
    txt = (txt or "").strip()[:80]
    if not txt:
        raise ValueError("Bitte einen Text eingeben.")
    tt = TTFont(FONT_DIR + FONTS.get(font, FONTS["sans-bold"]))
    gs, cmap = tt.getGlyphSet(), tt.getBestCmap()
    upm = tt["head"].unitsPerEm
    scale = height / (upm * 0.72)  # Großbuchstaben ≈ gewünschte Höhe
    polys, x0, lines = [], 0.0, txt.split("\n")
    y_off = 0.0
    for line in lines:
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
                elif op in ("qCurveTo", "curveTo"):
                    p0 = cur[-1] if cur else (0, 0)
                    pts = list(args)
                    if op == "qCurveTo":  # TrueType: implizite Mittelpunkte zwischen Kontrollpunkten
                        ctrl, end = pts[:-1], pts[-1]
                        segs, prev = [], p0
                        for k, c in enumerate(ctrl):
                            nxt = end if k == len(ctrl) - 1 else ((c[0] + ctrl[k + 1][0]) / 2, (c[1] + ctrl[k + 1][1]) / 2)
                            segs.append((prev, c, nxt))
                            prev = nxt
                        for a, c, b in segs:
                            for t in np.linspace(0, 1, 8)[1:]:
                                cur.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
                                            (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]))
                    else:
                        c1, c2, b = pts[-3], pts[-2], pts[-1]
                        a = p0
                        for t in np.linspace(0, 1, 10)[1:]:
                            cur.append(tuple((1 - t) ** 3 * np.array(a) + 3 * (1 - t) ** 2 * t * np.array(c1)
                                             + 3 * (1 - t) * t * t * np.array(c2) + t ** 3 * np.array(b)))
                elif op in ("closePath", "endPath"):
                    if len(cur) >= 3:
                        polys.append([((px + x0) * scale, (py * scale) - y_off) for px, py in cur])
                    cur = []
            x0 += g.width + upm * spacing
        y_off += height * 1.35
    if not polys:
        raise ValueError("Für diesen Text gibt es keine Zeichen in der Schrift.")
    cs = m3.CrossSection(polys, m3.FillRule.NonZero)
    man = m3.Manifold.extrude(cs, max(0.2, float(depth)))
    return from_manifold(man, f"Text {txt[:20]}")


def simplify(mesh: Mesh, tolerance: float = 0.05) -> Mesh:
    """Netz vereinfachen (weniger Dreiecke, Form bleibt innerhalb der Toleranz in mm)."""
    man = to_manifold(mesh).simplify(float(tolerance))
    out = from_manifold(man, mesh.name, mesh.extruder)
    if len(out.faces) >= len(mesh.faces):
        raise ValueError("Das Netz lässt sich mit dieser Toleranz nicht weiter vereinfachen.")
    return out


def _loops(v: np.ndarray, f: np.ndarray) -> list[list[int]] | None:
    """Ränder der Löcher, jeder in der Richtung der fehlenden Fläche. None = nicht eindeutig."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    n_v = len(v)
    edge = e[~np.isin(e[:, 0] * n_v + e[:, 1], e[:, 1] * n_v + e[:, 0])]   # Kanten ohne Nachbarfläche
    nxt: dict[int, int] = {}
    for a, b in edge.tolist():
        if b in nxt:
            return None   # Ränder berühren sich in einem Punkt: nicht eindeutig
        nxt[b] = a     # Gegenrichtung: So läuft der Rand der fehlenden Fläche
    out = []
    while nxt:
        a, loop = next(iter(nxt)), []
        while a in nxt:
            loop.append(a)
            a = nxt.pop(a)
        if a == loop[0] and len(loop) >= 3:
            out.append(loop)
    return out


def openings(mesh: Mesh) -> list[dict]:
    """Öffnungen im Netz für die Nachfrage „Soll das offen bleiben?“ (Vase nur aus Außenhaut): Mitte, Richtung, Größe. Größte zuerst."""
    v, f = _clean(mesh.vertices, mesh.faces)
    out = []
    for loop in _loops(v, f) or []:
        p = v[loop]
        n = np.cross(p - p[0], np.roll(p, -1, axis=0) - p[0]).sum(axis=0)
        area = float(np.linalg.norm(n))
        if area > 1e-9:
            out.append({"p": [round(float(x), 3) for x in p.mean(axis=0)], "n": [round(float(x), 4) for x in n / area], "size": round(float(np.ptp(p, axis=0).max()), 1)})
    return sorted(out, key=lambda o: -o["size"])[:20]


def fill_flat(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Ebene Löcher schließen, z. B. einen fehlenden Boden oder Deckel. Andere bleiben offen: Ihre Form wäre geraten."""
    groups: list[tuple] = []   # (Normale, Abstand, Ränder): Ring um ein Loch gehört zusammen
    for loop in _loops(v, f) or []:
        p = v[loop]
        n = np.cross(p - p[0], np.roll(p, -1, axis=0) - p[0]).sum(axis=0)
        size, area = float(np.ptp(p, axis=0).max()), float(np.linalg.norm(n))
        if area < 1e-9 or np.abs((p - p[0]) @ (n / area)).max() > max(0.01, size * 1e-3):
            continue
        groups.append((n / area, area, loop))
    groups.sort(key=lambda g: -g[1])
    new = [f]
    while groups:
        n, _, first = groups.pop(0)
        same = [g for g in groups if abs(g[0] @ n) > 0.9999 and abs((v[g[2][0]] - v[first[0]]) @ n) < 0.01]
        groups = [g for g in groups if not any(g is s for s in same)]
        x = np.cross(n, np.eye(3)[int(np.abs(n).argmin())])
        x /= np.linalg.norm(x)
        loops = [first, *(g[2] for g in same)]
        tri = np.asarray(m3.triangulate([np.c_[v[q] @ x, v[q] @ np.cross(n, x)] for q in loops]))
        if len(tri):
            new.append(np.concatenate(loops)[tri])
    return np.concatenate(new).astype(np.int64)


def repair(mesh: Mesh) -> tuple[Mesh, dict]:
    """Doppelte Punkte/Dreiecke und entartete Dreiecke entfernen, Netz schließen soweit möglich."""
    before = mesh_info(mesh)
    v, f = _clean(mesh.vertices, mesh.faces)
    rep = Mesh(mesh.name, v, f, None, mesh.extruder)
    try:  # über manifold: Ausrichtung der Dreiecke vereinheitlichen und kleine Fehler schließen
        rep = from_manifold(to_manifold(rep), mesh.name, mesh.extruder)
    except Exception:  # noqa: BLE001
        try:   # offen: ebene Löcher füllen, danach muss das Netz wirklich geschlossen sein
            rep = from_manifold(to_manifold(Mesh(mesh.name, v, fill_flat(v, f), None, mesh.extruder)), mesh.name, mesh.extruder)
        except Exception:  # noqa: BLE001
            pass
    after = mesh_info(rep)
    return rep, {"before": before, "after": after}
