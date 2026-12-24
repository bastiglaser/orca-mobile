"""Eigene Filamentspulen: Restmenge führen, nach jedem Druck abziehen.

Eine Spule kann in einem Drucker eingelegt sein ({"printer": ID, "slot": 0 …}); slot = Filament-Nummer im Slice.
Welche Spulen ein Druck benutzt, wird beim Start festgehalten – wechselt man danach, stimmt der Abzug trotzdem."""
import json
import math
import re
import time
import uuid
from pathlib import Path


def _g(v, default: float) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return round(min(max(v, 0.0), 20000.0), 1) if math.isfinite(v) else default


class Spools:
    def __init__(self, data_dir: Path):
        self.file = Path(data_dir) / "spools.json"
        self.items: list[dict] = []
        if self.file.exists():
            try:
                d = json.loads(self.file.read_text(encoding="utf-8"))
                self.items = [x for x in d if isinstance(x, dict) and x.get("id")] if isinstance(d, list) else []
            except ValueError:
                pass

    def _save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    def get(self, sid: str) -> dict | None:
        return next((x for x in self.items if x["id"] == sid), None)

    def put(self, body: dict, sid: str | None = None) -> dict:
        """Spule anlegen (ohne sid) oder ändern. Im selben Fach kann nur eine stecken: die bisherige wird herausgenommen."""
        x = self.get(sid) if sid else None
        if sid and not x:
            raise LookupError("Spule nicht gefunden")
        name = str(body.get("name", (x or {}).get("name", ""))).strip()[:60]
        typ = str(body.get("type", (x or {}).get("type", ""))).strip().upper()[:20]
        if not name and not typ:
            raise ValueError("Bitte einen Namen oder das Material angeben")
        if not x:
            if len(self.items) >= 200:
                raise ValueError("Mehr als 200 Spulen sind nicht möglich")
            x = {"id": uuid.uuid4().hex[:8], "added": time.time(), "left": 1000.0, "full": 1000.0, "in": None}
            self.items.append(x)
        color = str(body.get("color", x.get("color") or "#808080"))
        x["name"], x["type"] = name or typ, typ
        x["color"] = color if len(color) == 7 and color[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in color[1:]) else "#808080"
        x["left"] = _g(body.get("left"), x["left"])
        x["full"] = max(_g(body.get("full"), x["full"]), x["left"], 1.0)
        was = x["in"]
        if "in" in body:
            w = body["in"]
            x["in"] = {"printer": str(w["printer"]), "slot": max(0, min(15, int(w.get("slot") or 0)))} if isinstance(w, dict) and w.get("printer") else None
            for o in self.items:
                if o is not x and x["in"] and o.get("in") == x["in"]:
                    o["in"], o["since"] = None, None
        # „eingelegt seit“: vom Nutzer gesetzt, sonst der Tag, an dem die Spule in dieses Fach kam
        if not x["in"]:
            x["since"] = None
        elif re.fullmatch(r"\d{4}-\d\d-\d\d", str(body.get("since") or "")):
            x["since"] = body["since"]
        elif x["in"] != was:
            x["since"] = time.strftime("%Y-%m-%d")
        self._save()
        return x

    def remove(self, sid: str):
        self.items = [x for x in self.items if x["id"] != sid]
        self._save()

    def loaded(self, pid: str) -> dict[int, dict]:
        """Eingelegte Spulen eines Druckers: {Fach: Spule}"""
        return {x["in"]["slot"]: x for x in self.items if x.get("in") and x["in"]["printer"] == pid}

    def ids(self, pid: str) -> dict[str, str]:
        return {str(k): x["id"] for k, x in self.loaded(pid).items()}

    def use(self, ids: dict[str, str], grams: list[float], part: float = 1.0) -> list[dict]:
        """Verbrauch eines Drucks abziehen (part = gedruckter Anteil). Liefert die Spulen, die sich geändert haben."""
        out = []
        for i, g in enumerate(grams):
            x = self.get(ids.get(str(i)) or "")
            if x and g > 0 and part > 0:
                x["left"] = round(max(0.0, x["left"] - float(g) * min(part, 1.0)), 1)
                out.append(x)
        if out:
            self._save()
        return out
