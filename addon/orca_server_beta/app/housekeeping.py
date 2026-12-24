"""Ressourcen schonen: Modelle nur bei Bedarf im RAM, alte Aufträge/Modelle automatisch aufräumen."""
from __future__ import annotations

import re

import ctypes
import json
import os
import shutil
import time
from collections import OrderedDict
from pathlib import Path

from . import meshes


def release_memory():
    """Gibt freigegebenen Speicher an das System zurück (glibc hält ihn sonst oft fest)."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


class ModelStore:
    """Wie ein dict id -> Mesh, hält aber nur die zuletzt benutzten Modelle im Speicher.
    Alles andere liegt nur als Datei unter /data/models und wird beim Zugriff nachgeladen."""

    def __init__(self, folder: Path, size: int = 6):
        self.dir, self.size = Path(folder), size
        self.cache: OrderedDict[str, meshes.Mesh] = OrderedDict()
        self.temp: OrderedDict[str, meshes.Mesh] = OrderedDict()  # Kalibriermodelle (nicht auf Platte gespeichert)

    def _load(self, mid: str) -> meshes.Mesh | None:
        meta_p = self.dir / f"{mid}.json"
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            m = meshes.load_stl((self.dir / f"{mid}.stl").read_bytes(), meta["name"])[0]
        except (OSError, ValueError, KeyError, IndexError):
            return None
        # STL-Laden fasst Punkte zusammen, die Dreiecks-Reihenfolge bleibt -> Bemalung passt
        for layer in ("paint", "supports", "seam"):
            lf = self.dir / f"{mid}.{layer}"
            try:
                lst = json.loads(lf.read_text()) if lf.exists() else None
            except (OSError, ValueError):   # beschädigt: Modell ohne diese Bemalung laden
                lst = None
            if isinstance(lst, list) and len(lst) == len(m.faces):
                setattr(m, layer, lst)
        m.extruder = int(meta.get("extruder", 1))
        return m

    def touch(self, mid: str):
        """Merkt die letzte Nutzung (Dateizeit), damit das Aufräumen benutzte Modelle behält."""
        try:
            os.utime(self.dir / f"{mid}.json")
        except OSError:
            pass

    def _trim(self):
        while len(self.cache) > self.size:
            self.cache.popitem(last=False)
        while len(self.temp) > 20:
            self.temp.popitem(last=False)

    def get(self, mid: str, default=None):
        if not isinstance(mid, str) or not re.fullmatch(r"[0-9A-Za-z_]{1,40}", mid):
            return default
        if mid in self.temp:
            return self.temp[mid]
        if mid in self.cache:
            self.cache.move_to_end(mid)
            return self.cache[mid]
        m = self._load(mid)
        if m is None:
            return default
        self.cache[mid] = m
        self.touch(mid)
        self._trim()
        return m

    def __getitem__(self, mid: str):
        m = self.get(mid)
        if m is None:
            raise KeyError(mid)
        return m

    def __contains__(self, mid: str) -> bool:
        if not isinstance(mid, str) or not re.fullmatch(r"[0-9A-Za-z_]{1,40}", mid):
            return False  # nur echte Modell-IDs (kein Pfad-Ausbruch über die Adresse)
        return mid in self.temp or mid in self.cache or (self.dir / f"{mid}.json").exists()

    def __setitem__(self, mid: str, m):
        (self.temp if mid.startswith("calib_") else self.cache)[mid] = m
        self._trim()

    def pop(self, mid: str, default=None):
        return self.temp.pop(mid, None) or self.cache.pop(mid, default)


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    n = 0
    for f in p.rglob("*"):
        try:
            n += f.stat().st_size if f.is_file() else 0
        except OSError:   # inzwischen gelöscht
            pass
    return n


def storage_info(data: Path, slicer, models_dir: Path) -> dict:
    jobs = [j.folder for j in slicer.jobs.values()]
    model_files = list(models_dir.glob("*.json"))
    return {
        "jobs": len(jobs), "jobs_mb": round(sum(_size(f) for f in jobs if f.exists()) / 1048576, 1),
        "models": len(model_files), "models_mb": round(sum(_size(f) for f in models_dir.iterdir() if f.is_file()) / 1048576, 1),
        "total_mb": round(_size(data) / 1048576, 1),
    }


def cleanup(slicer, queue, models: ModelStore, state: dict, keep_days: float, everything: bool = False) -> dict:
    """Löscht Aufträge, die älter als keep_days sind (oder alle bei everything=True), außer sie stehen
    noch in der Warteschlange. Modelle werden gelöscht, wenn sie nicht auf einer Platte liegen und
    länger als keep_days (mind. 7 Tage) nicht benutzt wurden – bei everything=True sofort."""
    now = time.time()
    active = {i["job"] for i in queue.items if i.get("status") in ("wartet", "startet", "druckt")}
    newest = sorted(slicer.jobs.values(), key=lambda j: -j.created)[:3]  # die letzten drei immer behalten
    keep_jobs = active | {j.id for j in newest}
    removed_jobs = 0
    for j in list(slicer.jobs.values()):
        if j.id in keep_jobs or j.status in ("wartend", "slicen"):
            continue
        if everything or now - j.created > keep_days * 86400:
            slicer.delete(j.id)
            removed_jobs += 1
    on_plate = {o.get("id") for o in state.get("plate") or [] if isinstance(o, dict)}
    model_age = 0 if everything else max(7.0, keep_days) * 86400
    removed_models = 0
    for meta in list(models.dir.glob("*.json")):
        mid = meta.stem
        if mid in on_plate:
            continue
        try:
            age = now - meta.stat().st_mtime
        except OSError:
            continue
        if age >= model_age:
            models.pop(mid, None)
            for ext in ("stl", "json", "paint", "supports", "seam"):
                (models.dir / f"{mid}.{ext}").unlink(missing_ok=True)
            removed_models += 1
    # Reste eines Stromausfalls mitten im Speichern (halbe Nebendateien, Modell ohne Beschreibung)
    left = [f for d in (models.dir.parent, *(p for p in models.dir.parent.iterdir() if p.is_dir())) for f in d.glob(".*.tmp")]
    left += [f for f in models.dir.iterdir() if f.suffix in (".stl", ".paint", ".supports", ".seam") and not f.with_suffix(".json").exists()]
    for f in left:
        try:
            if now - f.stat().st_mtime > 3600:
                f.unlink()
        except OSError:
            pass
    release_memory()
    return {"jobs": removed_jobs, "models": removed_models}


def slim_job(folder: Path):
    """Nach erfolgreichem Slicen nur behalten, was gebraucht wird: G-Code, Vorschau, job.json."""
    for name in ("plate.3mf", "machine.json", "process.json"):
        (folder / name).unlink(missing_ok=True)
    for f in folder.glob("filament_*.json"):
        f.unlink(missing_ok=True)
    shutil.rmtree(folder / "out", ignore_errors=True)
