"""Druck-Warteschlange mit manueller Freigabe, Verlauf/Verbrauch und HA-Benachrichtigungen.

Sicherheitsregel: Es wird NIE automatisch gedruckt. Jeder Start (auch der nächste Auftrag der
Warteschlange) braucht die Bestätigung „Platte ist leer“ in der App – nach Blick auf die Kamera.
"""
from __future__ import annotations

import asyncio
import contextlib
import gzip
import io
import json
import logging
import os
import re
import time
import uuid
import zlib
from pathlib import Path

import httpx

from . import safefile
from .slicer import PLATE_KEYS

IDLE_CODES = {0, 8, 9}          # Bereit, Gestoppt, Fertig
FIRST_LAYER = range(2, 9)       # sobald eine dieser Schichten läuft, ist die erste fertig
PRINTING = 13
START_LOST = 120   # so lange nach dem Startbefehl darf der Drucker noch „bereit“ melden (s)
RUNNING = {5, 6, 7, 12, 13, 15, 16}   # sicher ein echter Druck (ohne Zwischenschritte, die auch beim Hochladen vorkommen können)
START_LAG = 20   # s: so lange kann es dauern, bis der Drucker einen angenommenen Start selbst meldet
DISPLAY = "am Drucker gestartet"
BUSY_CODES = {1, 2, 5, 6, 7, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22}


log = logging.getLogger("orca")


# Werte, an denen die Vorschläge nach einem misslungenen Druck drehen (static/rate.js)
USED_FIL = ("filament_type", "nozzle_temperature", "nozzle_temperature_range_low", "nozzle_temperature_range_high", "filament_max_volumetric_speed")
USED_PROC = ("brim_type", "outer_wall_speed", "support_top_z_distance", "elefant_foot_compensation", "top_shell_layers", "enable_support", "layer_height", "outer_wall_line_width")


PROBLEMS = ("", "faeden", "loest", "rau", "luecken", "bricht", "stuetzen", "oben", "fuss", "anders")


def flow_peak(proc: dict, nozzle: float) -> float | None:
    """Größter Materialfluss (mm³/s), den die eingestellten Tempi überhaupt verlangen. Eine Grenze darüber bewirkt nichts."""
    def val(k, whole=0.0):
        x = proc.get(k)
        s = str((x[0] if x else "") if isinstance(x, list) else x or 0)
        return float(s[:-1]) / 100 * whole if s.endswith("%") else float(s)
    try:
        h, base = val("layer_height"), val("line_width", nozzle) or nozzle * 1.05
        kinds = ["outer_wall", "inner_wall", "internal_solid_infill", "top_surface"] + ["sparse_infill"] * (val("sparse_infill_density", 1) > 0)
        return round(max(val(k + "_speed") * h * ((val(k + "_line_width", nozzle) or base) - h * 0.215) for k in kinds), 1) or None
    except ValueError:
        return None


def used_values(folder, grams, fil_i: int | None = None) -> dict:
    """Mit welchen Werten wurde dieser Auftrag gedruckt? Aus dem gemerkten Stand des Slice; {} = nicht mehr da.
    fil_i: welches Filament das Problem hatte (sonst das, aus dem das meiste gedruckt ist)."""
    try:
        with gzip.open(folder / "settings.json.gz") as f:
            v = json.load(f)
        g = [float(x or 0) for x in grams or []]
        i = fil_i if fil_i is not None and 0 <= fil_i < len(g) and g[fil_i] > 0 else g.index(max(g)) if g else 0
        one = lambda x: str((x[0] if x else "") if isinstance(x, list) else x)  # noqa: E731
        fil = v["values"]["filaments"][min(i, len(v["values"]["filaments"]) - 1)]
        names = v["sel"].get("filaments") or [{}]
        out = {"filament_name": str(names[min(i, len(names) - 1)].get("name") or "")} | {k: one(fil[k]) for k in USED_FIL if k in fil} | {k: one(v["values"]["process"][k]) for k in USED_PROC if k in v["values"]["process"]}
        peak = flow_peak(v["values"]["process"], float(one((v["values"].get("machine") or {}).get("nozzle_diameter") or "0.4")))
        out |= {"flow_peak": str(peak)} if peak else {}
        bed = PLATE_KEYS.get(v["sel"].get("bed_type"))
        return out | ({"bed_key": bed, "bed": one(fil[bed])} if bed and bed in fil else {}) | {"filament_type": out.get("filament_type", "").upper()}
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, EOFError, zlib.error):
        return {}


def base_name(f: str | None) -> str:
    return str(f or "").rsplit("/", 1)[-1]


