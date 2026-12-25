#!/usr/bin/env python3
"""Ungültige Profilwerte (Orca-CLI Code 238/-18, Issue #57) werden vor dem Slicen korrigiert. Ohne Orca: python3 tests/cli_safe_test.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon/orca_server_beta"))
from app.slicer import cli_safe, fill_missing  # noqa: E402

w = []
m = cli_safe({"retraction_distances_when_cut": ["0"], "extruder_printable_height": "2100", "wall_loops": "3"}, w, ["0.4"])
assert m["retraction_distances_when_cut"] == ["10"], m
assert m["extruder_printable_height"] == "1000", m
assert m["wall_loops"] == "3"
f = cli_safe({"filament_flush_temp": ["nil", "250"], "filament_retraction_length": ["nil"]}, w)
assert f["filament_flush_temp"] == ["0", "250"], f
assert f["filament_retraction_length"] == ["nil"], f  # nil bei Gleitkomma-Werten mit „nullable“ ist erlaubt
p = cli_safe({"layer_height": "0.2"}, w, ["0.4", "0.6"])
assert p["bridge_line_width"] == "0.4", p
p2 = cli_safe({"layer_height": "0.2"}, [], ["0.4", "0.4"])
assert "bridge_line_width" not in p2, p2
assert any("korrigiert" in x for x in w), w
fils = [{"filament_type": ["PETG"]}, {"filament_type": ["PLA"], "additional_cooling_fan_speed": ["70"]}]
assert fill_missing(fils) == [0] and fils[0]["additional_cooling_fan_speed"] == ["0"] and fils[1]["additional_cooling_fan_speed"] == ["70"], fils
print("cli_safe ok:", w)
