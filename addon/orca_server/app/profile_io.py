"""Eigene OrcaSlicer-Profile vom PC übernehmen und zurückgeben.

Import:  .orca_printer / .orca_filament / .orca_bundle / .zip (Preset-Bundle oder gezippter Orca-Ordner „user“),
         einzelne .json-Profile und Orca-Projekte (.3mf: die dort gespeicherten, geänderten Profile).
Export:  .zip mit allen eigenen Profilen – in OrcaSlicer am PC über „Datei › Importieren › Konfigurationen importieren“.

Orca speichert eigene Profile als „erbt von <Systemprofil>“ + nur die geänderten Werte – genau wie dieser Server.
Fehlt das Systemprofil (anderer Hersteller), wird der Hersteller automatisch dazugeladen.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import PurePosixPath

from . import safefile
from .profiles import ProfileStore

TYPE_DIRS = {"printer": "machine", "machine": "machine", "process": "process", "print": "process", "filament": "filament"}
ID_KEY = {"machine": "printer_settings_id", "process": "print_settings_id", "filament": "filament_settings_id"}
DROP = {"user_id", "updated_time", "setting_id", "base_id", "version", "is_custom_defined", "renamed_from", "_machine"}
MAX_FILES = 2000
MAX_UNPACKED = 200 * 1024 * 1024


def classify(d: dict, path: str = "") -> str | None:
    """Profiltyp wie in Orca: über *_settings_id, das Feld „type“ oder den Ordnernamen im Paket."""
    for t, k in ID_KEY.items():
        if k in d:
            return t
    if d.get("type") in ("machine", "printer"):
        return "machine"
    if d.get("type") in ("process", "print", "filament"):
        return {"print": "process"}.get(d["type"], d["type"])
    for part in reversed(PurePosixPath(path.replace("\\", "/")).parts[:-1]):
        if part.lower() in TYPE_DIRS:
            return TYPE_DIRS[part.lower()]
    return None


def _name(d: dict, t: str, path: str) -> str:
    n = d.get("name") or d.get(ID_KEY[t]) or PurePosixPath(path.replace("\\", "/")).stem
    return str(n[0] if isinstance(n, list) and n else n).strip()


def collect(data: bytes, filename: str) -> list[tuple[str, dict, str]]:
    """Liefert (Typ, Profil-JSON, Herkunft) aus einer hochgeladenen Datei."""
    low = filename.lower()
    out = []
    if low.endswith(".json"):
        d = json.loads(data.decode("utf-8-sig"))
        t = classify(d, filename) if isinstance(d, dict) else None
        if not t:
            raise ValueError("Unbekannter Profiltyp – ist das ein OrcaSlicer-Profil (Drucker, Filament oder Prozess)?")
        return [(t, d, filename)]
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as ex:
        raise ValueError("Datei ist kein Orca-Profilpaket (ZIP) und kein JSON-Profil") from ex
    names = z.namelist()
    if sum(i.file_size for i in z.infolist() if i.filename.lower().endswith((".json", ".config"))) > MAX_UNPACKED:
        raise ValueError("Das Paket ist entpackt zu groß")
    if "Metadata/project_settings.config" in names:
        return from_project(json.loads(z.read("Metadata/project_settings.config").decode("utf-8-sig")))
    jsons = [n for n in names if n.lower().endswith(".json") and not n.endswith("bundle_structure.json")
             and "/." not in n and not n.startswith("__MACOSX")][:MAX_FILES]
    for n in jsons:
        try:
            d = json.loads(z.read(n).decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            continue
        if not isinstance(d, dict):
            continue
        # Orca-Ordner „user“ enthält auch .info-Dateien und Systemkopien; nur echte Profile übernehmen
        t = classify(d, n)
        if t and (d.get("name") or d.get(ID_KEY[t])):
            out.append((t, d, n))
    if not out:
        raise ValueError("Im Paket wurden keine Orca-Profile gefunden")
    return out


def from_project(cfg: dict) -> list[tuple[str, dict, str]]:
    """Orca-Projekt (3MF): Profile = Name + Elternprofil + die als „geändert“ markierten Werte.
    Reihenfolge in inherits_group / different_settings_to_system: Prozess, Filament 1…n, Drucker."""
    if not isinstance(cfg, dict):
        raise ValueError("Die Einstellungen im Projekt sind beschädigt")
    fils = cfg.get("filament_settings_id") or []
    if isinstance(fils, str):
        fils = [fils]
    n = len(fils)
    inh = list(cfg.get("inherits_group") or [])
    diff = list(cfg.get("different_settings_to_system") or [])
    inh += [""] * (n + 2 - len(inh))
    diff += [""] * (n + 2 - len(diff))

    def pick(keys: str, idx: int | None = None):
        vals = {}
        for k in filter(None, keys.split(";")):
            if k not in cfg:
                continue
            v = cfg[k]
            if idx is not None and isinstance(v, list) and len(v) == n and n:
                v = [v[idx]]
            vals[k] = v
        return vals

    out = []
    if cfg.get("print_settings_id"):
        out.append(("process", {"name": cfg["print_settings_id"], "inherits": inh[0], **pick(diff[0])}, "Projekt"))
    for i, fn in enumerate(fils):
        if fn:
            out.append(("filament", {"name": fn, "inherits": inh[1 + i], **pick(diff[1 + i], i)}, "Projekt"))
    if cfg.get("printer_settings_id"):
        out.append(("machine", {"name": cfg["printer_settings_id"], "inherits": inh[n + 1], **pick(diff[n + 1])}, "Projekt"))
    return out


def import_profiles(store: ProfileStore, items: list[tuple[str, dict, str]], vendors: list[str], overwrite: bool = True) -> dict:
    """Übernimmt die Profile in den Speicher. Gibt Ergebnis + ggf. neu benötigte Hersteller zurück."""
    imported, skipped, need_vendors = [], [], []
    usable: list[tuple[str, str]] = []  # (Typ, Name) – auch schon vorhandene Systemprofile, zum Auswählen
    batch = {(t, _name(d, t, src)) for t, d, src in items}
    original = [(t, _name(d, t, src)) for t, d, src in items]
    final: dict[tuple[str, str], str] = {}
    order = {"machine": 0, "process": 1, "filament": 2}
    # Eltern vor Kindern: Profile, die von einem anderen importierten Profil erben, kommen danach
    items = sorted(items, key=lambda x: (order[x[0]], (x[0], str(x[1].get("inherits") or "")) in batch))
    seen = set()
    for t, d, src in items:
        name = _name(d, t, src)
        if not name or (t, name) in seen:
            continue
        seen.add((t, name))
        system_names = store._index[t]
        if name in system_names:
            if len([k for k in d if k not in DROP and k not in ID_KEY.values() and k not in ("name", "inherits", "from", "type", "instantiation")]) == 0 \
                    or d.get("from", "").lower() == "system" or d.get("instantiation") == "false":
                skipped.append({"type": t, "name": name, "reason": "Systemprofil – ist schon vorhanden"})
                usable.append((t, name))
                final[(t, name)] = name
                continue
            final[(t, name)] = f"{name} (PC)"
            name = f"{name} (PC)"
        inherits = str(d.get("inherits") or "")
        if inherits and inherits not in system_names and not store._user_path(t, inherits).exists() and (t, inherits) not in batch:
            v = store.find_vendor(t, inherits)
            if v:
                if v not in vendors and v not in need_vendors:
                    need_vendors.append(v)
                    store.set_vendors([*store.vendors, v])
            else:
                skipped.append({"type": t, "name": name, "reason": f"Basisprofil „{inherits}“ ist in OrcaSlicer nicht bekannt"})
                continue
        if not inherits and t == "machine" and not d.get("printable_area"):
            skipped.append({"type": t, "name": name, "reason": "unvollständig (kein Basisprofil und keine Druckfläche)"})
            continue
        vals = {k: v for k, v in d.items() if k not in DROP and k not in ID_KEY.values()
                and k not in ("name", "inherits", "from", "type", "instantiation")}
        # Kompatibilität wie in Orca behalten (Filament/Prozess passend zum Drucker anzeigen)
        cp = d.get("compatible_printers")
        machine = cp[0] if isinstance(cp, list) and cp else None
        vals.pop("compatible_printers", None)
        store.save_user(t, name, inherits, vals, machine)
        if isinstance(cp, list) and cp:
            p = store._user_path(t, name)
            data = json.loads(p.read_text(encoding="utf-8"))
            data["compatible_printers"] = cp
            safefile.write_json(p, data, indent=2)
        imported.append({"type": t, "name": name, "inherits": inherits})
        usable.append((t, name))
        final.setdefault((t, _name(d, t, src)), name)
    usable = [(t, final[(t, n)]) for t, n in original if (t, n) in final]  # Reihenfolge wie in der Datei (Slots!)
    sel = {"machine": next((n for t, n in usable if t == "machine"), None),
           "process": next((n for t, n in usable if t == "process"), None),
           "filaments": [n for t, n in usable if t == "filament"]}
    return {"imported": imported, "skipped": skipped, "vendors_added": need_vendors, "select": sel}


def export_zip(store: ProfileStore) -> tuple[bytes, int]:
    """Alle eigenen Profile als ZIP (Orca liest jedes JSON und erkennt den Typ an *_settings_id)."""
    buf = io.BytesIO()
    n = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for t, folder in (("machine", "printer"), ("process", "process"), ("filament", "filament")):
            for f in sorted((store.user_dir / t).glob("*.json")):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                except ValueError:
                    continue
                name = d.get("name") or f.stem
                out = {k: v for k, v in d.items() if not k.startswith("_") and k != "type"}
                out.update({"name": name, "from": "User", "instantiation": "true", ID_KEY[t]: name})
                if t == "machine":
                    out.setdefault("version", "2.5.0.0")
                safe = re.sub(r'[\\/:*?"<>|]', "_", name)
                z.writestr(f"{folder}/{safe}.json", json.dumps(out, ensure_ascii=False, indent=2))
                n += 1
    return buf.getvalue(), n
