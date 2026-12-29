"""G-Code auswerten: Linien je Schicht/Typ für die Vorschau + Statistik aus dem Orca-Footer."""
from __future__ import annotations

import math
import mmap
import os
import re
import struct
import threading
import zlib
from array import array
from pathlib import Path

import numpy as np

# Reihenfolge = Farbindex in der App (Orca-Farben)
TYPES = ["Outer wall", "Inner wall", "Overhang wall", "Sparse infill", "Internal solid infill",
         "Top surface", "Bottom surface", "Bridge", "Internal Bridge", "Gap infill", "Skirt", "Brim",
         "Support", "Support interface", "Support transition", "Prime tower", "Ironing", "Custom", "Travel"]
TYPE_IDX = {t.lower(): i for i, t in enumerate(TYPES)}
TRAVEL = TYPES.index("Travel")
CUSTOM = TYPES.index("Custom")

_word = re.compile(r"([XYZEIJ])(-?\d*\.?\d+)")
# Der Großteil jedes G-Codes: viele Druckzeilen „G1 X… Y… E…“ hintereinander. Solche Blöcke rechnet numpy am Stück.
_NUM = rb"-?\d*\.?\d+"
_run = re.compile(rb"(?:G1 X" + _NUM + rb" Y" + _NUM + rb" E" + _NUM + rb"\n){6,20000}")
_run_words = bytes.maketrans(b"GXYE\n", b"     ")


# Doppelte Extrusion (Arachne-Fehler in Orca/Bambu/Prusa/Cura, Meldung 12/2026): zwei fast deckungsgleiche Druckbahnen
# derselben Schicht. Wir suchen parallele Bahnen < ~0,1 mm Abstand (echte Nachbarlinien liegen ≥ 0,3 mm auseinander).
_DBL_TYPES = [TYPE_IDX[t.lower()] for t in ("Outer wall", "Inner wall", "Overhang wall", "Sparse infill", "Internal solid infill",
                                            "Top surface", "Bottom surface", "Bridge", "Internal Bridge", "Gap infill")]
DBL_MIN_MM = 30.0   # ab so viel doppelt belegter Bahnlänge in einer Schicht melden


def double_extrusion(segs, typ, layer_start: list[int], cell: float = 0.2, step: float = 0.1) -> list[dict]:
    """Liefert [{layer, z?, mm}] für Schichten mit mehr als DBL_MIN_MM doppelt gedruckter Bahn. Nur zur Warnung."""
    n = len(typ)
    if n < 10 or not layer_start:
        return []
    a = np.frombuffer(segs, dtype=np.float32).reshape(-1, 5)
    t = np.frombuffer(typ, dtype=np.uint8)
    out = []
    bounds = list(layer_start) + [n]
    for li in range(len(layer_start)):
        lo, hi = bounds[li], bounds[li + 1]
        if hi - lo < 10:
            continue
        sel = np.nonzero(np.isin(t[lo:hi], _DBL_TYPES))[0]
        if len(sel) < 10:
            continue
        seg = a[lo:hi][sel].astype(np.float64)
        dx, dy = seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]
        ln = np.hypot(dx, dy)
        ok = ln >= 0.3
        if ok.sum() < 10:
            continue
        seg, dx, dy, ln, sid = seg[ok], dx[ok], dy[ok], ln[ok], sel[ok]
        cnt = np.maximum(1, np.ceil(ln / step).astype(np.int64))
        rep = np.repeat(np.arange(len(ln)), cnt)
        first = np.cumsum(cnt) - cnt
        f = (np.arange(len(rep)) - first[rep] + 0.5) / cnt[rep]
        px, py = seg[rep, 0] + dx[rep] * f, seg[rep, 1] + dy[rep] * f
        key = (np.floor(px / cell).astype(np.int64) + 1_000_000) * 4_000_000 + (np.floor(py / cell).astype(np.int64) + 1_000_000)
        order = np.argsort(key, kind="stable")
        k2, r2 = key[order], rep[order]
        ux, uy = dx / ln, dy / ln
        flag = np.zeros(len(k2), dtype=bool)
        for off in (1, 2, 3):   # nicht nur direkte Nachbarn vergleichen (mehrere Punkte je Zelle)
            if len(k2) <= off:
                break
            ra, rb = r2[off:], r2[:-off]
            hit = (k2[off:] == k2[:-off]) & (np.abs(sid[ra] - sid[rb]) > 6) & \
                  (np.abs(ux[ra] * uy[rb] - uy[ra] * ux[rb]) < 0.1)
            flag[off:] |= hit
            flag[:-off] |= hit
        mm = float(flag.sum()) * step / 2   # beide Bahnen sind markiert → halbieren = Länge der doppelten Strecke
        if mm >= DBL_MIN_MM:
            out.append({"layer": li, "mm": round(mm)})
    return out


