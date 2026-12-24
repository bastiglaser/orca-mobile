"""Nachgestellte Mini-Profile (Elegoo CC) für lokale Tests ohne OrcaSlicer."""
import json
import tempfile
from pathlib import Path

T = Path(tempfile.mkdtemp())
M = "Elegoo Centauri Carbon 0.4 nozzle"


def profiles():
    v = T / "prof/Elegoo"
    for d in ("machine", "process", "filament"):
        (v / d).mkdir(parents=True)
    idx = {"name": "Elegoo", "machine_list": [], "process_list": [], "filament_list": []}

    def add(t, name, vals):
        fn = f"{t}/{len(idx[t + '_list'])}.json"
        extra = {} if t == "machine" else {"compatible_printers": [M]}
        (v / fn).write_text(json.dumps({"name": name, "type": t, "instantiation": "true", **extra, **vals}))
        idx[t + "_list"].append({"name": name, "sub_path": fn})
    add("machine", M, {"printer_model": "Elegoo Centauri Carbon", "nozzle_diameter": ["0.4"], "printable_height": "256",
                       "printable_area": ["0x0", "256x0", "256x256", "0x256"]})
    for n, h in (("0.20mm Standard", "0.2"), ("0.12mm Fine", "0.12"), ("0.28mm Draft", "0.28"), ("0.20mm Strength", "0.2")):
        add("process", f"{n} @Elegoo CC 0.4 nozzle", {"layer_height": h, "wall_loops": "2", "sparse_infill_density": "15%",
                                                     "brim_type": "no_brim", "enable_support": "0"})
    for n, t, temp, lo, hi, bed in (("Elegoo PLA @ECC", "PLA", 210, 190, 230, 60), ("Elegoo PETG @ECC", "PETG", 240, 230, 260, 70),
                                    ("Elegoo ABS @ECC", "ABS", 260, 240, 280, 100)):
        add("filament", n, {"filament_type": [t], "nozzle_temperature": [str(temp)], "nozzle_temperature_range_low": [str(lo)],
                            "nozzle_temperature_range_high": [str(hi)], "textured_plate_temp": [str(bed)], "hot_plate_temp": [str(bed)],
                            "cool_plate_temp": ["35" if t == "PLA" else "0"]})
    (T / "prof/Elegoo.json").write_text(json.dumps(idx))
