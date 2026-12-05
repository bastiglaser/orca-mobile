"""Slice-Jobs mit der echten OrcaSlicer-CLI."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
import uuid
from pathlib import Path

import numpy as np

from . import gcode, meshes

ORCA_BIN = os.environ.get("ORCA_BIN", "/opt/orca/AppRun")

# Rückgabecodes der Orca-CLI (src/libslic3r/Utils.hpp) -> verständliche Meldung
CLI_ERRORS = {
    -2: "Ungültige Parameter für den Slicer.",
    -3: "Eingabedatei nicht gefunden.",
    -5: "Ein Profil ist ungültig und konnte nicht gelesen werden.",
    -6: "Das Modell konnte nicht gelesen werden.",
    -14: "Zu wenig Arbeitsspeicher beim Slicen – Modell vereinfachen.",
    -21: "Fehler beim automatischen Anordnen.",
    -22: "Fehler bei der Auto-Ausrichtung.",
    -50: "Nichts zu slicen: Kein Objekt liegt vollständig auf der Druckplatte.",
    -51: "Einige Slice-Einstellungen sind ungültig bzw. passen nicht zusammen.",
    -52: "Ein Objekt ragt über den Rand der Druckplatte.",
    -61: "Das Filament passt nicht zur gewählten Druckplatte (Betttemperatur für diese Platte ist 0).",
    -62: "Die Temperaturen der Filamente liegen zu weit auseinander.",
    -63: "Objektkollision bei „Objekt für Objekt“: Die Teile stehen zu nah beieinander oder sind höher als der "
         "Freiraum des Extruders. Objekte weiter auseinanderschieben oder unter Prozess › Sonstiges › "
         "Druckreihenfolge wieder „Nach Ebene“ wählen.",
    -64: "Objekte überschneiden sich – bitte auseinanderschieben.",
    -65: "Einige Einstellungen sind im Vasenmodus nicht erlaubt.",
    -100: "Das Slicen ist fehlgeschlagen (Modell oder Einstellungen prüfen).",
}


def cli_error(code: int) -> str:
    neg = code - 256 if code > 127 else code
    return CLI_ERRORS.get(neg, f"Orca-CLI fehlgeschlagen (Code {code} / {neg}).")


class Job:
    def __init__(self, jid: str, folder: Path, name: str):
        self.id, self.folder, self.name = jid, folder, name
        self.status = "wartend"
        self.log = ""
        self.error = ""
        self.created = time.time()
        self.result: dict = {}

    def to_dict(self):
        return {"id": self.id, "name": self.name, "status": self.status, "error": self.error,
                "created": self.created, "result": self.result, "log": self.log[-6000:]}

    def save(self):
        (self.folder / "job.json").write_text(json.dumps(self.to_dict(), ensure_ascii=False), encoding="utf-8")


class Slicer:
    def __init__(self, store, jobs_dir: Path):
        self.store = store
        self.jobs_dir = Path(jobs_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._lock = asyncio.Lock()
        for f in sorted(self.jobs_dir.glob("*/job.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                j = Job(d["id"], f.parent, d["name"])
                j.status, j.error, j.created, j.result, j.log = d["status"], d.get("error", ""), d["created"], d.get("result", {}), d.get("log", "")
                if j.status in ("wartend", "slicen"):
                    j.status, j.error = "fehler", "Server wurde neu gestartet"
                self.jobs[j.id] = j
            except Exception:
                pass

    def list(self):
        return [j.to_dict() | {"log": ""} for j in sorted(self.jobs.values(), key=lambda j: -j.created)]

    def delete(self, jid: str):
        j = self.jobs.pop(jid)
        shutil.rmtree(j.folder, ignore_errors=True)

    def start(self, req: dict, models: dict) -> Job:
        jid = uuid.uuid4().hex[:12]
        folder = self.jobs_dir / jid
        folder.mkdir()
        names = [models[o["id"]].name for o in req["objects"]]
        name = req.get("name") or (names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}")
        job = Job(jid, folder, name)
        self.jobs[jid] = job
        job.save()
        asyncio.create_task(self._run(job, req, models))
        return job

    async def _run(self, job: Job, req: dict, models: dict):
        async with self._lock:  # immer nur ein Slice gleichzeitig (CPU/RAM vom NUC)
            job.status = "slicen"
            job.save()
            try:
                await self._slice(job, req, models)
                job.status = "fertig"
            except Exception as ex:  # noqa: BLE001
                job.status, job.error = "fehler", str(ex)
            job.save()

    async def _slice(self, job: Job, req: dict, models: dict):
        f = job.folder
        parts = []
        for o in req["objects"]:
            mat = np.array(o["matrix"], dtype=np.float64).reshape(4, 4).T  # three.js: column-major
            parts.append((models[o["id"]], mat))
        (f / "plate.3mf").write_bytes(meshes.write_3mf(parts))

        ov = req.get("overrides", {})
        machine = self.store.flattened("machine", req["machine"], ov.get("machine"))
        process = self.store.flattened("process", req["process"], ov.get("process"))
        filament = self.store.flattened("filament", req["filament"], ov.get("filament"))
        if req.get("bed_type"):
            process["curr_bed_type"] = req["bed_type"]
        for n, d in (("machine", machine), ("process", process), ("filament", filament)):
            (f / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

        out = f / "out"
        out.mkdir(exist_ok=True)
        cmd = [ORCA_BIN, "--load-settings", f"{f / 'machine.json'};{f / 'process.json'}",
               "--load-filaments", str(f / "filament.json"),
               "--orient", "1" if req.get("orient") else "0",
               "--arrange", "1" if req.get("arrange") else "0",
               "--slice", "0", "--outputdir", str(out), str(f / "plate.3mf")]
        env = dict(os.environ)
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(f), env=env,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=1800)
        job.log = stdout.decode("utf-8", errors="ignore")
        gfiles = sorted(out.glob("*.gcode"))
        if proc.returncode != 0 or not gfiles:
            raise RuntimeError(cli_error(proc.returncode or 0))
        gpath = f / "result.gcode"
        shutil.move(str(gfiles[0]), gpath)
        info = await asyncio.to_thread(gcode.parse, gpath, f / "preview.bin")
        info["size"] = gpath.stat().st_size
        info["machine"], info["process"], info["filament"] = req["machine"], req["process"], req["filament"]
        info["bed_type"] = req.get("bed_type", "")
        job.result = info
