"""Einlesen von STL/OBJ/3MF und Schreiben eines 3MF für die Orca-CLI."""
from __future__ import annotations

import io
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

import numpy as np

NS3MF = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


class Mesh:
    def __init__(self, name: str, vertices: np.ndarray, faces: np.ndarray):
        self.name = name
        self.vertices = np.asarray(vertices, dtype=np.float64)
        self.faces = np.asarray(faces, dtype=np.int64)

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

    def collect(path, oid, mat, out_v, out_f):
        obj = objects(path).get(oid)
        if obj is None:
            return
        mesh = obj.find(f"{{{NS3MF}}}mesh")
        if mesh is not None:
            v = np.array([[float(x.get("x")), float(x.get("y")), float(x.get("z"))]
                          for x in mesh.find(f"{{{NS3MF}}}vertices")], dtype=np.float64)
            f = np.array([[int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))]
                          for t in mesh.find(f"{{{NS3MF}}}triangles")], dtype=np.int64)
            vh = np.c_[v, np.ones(len(v))] @ mat.T
            base = sum(len(x) for x in out_v)
            out_v.append(vh[:, :3])
            out_f.append(f + base)
        comps = obj.find(f"{{{NS3MF}}}components")
        if comps is not None:
            for c in comps:
                p = c.get("{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path") or path
                p = "/" + p.lstrip("/")
                collect(p if p in models else path, c.get("objectid"), mat @ _parse_transform(c.get("transform")), out_v, out_f)

    names = {}
    if "Metadata/model_settings.config" in z.namelist():
        try:
            cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
            for o in cfg.iter("object"):
                md = next((m for m in o.findall("metadata") if m.get("key") == "name"), None)
                if md is not None:
                    names[o.get("id")] = re.sub(r"\.(stl|obj|3mf|step|stp)$", "", md.get("value", ""), flags=re.I)
        except ET.ParseError:
            pass
    meshes = []
    build = models[root_path].find(f"{{{NS3MF}}}build")
    items = list(build) if build is not None else []
    for i, item in enumerate(items):
        vs, fs = [], []
        collect(root_path, item.get("objectid"), _parse_transform(item.get("transform")), vs, fs)
        if vs:
            obj = objects(root_path).get(item.get("objectid"))
            oname = names.get(item.get("objectid")) or (obj.get("name") if obj is not None else None) or f"{name} {i + 1}"
            meshes.append(Mesh(oname, np.vstack(vs), np.vstack(fs)))
    if not meshes:
        raise ValueError("Keine Objekte im 3MF gefunden")
    return meshes


def load_any(data: bytes, filename: str) -> list[Mesh]:
    ext = filename.lower().rsplit(".", 1)[-1]
    base = filename.rsplit(".", 1)[0]
    if ext == "stl":
        return load_stl(data, base)
    if ext == "obj":
        return load_obj(data, base)
    if ext == "3mf":
        return load_3mf(data, base)
    raise ValueError(f"Dateityp .{ext} wird nicht unterstützt (STL, OBJ, 3MF)")


# ---------------------------------------------------------------- 3MF schreiben
def write_3mf(parts: list[tuple[Mesh, np.ndarray]]) -> bytes:
    """parts: (Mesh, 4x4-Matrix). Transformation wird in die Punkte eingerechnet."""
    out = [f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="{NS3MF}">\n<resources>']
    build = []
    for i, (m, mat) in enumerate(parts, start=1):
        v = (np.c_[m.vertices, np.ones(len(m.vertices))] @ mat.T)[:, :3]
        f = m.faces
        if np.linalg.det(mat[:3, :3]) < 0:  # Spiegelung -> Dreiecksorientierung umdrehen
            f = f[:, [0, 2, 1]]
        name = re.sub(r'[<>&"]', "_", m.name)
        out.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>')
        out.append("".join(f'<vertex x="{a:.5f}" y="{b:.5f}" z="{c:.5f}"/>' for a, b, c in v))
        out.append("</vertices><triangles>")
        out.append("".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in f))
        out.append("</triangles></mesh></object>")
        build.append(f'<item objectid="{i}"/>')
    out.append("</resources><build>" + "".join(build) + "</build></model>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", "".join(out))
    return buf.getvalue()
