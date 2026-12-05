"""Orca-Profile: System-Profile (aus der Orca-Installation) + eigene Profile (in /data).

Eigene Profile werden wie in OrcaSlicer gespeichert: "inherits" = Elternprofil,
dazu nur die geänderten Werte. Zum Slicen wird die Kette vollständig aufgelöst.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TYPES = ("machine", "process", "filament")
VENDORS = ("Elegoo", "OrcaFilamentLibrary")
META_KEYS = {"inherits", "instantiation", "setting_id", "from", "type", "name", "is_custom_defined",
             "compatible_printers", "compatible_printers_condition", "compatible_prints",
             "compatible_prints_condition", "version", "filament_id", "base_id", "renamed_from"}


class ProfileStore:
    def __init__(self, system_dir: Path, user_dir: Path):
        self.system_dir = Path(system_dir)
        self.user_dir = Path(user_dir)
        for t in TYPES:
            (self.user_dir / t).mkdir(parents=True, exist_ok=True)
        self._index: dict[str, dict[str, Path]] = {t: {} for t in TYPES}
        self._cache: dict[Path, dict] = {}
        self._load_index()

    # ------------------------------------------------------------ System
    def _load_index(self):
        for vendor in VENDORS:
            vfile = self.system_dir / f"{vendor}.json"
            if not vfile.exists():
                continue
            v = json.loads(vfile.read_text(encoding="utf-8"))
            for t, key in (("machine", "machine_list"), ("process", "process_list"), ("filament", "filament_list")):
                for e in v.get(key, []):
                    self._index[t].setdefault(e["name"], self.system_dir / vendor / e["sub_path"])

    def _read(self, path: Path) -> dict:
        if path not in self._cache:
            self._cache[path] = json.loads(path.read_text(encoding="utf-8"))
        return self._cache[path]

    def _user_path(self, t: str, name: str) -> Path:
        safe = re.sub(r'[\\/:*?"<>|]', "_", name)
        return self.user_dir / t / f"{safe}.json"

    def raw(self, t: str, name: str) -> tuple[dict, bool]:
        """(Profil-JSON, ist_system)"""
        up = self._user_path(t, name)
        if up.exists():
            return json.loads(up.read_text(encoding="utf-8")), False
        p = self._index[t].get(name)
        if p is None:
            raise KeyError(f"Profil nicht gefunden: {t}/{name}")
        return self._read(p), True

    def resolve(self, t: str, name: str) -> dict:
        chain, seen, cur = [], set(), name
        while cur:
            if cur in seen:
                break
            seen.add(cur)
            data, _ = self.raw(t, cur)
            chain.append(data)
            cur = data.get("inherits", "")
        out: dict = {}
        for data in reversed(chain):
            out.update({k: v for k, v in data.items() if k not in META_KEYS})
        return out

    # ------------------------------------------------------------ Listen
    def machine_chain(self, name: str) -> list[str]:
        """Druckerprofil + alle Elternprofile (eigene Profile erben die Kompatibilität wie in Orca)."""
        chain, cur = [], name
        while cur and cur not in chain:
            chain.append(cur)
            try:
                cur = self.raw("machine", cur)[0].get("inherits", "")
            except KeyError:
                break
        return chain

    def list(self, t: str, machine: str | None = None) -> list[dict]:
        res = []
        chain = self.machine_chain(machine) if machine else []
        for name, path in self._index[t].items():
            d = self._read(path)
            if d.get("instantiation") != "true":
                continue
            if t == "machine" and "Elegoo" not in name:
                continue
            if t != "machine" and machine and not self._compatible(d, chain, name, t):
                continue
            res.append({"name": name, "system": True})
        for f in sorted((self.user_dir / t).glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if t != "machine" and machine:
                base_machine = d.get("_machine")
                if base_machine and not set(self.machine_chain(base_machine)) & set(chain):
                    continue
            res.append({"name": d.get("name", f.stem), "system": False, "inherits": d.get("inherits", "")})
        return res

    def _inherited(self, t: str, d: dict, key: str):
        seen = set()
        while d is not None:
            if d.get(key):
                return d[key]
            parent = d.get("inherits")
            if not parent or parent in seen or parent not in self._index[t]:
                return None
            seen.add(parent)
            d = self._read(self._index[t][parent])
        return None

    def _compatible(self, d: dict, chain: list[str], name: str, t: str) -> bool:
        cp = self._inherited(t, d, "compatible_printers")
        if cp:
            return any(m in cp for m in chain)
        if t == "filament":
            # Bibliothek: nur generische Filamente anbieten, sonst wird die Liste riesig
            return name.startswith("Generic") or name.startswith("Elegoo")
        return "Elegoo" in name

    # ------------------------------------------------------------ Eigene Profile
    def save_user(self, t: str, name: str, inherits: str, values: dict, machine: str | None = None) -> dict:
        """Speichert nur die Werte, die vom Elternprofil abweichen (wie Orca)."""
        if name in self._index[t]:
            raise ValueError("Name ist bereits ein Systemprofil – bitte anderen Namen wählen.")
        parent = self.resolve(t, inherits) if inherits else {}
        diff = {k: v for k, v in values.items() if k not in META_KEYS and parent.get(k) != v}
        data = {"type": t, "name": name, "inherits": inherits, "from": "User", "instantiation": "true", **diff}
        if machine and t != "machine":
            data["_machine"] = machine
        self._user_path(t, name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def delete_user(self, t: str, name: str):
        p = self._user_path(t, name)
        if not p.exists():
            raise KeyError("Nur eigene Profile können gelöscht werden.")
        p.unlink()

    def detail(self, t: str, name: str) -> dict:
        data, system = self.raw(t, name)
        inherits = data.get("inherits", "")
        own = {k: v for k, v in data.items() if k not in META_KEYS and not k.startswith("_")}
        return {"type": t, "name": name, "system": system, "inherits": inherits,
                "values": self.resolve(t, name), "own": own}

    # ------------------------------------------------------------ Für die CLI
    def flattened(self, t: str, name: str, overrides: dict | None = None) -> dict:
        cfg = self.resolve(t, name)
        cfg = {k: v for k, v in cfg.items() if not k.startswith("_")}
        if overrides:
            for k, v in overrides.items():
                base = cfg.get(k)
                if isinstance(base, list) and not isinstance(v, list):
                    v = [v] * max(1, len(base))
                elif base is not None and not isinstance(base, list) and isinstance(v, list):
                    v = v[0] if v else ""
                cfg[k] = v
        cfg.update({"type": t, "name": f"{name}", "from": "User", "inherits": "",
                    "compatible_printers": [], "compatible_printers_condition": "",
                    "compatible_prints": [], "compatible_prints_condition": ""})
        if t == "process":
            cfg.setdefault("print_settings_id", name)
        elif t == "filament":
            cfg.setdefault("filament_settings_id", [name])
        elif t == "machine":
            cfg.setdefault("printer_settings_id", name)
        return cfg