class PrintQueue:
    def __init__(self, data_dir: Path, printer, slicer, options_file: Path):
        self.file = Path(data_dir) / "queue.json"
        self.hist_file = Path(data_dir) / "history.json"
        self.data_dir = Path(data_dir)
        self.printer, self.slicer, self.options_file = printer, slicer, options_file  # printer = PrinterHub
        self.items: list[dict] = []
        # je Drucker: awaiting_clear (Druck fertig -> Platte abräumen + bestätigen), current (Eintrag, der druckt), note
        self.pst: dict[str, dict] = {}
        self.history: list[dict] = []
        self._armed: set[str] = set()       # Drucker, deren erste Schicht gerade läuft
        self.media = Path(os.environ.get("MEDIA_DIR", "/media"))
        self.snap = self.snapshot           # main.py setzt hier die Fassung, die das Live-Bild mitnutzt
        self.first_layer_on = lambda: True
        self.done_photo_on = lambda: True
        self.notify_to = lambda: ""        # in der App gewähltes Handy; leer = Add-on-Option notify_service
        self.light_wait = 2.0              # Sekunden, bis das Kamerabild nach dem Einschalten des Lichts hell ist
        self.spools = None                  # main.py setzt hier die Spulenverwaltung
        self._done: dict[str, float] = {}   # Drucker → gedruckter Anteil (0–1), solange er druckt
        self._on: dict[str, dict] = {}      # Drucker → {at, spools} beim Beginn des laufenden Drucks
        self._starting: set[str] = set()    # Drucker, bei denen gerade ein Start läuft (Upload dauert) → kein zweiter
        self._recent: dict[str, float] = {}  # Drucker → Zeitpunkt des letzten Starts, bis der Drucker selbst „druckt“ meldet
        self._boot = time.time()
        self._bg: set = set()               # laufende Nebenaufgaben (sonst räumt Python sie weg)
        self._load()

    # ------------------------------------------------------------ je Drucker
    def pid(self, pid: str | None = None) -> str:
        return pid or self.printer.active or "drucker"

    def ps(self, pid: str | None = None) -> dict:
        return self.pst.setdefault(self.pid(pid), {"awaiting_clear": False, "current": None, "note": ""})

    def ref_file(self, pid: str | None = None) -> Path:
        f = self.data_dir / f"plate_reference_{self.pid(pid)}.jpg"
        old = self.data_dir / "plate_reference.jpg"  # ältere Version: ein Drucker
        if not f.exists() and old.exists():
            old.rename(f)
        return f

    def _mine(self, item: dict, pid: str | None) -> bool:
        return (item.get("printer") or self.pid(None)) == self.pid(pid)

    # ------------------------------------------------------------ Speicher
    def _load(self):
        d = safefile.read_json(self.file)
        if d:
            self.items = [i for i in d.get("items") or [] if isinstance(i, dict) and i.get("id") and i.get("job") and i.get("status")]
            self.pst = {k: {"awaiting_clear": False, "current": None, "note": ""} | v for k, v in (d.get("printers") or {}).items() if isinstance(v, dict)}
            for i in self.items:
                if i["status"] == "startet":   # Neustart mitten im Hochladen: gedruckt wird nichts, wieder einreihen
                    i["status"] = "wartet"
            if "awaiting_clear" in d:  # ältere Version: ein Drucker
                self._legacy = {"awaiting_clear": d.get("awaiting_clear", False), "current": d.get("current"), "note": ""}
        self.history = [h for h in safefile.read_json(self.hist_file, list) if isinstance(h, dict)]

    def _save(self):
        try:
            safefile.write_json(self.file, {"items": self.items, "printers": self.pst})
            safefile.write_json(self.hist_file, self.history[-500:])
        except OSError as ex:   # Platte voll: weiterarbeiten (Meldungen, Heizung aus, Druckende), nur nicht gespeichert
            log.error("Warteschlange/Verlauf nicht gespeichert: %s", ex)

    def is_starting(self, pid: str | None = None) -> bool:
        """Läuft gerade ein Start – oder wurde eben gestartet und der Drucker meldet es noch nicht (einige Sekunden)?"""
        pid = self.pid(pid)
        if pid in self._starting:
            return True
        at = self._recent.get(pid)
        if at is None:
            return False
        if time.monotonic() - at > START_LAG or self.printer.get(pid).summary().get("state_code") in BUSY_CODES:
            self._recent.pop(pid, None)
            return False
        return True

    def started(self, pid: str | None = None):
        self._recent[self.pid(pid)] = time.monotonic()

    def still_free(self, pid: str | None = None):
        """Direkt vor dem Startbefehl: Hat beim Hochladen jemand am Drucker etwas anderes gestartet?"""
        if self.printer.get(pid).summary().get("state_code") in RUNNING:
            raise ValueError("Am Drucker läuft inzwischen ein anderer Druck. Die Datei ist hochgeladen, gestartet wurde nichts.")

    @contextlib.contextmanager
    def starting(self, pid: str | None = None, on: bool = True):
        """Solange ein Start läuft (Hochladen dauert), keinen zweiten annehmen – z. B. bei Doppeltipp oder zwei Geräten."""
        pid = self.pid(pid)
        if on and self.is_starting(pid):
            raise ValueError("Es wird gerade schon ein Druck gestartet – bitte kurz warten.")
        if on:
            self._starting.add(pid)
        try:
            yield
        finally:
            if on:
                self._starting.discard(pid)

    def adopt_legacy(self):
        """Einträge ohne Drucker (ältere Version) dem aktiven Drucker zuordnen."""
        leg = getattr(self, "_legacy", None)
        if leg and self.printer.active:
            self.pst.setdefault(self.printer.active, leg)
            self._legacy = None
        for i in self.items:
            i.setdefault("printer", self.printer.active)

    def state(self, pid: str | None = None) -> dict:
        p = self.ps(pid)
        return {"items": [i for i in self.items if self._mine(i, pid)], "awaiting_clear": p["awaiting_clear"],
                "current": p["current"], "note": p["note"], "has_reference": self.ref_file(pid).exists(),
                "first_layer": p.get("first_layer"), "again": self.again(pid) if p["awaiting_clear"] or self._just_cleared(pid) else None, "last": self.again(pid, True),
                "rate": self.rate_state(pid), "rated": self.rated(pid), "printer": self.pid(pid),
                "others": {k: len([i for i in self.items if i.get("printer") == k and i["status"] == "wartet"])
                           for k in self.printer.devices if k != self.pid(pid)}}

    def again(self, pid: str | None = None, only_orca: bool = False) -> dict | None:
        """Letzter Druck dieses Druckers, wenn sein Slice noch da ist (für „Nochmal drucken“)."""
        h = next((h for h in reversed(self.history) if (h.get("printer") or self.pid(pid)) == self.pid(pid) and not (only_orca and h.get("source") == DISPLAY)), None)
        j = h and self.slicer.jobs.get(h.get("job"))
        r = (h or {}).get("rating")
        bad = {"problem": str(r.get("problem")), "used": r["used"]} if isinstance(r, dict) and not r.get("ok") and r.get("problem") and isinstance(r.get("used"), dict) else None
        return {"job": j.id, "name": j.name} | ({"bad": bad} if bad else {}) if j and j.status == "fertig" else None

    # ------------------------------------------------------------ Bedienung
    def add(self, job_ids: list[str], pid: str | None = None):
        for jid in job_ids:
            j = self.slicer.jobs.get(jid)
            if not j or j.status != "fertig":
                raise ValueError("Nur fertig geslicte Aufträge können in die Warteschlange")
            self.items.append({"id": uuid.uuid4().hex[:8], "job": jid, "name": j.name, "printer": self.pid(pid),
                               "plate": j.result.get("plate"), "quick": j.result.get("quick", ""), "warnings": len(j.result.get("warnings") or []),
                               "status": "wartet", "added": time.time()})
        self._save()

    def renamed(self, jid: str, name: str):
        """Slice umbenannt: Warteschlange und Verlauf zeigen denselben Namen."""
        for x in (*self.items, *self.history):
            if x.get("job") == jid:
                x["name"] = name
        self._save()

    def remove(self, qid: str):
        self.items = [i for i in self.items if not (i["id"] == qid and i["status"] != "druckt")]
        self._save()

    def move(self, qid: str, delta: int):
        idx = next((k for k, i in enumerate(self.items) if i["id"] == qid), None)
        if idx is None:
            return
        # nur unter den Aufträgen desselben Druckers verschieben – die anderen sieht man in der Liste nicht
        slots = [k for k, i in enumerate(self.items) if i.get("printer") == self.items[idx].get("printer")]
        own = [self.items[k] for k in slots]
        at = slots.index(idx)
        own.insert(max(0, min(len(own) - 1, at + delta)), own.pop(at))
        for k, i in zip(slots, own):
            self.items[k] = i
        self._save()

    def printer_idle(self, pid: str | None = None) -> bool:
        s = self.printer.get(pid).summary()
        if not s["connected"]:
            return False
        code = s["state_code"]
        cur = s.get("current_status") or [0]
        return (code in IDLE_CODES or code is None) and not any(cur)

    async def confirm_and_start(self, start_fn, plate_checked: bool, pid: str | None = None) -> dict:
        """„Platte ist leer – weiter“: startet den nächsten wartenden Auftrag dieses Druckers (nur nach Bestätigung)."""
        pid = self.pid(pid)
        if plate_checked is not True:
            raise ValueError("Bitte bestätigen, dass die Druckplatte leer ist.")
        if not self.printer.get(pid).connected:
            raise ValueError("Drucker ist nicht verbunden.")
        if not self.printer_idle(pid):
            raise ValueError("Der Drucker ist noch beschäftigt.")
        with self.starting(pid):
            return await self._start_next(start_fn, pid)

    async def _start_next(self, start_fn, pid: str) -> dict:
        self.ps(pid)["awaiting_clear"] = False
        nxt = next((i for i in self.items if i["status"] == "wartet" and self._mine(i, pid)), None)
        if not nxt:
            self._save()
            return {"started": None}
        nxt["status"] = "startet"
        self._save()
        try:
            await start_fn(nxt["job"], pid)
        except Exception as ex:  # noqa: BLE001
            nxt["status"] = "wartet"
            self._save()
            raise RuntimeError(str(ex)) from ex
        nxt["status"], nxt["started"] = "druckt", time.time()
        self.ps(pid)["current"] = nxt["id"]
        self._save()
        return {"started": nxt}

    def log_start(self, job, source: str, pid: str | None = None, file: str = ""):
        r = job.result or {}
        self.history.append({"id": uuid.uuid4().hex[:8], "job": job.id, "name": job.name, "started": time.time(),
                             "printer": self.pid(pid),
                             "grams": r.get("grams") or [], "cost": r.get("cost"), "filaments": r.get("filaments") or [],
                             "time": (r.get("stats") or {}).get("estimated printing time (normal mode)"),
                             "result": "druckt", "source": source, "file": file,
                             "spools": self.spools.ids(self.pid(pid)) if self.spools else {}})
        self._done.pop(self.pid(pid), None)
        self.ps(pid)["awaiting_clear"] = False
        self.ps(pid).pop("rate", None)
        self.ps(pid).pop("cleared_at", None)
        self._save()

    def stats(self) -> dict:
        per = {}
        total_g = total_c = 0.0
        done = [h for h in self.history if h.get("result") in ("fertig", "druckt")]
        for h in self.history:
            if h.get("result") not in ("fertig", "druckt", "abgebrochen"):
                continue
            part = 1.0 if h["result"] != "abgebrochen" else h["part"] if isinstance(h.get("part"), (int, float)) else 0.0   # Abbruch: nur das Gedruckte
            for k, g in enumerate(h.get("grams") or []):
                g = float(g) * part
                fl = (h.get("filaments") or [{}])[min(k, len(h.get("filaments") or [{}]) - 1)] if h.get("filaments") else {}
                name = fl.get("name", "?")
                per[name] = per.get(name, 0) + float(g)
                total_g += float(g)
            total_c += float(h.get("cost") or 0) * part
        kwh = [h for h in self.history if h.get("kwh") is not None]
        return {"kwh": round(sum(h["kwh"] for h in kwh), 2) if kwh else None,
                "kwh_cost": round(sum(h.get("kwh_cost") or 0 for h in kwh), 2) if kwh else None,
                "prints": len(done), "failed": len([h for h in self.history if h.get("result") == "abgebrochen"]),
                "grams": round(total_g, 1), "cost": round(total_c, 2),
                "per_filament": [{"name": n, "grams": round(g, 1)} for n, g in sorted(per.items(), key=lambda x: -x[1])],
                "history": [h | {"again": getattr(self.slicer.jobs.get(h.get("job")), "status", "") == "fertig"} for h in reversed(self.history[-50:])]}

    # ------------------------------------------------------------ Überwachung
    def _first_layer(self, pid: str, s: dict) -> bool:
        """True genau einmal je Druck, wenn die erste Schicht fertig ist. Scharf erst, wenn Schicht 0/1 wirklich gesehen wurde:
        So meldet sich nach einem Neustart mitten im Druck nichts, und die alte Schichtzahl des letzten Drucks zählt nicht."""
        if s["state_code"] not in BUSY_CODES:
            self._armed.discard(pid)
            self.ps(pid).pop("first_layer", None)
            return False
        lay = s.get("layer")
        if not isinstance(lay, (int, float)):
            return False
        if lay <= 1:
            self._armed.add(pid)
        elif pid in self._armed and s["state_code"] == PRINTING:
            self._armed.discard(pid)
            return lay in FIRST_LAYER and (s.get("layers") or 99) > 5
        return False

    async def _first_layer_done(self, pid: str, s: dict):
        if not self.first_layer_on():
            return
        self.ps(pid)["first_layer"] = {"at": time.time(), "file": s.get("filename") or ""}
        img = ""
        try:
            if self._service().startswith("notify.mobile_app_"):  # nur dort kann HA das Bild anzeigen
                img = self._share_image(pid, await asyncio.wait_for(self.snap(pid), 20))
        except Exception:  # noqa: BLE001 – ohne Kamera kommt die Meldung ohne Bild
            pass
        await self.notify("Erste Schicht fertig", f"{self.label(pid)}: {s.get('filename') or 'Druck'} – haftet alles? "
                          "Wenn nicht, in Orca Mobile unter „Gerät“ stoppen.", img)

    async def photo(self, pid: str) -> str:
        """Kamerabild für die Handy-Meldung, leer ohne Kamera oder wenn der Dienst kein Bild zeigen kann.
        Ist das Licht des Druckers aus, geht es kurz an und danach wieder aus."""
        if not self._service().startswith("notify.mobile_app_"):  # nur dort kann HA das Bild anzeigen
            return ""
        dev, lit = None, False
        try:
            dev = self.printer.get(pid)
            if hasattr(dev, "light_on") and dev.light_on() is False:
                lit = True
                await asyncio.wait_for(dev.set_light(True), 12)
                await asyncio.sleep(self.light_wait)
        except Exception as ex:  # noqa: BLE001 – dann eben ohne Licht
            log.info("Licht für das Foto nicht eingeschaltet: %r", ex)
        try:
            return self._share_image(pid, await asyncio.wait_for(self.snap(pid), 20), "druckende")
        except Exception as ex:  # noqa: BLE001 – ohne Kamera kommt die Meldung ohne Bild
            log.info("Kein Foto für die Meldung: %r", ex)
            return ""
        finally:
            if lit:
                try:
                    await asyncio.wait_for(dev.set_light(False), 12)
                except Exception:  # noqa: BLE001
                    pass

    async def _notify_end(self, pid: str, title: str, message: str):
        await self.notify(title, message, await self.photo(pid))

    def _share_image(self, pid: str, jpg: bytes, kind: str = "erste-schicht") -> str:
        """Bild für die Handy-Meldung ablegen. HA liefert /media nur an angemeldete Geräte aus. Alte eigene Bilder fallen weg."""
        folder = self.media / "orca_mobile"
        folder.mkdir(parents=True, exist_ok=True)
        key = "".join(ch if ch.isalnum() else "-" for ch in pid)
        for old in folder.glob(f"{kind}-{key}-*.jpg"):
            old.unlink(missing_ok=True)
        name = f"{kind}-{key}-{int(time.time())}.jpg"
        (folder / name).write_bytes(jpg)
        return f"/media/local/orca_mobile/{name}"

    def _first_layer_old(self, pid: str, s: dict, now: float | None = None):
        """Unbeantwortete Frage zur ersten Schicht zurückziehen: nach 10 min und 5 Schichten, spätestens zur Hälfte des Drucks."""
        q = self.ps(pid).get("first_layer")
        if q and ((now or time.time()) - q["at"] > 600 and (s.get("layer") or 0) >= 6 or (self.part_done(s) or 0) >= .5):
            self.first_layer_seen(pid)

    def cleared(self, pid: str | None = None):
        """„Platte ist leer“: nur die Erinnerung abhaken. Vor dem nächsten Druck wird trotzdem gefragt."""
        if self.ps(pid)["awaiting_clear"]:
            self.ps(pid)["cleared_at"] = time.time()
        self.ps(pid)["awaiting_clear"] = False
        self._save()

    def _just_cleared(self, pid: str | None = None) -> bool:
        """Platte vor Kurzem abgehakt und seitdem nichts gedruckt: Bewerten und „Nochmal drucken“ bleiben noch erreichbar."""
        at = self.ps(pid).get("cleared_at")
        return isinstance(at, (int, float)) and time.time() - at < 2 * 3600

    # ------------------------------------------------------------ Bewertung „Wie ist der Druck geworden?“
    def rate(self, pid: str | None, hid: str, ok: bool | None, problem: str = "", fil: int | None = None):
        """Bewertung am Verlaufseintrag merken. Dazu die Werte, mit denen gedruckt wurde: Daraus macht die App den Vorschlag
        für den nächsten Slice. ok=None nimmt die Bewertung zurück."""
        h = next((h for h in reversed(self.history) if h.get("id") == hid and (h.get("printer") or self.pid(pid)) == self.pid(pid)
                  and h.get("result") in ("fertig", "abgebrochen")), None)
        if not h:
            raise ValueError("Diesen Druck gibt es im Verlauf nicht mehr")
        if ok is None:
            h.pop("rating", None)
        else:
            folder, g = self.slicer.jobs_dir / str(h.get("job")), h.get("grams") or []
            h["rating"] = {"ok": ok, "problem": "" if ok else problem, "at": time.time(), "used": used_values(folder, g, fil)
                           or (h.get("rating") or {}).get("used") or {}}
            if problem and not ok:   # mehrere Filamente: Die App lässt wählen, welches das Problem hatte
                names = {used_values(folder, g, i).get("filament_name"): i for i in reversed(range(len(g))) if isinstance(g[i], (int, float)) and g[i] > 0}
                if len(names) > 1:
                    h["rating"]["fils"] = sorted(([i, n] for n, i in names.items() if n), key=lambda x: x[0])
        self._save()

    def rated(self, pid: str | None = None) -> list[dict]:
        """Je Filament die letzte Bewertung an diesem Drucker: ein offenes Problem oder das, was dagegen geholfen hat."""
        out: dict[str, dict] = {}
        for h in reversed(self.history):
            r = h.get("rating")
            if not isinstance(r, dict) or not isinstance(r.get("used"), dict) or (h.get("printer") or self.pid(pid)) != self.pid(pid):
                continue
            kind = str(r["used"].get("filament_name") or "")
            if not kind or (kind in out and "problem" in out[kind]):
                continue
            if r.get("ok"):
                out.setdefault(kind, {"filament": kind, "good": r["used"]})
            else:   # nach einem guten Druck: das Problem davor, damit die Lösung nicht wieder verloren geht
                out.setdefault(kind, {"filament": kind})
                out[kind] |= {"problem": str(r.get("problem") or ""), "name": str(h.get("name") or ""), "used": r["used"]}
        return [x for x in out.values() if x.get("problem")]

    def rate_state(self, pid: str | None = None) -> dict | None:
        """Der gerade beendete Druck: bis die Platte abgehakt ist, unbewertet noch zwei Stunden danach."""
        hid = self.ps(pid).get("rate")
        h = next((h for h in reversed(self.history) if h.get("id") == hid), None) if hid and (self.ps(pid)["awaiting_clear"] or self._just_cleared(pid)) else None
        r = (h or {}).get("rating")
        if h and not self.ps(pid)["awaiting_clear"] and isinstance(r, dict):   # erst nach dem Abhaken bewertet: Vorschlag kurz stehen lassen
            at = r.get("at") if isinstance(r.get("at"), (int, float)) else 0
            if at < self.ps(pid)["cleared_at"] or time.time() - at > 300:
                return None
        return {"id": hid, "name": h.get("name"), "result": h.get("result"), "rating": r if isinstance(r, dict) else None} if h else None

    def first_layer_seen(self, pid: str | None = None):
        self.ps(pid).pop("first_layer", None)

    @staticmethod
    def part_done(s: dict) -> float | None:
        """Gedruckter Anteil laut Drucker: nach Schichten, sonst nach Prozent. None = unbekannt."""
        try:
            if s.get("layers") and s.get("layer") is not None:
                return max(0.0, min(1.0, float(s["layer"]) / float(s["layers"])))
            if s.get("progress") is not None:
                return max(0.0, min(1.0, float(s["progress"]) / 100))
        except (TypeError, ValueError, ZeroDivisionError):   # Drucker meldet keine Zahl
            pass
        return None

    async def run(self):
        last: dict[str, int | None] = {}
        errs: dict[str, str] = {}
        while True:
            await asyncio.sleep(4)
            try:
                self.adopt_legacy()
            except Exception as ex:  # noqa: BLE001
                log.warning("Warteschlange: alte Einträge nicht übernommen: %s", ex)
            for pid, dev in list(self.printer.devices.items()):
                try:
                    s = dev.summary()
                    if not s["connected"]:
                        continue
                    code, prev = s["state_code"], last.get(pid)
                    if code in BUSY_CODES:
                        self._recent.pop(pid, None)   # Start ist angekommen
                        self._on.setdefault(pid, {"at": time.time(), "spools": self.spools.ids(pid) if self.spools else {}})
                    if code == PRINTING and (d := self.part_done(s)) is not None:
                        self._done[pid] = d
                    if code in IDLE_CODES and prev not in BUSY_CODES:
                        await self._missed_end(pid, code, s, prev is None)
                    if prev is not None and code != prev:
                        if code == 9 and prev in BUSY_CODES:
                            await self._finished(True, s, pid)
                        elif code == 8 and prev in BUSY_CODES:
                            await self._finished(False, s, pid)
                        elif code == 6 and prev != 6:
                            why = await self._reason(dev)
                            await self.notify("Druck pausiert", f"{self.label(pid)}: {s.get('filename') or 'Druck'} ist pausiert"
                                              + (f" – Grund: {why}" if why else "") + " – bitte am Drucker prüfen.")
                    if code in IDLE_CODES:
                        self._on.pop(pid, None)
                    last[pid] = code
                    if self._first_layer(pid, s):
                        await self._first_layer_done(pid, s)
                    self._first_layer_old(pid, s)
                    errs.pop(pid, None)
                except Exception as ex:  # noqa: BLE001
                    if errs.get(pid) != repr(ex):   # denselben Fehler nicht alle 4 s melden
                        errs[pid] = repr(ex)
                        log.warning("Überwachung von %s: %r", pid, ex)

    async def _missed_end(self, pid: str, code: int, s: dict, boot: bool = True):
        """Nach einem Neustart des Add-ons: Ein Druck lief noch, der Drucker ist aber schon fertig. Sonst bliebe der Eintrag
        für immer auf „druckt“ und ließe sich nicht löschen. boot=False: im laufenden Betrieb, wenn ein Druck so früh endete,
        dass zwischen zwei Abfragen nie „druckt“ zu sehen war."""
        cur = self.ps(pid).get("current")
        h = next((h for h in reversed(self.history) if h.get("result") == "druckt" and (h.get("printer") or pid) == pid), None)
        item = next((i for i in self.items if i["id"] == cur), None) if cur else None
        if not (h or item) or max((x or {}).get("started") or 0 for x in (h, item)) >= (self._boot if boot else time.time() - START_LOST):
            return
        plain = lambda f: re.sub(r"[\s_]+", "_", re.sub(r"(\.gcode)?(\.3mf)?$", "", base_name(f), flags=re.I))  # noqa: E731
        if h and (code == 8 or code == 9 and boot) and h.get("file") and plain(h["file"]) == plain(s.get("filename")):
            await self._finished(code == 9, s, pid)
            return
        if h:
            h["result"] = "Ende nicht gesehen"
        if item:
            item["status"], item["finished"] = "Ende nicht gesehen", time.time()
        self.ps(pid)["current"] = None
        self._save()

    def label(self, pid: str) -> str:
        return (getattr(self.printer, "names", {}) or {}).get(pid, pid)

    async def _finished(self, ok: bool, s: dict, pid: str):
        file = base_name(s.get("filename"))
        reads = hasattr(self.printer.get(pid), "file_grams")   # nur Elegoo: auch Starts am Display zuordnen
        mine = False
        for h in reversed(self.history):
            if h.get("result") == "druckt" and (h.get("printer") or pid) == pid:
                if reads and file and h.get("file") and base_name(h["file"]) != file:
                    h["result"] = "Ende nicht gesehen"   # älterer Auftrag; fertig geworden ist gerade ein anderer
                    continue
                mine = True
                h["result"], h["finished"] = ("fertig" if ok else "abgebrochen"), time.time()
                part = 1.0 if ok else self._done.get(pid, 0.0)   # vor der ersten Schicht gestoppt: fast nichts verbraucht
                h["part"] = round(part, 3)
                self.ps(pid)["rate"] = h.setdefault("id", uuid.uuid4().hex[:8])   # ganz alte Einträge haben keine Nummer
                if self.spools:
                    self.spools.use(h.get("spools") or {}, h.get("grams") or [], part)
                break
        if reads and file and not mine:
            t = asyncio.create_task(self._from_display(ok, s["filename"], pid, 1.0 if ok else self._done.get(pid, 0.0), self._on.get(pid) or {}))
            self._bg.add(t)
            t.add_done_callback(self._bg.discard)
        p = self.ps(pid)
        if p["current"]:
            for i in self.items:
                if i["id"] == p["current"]:
                    i["status"], i["finished"] = ("fertig" if ok else "abgebrochen"), time.time()
            p["current"] = None
        p["awaiting_clear"] = True
        waiting = len([i for i in self.items if i["status"] == "wartet" and self._mine(i, pid)])
        p["note"] = ("Druck fertig." if ok else "Druck abgebrochen.") + " Bitte Platte abräumen. Vor dem nächsten Druck fragt die App danach."
        self._save()
        why = "" if ok else await self._reason(self.printer.get(pid))
        msg = (f"{self.label(pid)}: {s.get('filename') or 'Druck'} ist {'fertig' if ok else 'abgebrochen'}"
               + (f" (Grund: {why})" if why else "") + ". Bitte Platte abräumen.")
        if waiting:
            msg += f" Noch {waiting} Auftrag/Aufträge in der Warteschlange."
        title = "3D-Druck fertig" if ok else "3D-Druck abgebrochen"
        if not self.done_photo_on():
            await self.notify(title, msg)
            return
        # nebenher: Licht und Kamera dauern, die Überwachung der anderen Drucker soll nicht warten
        t = asyncio.create_task(self._notify_end(pid, title, msg))
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)

    async def _from_display(self, ok: bool, filename: str, pid: str, part: float, on: dict, waits=(5, 15, 40)):
        """Druck wurde am Drucker gestartet: Verbrauch aus der Datei auf dem Drucker lesen und von der Spule abziehen."""
        ended, grams = time.time(), None
        for w in waits:
            await asyncio.sleep(w)   # der Drucker gibt Dateien erst frei, wenn er nicht mehr druckt
            try:
                grams = await self.printer.get(pid).file_grams(filename)
            except Exception as ex:  # noqa: BLE001
                log.info("Verbrauch von „%s“ nicht lesbar: %s", base_name(filename), ex)
            if grams:
                break
        if not grams:
            return
        name = base_name(filename)
        self.history.append({"id": uuid.uuid4().hex[:8], "job": "", "name": name.removesuffix(".gcode"), "file": name, "started": on.get("at") or ended,
                             "finished": ended, "printer": pid, "grams": grams, "filaments": [{"name": "Am Drucker gestartet"}], "part": round(part, 3),
                             "result": "fertig" if ok else "abgebrochen", "source": DISPLAY, "spools": on.get("spools") or {}})
        self.history.sort(key=lambda h: h.get("started") or 0)
        if self.spools:
            self.spools.use(on.get("spools") or {}, grams, part)
        self._save()

    @staticmethod
    async def _reason(dev) -> str:
        """Fehlergrund vom Drucker (nur Elegoo), z. B. „Filament leer“. Leer, wenn unbekannt."""
        if not hasattr(dev, "task_reason"):
            return ""
        try:
            return await dev.task_reason()
        except Exception:  # noqa: BLE001
            return ""

    # ------------------------------------------------------------ HA-Benachrichtigung
    def _options(self) -> dict:
        try:
            return json.loads(self.options_file.read_text())
        except (OSError, ValueError):
            return {}

    def _service(self) -> str:
        return (self.notify_to() or self._options().get("notify_service") or "persistent_notification.create").strip()

    async def notify(self, title: str, message: str, image: str = ""):
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            return False
        service = self._service()
        domain, _, name = service.partition(".")
        data = {"title": title, "message": message}
        if domain == "persistent_notification":
            data["notification_id"] = "orca_mobile"
        elif image and name.startswith("mobile_app_"):
            data["data"] = {"image": image}
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(f"http://supervisor/core/api/services/{domain}/{name}", json=data,
                                 headers={"Authorization": f"Bearer {token}"})
            return r.status_code < 400
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------ Kamera-Bild + Vergleich mit leerer Platte
    async def snapshot(self, pid: str | None = None) -> bytes:
        url = await self.printer.get(pid).video_url()
        buf = b""
        async with httpx.AsyncClient(timeout=10) as c:
            async with c.stream("GET", url) as r:
                async for chunk in r.aiter_raw():
                    buf += chunk
                    a = buf.find(b"\xff\xd8")
                    b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                    if a >= 0 and b > a:
                        return buf[a:b + 2]
                    if len(buf) > 4_000_000:
                        break
        raise RuntimeError("Kein Kamerabild erhalten")

    def save_reference(self, jpg: bytes, pid: str | None = None):
        self.ref_file(pid).write_bytes(jpg)

    def compare(self, jpg: bytes, pid: str | None = None) -> dict | None:
        """Nur ein Hinweis! Vergleicht das Bild mit dem gespeicherten Bild der leeren Platte."""
        if not self.ref_file(pid).exists():
            return None
        from PIL import Image, ImageChops, ImageStat
        size = (96, 54)
        a = Image.open(io.BytesIO(jpg)).convert("L").resize(size)
        b = Image.open(self.ref_file(pid)).convert("L").resize(size)
        diff = ImageChops.difference(a, b)
        mean = ImageStat.Stat(diff).mean[0]
        changed = sum(1 for px in diff.getdata() if px > 40) / (size[0] * size[1])
        similar = max(0.0, 100 - changed * 400)
        return {"similarity": round(similar), "looks_empty": changed < 0.04 and mean < 18}
