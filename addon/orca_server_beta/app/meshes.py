"""Einlesen von STL/OBJ/3MF/STEP und Schreiben eines 3MF für die Orca-CLI."""
from __future__ import annotations

import io
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

import numpy as np

MAX_UNPACKED = 1_500_000_000   # Byte: mehr entpackt kein echtes 3MF (Schutz vor „ZIP-Bomben“)
MAX_COMPONENTS = 20_000        # Teile-Verweise in einem 3MF (Schutz vor endlos verschachtelten Baugruppen)

NS3MF = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def paint_code(extruder: int) -> str:
    """Orca/Prusa-Kodierung (paint_color) für ein ganz mit Filament N bemaltes Dreieck."""
    if extruder <= 0:
        return ""
    if extruder < 3:
        return "4" if extruder == 1 else "8"
    return format(extruder - 3, "X") + "C"


def paint_extruder(code: str) -> int:
    """Näherung: Filament eines bemalten Dreiecks (bei fein unterteilten Dreiecks der häufigste Wert)."""
    if not code:
        return 0
    if code == "4":
        return 1
    if code == "8":
        return 2
    if len(code) == 2 and code[1] in "Cc":
        return int(code[0], 16) + 3
    counts = {}
    nib = code[::-1].upper()
    i = 0
    while i < len(nib):
        v = int(nib[i], 16)
        st = (v >> 2) & 3
        if st == 3 and i + 1 < len(nib):
            st = int(nib[i + 1], 16) + 3
            i += 1
        if st:
            counts[st] = counts.get(st, 0) + 1
        i += 1
    return max(counts, key=counts.get) if counts else 0


class Mesh:
    def __init__(self, name: str, vertices: np.ndarray, faces: np.ndarray, paint=None, extruder: int = 1):
        self.name = name
        self.vertices = np.asarray(vertices, dtype=np.float64)
        self.faces = np.asarray(faces, dtype=np.int64)
        self.paint = list(paint) if paint is not None else None  # je Dreieck paint_color oder ""
        self.extruder = extruder
        # weitere Mal-Ebenen wie in Orca: Stützen (paint_supports) und Naht (paint_seam); 1 = erzwingen, 2 = blockieren
        self.supports: list[str] | None = None
        self.seam: list[str] | None = None

    def layer(self, name: str):
        return {"color": self.paint, "supports": self.supports, "seam": self.seam}[name]

    def layer_painted(self, name: str) -> bool:
        lst = self.layer(name)
        return bool(lst) and any(lst)

    def layer_states(self, name: str) -> np.ndarray:
        """je Dreieck 0/1/2 (Stützen/Naht) bzw. Filament-Nummer (Farbe)"""
        lst = self.layer(name)
        if not lst:
            return np.zeros(len(self.faces), dtype=np.uint8)
        return np.array([paint_extruder(c) if c else 0 for c in lst], dtype=np.uint8)

    @property
    def painted(self) -> bool:
        return bool(self.paint) and any(self.paint)

    def face_extruders(self) -> np.ndarray:
        """Filament je Dreieck (0 = Objekt-Filament) – für die Farbanzeige in der App."""
        if not self.painted:
            return np.zeros(len(self.faces), dtype=np.uint8)
        return np.array([paint_extruder(c) for c in self.paint], dtype=np.uint8)

    @property
    def bbox(self):
        return self.vertices.min(axis=0), self.vertices.max(axis=0)

    def center_on_origin(self):
        """XY-Mitte auf 0, Unterseite auf Z=0 (so platziert die App es auf der Platte)."""
        mn, mx = self.bbox
        off = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
        self.vertices = self.vertices - off
        return self

    def to_stl(self) -> bytes:
        tri = self.vertices[self.faces].astype(np.float32)  # (n,3,3)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.divide(n, ln, out=np.zeros_like(n), where=ln > 0)
        rec = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"], rec["v"] = n, tri
        return b"\0" * 80 + struct.pack("<I", len(tri)) + rec.tobytes()