def parse(path: Path, out_bin: Path, with_travel: bool = False, progress=None) -> dict:
    x = y = z = e = 0.0
    abs_xyz, abs_e = True, False
    cur_type = CUSTOM
    tool = 0
    # Kompakte Puffer statt Python-Listen mit Tupeln: 4 Byte je Wert statt ~30 Byte je Python-Zahl.
    # Bei vollen, bunten Platten (mehrere Mio. Linienstücke) spart das über 1 GB RAM (wichtig für Raspberry Pi).
    segs = array("f")    # je Linienstück x0, y0, x1, y1, z
    typ = array("B")     # Linientyp
    tools = array("B")   # Werkzeug/Filament
    layer = -1
    layer_z: list[float] = []
    layer_start: list[int] = []
    stats: dict = {}
    # für die Vorschau-Farben wie in Orca: je Linienstück Geschwindigkeit, Breite, Höhe, Lüfter, Temperatur
    feed = 0.0            # mm/min
    width = height = 0.0  # aus ;WIDTH: / ;HEIGHT:
    fan = 0.0             # %
    temp = 0.0            # °C
    ext = array("f")      # je Linienstück 5 Werte (Geschw., Breite, Höhe, Lüfter, Temperatur)

    def new_layer(zv):
        nonlocal layer
        layer += 1
        layer_z.append(zv)
        layer_start.append(len(typ))

    total = path.stat().st_size if progress else 0
    done = 0
    nxt = 0
    size = path.stat().st_size
    with open(path, "rb") as bf, (mmap.mmap(bf.fileno(), 0, access=mmap.ACCESS_READ) if size else bf) as fh:
        while True:
            pos = fh.tell()
            block = _run.match(fh, pos) if abs_xyz and layer >= 0 and fh.read(4) == b"G1 X" else None
            if block:
                fh.seek(block.end())
                w4 = np.fromstring(block.group().translate(_run_words), dtype=np.float64, sep=" ").reshape(-1, 4)
                px, py = np.concatenate(([x], w4[:, 1])), np.concatenate(([y], w4[:, 2]))
                de = np.diff(w4[:, 3], prepend=e) if abs_e else w4[:, 3]
                hit = (np.diff(px) != 0) | (np.diff(py) != 0)
                if not with_travel:
                    hit &= de > 1e-6
                k = int(hit.sum())
                if k:
                    s5 = np.empty((k, 5), dtype=np.float32)
                    s5[:, 0], s5[:, 1], s5[:, 2], s5[:, 3], s5[:, 4] = px[:-1][hit], py[:-1][hit], px[1:][hit], py[1:][hit], z
                    segs.frombytes(s5.tobytes())
                    typ.frombytes(np.where(de[hit] > 1e-6, cur_type, TRAVEL).astype(np.uint8).tobytes())
                    tools.extend([tool] * k)
                    ext.extend(array("f", (feed / 60, width, height, fan, temp)) * k)
                x, y = float(px[-1]), float(py[-1])
                e = float(w4[-1, 3]) if abs_e else e + float(w4[:, 3].sum())
                if progress:
                    done += block.end() - pos
                    if done >= nxt:
                        progress(min(done / total, 1.0) if total else 0.0)
                        nxt = done + max(total // 100, 65536)
                continue
            fh.seek(pos)
            raw = fh.readline()
            if not raw:
                break
            raw = raw.decode("utf-8", errors="ignore")
            if progress:  # Fortschritt in Bruchteilen der Dateigröße melden (gleichmäßiger Balken bei großen G-Codes)
                done += len(raw)
                if done >= nxt:
                    progress(min(done / total, 1.0) if total else 0.0)
                    nxt = done + max(total // 100, 65536)
            if raw.startswith(";"):
                c = raw[1:].strip()
                if c.startswith("TYPE:"):
                    cur_type = TYPE_IDX.get(c[5:].strip().lower(), CUSTOM)
                elif c.startswith("WIDTH:"):
                    try:
                        width = float(c[6:])
                    except ValueError:
                        pass
                elif c.startswith("HEIGHT:"):
                    try:
                        height = float(c[7:])
                    except ValueError:
                        pass
                elif c == "LAYER_CHANGE" or c == "CHANGE_LAYER":
                    pass
                elif c.startswith("Z_HEIGHT:"):  # Bambu-Stil (Orca für BBL-Drucker): statt „;Z:“
                    try:
                        new_layer(float(c[9:]))
                    except ValueError:
                        pass
                elif c.startswith("FEATURE:"):
                    cur_type = TYPE_IDX.get(c[8:].strip().lower(), CUSTOM)
                elif c.startswith("LINE_WIDTH:"):
                    try:
                        width = float(c[11:])
                    except ValueError:
                        pass
                elif c.startswith("LAYER_HEIGHT:"):
                    try:
                        height = float(c[13:])
                    except ValueError:
                        pass
                elif c.startswith("model printing time:"):  # „model printing time: 10m 49s; total estimated time: 11m 9s“
                    for part in c.split(";"):
                        k2, _, v2 = part.partition(":")
                        if k2.strip() in ("model printing time", "total estimated time"):
                            stats[k2.strip()] = v2.strip()
                elif c.startswith("Z:"):
                    try:
                        new_layer(float(c[2:]))
                    except ValueError:
                        pass
                elif "=" in c:
                    k, _, v = c.partition("=")
                    k = k.strip()
                    if k in ("estimated printing time (normal mode)", "total filament used [g]", "filament used [g]",
                             "filament used [mm]", "total layers count", "filament used [cm3]", "total filament weight [g]",
                             "model printing time", "total estimated time"):
                        stats[k] = v.strip()
                continue
            line = raw.split(";", 1)[0].strip()
            if not line:
                continue
            cmd = line.split(None, 1)[0].upper()
            if len(cmd) >= 2 and cmd[0] == "T" and cmd[1:].isdigit():
                if len(cmd) <= 4 and int(cmd[1:]) <= 255:  # T1000, T65535 u. Ä. sind Sonderbefehle, kein Filament
                    tool = int(cmd[1:])
                continue
            if cmd in ("M106", "M107"):
                m = re.search(r"S(\d*\.?\d+)", line)
                if cmd == "M107":
                    fan = 0.0
                elif m:
                    v = float(m.group(1))
                    fan = v / 255 * 100 if v > 1.0 else v * 100
                continue
            if cmd in ("M104", "M109"):
                m = re.search(r"S(\d*\.?\d+)", line)
                if m and not re.search(r"\bT[1-9]", line):
                    temp = float(m.group(1))
                continue
            if cmd == "G90":
                abs_xyz = True
            elif cmd == "G91":
                abs_xyz = False
            elif cmd == "M82":
                abs_e = True
            elif cmd == "M83":
                abs_e = False
            elif cmd == "G92":
                for k, v in _word.findall(line):
                    if k == "E":
                        e = float(v)
            elif cmd in ("G0", "G1", "G2", "G3"):
                w = {k: float(v) for k, v in _word.findall(line)}
                mf = re.search(r"F(\d*\.?\d+)", line)
                if mf:
                    feed = float(mf.group(1))
                nx = (w["X"] if abs_xyz else x + w["X"]) if "X" in w else x
                ny = (w["Y"] if abs_xyz else y + w["Y"]) if "Y" in w else y
                nz = (w["Z"] if abs_xyz else z + w["Z"]) if "Z" in w else z
                extr = False
                if "E" in w:
                    de = w["E"] - e if abs_e else w["E"]
                    e = w["E"] if abs_e else e + w["E"]
                    extr = de > 1e-6
                if layer < 0 and extr:
                    new_layer(nz)
                moved = (nx != x or ny != y)
                if moved and (extr or with_travel) and layer >= 0:
                    t = cur_type if extr else TRAVEL
                    if cmd in ("G2", "G3") and ("I" in w or "J" in w):
                        cx, cy = x + w.get("I", 0.0), y + w.get("J", 0.0)
                        a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                        r = math.hypot(x - cx, y - cy)
                        if cmd == "G2" and a1 >= a0:
                            a1 -= 2 * math.pi
                        if cmd == "G3" and a1 <= a0:
                            a1 += 2 * math.pi
                        n = max(2, min(32, int(abs(a1 - a0) * r / 1.0)))
                        px, py = x, y
                        for i in range(1, n + 1):
                            a = a0 + (a1 - a0) * i / n
                            qx, qy = (cx + r * math.cos(a), cy + r * math.sin(a)) if i < n else (nx, ny)
                            segs.extend((px, py, qx, qy, nz))
                            typ.append(t)
                            tools.append(tool)
                            ext.extend((feed / 60, width, height, fan, temp))
                            px, py = qx, qy
                    else:
                        segs.extend((x, y, nx, ny, nz))
                        typ.append(t)
                        tools.append(tool)
                        ext.extend((feed / 60, width, height, fan, temp))
                x, y, z = nx, ny, nz

    n_seg = len(typ)
    with open(out_bin, "wb") as fh:
        fh.write(struct.pack("<II", n_seg, len(layer_start)))
        fh.write(np.array(layer_start, dtype=np.uint32).tobytes())
        fh.write(np.array(layer_z, dtype=np.float32).tobytes())
        fh.write(segs.tobytes())
        fh.write(typ.tobytes())
        fh.write(tools.tobytes())
        # Erweiterung (ab 0.6): Kennung + je Größe ein float32-Block (Geschw. mm/s, Breite, Höhe, Lüfter %, Temperatur)
        fh.write(b"EXT1")
        ea = np.frombuffer(ext, dtype=np.float32).reshape(-1, 5)
        for k in range(5):
            fh.write(np.ascontiguousarray(ea[:, k]).tobytes())
    try:
        dbl = double_extrusion(segs, typ, layer_start)
    except Exception:  # nur Hinweis – nie den Slice daran scheitern lassen
        dbl = []
    del segs, ext
    used = sorted(set(typ))
    if "estimated printing time (normal mode)" not in stats and stats.get("total estimated time"):
        stats["estimated printing time (normal mode)"] = stats["total estimated time"]  # Bambu-Kopf
    return {"segments": n_seg, "layers": len(layer_start), "types": TYPES, "used_types": used,
            "used_tools": sorted(set(tools)),
            "max_z": max(layer_z) if layer_z else 0, "stats": stats, "double_extrusion": dbl[:50]}


def compact(bin_path: Path, out: Path) -> None:
    """Vorschau fürs Handy klein packen (gzip): Spalten statt Zeilen, nur die Änderung zum vorigen Linienstück, Bytes nach
    Stellenwert sortiert – fast alles wird 0. Koordinaten in µm (feiner schreibt Orca nicht). Gegenstück: preview.js unpack().
    Aufbau: „OMP2“, n, Schichten, Spaltenzahl, Schichtanfänge u32, Schichthöhen f32, Typen u8, Werkzeuge u8,
    dann je Spalte 4 Byte-Ebenen: x0−x1(vorher), y0−y1(vorher), x1−x0, y1−y0, z und je nach Datei 5 Zusatzwerte (Bits der f32)."""
    buf = bin_path.read_bytes()
    n, nl = struct.unpack_from("<II", buf)
    o = 8 + nl * 8
    segs = np.frombuffer(buf, "<f4", n * 5, o).reshape(n, 5)
    o += n * 20
    has_tools = len(buf) >= o + 2 * n
    tools = buf[o + n:o + 2 * n] if has_tools else bytes(n)
    eo = o + 2 * n
    has_ext = len(buf) >= eo + 4 + n * 20 and buf[eo:eo + 4] == b"EXT1"
    q = np.rint(segs.astype(np.float64) * 1000).astype(np.int32)
    delta = lambda a: np.diff(a, prepend=a.dtype.type(0))
    cols = [q[:, 0] - np.concatenate(([0], q[:-1, 2])).astype(np.int32), q[:, 1] - np.concatenate(([0], q[:-1, 3])).astype(np.int32),
            q[:, 2] - q[:, 0], q[:, 3] - q[:, 1], delta(q[:, 4])]
    if has_ext:
        cols += [delta(np.frombuffer(buf, "<u4", n, eo + 4 + k * n * 4)) for k in range(5)]
    z = zlib.compressobj(4, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    tmp = out.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")  # zwei Geräte gleichzeitig: jeder schreibt seine eigene
    with open(tmp, "wb") as fh:
        fh.write(z.compress(b"OMP2" + struct.pack("<III", n, nl, len(cols)) + buf[8:8 + nl * 8] + buf[o:o + n] + tools))
        for c in cols:
            if c.dtype == np.int32:  # Vorzeichen ins letzte Bit: kleine negative Werte bleiben klein
                c = ((c << 1) ^ (c >> 31)).view(np.uint32)
            fh.write(z.compress(c.astype("<u4").view(np.uint8).reshape(n, 4).T.tobytes()))
        fh.write(z.flush())
    tmp.replace(out)


def thumbnail(bin_path: Path, out_png: Path, colors: list[str] | None = None, size: int = 320,
              max_segs: int = 250_000) -> None:
    """Kleines Schrägbild des gesliceten Objekts aus preview.bin (für die Geräteübersicht).
    Unabhängig davon, ob Orca selbst ein Vorschaubild in den G-Code schreibt."""
    from PIL import Image, ImageDraw

    with open(bin_path, "rb") as fh:
        n, nl = struct.unpack("<II", fh.read(8))
        fh.seek(8 + nl * 8)
        segs = np.frombuffer(fh.read(n * 20), dtype=np.float32).reshape(n, 5)
        typ = np.frombuffer(fh.read(n), dtype=np.uint8)
        tools = np.frombuffer(fh.read(n), dtype=np.uint8)
    keep = (typ != TRAVEL) & (typ != TYPES.index("Skirt")) & (typ != CUSTOM)  # ohne Reinigungslinie/Startcode
    segs, tools = segs[keep], tools[keep]
    if not len(segs):
        raise ValueError("keine Druckbahnen")
    if len(segs) > max_segs:  # für schnelle Vorschau ausdünnen (gleichmäßig über alle Schichten)
        idx = np.linspace(0, len(segs) - 1, max_segs).astype(np.int64)
        segs, tools = segs[idx], tools[idx]
    # Schrägansicht von vorn links (wie die Platte in der App): um z drehen, dann kippen
    c, s, tilt = math.cos(math.radians(-35)), math.sin(math.radians(-35)), 0.55
    x0, y0, x1, y1, z = (segs[:, k] for k in range(5))
    def proj(x, y):
        u = x * c - y * s
        d = x * s + y * c
        return u, -z - d * tilt
    u0, v0 = proj(x0, y0)
    u1, v1 = proj(x1, y1)
    lo_u, hi_u = min(u0.min(), u1.min()), max(u0.max(), u1.max())
    lo_v, hi_v = min(v0.min(), v1.min()), max(v0.max(), v1.max())
    ss = size * 2  # doppelt zeichnen und verkleinern = glatte Linien
    pad = ss * 0.06
    scale = (ss - 2 * pad) / max(hi_u - lo_u, hi_v - lo_v, 1e-3)
    ox = (ss - (hi_u - lo_u) * scale) / 2 - lo_u * scale
    oy = (ss - (hi_v - lo_v) * scale) / 2 - lo_v * scale
    P = np.stack([u0 * scale + ox, v0 * scale + oy, u1 * scale + ox, v1 * scale + oy], axis=1)
    pal = colors or ["#00a896", "#f0a020", "#4d80ba", "#e5534b"]
    def rgb(h):
        h = (h or "#00a896").lstrip("#")[:6].ljust(6, "0")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    zmin, zmax = float(z.min()), float(z.max())
    shade = np.clip(((z - zmin) / max(zmax - zmin, 1e-3) * 5).astype(np.int64), 0, 4)  # unten dunkler, oben heller
    order = np.argsort(z, kind="stable")  # von unten nach oben zeichnen
    img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    w = max(2, int(ss / 160))
    cache: dict[tuple, tuple] = {}
    for i in order:
        key = (int(tools[i]), int(shade[i]))
        col = cache.get(key)
        if col is None:
            r, g, b = rgb(pal[key[0] % len(pal)])
            f = 0.6 + 0.1 * key[1]
            col = cache[key] = (min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f)), 255)
        dr.line(tuple(P[i]), fill=col, width=w)
    img.resize((size, size), Image.LANCZOS).save(out_png, "PNG", optimize=True)


def embed_thumbnails(gpath: Path, bin_path: Path, colors: list[str] | None = None, sizes=(320, 160)) -> bool:
    """Schreibt Vorschaubilder (Orca-Format „; thumbnail begin BxH LEN“) in den G-Code, falls Orca keine geliefert
    hat (Orca-CLI ohne Bildschirm rendert oft keine) – der Drucker (z. B. Centauri Carbon) zeigt sie im Display.
    Gibt True zurück, wenn eingefügt wurde."""
    import base64, io, shutil, tempfile
    with open(gpath, "rb") as fh:
        head = fh.read(400_000)
    if b"; thumbnail begin" in head or b"; thumbnail_JPG begin" in head or b"; thumbnail_QOI begin" in head:
        return False
    from PIL import Image
    tmp = Path(tempfile.mkdtemp(prefix="thumb_"))
    try:
        big = tmp / "t.png"
        thumbnail(bin_path, big, colors, size=max(sizes))
        im = Image.open(big)
        block = ["; THUMBNAIL_BLOCK_START", ";"]
        for s in sizes:
            buf = io.BytesIO()
            (im if im.size == (s, s) else im.resize((s, s), Image.LANCZOS)).save(buf, "PNG")
            b64 = base64.b64encode(buf.getvalue()).decode()
            block.append(f"; thumbnail begin {s}x{s} {len(b64)}")
            block += ["; " + b64[i:i + 78] for i in range(0, len(b64), 78)]
            block += ["; thumbnail end", ";"]
        block.append("; THUMBNAIL_BLOCK_END")
        ins = ("\n".join(block) + "\n").encode()
        m = re.search(rb"; HEADER_BLOCK_END[^\n]*\n", head)
        pos = m.end() if m else 0
        out = tmp / "g.gcode"
        with open(gpath, "rb") as src, open(out, "wb") as dst:
            dst.write(src.read(pos)); dst.write(ins)
            shutil.copyfileobj(src, dst, 1 << 20)
        shutil.move(str(out), gpath)
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
