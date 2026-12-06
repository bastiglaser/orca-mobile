"""Bild/Logo → Umriss für ein 3D-Relief. Hintergrund (transparent oder Randfarbe) fällt weg,
die übrigen Farben werden auf höchstens 4 zusammengefasst – je Farbe kann ein eigenes Teil entstehen."""
from __future__ import annotations

import io
import json
import uuid
from collections import OrderedDict
from pathlib import Path

import numpy as np

import manifold3d as m3

from .geo import ShapeError

MAX_PX = 320
_cache: OrderedDict = OrderedDict()


class ImageError(ShapeError):
    pass


def store(data: bytes, folder: Path) -> dict:
    from PIL import Image, ImageOps
    if not data:
        raise ImageError("Die Datei ist leer.")
    if len(data) > 20 * 1024 * 1024:
        raise ImageError("Bild zu groß (max. 20 MB).")
    try:
        Image.MAX_IMAGE_PIXELS = 40_000_000  # riesige Bilder gar nicht erst auspacken (Speicher)
        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (MAX_PX * 2, MAX_PX * 2))  # JPEG gleich verkleinert laden
        img = ImageOps.exif_transpose(img).convert("RGBA")
    except Exception as ex:  # noqa: BLE001
        raise ImageError("Bild konnte nicht gelesen werden (PNG, JPG, WebP, GIF, BMP).") from ex
    img.thumbnail((MAX_PX, MAX_PX))
    a = np.asarray(img).astype(np.int32)
    h, w = a.shape[:2]
    rgb, alpha = a[:, :, :3], a[:, :, 3]
    if (alpha < 128).mean() > 0.02:  # echte Transparenz → das ist der Hintergrund
        fg = alpha >= 128
    else:  # sonst: häufigste Farbe am Rand ist der Hintergrund
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        q = (border // 24)
        keys, counts = np.unique(q, axis=0, return_counts=True)
        bg = border[(q == keys[counts.argmax()]).all(axis=1)].mean(axis=0)
        fg = np.abs(rgb - bg).sum(axis=2) > 90
    if fg.sum() < 20:
        raise ImageError("Im Bild wurde kein Motiv erkannt (alles Hintergrund).")
    # Motivfarben auf höchstens 4 reduzieren (k-Means, wenige Durchläufe reichen)
    px = rgb[fg].astype(np.float64)
    k = min(4, len(np.unique((px // 32).astype(int), axis=0)))
    rng = np.random.default_rng(1)
    centers = px[rng.choice(len(px), size=k, replace=False)]
    for _ in range(12):
        lab = ((px[:, None, :] - centers[None]) ** 2).sum(axis=2).argmin(axis=1)
        centers = np.array([px[lab == i].mean(axis=0) if (lab == i).any() else centers[i] for i in range(k)])
    # sehr ähnliche Farben zusammenlegen, winzige Anteile (Kantenpixel) dem nächsten Nachbarn geben
    share = np.bincount(lab, minlength=k) / len(lab)
    keep = [i for i in np.argsort(-share) if share[i] >= 0.03]
    merged = []
    for i in keep:
        if all(np.abs(centers[i] - centers[j]).sum() > 80 for j in merged):
            merged.append(i)
    centers = centers[merged]
    lab = ((px[:, None, :] - centers[None]) ** 2).sum(axis=2).argmin(axis=1)
    labels = np.full((h, w), 255, dtype=np.uint8)
    labels[fg] = lab
    # auf das Motiv zuschneiden (1 px Rand) – „Breite“ ist dann die Breite des Logos, nicht des Bildes
    ys, xs = np.nonzero(fg)
    y0, y1, x0, x1 = max(ys.min() - 1, 0), min(ys.max() + 2, h), max(xs.min() - 1, 0), min(xs.max() + 2, w)
    labels = np.ascontiguousarray(labels[y0:y1, x0:x1])
    img = img.crop((x0, y0, x1, y1))
    h, w = labels.shape
    ref = uuid.uuid4().hex[:12]
    folder.mkdir(parents=True, exist_ok=True)
    np.save(folder / f"{ref}.npy", labels)
    img.save(folder / f"{ref}.png")
    colors = [{"hex": "#%02x%02x%02x" % tuple(int(x) for x in c), "share": round(float((lab == i).mean()), 3)} for i, c in enumerate(centers)]
    (folder / f"{ref}.json").write_text(json.dumps({"w": w, "h": h, "colors": colors}))
    return {"ref": ref, "w": w, "h": h, "colors": colors}


def cross_section(ref: str, layer: int, inv: bool, width_mm: float, folder: Path | None):
    """Umriss eines Bildes (alle Motivpixel oder nur eine Farbe) in mm, Breite width_mm."""
    if not ref.isalnum() or folder is None or not (folder / f"{ref}.npy").exists():
        raise ImageError("Das Bild fehlt auf dem Server – bitte neu hinzufügen.")
    key = (ref, layer, inv)
    if key not in _cache:
        labels = np.load(folder / f"{ref}.npy")
        mask = labels != 255 if layer < 0 else labels == layer
        if inv:
            mask = ~mask
        h, w = mask.shape
        rects = []
        for y in range(h):
            row = np.concatenate([[False], mask[y], [False]])
            d = np.diff(row.astype(np.int8))
            starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
            yy = h - 1 - y  # Bild oben = +Y
            rects += [[(x0, yy), (x1, yy), (x1, yy + 1), (x0, yy + 1)] for x0, x1 in zip(starts, ends)]
        if not rects:
            raise ImageError("Diese Farbe kommt im Bild nicht vor.")
        cs = m3.CrossSection(rects, m3.FillRule.Positive)
        # Pixeltreppen glätten: kleine Lücken schließen, Ecken runden, Punkte sparen
        cs = cs.offset(0.45, m3.JoinType.Round, 2.0, 8).offset(-0.45, m3.JoinType.Round, 2.0, 8).simplify(0.25)
        _cache[key] = (cs, w)
        while len(_cache) > 24:
            _cache.popitem(last=False)
    cs, w = _cache[key]
    if cs.area() < 1:
        raise ImageError("Das Motiv ist zu klein.")
    f = width_mm / w
    h = np.load(folder / f"{ref}.npy", mmap_mode="r").shape[0]
    return cs.translate([-w / 2, -h / 2]).scale([f, f])  # Bildmitte = Bezugspunkt: Farbteile passen aufeinander
