#!/usr/bin/env python3
"""Slice-Einstellungen als Text: Export (lesbar, ohne Zugangsdaten) und Import (nur bekannte Schlüssel, Prüfung, Unterschiede).
Läuft ohne Orca und ohne Netz: python3 tests/settings_text_test.py"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "addon/orca_server_beta"))
from app import settings_text as st  # noqa: E402
from app.profiles import ProfileStore  # noqa: E402

META = json.loads((ROOT / "addon/orca_server_beta/app/data/settings_meta.json").read_text(encoding="utf-8"))
M, P, F = "Test 0.4 nozzle", "0.20mm Standard @Test", "Generic PLA @Test"


def write(p: Path, d: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d), encoding="utf-8")


tmp = Path(tempfile.mkdtemp())
sysd = tmp / "system"
write(sysd / "Elegoo.json", {"name": "Elegoo", "machine_list": [{"name": M, "sub_path": "machine/m.json"}],
                             "process_list": [{"name": P, "sub_path": "process/p.json"}],
                             "filament_list": [{"name": F, "sub_path": "filament/f.json"}]})
write(sysd / "Elegoo/machine/m.json", {"name": M, "instantiation": "true", "nozzle_diameter": ["0.4"],
                                       "printable_height": "256", "printhost_apikey": "GEHEIM123", "print_host": "192.168.1.5",
                                       "machine_start_gcode": "G28\nM104 S[nozzle_temperature_initial_layer]\n; Start"})
write(sysd / "Elegoo/process/p.json", {"name": P, "instantiation": "true", "layer_height": "0.2", "wall_loops": "2",
                                       "sparse_infill_density": "15%", "sparse_infill_pattern": "crosshatch", "enable_support": "0"})
write(sysd / "Elegoo/filament/f.json", {"name": F, "instantiation": "true", "nozzle_temperature": ["220"], "filament_flow_ratio": ["0.98"]})
store = ProfileStore(sysd, tmp / "user", ["Elegoo"])
store.save_user("process", "Mein Prozess", P, {**store.resolve("process", P), "wall_loops": "4"}, M)

sel = {"machine": M, "process": "Mein Prozess", "filaments": [F], "quick": "", "bed_type": "Textured PEI Plate",
       "overrides": {"process": {"sparse_infill_density": "25%"}, "filament": {}, "machine": {}}}
txt = st.export_text(store, META, sel)
assert st.MARK in txt and "## Auswahl" in txt and "- Prozess: Mein Prozess" in txt
assert "GEHEIM123" not in txt and "192.168.1.5" not in txt and "printhost_apikey" not in txt, "Zugangsdaten im Export"
assert "| Wandschleifen | `wall_loops` | 4 | 2 |" in txt, txt
assert "sparse_infill_density = 25%" in txt and "[filament 1]" in txt and "[machine]" in txt
assert "machine_start_gcode = G28\\nM104" in txt
print("1) Export: lesbar, Abweichungen markiert, keine Zugangsdaten: OK")

# Unveränderter Export zurück → keine Änderungen
cur = {"process": {**store.resolve("process", "Mein Prozess"), "sparse_infill_density": "25%"},
       "filament": store.resolve("filament", F), "machine": store.resolve("machine", M)}
r = st.diff(st.parse_text(txt, META), cur, META)
assert not r["changes"] and not r["errors"], r
print("2) Export → Import ohne Unterschiede (auch G-Code mit Zeilenumbrüchen): OK")

# KI-Antwort mit Fließtext, Fehlern und Zugangsdaten
ai = """Gerne! Hier meine Vorschläge:
```ini
[process]
wall_loops = 3
sparse_infill_density = 20
layer_height = 0,16
sparse_infill_pattern = zickzack
top_shell_layers = viele
enable_support: 1
[filament]
nozzle_temperature = 215
[filament 2]
nozzle_temperature = 999
[machine]
printhost_apikey = xyz
erfundener_schluessel = 5
```
Die wall_loops = 3 machen das Teil stabiler.
"""
p = st.parse_text(ai, META)
assert p["secret"] == ["printhost_apikey"], p
r = st.diff(p, cur, META)
assert "erfundener_schluessel" in p["unknown"], p
ch = {c["key"]: c for c in r["changes"]}
assert ch["wall_loops"]["new"] == "3" and ch["wall_loops"]["old"] == "4"
assert ch["sparse_infill_density"]["value"] == "20%"
assert ch["layer_height"]["value"] == "0.16"
thick = st.diff(st.parse_text("[prozess]\nlayer_height = 9\n", META), {**cur, "machine": {"nozzle_diameter": ["0.4"]}}, META)
assert not thick["changes"] and "0.32" in thick["errors"][0]["reason"], thick
assert ch["enable_support"]["value"] == "1"
assert ch["nozzle_temperature"]["type"] == "filament" and ch["nozzle_temperature"]["value"] == ["215"]
errs = {e["key"]: e["reason"] for e in r["errors"]}
assert "top_shell_layers" in errs and "sparse_infill_pattern" in errs, errs
assert all(c["value"] != ["999"] for c in r["changes"]), "Filament 2 darf nicht übernommen werden"
print("3) KI-Antwort: nur bekannte Schlüssel, Werte geprüft, Zugangsdaten/Filament 2 ignoriert: OK")

# Grenzen aus settings_meta (vgl. Orca-Fehler -18)
try:
    st.check_value(META["options"]["sparse_infill_density"], "150%")
    raise AssertionError("150 % angenommen")
except ValueError as ex:
    assert "max" in str(ex)
assert st.check_value(META["options"]["wall_loops"], "3") == "3"
print("4) Min/Max-Prüfung: OK")
# Teile: Kennzahlen + Einstellungen je Teil
import numpy as np  # noqa: E402
from app.meshes import Mesh  # noqa: E402


def box(x0, y0, z0, x1, y1, z1):
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
    return v, f


v1, f1 = box(0, 0, 0, 10, 10, 30)
v2, f2 = box(-15, -5, 30, 25, 15, 35)
mesh = Mesh("T-Halter", np.vstack([v1, v2]), np.vstack([f1, f2 + 8]))
info = st.part_info(mesh, np.eye(4), {"uid": 7, "settings": {"wall_loops": "4"}})
assert info["size"] == [40.0, 20.0, 35.0] and abs(info["volume_cm3"] - 7.0) < 0.01, info
assert info["bed_contact_mm2"] == 100.0 and info["overhang_mm2"] == 800.0, info
txt2 = st.export_text(store, META, sel, parts=[{**info, "name": "T-Halter"}], purpose="Teil 1: Wandhalter, 3 kg")
assert "### Teil 1: T-Halter" in txt2 and "Wandhalter, 3 kg" in txt2 and "Wandschleifen (`wall_loops`) = 4" in txt2
r = st.diff(st.parse_text(txt2, META), cur, META)
assert not r["changes"] and not r["errors"], "Beispiel im KI-Hinweis darf nicht gelesen werden: %s" % r
ai2 = "[teil 1: T-Halter]\nsparse_infill_density = 40%\nwall_loops = 4\nnozzle_temperature = 230\n[teil 3]\nwall_loops = 2\n"
p2 = st.parse_text(ai2, META)
r = st.diff(p2, {**cur, "parts": [{"uid": 7, "name": "T-Halter", "settings": {"wall_loops": "4"}}]}, META)
assert [(c["type"], c["part"], c["key"], c["value"]) for c in r["changes"]] == [("part", 1, "sparse_infill_density", "40%")], r
assert "nozzle_temperature" in p2["unknown"] and r["errors"][0]["reason"].startswith("Teil 3"), (p2, r)
print("5) Teile: Maße/Auflage/Überhang, Einstellungen je Teil, Import [teil N]: OK")
print("Alle Tests OK")
if "-v" in sys.argv:
    print(txt)