def subdivide(m: "Mesh", max_edge: float = 2.0, max_tris: int = 400_000) -> "Mesh":
    """Gleichmäßig unterteilen (jedes Dreieck -> 4), bis alle Kanten kürzer als max_edge sind.
    Gemeinsame Kanten bekommen denselben Mittelpunkt -> Netz bleibt geschlossen. Bemalung wird vererbt."""
    v, f = m.vertices.copy(), m.faces.copy()
    paint = list(m.paint) if m.painted else None
    extra = {k: list(m.layer(k)) for k in ("supports", "seam") if m.layer_painted(k)}
    while len(f) * 4 <= max_tris:
        e = np.linalg.norm(v[f[:, [1, 2, 0]]] - v[f], axis=2).max()
        if e <= max_edge:
            break
        mids, newv = {}, [v]
        nv = len(v)

        def mid(a, b):
            nonlocal nv
            k = (a, b) if a < b else (b, a)
            if k not in mids:
                mids[k] = nv
                newv.append(((v[a] + v[b]) / 2)[None, :])
                nv += 1
            return mids[k]

        nf, npaint = [], [] if paint is not None else None
        nextra = {k: [] for k in extra}
        for i, (a, b, c) in enumerate(f):
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
            if npaint is not None:
                code = paint_code(paint_extruder(paint[i])) if paint[i] else ""
                npaint += [code] * 4
            for k, lst in nextra.items():
                code = paint_code(paint_extruder(extra[k][i])) if extra[k][i] else ""
                lst += [code] * 4
        v, f, paint = np.vstack(newv), np.array(nf, dtype=np.int64), npaint
        extra = nextra
    out = Mesh(m.name, v, f, paint, m.extruder)
    out.supports, out.seam = extra.get("supports"), extra.get("seam")
    return out


# ---------------------------------------------------------------- Laden
def _merge_vertices(tris: np.ndarray):
    flat = tris.reshape(-1, 3)
    uniq, inv = np.unique(np.round(flat, 5), axis=0, return_inverse=True)
    return uniq, inv.reshape(-1, 3)


def load_stl(data: bytes, name: str) -> list[Mesh]:
    if len(data) >= 84:
        count = struct.unpack("<I", data[80:84])[0]
        if 84 + count * 50 == len(data):
            rec = np.frombuffer(data, dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")], offset=84, count=count)
            v, f = _merge_vertices(rec["v"].astype(np.float64))
            return [Mesh(name, v, f)]
    text = data.decode("utf-8", errors="ignore")
    nums = re.findall(r"vertex\s+([-+\deE.]+)\s+([-+\deE.]+)\s+([-+\deE.]+)", text)
    if not nums:
        raise ValueError("STL konnte nicht gelesen werden")
    tris = np.array(nums, dtype=np.float64).reshape(-1, 3, 3)
    v, f = _merge_vertices(tris)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]  # Pol-Dreiecke ohne Fläche weg
    return [Mesh(name, v, f)]


def load_obj(data: bytes, name: str) -> list[Mesh]:
    verts, faces = [], []
    for line in data.decode("utf-8", errors="ignore").splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            verts.append([float(x) for x in p[1:4]])
        elif p[0] == "f":
            idx = [int(x.split("/")[0]) for x in p[1:]]
            idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
            for i in range(1, len(idx) - 1):
                faces.append([idx[0], idx[i], idx[i + 1]])
    return [Mesh(name, np.array(verts), np.array(faces))]


def _parse_transform(s: str | None) -> np.ndarray:
    m = np.eye(4)
    if s:
        v = [float(x) for x in s.split()]
        if len(v) == 12:
            m[:3, :3] = np.array(v[:9]).reshape(3, 3).T
            m[:3, 3] = v[9:12]
    return m


