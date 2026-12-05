"""Druck-Warteschlange mit manueller Freigabe, Verlauf/Verbrauch und HA-Benachrichtigungen.

Sicherheitsregel: Es wird NIE automatisch gedruckt. Jeder Start (auch der nächste Auftrag der
Warteschlange) braucht die Bestätigung „Platte ist leer“ in der App – nach Blick auf die Kamera.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import time
import uuid
from pathlib import Path

import httpx

IDLE_CODES = {0, 8, 9}          # Bereit, Gestoppt, Fertig
BUSY_CODES = {1, 2, 5, 6, 7, 10, 13, 16, 18, 19, 20, 21}


class PrintQueue:
    def __init__(self, data_dir: Path, printer, slicer, options_file: Path):
        self.file = Path(data_dir) / "queue.json"
        self.hist_file = Path(data_dir) / "history.json"
        self.ref_file = Path(data_dir) / "plate_reference.jpg"
        self.printer, self.slicer, self.options_file = printer, slicer, options_file
        self.items: list[dict] = []
        self.awaiting_clear = False      # Druck fertig -> Platte muss abgeräumt + bestätigt werden
        self.current: str | None = None  # Queue-Eintrag, der gerade druckt
        self.seen_busy = False
        self.history: list[dict] = []
        self.last_note = ""
        self._load()

    # ------------------------------------------------------------ Speicher
    def _load(self):
        if self.file.exists():
            d = json.loads(self.file.read_text(encoding="utf-8"))
            self.items, self.awaiting_clear, self.current = d.get("items", []), d.get("awaiting_clear", False), d.get("current")
        if self.hist_file.exists():
            self.history = json.loads(self.hist_file.read_text(encoding="utf-8"))

    def _save(self):
        self.file.write_text(json.dumps({"items": self.items, "awaiting_clear": self.awaiting_clear,
                                         "current": self.current}, ensure_ascii=False), encoding="utf-8")
        self.hist_file.write_text(json.dumps(self.history[-500:], ensure_ascii=False), encoding="utf-8")

    def state(self) -> dict:
        return {"items": self.items, "awaiting_clear": self.awaiting_clear, "current": self.current,
                "note": self.last_note, "has_reference": self.ref_file.exists()}

    # ------------------------------------------------------------ Bedienung
    def add(self, job_ids: list[str]):
        for jid in job_ids:
            j = self.slicer.jobs.get(jid)
            if not j or j.status != "fertig":
                raise ValueError("Nur fertig geslicte Aufträge können in die Warteschlange")
            self.items.append({"id": uuid.uuid4().hex[:8], "job": jid, "name": j.name,
                               "plate": j.result.get("plate"), "quick": j.result.get("quick", ""), "warnings": len(j.result.get("warnings") or []),
                               "status": "wartet", "added": time.time()})
        self._save()

    def remove(self, qid: str):
        self.items = [i for i in self.items if not (i["id"] == qid and i["status"] != "druckt")]
        self._save()

    def move(self, qid: str, delta: int):
        idx = next((k for k, i in enumerate(self.items) if i["id"] == qid), None)
        if idx is None:
            return
        n = max(0, min(len(self.items) - 1, idx + delta))
        self.items.insert(n, self.items.pop(idx))
        self._save()

    def printer_idle(self) -> bool:
        s = self.printer.summary()
        if not s["connected"]:
            return False
        code = s["state_code"]
        cur = s.get("current_status") or [0]
        return (code in IDLE_CODES or code is None) and not any(cur)

    async def confirm_and_start(self, start_fn, plate_checked: bool) -> dict:
        """„Platte ist leer – weiter“: startet den nächsten wartenden Auftrag (nur nach Bestätigung)."""
        if not plate_checked:
            raise ValueError("Bitte bestätigen, dass die Druckplatte leer ist.")
        if not self.printer.connected:
            raise ValueError("Drucker ist nicht verbunden.")
        if not self.printer_idle():
            raise ValueError("Der Drucker ist noch beschäftigt.")
        self.awaiting_clear = False
        nxt = next((i for i in self.items if i["status"] == "wartet"), None)
        if not nxt:
            self._save()
            return {"started": None}
        nxt["status"] = "startet"
        self._save()
        try:
            await start_fn(nxt["job"])
        except Exception as ex:  # noqa: BLE001
            nxt["status"] = "wartet"
            self._save()
            raise RuntimeError(str(ex)) from ex
        nxt["status"], nxt["started"] = "druckt", time.time()
        self.current, self.seen_busy = nxt["id"], False
        self._save()
        return {"started": nxt}

    def log_start(self, job, source: str):
        r = job.result or {}
        self.history.append({"id": uuid.uuid4().hex[:8], "job": job.id, "name": job.name, "started": time.time(),
                             "grams": r.get("grams") or [], "cost": r.get("cost"), "filaments": r.get("filaments") or [],
                             "time": (r.get("stats") or {}).get("estimated printing time (normal mode)"),
                             "result": "druckt", "source": source})
        self.awaiting_clear = False
        self._save()

    def stats(self) -> dict:
        per = {}
        total_g = total_c = 0.0
        done = [h for h in self.history if h.get("result") in ("fertig", "druckt")]
        for h in done:
            for k, g in enumerate(h.get("grams") or []):
                fl = (h.get("filaments") or [{}])[min(k, len(h.get("filaments") or [{}]) - 1)] if h.get("filaments") else {}
                name = fl.get("name", "?")
                per[name] = per.get(name, 0) + float(g)
                total_g += float(g)
            total_c += float(h.get("cost") or 0)
        return {"prints": len(done), "failed": len([h for h in self.history if h.get("result") == "abgebrochen"]),
                "grams": round(total_g, 1), "cost": round(total_c, 2),
                "per_filament": [{"name": n, "grams": round(g, 1)} for n, g in sorted(per.items(), key=lambda x: -x[1])],
                "history": list(reversed(self.history[-50:]))}

    # ------------------------------------------------------------ Überwachung
    async def run(self):
        last_code = None
        while True:
            await asyncio.sleep(4)
            try:
                s = self.printer.summary()
                if not s["connected"]:
                    continue
                code = s["state_code"]
                busy = code in BUSY_CODES or any(s.get("current_status") or [])
                if busy:
                    self.seen_busy = True
                if code != last_code and last_code is not None:
                    if code == 9 and last_code in BUSY_CODES:
                        await self._finished(True, s)
                    elif code == 8 and last_code in BUSY_CODES:
                        await self._finished(False, s)
                    elif code == 6 and last_code != 6:
                        await self.notify("Druck pausiert", f"{s.get('filename') or 'Druck'} ist pausiert – bitte am Drucker prüfen.")
                last_code = code
            except Exception:  # noqa: BLE001
                pass

    async def _finished(self, ok: bool, s: dict):
        for h in reversed(self.history):
            if h.get("result") == "druckt":
                h["result"], h["finished"] = ("fertig" if ok else "abgebrochen"), time.time()
                break
        if self.current:
            for i in self.items:
                if i["id"] == self.current:
                    i["status"], i["finished"] = ("fertig" if ok else "abgebrochen"), time.time()
            self.current = None
        self.awaiting_clear = True
        waiting = len([i for i in self.items if i["status"] == "wartet"])
        self.last_note = ("Druck fertig." if ok else "Druck abgebrochen.") + " Bitte Platte abräumen und in Orca Mobile bestätigen."
        self._save()
        msg = f"{s.get('filename') or 'Druck'} ist {'fertig' if ok else 'abgebrochen'}. Platte abräumen und in Orca Mobile „Platte ist leer – weiter“ tippen."
        if waiting:
            msg += f" Noch {waiting} Auftrag/Aufträge in der Warteschlange."
        await self.notify("3D-Druck fertig" if ok else "3D-Druck abgebrochen", msg)

    # ------------------------------------------------------------ HA-Benachrichtigung
    def _options(self) -> dict:
        try:
            return json.loads(self.options_file.read_text())
        except (OSError, ValueError):
            return {}

    async def notify(self, title: str, message: str):
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            return
        service = (self._options().get("notify_service") or "persistent_notification.create").strip()
        domain, _, name = service.partition(".")
        data = {"title": title, "message": message}
        if domain == "persistent_notification":
            data["notification_id"] = "orca_mobile"
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                await c.post(f"http://supervisor/core/api/services/{domain}/{name}", json=data,
                             headers={"Authorization": f"Bearer {token}"})
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ Kamera-Bild + Vergleich mit leerer Platte
    async def snapshot(self) -> bytes:
        url = await self.printer.video_url()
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

    def save_reference(self, jpg: bytes):
        self.ref_file.write_bytes(jpg)

    def compare(self, jpg: bytes) -> dict | None:
        """Nur ein Hinweis! Vergleicht das Bild mit dem gespeicherten Bild der leeren Platte."""
        if not self.ref_file.exists():
            return None
        from PIL import Image, ImageChops, ImageStat
        size = (96, 54)
        a = Image.open(io.BytesIO(jpg)).convert("L").resize(size)
        b = Image.open(self.ref_file).convert("L").resize(size)
        diff = ImageChops.difference(a, b)
        mean = ImageStat.Stat(diff).mean[0]
        changed = sum(1 for px in diff.getdata() if px > 40) / (size[0] * size[1])
        similar = max(0.0, 100 - changed * 400)
        return {"similarity": round(similar), "looks_empty": changed < 0.04 and mean < 18}
