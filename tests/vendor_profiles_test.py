#!/usr/bin/env python3
"""Lücken in Herstellerprofilen: Bedingungen (Prusa), Sperrflächen, Nullsetzen der Extrusion, Rückzug durch die Firmware.
Ohne Orca: python3 tests/vendor_profiles_test.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app.profiles import condition  # noqa: E402
from app.slicer import bed_points, in_area, repair_profiles  # noqa: E402

# Bedingungen statt Druckerliste (Prusa MK4S, CORE One)
mk4s = {"printer_notes": "Zeile 1\nPRINTER_MODEL_MK4S\nEnde", "nozzle_diameter": ["0.4"], "nozzle_high_flow": ["0"]}
assert condition("printer_notes=~/.*MK4S.*/ and nozzle_diameter[0]==0.4", mk4s)
assert condition("nozzle_diameter[0]!=0.6 and ! nozzle_high_flow[0]", mk4s) or condition("nozzle_diameter[0]!=0.6 and !nozzle_high_flow[0]", mk4s)
assert not condition("printer_notes=~/.*MK4S.*/ and nozzle_diameter[0]==0.6", mk4s)
assert not condition("printer_notes!~/.*MK4S.*/", mk4s)
assert condition("nozzle_diameter[0]==0.6 or nozzle_diameter[0]<=0.4", mk4s)
assert not condition("irgendwas(1)", mk4s)

# Sperrflächen: Rahmen sperrt nur den Rand, Text-Schreibweise von Creality
frame = bed_points(["0x0", "255x0", "255x255", "0x255", "0x0", "2x2", "2x253", "253x253", "253x2", "2x2"])
assert not in_area(frame, (100, 100), (150, 150)) and in_area(frame, (1, 100), (40, 150)) and in_area(frame, (230, 230), (254.5, 254))
assert len(bed_points("0x0,260x0,260x260,0x260")) == 4 and bed_points("0x0") == [] and bed_points(None) == []
corner = bed_points(["0x0", "18x0", "18x28", "0x28"])
assert in_area(corner, (10, 10), (60, 60)) and not in_area(corner, (18, 0), (60, 60))

# Marlin mit relativer Extrusion braucht „G92 E0“ je Schicht, mit absoluter darf es nicht da sein
m = {"gcode_flavor": "marlin", "use_relative_e_distances": "1", "layer_change_gcode": ";AFTER", "printer_model": "Anycubic Vyper"}
assert repair_profiles(m, {}, []) == ["layer_change_gcode"] and m["layer_change_gcode"] == ";AFTER\nG92 E0" and m["bed_exclude_area"] == ["0x0"]
assert repair_profiles(m, {}, []) == [], "zweimal anwenden ändert nichts mehr"
m = {"gcode_flavor": "marlin", "use_relative_e_distances": "0", "before_layer_change_gcode": "A\nG92 E0\nB"}
repair_profiles(m, {}, [])
assert m["before_layer_change_gcode"] == "A\nB", m
for same in ({"gcode_flavor": "klipper", "layer_change_gcode": ""}, {"gcode_flavor": "marlin", "layer_change_gcode": "", "printer_model": "Bambu Lab X1C"}):
    same = {**same, "use_relative_e_distances": "1", "bed_exclude_area": ["0x0", "1x0", "1x1"]}
    old = dict(same)
    assert repair_profiles(same, {}, []) == [] and same == old, same

# Rückzug durch die Firmware: Wischen aus. Leere Farbe (Cubicon) stürzt nicht ab
m, f = {"use_firmware_retraction": ["1"], "wipe": ["1", "1"], "bed_exclude_area": ["0x0"]}, {"filament_wipe": ["1"], "default_filament_colour": ""}
repair_profiles(m, {}, [f])
assert m["wipe"] == ["0", "0"] and f == {"filament_wipe": ["0"], "default_filament_colour": [""]}, (m, f)
print("Herstellerprofile ok")