def load_3mf(data: bytes, name: str) -> list[Mesh]:
    z = zipfile.ZipFile(io.BytesIO(data))
    big = [i for i in z.infolist() if i.filename.lower().endswith((".model", ".config"))]
    size = sum(i.file_size for i in big)
    if size > MAX_UNPACKED or size > 100_000_000 and size > 200 * max(1, sum(i.compress_size for i in big)):
        raise ValueError("Das 3MF ist entpackt zu groß oder beschädigt")
    models: dict[str, ET.Element] = {}
    for n in z.namelist():
        if n.lower().endswith(".model"):
            models["/" + n.lstrip("/")] = ET.fromstring(z.read(n))
    root_path = next((p for p in models if p.lower().endswith("3d/3dmodel.model")), None)
    if root_path is None:
        raise ValueError("3MF ohne 3D/3dmodel.model")

    def objects(path):
        res = {}
        for o in models[path].iter(f"{{{NS3MF}}}object"):
            res[o.get("id")] = o
        return res

    part_ext: dict[str, int] = {}
    part_type: dict[str, str] = {}  # Modifier/Negativteile nicht als Geometrie übernehmen

    def collect(path, oid, mat, out_v, out_f, out_p, ext=0):
        obj = objects(path).get(oid)
        if obj is None:
            return
        steps[0] += 1
        if steps[0] > MAX_COMPONENTS:
            raise ValueError("Das 3MF enthält zu viele verschachtelte Teile")
        mesh = obj.find(f"{{{NS3MF}}}mesh")
        if mesh is not None:
            v = np.array([[float(x.get("x")), float(x.get("y")), float(x.get("z"))]
                          for x in mesh.find(f"{{{NS3MF}}}vertices")], dtype=np.float64)
            tris = list(mesh.find(f"{{{NS3MF}}}triangles"))
            f = np.array([[int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))] for t in tris], dtype=np.int64)
            pe = part_ext.get(oid, ext)
            ns = "{http://schemas.slic3r.org/3mf/2017/06}"
            for t in tris:
                pc = t.get("paint_color") or t.get(ns + "mmu_segmentation") or ""
                out_p.append(pc or (paint_code(pe) if pe else ""))
                cur_layers["supports"].append(t.get("paint_supports") or t.get(ns + "custom_supports") or "")
                cur_layers["seam"].append(t.get("paint_seam") or t.get(ns + "custom_seam") or "")
            vh = np.c_[v, np.ones(len(v))] @ mat.T
            base = sum(len(x) for x in out_v)
            out_v.append(vh[:, :3])
            out_f.append(f + base)
        comps = obj.find(f"{{{NS3MF}}}components")
        if comps is not None:
            for c in comps:
                if part_type.get(c.get("objectid"), "normal_part") != "normal_part":
                    continue
                p = c.get("{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path") or path
                p = "/" + p.lstrip("/")
                collect(p if p in models else path, c.get("objectid"), mat @ _parse_transform(c.get("transform")), out_v, out_f, out_p, ext)

    steps = [0]
    cur_layers = {"supports": [], "seam": []}
    names, obj_ext = {}, {}
    if "Metadata/model_settings.config" in z.namelist():
        try:
            cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
            for o in cfg.iter("object"):
                meta = {m.get("key"): m.get("value") for m in o.findall("metadata")}
                if meta.get("name"):
                    names[o.get("id")] = re.sub(r"\.(stl|obj|3mf|step|stp)$", "", meta["name"], flags=re.I)
                if meta.get("extruder", "").isdigit():
                    obj_ext[o.get("id")] = int(meta["extruder"])
                for part in o.findall("part"):
                    part_type[part.get("id")] = part.get("subtype") or "normal_part"
                    pm = {m.get("key"): m.get("value") for m in part.findall("metadata")}
                    if pm.get("extruder", "").isdigit():
                        part_ext[part.get("id")] = int(pm["extruder"])
        except ET.ParseError:
            pass
    meshes = []
    build = models[root_path].find(f"{{{NS3MF}}}build")
    items = list(build) if build is not None else []
    for i, item in enumerate(items):
        vs, fs, ps = [], [], []
        cur_layers = {"supports": [], "seam": []}
        oid = item.get("objectid")
        oext = obj_ext.get(oid, 1)
        collect(root_path, oid, _parse_transform(item.get("transform")), vs, fs, ps, 0)
        if vs:
            obj = objects(root_path).get(oid)
            oname = names.get(oid) or (obj.get("name") if obj is not None else None) or f"{name} {i + 1}"
            # Teile mit Objekt-Filament brauchen keine Bemalung; nur echte Abweichungen behalten
            own = paint_code(oext)
            ps = ["" if p == own else p for p in ps]
            mm = Mesh(oname, np.vstack(vs), np.vstack(fs), ps if any(ps) else None, oext)
            mm.supports = cur_layers["supports"] if any(cur_layers["supports"]) else None
            mm.seam = cur_layers["seam"] if any(cur_layers["seam"]) else None
            meshes.append(mm)
    if not meshes:
        raise ValueError("Keine Objekte im 3MF gefunden")
    return meshes


