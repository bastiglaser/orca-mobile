#!/usr/bin/env python3
"""Adaptive Schichthöhe bei „Max. Qualität“ und Flussreserve bei „Max. Speed“ im Serverteil. Ohne Orca: python3 tests/precheck_test.py"""
import json, re, sys, tempfile, types, zipfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app import meshes, slicer  # noqa: E402

# --- Materialfluss
f = lambda v, t="PLA", s=.8: (d := {"filament_max_volumetric_speed": v, "filament_type": [t]}, slicer.flow_reserve(d, s))[0]["filament_max_volumetric_speed"]
assert f(["21"]) == ["16.8"] and f(["12", "20"]) == ["9.6", "16"], "80 % des Profilwerts, auch je Düsenvariante"
assert f(["0"]) == ["12"] and f(None, "TPU") == ["3"], "ohne Angabe: vorsichtiger Wert fürs Material"
assert f("21") == "16.8" and f(["21"], s=1) == ["21"] and f(["21"], s=None) == ["21"] and f(["21"], s="x") == ["21"], "sonst unverändert"


# --- Variable Schichthöhe im 3MF
class Store:
    base = {"machine": {"min_layer_height": ["0.08"], "max_layer_height": ["0.28"], "nozzle_diameter": ["0.4"], "printable_area": ["0x0", "256x0", "256x256", "0x256"], "printable_height": "256"},
            "process": {"layer_height": "0.12", "initial_layer_print_height": "0.2"}, "filament": {"filament_type": ["PLA"], "filament_max_volumetric_speed": ["21"]}}

    def flattened(self, kind, name, over=None):
        return {**self.base[kind], **(over or {})}


def sphere(r, n=40):
    p = lambda i, j: [r * np.sin(np.pi * i / n) * np.cos(2 * np.pi * j / n), r * np.sin(np.pi * i / n) * np.sin(2 * np.pi * j / n), r * np.cos(np.pi * i / n)]
    v = np.array([p(i, j) for i in range(n + 1) for j in range(n)])
    k = lambda i, j: i * n + j % n
    return meshes.Mesh("Kugel", v, np.array([t for i in range(n) for j in range(n) for t in ((k(i, j), k(i + 1, j), k(i + 1, j + 1)), (k(i, j), k(i + 1, j + 1), k(i, j + 1)))]))


ball = sphere(15)
mat = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 128, 128, -float(ball.vertices[:, 2].min()), 1]


def prepare(vl, process=None, settings=None, **more):
    out = Path(tempfile.mkdtemp())
    s = types.SimpleNamespace(store=Store())
    r = slicer.Slicer.prepare(s, {"objects": [{"id": "a", "matrix": mat, "variable_layer": vl, "settings": settings or {}}], "machine": "m", "process": "p", "filament": "f",
                                  "overrides": {"process": process or {}, **more.pop("overrides", {})}, **more}, {"a": ball}, out, [])
    z = zipfile.ZipFile(out / "plate.3mf")
    prof = next((z.read(n).decode() for n in z.namelist() if "layer_heights_profile" in n), "")
    hs = [float(x) for x in prof.split("|")[1].split(";")][1::2] if prof else []
    return hs, z.read("Metadata/model_settings.config").decode(), r


AUTO = {"quality": .8, "auto": True}
hs, cfg, _ = prepare(AUTO)
assert hs and min(hs) < .09 and max(hs[1:]) <= .1201, f"nur feiner als 0,12 mm: {min(hs)} {max(hs[1:])}"
assert "support_style" not in cfg
hs, _, _ = prepare({"quality": .8}); assert max(hs[1:]) > .2, "von Hand gewählt: volle Spanne des Druckers"
hs, _, _ = prepare(AUTO, {"layer_height": "0.08"}); assert not hs, "feiner geht nicht: feste Schichthöhe"
tree = {"enable_support": "1", "support_type": "tree(auto)"}
assert "tree_hybrid" in prepare(AUTO, tree)[1] and "tree_hybrid" in prepare(AUTO, settings=tree)[1], "organische Baumstützen vertragen keine wechselnde Schichthöhe"
assert "tree_hybrid" not in prepare(None, tree)[1] and "tree_hybrid" not in prepare(AUTO, {**tree, "support_style": "tree_slim"})[1]
big = {"machine": {"nozzle_diameter": ["0.8"]}}
assert prepare(None, tree, overrides=big)[2]["process"]["support_style"] == "tree_hybrid" and "tree_hybrid" in prepare(None, settings=tree, overrides=big)[1], "große Düse: Hybrid statt organisch"
assert "support_style" not in prepare(None, tree)[2]["process"]
fl = lambda **k: prepare(None, **k)[2]["fil_dicts"][0]["filament_max_volumetric_speed"]
assert fl(flow=.8) == ["16.8"] and fl() == ["21"] and fl(flow=.8, overrides={"filament": {"filament_max_volumetric_speed": ["25"]}}) == ["25"], "eigener Wert gewinnt"
print("precheck ok")
