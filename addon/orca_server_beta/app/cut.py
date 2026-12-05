"""Modell an einer Ebene schneiden (wie „Schneiden“ in OrcaSlicer) – mit manifold3d, Schnittflächen werden geschlossen."""
from __future__ import annotations

import numpy as np

from .meshes import Mesh


def cut(mesh: Mesh, matrix: np.ndarray, axis: str, value: float, flip_upper: bool = True) -> list[Mesh]:
    """Schneidet das platzierte Modell (Welt-Koordinaten über matrix) an axis=value.
    Gibt die Teile zurück (in Welt-Koordinaten, die App zentriert sie danach)."""
    import manifold3d as m3

    v = (np.c_[mesh.vertices, np.ones(len(mesh.vertices))] @ matrix.T)[:, :3]
    f = mesh.faces
    if np.linalg.det(matrix[:3, :3]) < 0:
        f = f[:, [0, 2, 1]]
    man = m3.Manifold(m3.Mesh(vert_properties=np.asarray(v, dtype=np.float32), tri_verts=np.asarray(f, dtype=np.uint32)))
    if man.status() != m3.Error.NoError or man.is_empty():
        # nicht geschlossenes Netz: Punkte zusammenfassen und erneut versuchen
        uniq, inv = np.unique(np.round(v, 4), axis=0, return_inverse=True)
        mm = m3.Mesh(vert_properties=uniq.astype(np.float32), tri_verts=inv.reshape(-1, 3).astype(np.uint32))
        mm.merge()
        man = m3.Manifold(mm)
        if man.status() != m3.Error.NoError or man.is_empty():
            raise ValueError("Das Modell ist nicht geschlossen (nicht wasserdicht) und kann nicht geschnitten werden.")
    normal = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[axis]
    upper, lower = man.split_by_plane(normal, float(value))
    res = []
    for k, part in enumerate((lower, upper)):
        if part.is_empty():
            continue
        out = part.to_mesh()
        pv = np.asarray(out.vert_properties)[:, :3].astype(np.float64)
        pf = np.asarray(out.tri_verts).astype(np.int64)
        if k == 1 and flip_upper and axis == "z":
            # oberes Teil mit der Schnittfläche nach unten legen (180° um X)
            pv = pv * np.array([1, -1, -1])
        res.append(Mesh(f"{mesh.name} ({'oben' if k == 1 else 'unten'})" if axis == "z" else f"{mesh.name} ({k + 1})", pv, pf))
    if len(res) < 2:
        raise ValueError("Die Schnittebene liegt außerhalb des Modells.")
    return res
