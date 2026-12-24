"""Energie & Steckdose je Drucker über Home Assistant.

- Live-Leistung, Zählerstand und Verlauf aus HA-Entitäten (Zigbee-/WLAN-Steckdose mit Leistungs-/Energiesensor)
- Drucker per Steckdose ein-/ausschalten (Ausschalten gesperrt, solange der Drucker druckt oder pausiert)
- Auto-Aus nach dem Druck: erst wenn der Druck vorbei ist, die Wartezeit abgelaufen ist und die Düse abgekühlt ist
- Verbrauch pro Auftrag (Zählerdifferenz, sonst Leistungsverlauf aufsummiert) und mittlere Leistung für die Prognose

Die Rauchmelder-Notabschaltung läuft bewusst NICHT hier, sondern als HA-Blueprint (greift auch ohne Add-on).
Hier wird nur angezeigt, ob eine solche Automation für die Steckdose aktiv ist.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

from . import safefile
from .printqueue import BUSY_CODES

BLUEPRINT_FILE = "orca_mobile_notabschaltung.yaml"
BLUEPRINT_URL = f"https://github.com/bastiglaser/orca-mobile/blob/main/blueprints/{BLUEPRINT_FILE}"
DEFAULTS = {"switch": "", "power": "", "energy": "", "auto_off": False, "off_delay": 60, "off_temp": 50, "standby_w": 10}
SWITCH_DOMAINS = ("switch.", "input_boolean.")


def _f(v) -> float | None:
    try:
        x = float(v)
        return x if x == x else None  # NaN raus
    except (TypeError, ValueError):
        return None


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def _ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def to_kwh(value, unit: str | None) -> float | None:
    v = _f(value)
    if v is None:
        return None
    return {"wh": v / 1000, "kwh": v, "mwh": v * 1000}.get((unit or "kWh").lower(), v)


def to_w(value, unit: str | None) -> float | None:
    v = _f(value)
    if v is None:
        return None
    return v * 1000 if (unit or "W").lower() == "kw" else v


class HA:
    """Zugriff auf die HA-REST-API über den Supervisor (homeassistant_api: true im Add-on)."""

    def __init__(self):
        self.base = os.environ.get("HA_API_URL", "http://supervisor/core/api").rstrip("/")

    @property
    def token(self) -> str:
        return os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HA_TOKEN") or ""

    @property
    def available(self) -> bool:
        return bool(self.token)

    def _client(self, timeout=10):
        return httpx.AsyncClient(timeout=timeout, headers={"Authorization": f"Bearer {self.token}"})

    async def get(self, path: str, **params):
        if not self.available:
            raise RuntimeError("Keine Verbindung zu Home Assistant (läuft Orca als HA-Add-on?)")
        async with self._client(20) as c:
            r = await c.get(self.base + path, params=params)
            r.raise_for_status()
            return r.json()

    async def state(self, entity_id: str) -> dict | None:
        try:
            return await self.get(f"/states/{entity_id}")
        except httpx.HTTPStatusError as ex:
            if ex.response.status_code == 404:
                return None
            raise

    async def service(self, domain: str, name: str, data: dict):
        if not self.available:
            raise RuntimeError("Keine Verbindung zu Home Assistant")
        async with self._client() as c:
            r = await c.post(f"{self.base}/services/{domain}/{name}", json=data)
            r.raise_for_status()

    async def history(self, entity_id: str, start: float, end: float | None = None) -> list[tuple[float, str]]:
        """Zustandswechsel [(Zeit, Zustand)] im Zeitraum; der erste Eintrag ist der Zustand zu Beginn."""
        params = {"filter_entity_id": entity_id, "minimal_response": "", "no_attributes": ""}
        if end:
            params["end_time"] = _iso(end)
        d = await self.get(f"/history/period/{_iso(start)}", **params)
        out = []
        for row in (d[0] if d else []):
            t = row.get("last_changed") or row.get("last_updated")
            if t and "state" in row:
                out.append((max(_ts(t), start), row["state"]))
        return out


def integrate_kwh(points: list[tuple[float, float | None]], start: float, end: float) -> float | None:
    """Leistung (W) als Treppenkurve (HA speichert nur Änderungen) über [start, end] aufsummieren → kWh."""
    pts = [(t, w) for t, w in points if w is not None]
    if not pts or end <= start:
        return None
    wh = 0.0
    for k, (t, w) in enumerate(pts):
        a = max(t, start)
        b = min(pts[k + 1][0] if k + 1 < len(pts) else end, end)
        if b > a:
            wh += w * (b - a) / 3600
    return wh / 1000


class Energy:
    def __init__(self, data_dir: Path, hub, queue, load_cfg, heating=None):
        self.file = Path(data_dir) / "energy.json"
        self.hub, self.queue, self.load_cfg = hub, queue, load_cfg  # load_cfg() -> {"price": .., "printers": {pid: {..}}}
        self.ha = HA()
        self.live: dict[str, dict] = {}      # je Drucker: power_w, energy_kwh, switch, updated, error
        self.heating = heating or (lambda pid: False)   # Trocknen/Vorheizen aktiv → nie stromlos schalten
        self.rt: dict[str, dict] = {}        # je Drucker: armed, idle_since, skip, off_at
        self._bp: dict = {"t": 0, "items": []}
        self.rt = {k: v for k, v in safefile.read_json(self.file).items() if isinstance(v, dict)}

    # ------------------------------------------------------------ Konfiguration
    def all_cfg(self) -> dict:
        c = self.load_cfg() or {}
        return {"price": _f(c.get("price")) or 0.0, "printers": c.get("printers") or {}}

    def cfg(self, pid: str) -> dict:
        return DEFAULTS | (self.all_cfg()["printers"].get(pid) or {})

    def configured(self, pid: str) -> bool:
        c = self.cfg(pid)
        return bool(c["switch"] or c["power"] or c["energy"])

    def _save(self):
        try:
            safefile.write_json(self.file, self.rt)
        except OSError:
            pass

    def r(self, pid: str) -> dict:
        return self.rt.setdefault(pid, {"armed": False, "idle_since": None, "skip": False, "off_at": None})

    # ------------------------------------------------------------ Live-Werte
    async def refresh(self, pid: str) -> dict:
        c, lv = self.cfg(pid), {"updated": time.time(), "error": ""}
        try:
            if c["power"]:
                s = await self.ha.state(c["power"])
                lv["power_w"] = to_w(s.get("state"), (s.get("attributes") or {}).get("unit_of_measurement")) if s else None
            if c["energy"]:
                s = await self.ha.state(c["energy"])
                lv["energy_kwh"] = to_kwh(s.get("state"), (s.get("attributes") or {}).get("unit_of_measurement")) if s else None
            if c["switch"]:
                s = await self.ha.state(c["switch"])
                lv["switch"] = s.get("state") if s else "fehlt"
        except Exception as ex:  # noqa: BLE001
            lv["error"] = str(ex)
        self.live[pid] = lv
        return lv

    # ------------------------------------------------------------ Schalten
    def _busy(self, pid: str) -> bool:
        s = self.hub.get(pid).summary()
        return bool(s.get("connected")) and (s.get("state_code") in BUSY_CODES or any(s.get("current_status") or [0]))

    @staticmethod
    def _nozzle(s: dict) -> float | None:
        temps = [_f(n.get("temp")) for n in (s.get("nozzles") or []) if isinstance(n, dict)]
        temps = [t for t in temps if t is not None]
        return max(temps) if temps else _f(s.get("nozzle"))

    async def switch(self, pid: str, on: bool, force: bool = False) -> dict:
        """Steckdose schalten. Rückgabe {ok} oder {confirm: Text} (App fragt nach und ruft mit force=True erneut)."""
        c = self.cfg(pid)
        ent = c["switch"]
        if not ent:
            raise ValueError("Für diesen Drucker ist keine Steckdose eingerichtet.")
        if not on:
            if self.heating(pid):
                raise ValueError("Trocknen/Vorheizen läuft – Ausschalten ist gesperrt. Erst unter 🕹 → Temperatur „Alles aus“.")
            if self._busy(pid):
                raise ValueError("Der Drucker druckt oder ist pausiert – Ausschalten ist gesperrt. Erst den Druck beenden.")
            s = self.hub.get(pid).summary()
            if not force:
                if not s.get("connected") and s.get("type") != "none":
                    return {"confirm": "Orca erreicht den Drucker gerade nicht und weiß deshalb nicht, ob er druckt. Trotzdem ausschalten?"}
                noz = self._nozzle(s)
                if noz is not None and noz > float(c["off_temp"]):
                    return {"confirm": f"Die Düse ist noch {round(noz)} °C heiß. Der Lüfter braucht Strom, um sie abzukühlen. Trotzdem ausschalten?"}
        domain = ent.split(".", 1)[0]
        await self.ha.service(domain, "turn_on" if on else "turn_off", {"entity_id": ent})
        r = self.r(pid)
        if not on:
            r.update(armed=False, idle_since=None, skip=False)
        r["off_at"] = None
        self._save()
        await asyncio.sleep(1)
        await self.refresh(pid)
        if on and hasattr(self.hub.get(pid), "reconnect"):
            asyncio.get_running_loop().call_later(25, self.hub.get(pid).reconnect)  # nach dem Hochfahren neu verbinden
        return {"ok": True}

    def skip_auto_off(self, pid: str, skip: bool = True):
        self.r(pid)["skip"] = skip
        self._save()

    # ------------------------------------------------------------ Überwachung
    async def run(self):
        errs: dict[str, str] = {}
        while True:
            await asyncio.sleep(15)
            for pid in list(self.hub.devices):
                try:
                    if not self.configured(pid) or not self.ha.available:
                        continue
                    await self.tick(pid)
                    errs.pop(pid, None)
                except Exception as ex:  # noqa: BLE001
                    if errs.get(pid) != repr(ex):   # denselben Fehler nicht alle 15 s melden
                        errs[pid] = repr(ex)
                        log.warning("Energie-Überwachung von %s: %r", pid, ex)

    async def tick(self, pid: str):
        """Ein Durchlauf für einen Drucker (für Tests)."""
        await self.refresh(pid)
        try:  # Verbrauchsbuchung darf Auto-Aus nie blockieren
            await self._book_jobs(pid)
        except Exception as ex:  # noqa: BLE001
            log.warning("Energie: Buchung fehlgeschlagen: %s", ex)
        try:
            await self._auto_off(pid)
            self.r(pid).pop("err", None)
        except Exception as ex:  # noqa: BLE001
            log.warning("Auto-Aus fehlgeschlagen (%s): %s", pid, ex)
            self.r(pid)["err"] = str(ex)[:200]

    def _why(self, pid: str, why: str):
        self.r(pid)["why"] = why

    async def _auto_off(self, pid: str):
        c, r, lv = self.cfg(pid), self.r(pid), self.live.get(pid) or {}
        s = self.hub.get(pid).summary()
        changed = False
        now = time.time()
        # Standby-Wächter: Leistung muss DURCHGEHEND unter der Schwelle liegen (zurückgesetzt bei Überschreitung/unbekanntem Wert)
        pw = lv.get("power_w")
        low = r.get("low_since")
        if c["power"] and pw is not None and pw < float(c["standby_w"]):
            low = low or now
        else:
            low = None
        if low != r.get("low_since"):
            r["low_since"] = low
            self._save()
        if self._busy(pid):
            if not r["armed"] or r["idle_since"] or r["skip"]:
                r.update(armed=True, idle_since=None, skip=False, off_at=None)
                self._save()
            return
        if self.heating(pid):  # Trocknen/Vorheizen: Drucker ist absichtlich untätig und heizt – Auto-Aus pausiert
            self._why(pid, "Trocknen/Vorheizen läuft")
            r.update(idle_since=None, off_at=None)
            return
        if not c["auto_off"] or not c["switch"] or not r["armed"]:
            if r.get("off_at"):
                r["off_at"] = None
                self._save()
            return
        if lv.get("switch") == "off":  # schon aus (von Hand oder in HA)
            r.update(armed=False, idle_since=None, off_at=None)
            self._save()
            return
        delay = float(c["off_delay"]) * 60
        if not s.get("connected"):
            # WLAN weg / Zustand unbekannt: nur abschalten, wenn die Steckdosen-Leistung
            # die ganze Wartezeit unter der Standby-Schwelle blieb (Drucker also wirklich aus/untätig)
            if not c["power"]:
                return
            if not low:
                if r.get("off_at"):
                    r["off_at"] = None
                    self._save()
                return
            off_at = low + delay
            if r.get("off_at") != off_at:
                r["off_at"] = off_at
                self._save()
            if r["skip"] or now < off_at:
                return
            if any(i["status"] == "wartet" and (i.get("printer") or pid) == pid for i in self.queue.items):
                return
            await self._turn_off(pid, c, r, "Drucker nicht erreichbar, Leistung dauerhaft im Standby (unter "
                                 f"{c['standby_w']:g} W) – automatisch stromlos geschaltet.")
            return
        if not self.queue.printer_idle(pid):
            self._why(pid, "Drucker nicht bereit")
            return  # Zustand unklar → nichts tun
        if not r["idle_since"]:
            r["idle_since"] = now
            changed = True
        off_at = r["idle_since"] + delay
        if c["power"]:  # mit Leistungssensor: zusätzlich durchgehend im Standby
            off_at = max(off_at, (low + delay) if low else float("inf"))
            if off_at == float("inf"):
                off_at = None
        if r.get("off_at") != off_at:
            r["off_at"], changed = off_at, True
        if changed:
            self._save()
        if r["skip"] or off_at is None or now < off_at:
            return
        self._why(pid, "")
        if any(i["status"] == "wartet" and (i.get("printer") or pid) == pid for i in self.queue.items):
            self._why(pid, "ein Auftrag wartet in der Warteschlange")
            return  # es wartet noch ein Auftrag → anlassen
        noz = self._nozzle(s)
        if noz is not None and noz > float(c["off_temp"]):
            self._why(pid, f"Düse noch {round(noz)} °C")
            return
        self._why(pid, "")
        await self._turn_off(pid, c, r, "nach dem Druck abgekühlt und automatisch stromlos geschaltet.")

    async def _turn_off(self, pid: str, c: dict, r: dict, msg: str):
        await self.ha.service(c["switch"].split(".", 1)[0], "turn_off", {"entity_id": c["switch"]})
        r.update(armed=False, idle_since=None, off_at=None, skip=False, low_since=None)
        self._save()
        await self.queue.notify("3D-Drucker ausgeschaltet", f"{self.queue.label(pid)}: {msg}")

    async def _book_jobs(self, pid: str):
        """Zählerstand bei Start/Ende in den Verlauf schreiben → kWh pro Auftrag."""
        c, lv = self.cfg(pid), self.live.get(pid) or {}
        meter = lv.get("energy_kwh")
        price = self.all_cfg()["price"]
        dirty = False
        for h in self.queue.history[-20:]:
            if (h.get("printer") or pid) != pid or h.get("kwh") is not None:
                continue
            if h.get("result") == "druckt":
                if meter is not None and h.get("kwh_start") is None:
                    h["kwh_start"], dirty = meter, True
            elif h.get("finished") and time.time() - h["finished"] < 6 * 3600:
                kwh = None
                if meter is not None and h.get("kwh_start") is not None:
                    kwh = meter - h["kwh_start"]
                    if kwh < 0:  # Zähler zurückgesetzt
                        kwh = None
                if kwh is None and c["power"]:
                    try:
                        hist = await self.ha.history(c["power"], h["started"], h["finished"])
                        kwh = integrate_kwh([(t, to_w(v, None)) for t, v in hist], h["started"], h["finished"])
                    except Exception:  # noqa: BLE001
                        kwh = None
                if kwh is not None:
                    h["kwh"] = round(kwh, 3)
                    if price:
                        h["kwh_cost"] = round(kwh * price, 2)
                    dirty = True
        if dirty:
            self.queue._save()

    # ------------------------------------------------------------ Auswertung
    def avg_w(self, pid: str) -> dict:
        """Mittlere Leistung der letzten (bis zu 10) gemessenen Drucke → Grundlage der Prognose."""
        done = [h for h in self.queue.history if (h.get("printer") or pid) == pid and h.get("kwh") is not None
                and h.get("finished") and h["finished"] > h["started"] and h.get("result") == "fertig"][-10:]
        hours = sum((h["finished"] - h["started"]) / 3600 for h in done)
        kwh = sum(h["kwh"] for h in done)
        return {"avg_w": round(kwh * 1000 / hours) if hours > 0.05 else None, "samples": len(done)}

    def recent(self, pid: str) -> list[dict]:
        out = []
        for h in reversed(self.queue.history):
            if (h.get("printer") or pid) == pid and h.get("kwh") is not None:
                out.append({k: h.get(k) for k in ("name", "started", "finished", "result", "kwh", "kwh_cost")})
            if len(out) >= 5:
                break
        return out

    async def power_history(self, pid: str, hours: float = 24, bins: int = 144) -> dict:
        c = self.cfg(pid)
        if not c["power"]:
            return {"points": []}
        end = time.time()
        start = end - hours * 3600
        raw = [(t, to_w(v, None)) for t, v in await self.ha.history(c["power"], start, end)]
        step = (end - start) / bins
        pts, k, cur = [], 0, None
        for b in range(bins):
            a, z = start + b * step, start + (b + 1) * step
            mx = cur
            while k < len(raw) and raw[k][0] < z:
                cur = raw[k][1]
                mx = cur if mx is None or (cur is not None and cur > mx) else mx
                k += 1
            pts.append([round(a), None if mx is None else round(mx, 1)])
        return {"points": pts, "kwh": integrate_kwh(raw, start, end), "hours": hours}

    async def entities(self) -> dict:
        """Passende HA-Entitäten für die Auswahllisten."""
        states = await self.ha.get("/states")
        sw, pw, en = [], [], []
        for s in states:
            eid, a = s.get("entity_id", ""), s.get("attributes") or {}
            item = {"id": eid, "name": a.get("friendly_name") or eid, "state": s.get("state"), "unit": a.get("unit_of_measurement")}
            unit = (a.get("unit_of_measurement") or "").lower()
            if eid.startswith(SWITCH_DOMAINS):
                sw.append(item)
            elif eid.startswith("sensor."):
                if a.get("device_class") == "power" or unit in ("w", "kw"):
                    pw.append(item)
                elif a.get("device_class") == "energy" or unit in ("wh", "kwh"):
                    en.append(item)
        key = lambda x: x["name"].lower()  # noqa: E731
        return {"switches": sorted(sw, key=key), "power": sorted(pw, key=key), "energy": sorted(en, key=key)}

    async def blueprints(self, force: bool = False) -> list[dict]:
        """Aktive Automationen aus dem Orca-Notabschaltungs-Blueprint (alle 10 min neu gelesen)."""
        if not force and time.time() - self._bp["t"] < 600:
            return self._bp["items"]
        items = []
        try:
            states = await self.ha.get("/states")
            autos = [s for s in states if s.get("entity_id", "").startswith("automation.") and (s.get("attributes") or {}).get("id")]
            for s in autos[:300]:
                try:
                    conf = await self.ha.get(f"/config/automation/config/{s['attributes']['id']}")
                except Exception:  # noqa: BLE001
                    continue
                ub = conf.get("use_blueprint") or {}
                if not str(ub.get("path", "")).endswith(BLUEPRINT_FILE):
                    continue
                sws = (ub.get("input") or {}).get("switches") or []
                items.append({"entity_id": s["entity_id"], "name": s["attributes"].get("friendly_name") or s["entity_id"],
                              "on": s.get("state") == "on", "switches": sws if isinstance(sws, list) else [sws]})
        except Exception:  # noqa: BLE001
            return self._bp["items"]
        self._bp = {"t": time.time(), "items": items}
        return items

    async def overview(self, pid: str) -> dict:
        c = self.cfg(pid)
        lv = self.live.get(pid)
        if self.configured(pid) and self.ha.available and (not lv or time.time() - lv.get("updated", 0) > 10):
            lv = await self.refresh(pid)
        r = self.r(pid)
        bps = await self.blueprints() if c["switch"] and self.ha.available else []
        smoke = [b for b in bps if c["switch"] in b["switches"]]
        return {"ha": self.ha.available, "configured": self.configured(pid), "cfg": c, "price": self.all_cfg()["price"],
                "live": lv or {}, "busy": self._busy(pid),
                "auto_off": {"armed": r["armed"], "skip": r["skip"], "off_at": r.get("off_at"), "why": r.get("why", ""), "err": r.get("err", "")},
                "smoke": {"active": any(b["on"] for b in smoke), "automations": smoke},
                "blueprint_url": BLUEPRINT_URL, **self.avg_w(pid), "recent": self.recent(pid)}


# ---------------------------------------------------------------- Feuchtesensoren (Filamentboxen)
def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


async def humidity_entities(ha: HA) -> dict:
    """Feuchte- und Temperatursensoren aus Home Assistant für die Auswahllisten."""
    hum, tmp = [], []
    for s in await ha.get("/states"):
        eid, a = s.get("entity_id", ""), s.get("attributes") or {}
        if not eid.startswith("sensor."):
            continue
        item = {"id": eid, "name": a.get("friendly_name") or eid, "state": s.get("state"), "unit": a.get("unit_of_measurement")}
        dc = a.get("device_class")
        if dc == "humidity" or a.get("unit_of_measurement") == "%" and "humid" in eid.lower():
            hum.append(item)
        elif dc == "temperature":
            tmp.append(item)
    key = lambda x: x["name"].lower()  # noqa: E731
    return {"humidity": sorted(hum, key=key), "temperature": sorted(tmp, key=key)}


def hourly(points: list[tuple[float, float | None]], start: float, end: float) -> list[list]:
    """Treppenkurve (HA speichert nur Änderungen) auf Stundenwerte verdichten: [[Beginn, Mittel, Min, Max]], None = keine Daten."""
    out, n = [], int((end - start + 3599) // 3600)
    acc = [[0.0, 0.0, None, None] for _ in range(n)]   # Sekunden, Summe, Min, Max
    for k, (t, v) in enumerate(points):
        if v is None:
            continue
        a, b = max(t, start), min(points[k + 1][0] if k + 1 < len(points) else end, end)
        while a < b:
            i = int((a - start) // 3600)
            z = min(b, start + (i + 1) * 3600)
            x = acc[i]
            x[0] += z - a
            x[1] += v * (z - a)
            x[2] = v if x[2] is None else min(x[2], v)
            x[3] = v if x[3] is None else max(x[3], v)
            a = z
    for i, (sec, total, lo, hi) in enumerate(acc):
        out.append([round(start + i * 3600)] + ([round(total / sec, 1), lo, hi] if sec else [None, None, None]))
    return out


async def humidity_history(ha: HA, cfg: dict, index: int, days: int = 7) -> dict:
    """Verlauf einer eingerichteten Box aus dem HA-Verlauf (HA hebt normalerweise 10 Tage auf)."""
    boxes = (cfg.get("boxes") or [])[:20]
    if not 0 <= index < len(boxes):
        raise LookupError("Box nicht gefunden")
    b, end = boxes[index], time.time()
    start = end - days * 86400
    pts = [(t, _num(s)) for t, s in await ha.history(b["humidity"], start, end)]
    vals = [v for _, v in pts if v is not None]
    return {"name": b.get("name") or b["humidity"], "points": hourly(pts, start, end),
            "min": min(vals) if vals else None, "max": max(vals) if vals else None}


async def humidity_overview(ha: HA, cfg: dict) -> dict:
    """Aktuelle Werte der eingerichteten Boxen: [{name, humidity, temp, ...}]."""
    out = []
    for b in (cfg.get("boxes") or [])[:20]:
        row = {"name": b.get("name") or b.get("humidity"), "humidity": None, "temp": None, "error": ""}
        for k in ("humidity", "temp"):
            eid = b.get(k)
            if not eid:
                continue
            try:
                st = await ha.state(eid)
            except Exception as ex:  # noqa: BLE001
                row["error"] = str(ex)[:120]
                continue
            if st is None:
                row["error"] = f"{eid} nicht gefunden"
            else:
                row[k] = _num(st.get("state"))
                if row[k] is None and st.get("state") in ("unavailable", "unknown"):
                    row["error"] = "Sensor nicht erreichbar"
                if k == "temp" and row[k] is not None and (st.get("attributes") or {}).get("unit_of_measurement") == "°F":
                    row[k] = round((row[k] - 32) * 5 / 9, 1)
        out.append(row)
    return {"ha": ha.available, "boxes": out, "warn": _num(cfg.get("warn")) or 30.0, "bad": _num(cfg.get("bad")) or 45.0}
