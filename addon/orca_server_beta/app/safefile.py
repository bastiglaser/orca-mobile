"""Dateien so speichern und lesen, dass ein Stromausfall oder eine volle Platte den Server nicht lahmlegt.

Schreiben: erst vollständig in eine Nebendatei, dann in einem Schritt tauschen – es gibt nie eine halbe Datei.
Lesen: Ist die Datei trotzdem beschädigt, wird sie zur Seite gelegt, die Sicherung (.bak) genommen und sonst neu begonnen."""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

log = logging.getLogger("orca")


def write_text(path: Path, text: str, mode: int | None = None):
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            if mode is not None:
                os.chmod(tmp, mode)
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def write_json(path: Path, obj, mode: int | None = None, indent: int | None = None):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=indent), mode)


def read_json(path: Path, kind: type = dict):
    """Inhalt oder ein leeres kind(). Beschädigte Datei: umbenennen (…​.kaputt-Zeit), Sicherung versuchen, nie abbrechen."""
    path = Path(path)
    for p in (path, bak(path)):
        try:
            d = json.loads(p.read_text(encoding="utf-8"), parse_constant=lambda _: None)   # NaN/unendlich → leer
            if isinstance(d, kind):
                if p != path:
                    log.warning("%s aus der Sicherung wiederhergestellt", path.name)
                    write_json(path, d, 0o600)
                return d
            why = "falscher Inhalt"
        except FileNotFoundError:
            if p == path:
                return kind()   # noch nie gespeichert oder absichtlich gelöscht
            break
        except (OSError, ValueError) as ex:
            why = str(ex)
        log.error("%s ist beschädigt (%s)", p.name, why)
        try:
            p.rename(p.with_name(f"{p.name}.kaputt-{int(time.time())}"))
        except OSError:
            pass
    return kind()


def bak(path: Path) -> Path:
    return Path(path).with_name(Path(path).name + ".bak")


def backup(path: Path):
    """Aktuellen, lesbaren Stand als Sicherung ablegen."""
    path = Path(path)
    try:
        json.loads(path.read_text(encoding="utf-8"))
        tmp = path.with_name(f".{path.name}.bak.tmp")
        try:
            shutil.copy2(path, tmp)
            os.replace(tmp, bak(path))
        finally:
            tmp.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