def load_any(data: bytes, filename: str) -> list[Mesh]:
    if not data:
        raise ValueError("Die Datei ist leer")
    out = [m for m in _load_any(data, filename) if len(m.faces) and len(m.vertices)]
    if not out:
        raise ValueError("Die Datei enthält kein Modell (keine Dreiecke)")
    for m in out:
        if m.faces.min() < 0 or m.faces.max() >= len(m.vertices) or not np.isfinite(m.vertices).all():
            raise ValueError("Das Modell ist beschädigt (ungültige Punkte)")
    return out


def _load_any(data: bytes, filename: str) -> list[Mesh]:
    ext = filename.lower().rsplit(".", 1)[-1]
    base = filename.rsplit(".", 1)[0]
    if ext == "stl":
        return load_stl(data, base)
    if ext == "obj":
        return load_obj(data, base)
    if ext == "3mf":
        return load_3mf(data, base)
    if ext in ("step", "stp"):
        return load_step(data, base)
    raise ValueError(f"Dateityp .{ext} wird nicht unterstützt (STL, OBJ, 3MF, STEP)")


def load_step(data: bytes, name: str) -> list[Mesh]:
    """STEP/STP: OpenCASCADE wandelt in Dreiecke um (eigener Prozess, siehe step_import). Alle Körper einer
    Datei bleiben ein Objekt, damit Baugruppen zueinander passend liegen bleiben (wie STL)."""
    from . import step_import
    tris = step_import.glb_triangles(step_import.step_to_glb(data))
    v, f = _merge_vertices(tris)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]  # Pol-Dreiecke ohne Fläche weg
    return [Mesh(name, v, f)]


# ---------------------------------------------------------------- 3MF schreiben
def adaptive_profile(v: np.ndarray, f: np.ndarray, min_h: float, max_h: float, quality: float = 0.5, first_h: float = 0.2) -> list[float]:
    """Variable Schichthöhe (wie Orcas „Adaptiv“): flache Schrägen → dünne Schichten, steile Wände → dicke.
    Ergebnis: Orca-Profil [z0, h0, z1, h1, …] ab Objektunterseite."""
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    nz = np.abs(n[ok, 2] / ln[ok])
    zlo, zhi = tri[ok, :, 2].min(axis=1), tri[ok, :, 2].max(axis=1)
    keep = nz < 0.999                       # waagrechte Flächen bestimmen keine Schichthöhe
    nz, zlo, zhi = nz[keep], zlo[keep], zhi[keep]
    top = float(v[:, 2].max())
    if not 0 < top < 10_000:  # über 10 m: Unsinn in der Datei, würde sonst ewig rechnen
        return []
    e = 0.02 + 0.15 * (1.0 - float(quality))  # erlaubte Stufenhöhe (mm): höhere Qualität → kleiner
    need = np.clip(e / np.maximum(nz, 1e-3), min_h, max_h)
    step = 0.05
    nb = int(np.ceil(top / step)) + 1
    req = np.full(nb, max_h)
    levels = np.linspace(min_h, max_h, 24)
    q = np.searchsorted(levels, need)       # Höhen in Stufen einteilen, kleinste zuerst eintragen
    for lv in range(len(levels)):
        sel = q == lv
        if not sel.any():
            continue
        cov = np.zeros(nb + 1)
        np.add.at(cov, np.clip((zlo[sel] / step).astype(int), 0, nb - 1), 1)
        np.add.at(cov, np.clip((zhi[sel] / step).astype(int) + 1, 0, nb), -1)
        hit = np.cumsum(cov)[:nb] > 0
        req[hit] = np.minimum(req[hit], levels[lv])
    # Orca verlangt: erster Eintrag = Höhe der ersten Schicht, letzter Eintrag genau an der Oberkante
    prof, z = [(0.0, float(first_h))], float(first_h)
    while z < top - 1e-6:
        i0 = int(z / step)
        h = float(req[i0:i0 + max(1, int(max_h / step))].min())  # über die ganze Schicht schauen
        h = max(min_h, min(max_h, h, top - z if top - z >= min_h else h))
        prof.append((z, h))
        z += h
    if len(prof) >= 4:                       # sanft glätten (ohne die erste Schicht), damit keine harten Sprünge entstehen
        hs = np.array([p[1] for p in prof[1:]])
        hs = np.convolve(np.pad(hs, 2, mode="edge"), np.ones(5) / 5, mode="valid")
        prof = prof[:1] + [(p[0], float(min(max_h, max(min_h, h)))) for p, h in zip(prof[1:], hs)]
    prof.append((top, prof[-1][1]))
    return [x for zh in prof for x in (round(zh[0], 5), round(zh[1], 5))]


_CHUNK = 20_000  # Ecken/Dreiecke je Schreibblock: hält den RAM-Bedarf klein, egal wie groß das Modell ist


def write_3mf(parts: list, bed_shift=(0.0, 0.0), project_config: dict | None = None, dest=None, level: int | None = None) -> bytes | None:
    """parts: Liste von dict(mesh, matrix, extruder, settings, modifiers, ranges, variable_layer).
    Schreibt ein OrcaSlicer-3MF (mit Metadata/model_settings.config), damit Objekt-Einstellungen, Filament,
    Bemalung, Modifier, Höhenbereiche und variable Schichthöhe ankommen. project_config → project_settings.config.
    dest (Pfad/Datei): das Modell wird blockweise direkt ins ZIP geschrieben statt erst als riesiger Text im RAM
    (volle, bunte Platten: über 1 GB gespart). Ohne dest kommen die Bytes zurück.
    level: Packstufe (1 = schnell, für die Zwischendatei beim Slicen; None = normal, für den Export)."""
    from xml.sax.saxutils import escape, quoteattr
    import json as _json
    lh_profiles, ranges_xml = [], []
    buf = io.BytesIO() if dest is None else None
    z = zipfile.ZipFile(buf if dest is None else dest, "w", zipfile.ZIP_DEFLATED, compresslevel=level)
    z.writestr("[Content_Types].xml",
               '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    z.writestr("_rels/.rels",
               '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    # grob geschätzte Größe: ab ~2 GB braucht der ZIP-Eintrag das 64-Bit-Format
    est = sum(len((p_[0] if isinstance(p_, tuple) else p_["mesh"]).faces) * 120 for p_ in parts)
    model_fh = z.open("3D/3dmodel.model", "w", force_zip64=est > 1_500_000_000)

    def put(text: str):
        model_fh.write(text.encode("utf-8"))

    put(f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="{NS3MF}">\n'
        '<metadata name="Application">OrcaSlicer-2.5.4</metadata>\n<resources>')
    try:
        build, cfg = [], ['<?xml version="1.0" encoding="UTF-8"?>\n<config>']
        for i, part in enumerate(parts, start=1):
            if isinstance(part, tuple):  # alte Form (mesh, matrix)
                part = {"mesh": part[0], "matrix": part[1]}
            m, mat = part["mesh"], part["matrix"]
            v = (np.c_[m.vertices, np.ones(len(m.vertices))] @ mat.T)[:, :3]
            f = m.faces
            if np.linalg.det(mat[:3, :3]) < 0:  # Spiegelung -> Dreiecksorientierung umdrehen
                f = f[:, [0, 2, 1]]
            # wie Orca: Netz um den Ursprung, Platzierung als Verschiebung im Build-Element
            mn, mx = v.min(axis=0), v.max(axis=0)
            off = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
            v = v - off
            name = re.sub(r'[<>&"]', "_", m.name)
            attrs = [(key, lst) for key, lst in (("paint_color", m.paint if m.painted else None),
                                                 ("paint_supports", m.supports if m.layer_painted("supports") else None),
                                                 ("paint_seam", m.seam if m.layer_painted("seam") else None)) if lst]
            # Modifier: wie Orca jedes Teil als eigenes Netz; das Objekt verweist per <components> auf die Teile
            mods = [(md["mesh"].vertices - off, md["mesh"].faces, md) for md in part.get("modifiers") or []]

            def mesh_xml(oid, vv, ff, with_attrs):
                put(f'<object id="{oid}" name="{name}" type="model"><mesh><vertices>')
                for s0 in range(0, len(vv), _CHUNK):
                    block = vv[s0:s0 + _CHUNK]  # ein Text für den ganzen Block: deutlich schneller als Punkt für Punkt
                    put(('<vertex x="%.5f" y="%.5f" z="%.5f"/>' * len(block)) % tuple(block.ravel().tolist()))
                put("</vertices><triangles>")
                for s0 in range(0, len(ff), _CHUNK):
                    if with_attrs and attrs:
                        block = ff[s0:s0 + _CHUNK].tolist()
                        put("".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"' + "".join(f' {key}="{lst[k]}"' for key, lst in attrs if lst[k]) + "/>"
                                    for k, (a, b, c) in enumerate(block, start=s0)))
                    else:
                        block = ff[s0:s0 + _CHUNK]
                        put(('<triangle v1="%d" v2="%d" v3="%d"/>' * len(block)) % tuple(block.ravel().tolist()))
                put("</triangles></mesh></object>")
            sub_ids = []
            if mods:
                main_id = 10000 + i * 100
                mesh_xml(main_id, v, f, True)
                sub_ids.append((main_id, "normal_part", None))
                for k, (mv, mf, md) in enumerate(mods, start=1):
                    mesh_xml(main_id + k, mv, mf, False)
                    sub_ids.append((main_id + k, "modifier_part", md))
                put(f'<object id="{i}" name="{name}" type="model"><components>' +
                    "".join(f'<component objectid="{sid}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' for sid, _, _ in sub_ids) +
                    '</components></object>')
            else:
                mesh_xml(i, v, f, True)
            tx, ty = off[0] - bed_shift[0], off[1] - bed_shift[1]
            build.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {tx:.5f} {ty:.5f} {off[2]:.5f}" printable="1"/>')
            ext = int(part.get("extruder") or m.extruder or 1)
            cfg.append(f'<object id="{i}"><metadata key="name" value={quoteattr(name)}/><metadata key="extruder" value="{ext}"/>')
            for k, val in (part.get("settings") or {}).items():
                if isinstance(val, list):
                    val = ",".join(str(x) for x in val)
                cfg.append(f'<metadata key={quoteattr(str(k))} value={quoteattr(str(val))}/>')
            if not sub_ids:
                sub_ids = [(i, "normal_part", None)]
            for sid, sub, md in sub_ids:
                pname = quoteattr(name if md is None else (md.get("name") or "Modifier"))
                cfg.append(f'<part id="{sid}" subtype="{sub}"><metadata key="name" value={pname}/>'
                           '<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>')
                for key, val in ((md or {}).get("settings") or {}).items():
                    cfg.append(f'<metadata key={quoteattr(str(key))} value={quoteattr(str(val))}/>')
                cfg.append('</part>')
            cfg.append('</object>')
            # Höhenbereiche (z ab Objektunterseite) und variable Schichthöhe
            if part.get("ranges"):
                r = [f' <object id="{i}">']
                for rg in part["ranges"]:
                    r.append(f'  <range min_z="{float(rg["min_z"]):.4f}" max_z="{float(rg["max_z"]):.4f}">')
                    for key, val in (rg.get("settings") or {}).items():
                        r.append(f'   <option opt_key={quoteattr(str(key))}>{escape(str(val))}</option>')
                    r.append('  </range>')
                r.append(' </object>')
                ranges_xml += r
            vl = part.get("variable_layer")
            if vl:
                prof = adaptive_profile(v, f, float(vl.get("min", 0.08)), float(vl.get("max", 0.28)), float(vl.get("quality", 0.5)),
                                        float(vl.get("first", 0.2)))
                if len(prof) >= 4:
                    lh_profiles.append(f"object_id={i}|" + ";".join(f"{x:f}" for x in prof))
        put("</resources><build>" + "".join(build) + "</build></model>")
        model_fh.close()
    except BaseException:
        model_fh.close()
        z.close()
        raise
    cfg.append("<plate><metadata key=\"plater_id\" value=\"1\"/><metadata key=\"locked\" value=\"false\"/>")
    for i in range(1, len(parts) + 1):
        cfg.append(f'<model_instance><metadata key="object_id" value="{i}"/><metadata key="instance_id" value="0"/></model_instance>')
    cfg.append("</plate></config>")
    with z:
        z.writestr("Metadata/model_settings.config", "\n".join(cfg))
        if ranges_xml:
            z.writestr("Metadata/layer_config_ranges.xml", '<?xml version="1.0" encoding="utf-8"?>\n<objects>\n' + "\n".join(ranges_xml) + "\n</objects>\n")
        if lh_profiles:
            z.writestr("Metadata/layer_heights_profile.txt", "\n".join(lh_profiles) + "\n")
        if project_config:
            z.writestr("Metadata/project_settings.config", _json.dumps(project_config, ensure_ascii=False, indent=1))
    return buf.getvalue() if buf is not None else None
