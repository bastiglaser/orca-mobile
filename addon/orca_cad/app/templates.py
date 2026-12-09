"""Vorlagen mit Schiebereglern: jede erzeugt normale Formen (Körper/Löcher), die man danach frei weiterbearbeiten kann.
Koordinaten: Mitte ungefähr bei (0,0), Boden bei z=0."""
from __future__ import annotations

import math

import numpy as np

from . import geo


def S(kind, pos, p, rot=(0, 0, 0), hole=False, color=1):
    return {"kind": kind, "pos": [float(x) for x in pos], "rot": [float(x) for x in rot], "p": p, "hole": hole, "color": color}


def G(children, **kw):
    return {"kind": "group", "children": children, "hole": False, "color": 0, **kw}


def num(k, label, v, lo, hi, step=1, unit="mm"):
    return {"k": k, "label": label, "type": "num", "v": v, "min": lo, "max": hi, "step": step, "unit": unit}


def chk(k, label, v=0):
    return {"k": k, "label": label, "type": "check", "v": v}


GF_SIZE = [num("ux", "Raster X (42 mm)", 2, 1, 6, 1, ""), num("uy", "Raster Y (42 mm)", 1, 1, 6, 1, "")]


TEMPLATES = {
    "box": {"name": "Box mit Deckel", "icon": "📦", "params": [
        num("L", "Länge außen", 60, 15, 250), num("B", "Breite außen", 40, 15, 250), num("H", "Höhe außen", 30, 8, 200),
        num("t", "Wandstärke", 2, 0.8, 6, 0.2), num("r", "Eckenradius", 4, 0, 30, 0.5),
        num("c", "Spiel Deckel", 0.25, 0, 1, 0.05), num("lip", "Deckelrand", 5, 2, 20, 0.5)]},
    "sign": {"name": "Schild mit Text", "icon": "🏷️", "params": [
        {"k": "text", "label": "Text", "type": "text", "v": "Werkstatt"},
        num("th", "Schrifthöhe", 10, 3, 60, 0.5), num("pad", "Rand", 5, 1, 30, 0.5), num("t", "Plattendicke", 2.4, 0.8, 10, 0.2),
        num("tr", "Schrift erhaben", 1, 0.2, 5, 0.2), num("r", "Eckenradius", 3, 0, 20, 0.5),
        num("hole", "Aufhängeloch Ø (0 = keins)", 4, 0, 10, 0.5),
        {"k": "tc", "label": "Schriftfarbe (Filament)", "type": "color", "v": 2}]},
    "label": {"name": "Beschriftungsschild", "icon": "🔖", "params": [
        {"k": "text", "label": "Text Zeile 1", "type": "text", "v": "Schrauben"},
        {"k": "text2", "label": "Zeile 2 (leer = keine)", "type": "text", "v": ""},
        num("th", "Schrifthöhe", 8, 3, 60, 0.5), num("W", "Breite (0 = passend zum Text)", 0, 0, 250, 1),
        num("H", "Höhe (0 = passend zum Text)", 0, 0, 150, 1), num("pad", "Rand um den Text", 4, 1, 30, 0.5),
        num("t", "Dicke", 2, 0.8, 10, 0.2), num("tr", "Schrift erhaben", 0.8, 0.2, 5, 0.2),
        num("r", "Eckenradius", 2, 0, 20, 0.5), chk("frame", "Rahmen in Schriftfarbe"),
        {"k": "bc", "label": "Hintergrundfarbe (Filament)", "type": "color", "v": 1},
        {"k": "tc", "label": "Schriftfarbe (Filament)", "type": "color", "v": 2}]},
    "hook": {"name": "Wandhaken", "icon": "🪝", "params": [
        num("w", "Breite", 15, 5, 60), num("ph", "Höhe Rückwand", 50, 15, 200), num("D", "Hakenweite", 25, 8, 120),
        num("t", "Dicke", 5, 2, 15, 0.5), num("tip", "Spitze", 10, 0, 60), num("d", "Schraubloch Ø (0 = keins)", 4, 0, 10, 0.5)]},
    "stand": {"name": "Handyständer", "icon": "📱", "params": [
        num("w", "Breite", 70, 20, 200), num("a", "Neigung", 65, 40, 85, 1, "°"), num("dt", "Gerätedicke", 12, 5, 30, 0.5),
        num("bd", "Standtiefe", 80, 40, 200), num("L", "Lehnenlänge", 90, 30, 200), num("t", "Materialstärke", 5, 2, 12, 0.5),
        num("lip", "Vorderkante", 15, 5, 40)]},
    "spacer": {"name": "Distanzhülse", "icon": "⭕", "params": [
        num("D", "Außen-Ø", 12, 3, 100, 0.5), num("d", "Innen-Ø (0 = voll)", 5.3, 0, 95, 0.1), num("h", "Höhe", 10, 0.5, 150, 0.5)]},
    "clip": {"name": "Kabelclip", "icon": "🔌", "params": [
        num("cd", "Kabel-Ø", 6, 2, 30, 0.5), num("w", "Breite", 8, 3, 30, 0.5), num("t", "Wandstärke", 1.6, 0.8, 4, 0.2),
        num("d", "Schraubloch Ø", 3.5, 0, 6, 0.5)]},
    "keychain": {"name": "Schlüsselanhänger", "icon": "🔑", "params": [
        {"k": "text", "label": "Text", "type": "text", "v": "Basti"},
        num("th", "Schrifthöhe", 9, 4, 30, 0.5), num("t", "Dicke", 3, 1.5, 8, 0.2), num("tr", "Schrift erhaben", 1, 0.4, 3, 0.2),
        num("ring", "Ösen-Ø innen", 5, 3, 12, 0.5), {"k": "tc", "label": "Schriftfarbe (Filament)", "type": "color", "v": 2}]},
    "coaster": {"name": "Untersetzer", "icon": "☕", "params": [
        num("D", "Durchmesser", 95, 50, 200), num("n", "Ecken (0 = rund)", 0, 0, 12, 1, ""), num("t", "Dicke", 3, 1.6, 8, 0.2),
        num("rim", "Rand hoch", 1.5, 0, 5, 0.5), {"k": "text", "label": "Text / Initiale (leer = keiner)", "type": "text", "v": "B"},
        {"k": "tc", "label": "Farbe Text und Rand", "type": "color", "v": 2}]},
    "divider": {"name": "Sortierbox mit Fächern", "icon": "🗃️", "params": [
        num("L", "Länge", 120, 30, 250), num("B", "Breite", 80, 20, 250), num("H", "Höhe", 35, 10, 150),
        num("nx", "Fächer in X", 3, 1, 10, 1, ""), num("ny", "Fächer in Y", 2, 1, 10, 1, ""), num("t", "Wandstärke", 1.6, 0.8, 5, 0.2),
        num("r", "Eckenradius", 3, 0, 20, 0.5)]},
    "gridfinity": {"name": "Gridfinity-Box", "icon": "🔲", "params": [
        *GF_SIZE, num("uh", "Höhe (7 mm)", 3, 2, 12, 1, ""),
        num("div", "Fächer in X", 1, 1, 8, 1, ""), num("divy", "Fächer in Y", 1, 1, 8, 1, ""), num("wall", "Wandstärke", 1.2, 0.8, 3, 0.1),
        chk("lip", "Stapelrand (Boxen stapelbar)", 1), chk("magnets", "Magnetlöcher unten (6 × 2 mm)"), chk("screws", "Schraublöcher unten (M3)"),
        chk("label", "Beschriftungslasche hinten"), chk("scoop", "Griffmulde vorne (Kleinteile rausholen)")]},
    "gfbase": {"name": "Gridfinity-Grundplatte", "icon": "▦", "params": [
        num("ux", "Raster X (42 mm)", 3, 1, 8, 1, ""), num("uy", "Raster Y (42 mm)", 3, 1, 8, 1, ""),
        chk("magnets", "Mit Boden und Magnetlöchern (dicker)")]},
    "gfbits": {"name": "Gridfinity-Bithalter", "icon": "🔩", "params": [
        *GF_SIZE, num("uh", "Höhe (7 mm)", 3, 2, 8, 1, ""), num("sw", "Bit-Schlüsselweite (1/4\" = 6,35)", 6.35, 3, 13, 0.05),
        num("c", "Spiel", 0.3, 0, 1, 0.05), num("pitch", "Lochabstand", 10, 7, 30, 0.5), num("depth", "Lochtiefe", 10, 4, 40, 0.5),
        chk("lip", "Stapelrand", 0), chk("magnets", "Magnetlöcher unten")]},
    "gftools": {"name": "Gridfinity-Werkzeughalter", "icon": "🪛", "params": [
        *GF_SIZE, num("uh", "Höhe (7 mm)", 4, 2, 12, 1, ""), num("d", "Loch-Ø (Schraubendreher, Stifte)", 12, 3, 40, 0.5),
        num("pitch", "Lochabstand", 17, 5, 60, 0.5), num("rows", "Reihen", 2, 1, 8, 1, ""), num("depth", "Lochtiefe", 20, 4, 80, 0.5),
        chk("lip", "Stapelrand", 0), chk("magnets", "Magnetlöcher unten")]},
    "penholder": {"name": "Stiftehalter", "icon": "✏️", "params": [
        num("D", "Durchmesser", 70, 30, 150), num("H", "Höhe", 95, 30, 200), num("n", "Ecken (0 = rund)", 6, 0, 12, 1, ""),
        num("t", "Wandstärke", 2, 1, 6, 0.2), num("b", "Bodenstärke", 2, 1, 6, 0.2)]},
    "gear": {"name": "Zahnrad", "icon": "⚙️", "params": [
        num("n", "Zähne", 24, 8, 100, 1, ""), num("m", "Modul (Zahngröße)", 1.5, 0.5, 5, 0.1), num("sz", "Dicke", 6, 1, 40, 0.5),
        num("bore", "Bohrung Ø", 5, 0, 60, 0.1)]},
    "cablecomb": {"name": "Kabelkamm", "icon": "🧵", "params": [
        num("cd", "Kabel-Ø", 5, 2, 15, 0.5), num("count", "Anzahl Kabel", 5, 1, 15, 1, ""), num("t", "Dicke", 4, 2, 10, 0.5),
        num("d", "Schraubloch Ø (0 = keins)", 4, 0, 8, 0.5)]},
    "knob": {"name": "Drehknopf", "icon": "🎛️", "params": [
        num("D", "Durchmesser", 30, 12, 80, 0.5), num("H", "Höhe", 15, 6, 50, 0.5), num("ridges", "Riffeln", 18, 0, 40, 1, ""),
        num("shaft", "Achse Ø", 6, 2, 15, 0.1), num("flat", "Abflachung (D-Form, 0 = rund)", 1.5, 0, 5, 0.1),
        num("depth", "Achse tief", 10, 3, 45, 0.5)]},
    "doorstop": {"name": "Türstopper", "icon": "🚪", "params": [
        num("L", "Länge", 110, 50, 200), num("W", "Breite", 35, 15, 80), num("H", "Höhe", 25, 8, 60),
        num("grip", "Griffloch Ø (0 = keins)", 12, 0, 30, 0.5)]},
}


def listing() -> list[dict]:
    return [{"id": k, "name": v["name"], "icon": v["icon"], "params": v["params"], "folder": FOLDER.get(k, "")} for k, v in TEMPLATES.items()]


# Ordner im Vorlagen-Fenster (leer = oberste Ebene)
FOLDER = {"gridfinity": "Gridfinity", "gfbase": "Gridfinity", "gfbits": "Gridfinity", "gftools": "Gridfinity"}


def _values(tid: str, given: dict) -> dict:
    out = {}
    for d in TEMPLATES[tid]["params"]:
        v = (given or {}).get(d["k"], d["v"])
        if d["type"] == "text":
            out[d["k"]] = str(v)[:80]
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise geo.ShapeError(f"„{d['label']}“ ist keine Zahl") from None
        if d["type"] == "check":
            out[d["k"]] = 1 if v >= 0.5 else 0
        elif d["type"] == "color":
            out[d["k"]] = int(min(16, max(1, v)))
        else:
            out[d["k"]] = min(d["max"], max(d["min"], v)) if math.isfinite(v) else d["v"]
    return out


def generate(tid: str, given: dict) -> list[dict]:
    if tid not in TEMPLATES:
        raise KeyError(f"Vorlage {tid}")
    v = _values(tid, given)
    return globals()["_" + tid](v)


def _box(v):
    L, B, H, t, r, c, lip = v["L"], v["B"], v["H"], v["t"], v["r"], v["c"], v["lip"]
    ri = max(0.0, r - t)
    box = G([S("box", (0, 0, H / 2), {"sx": L, "sy": B, "sz": H, "r": r}),
             S("box", (0, 0, t + H / 2), {"sx": L - 2 * t, "sy": B - 2 * t, "sz": H, "r": ri}, hole=True)], name="Box")
    li, bi = L - 2 * t - 2 * c, B - 2 * t - 2 * c
    off = B / 2 + 8 + B / 2
    lid = G([S("box", (0, off, t / 2), {"sx": L, "sy": B, "sz": t, "r": r}),
             S("box", (0, off, t + lip / 2), {"sx": li, "sy": bi, "sz": lip, "r": max(0.0, ri - c)}),
             S("box", (0, off, t + lip / 2 + 0.5), {"sx": li - 2 * t, "sy": bi - 2 * t, "sz": lip + 1, "r": max(0.0, ri - c - t)}, hole=True)],
            name="Deckel")
    if li - 2 * t < 1 or bi - 2 * t < 1:
        raise geo.ShapeError("Box zu klein für diese Wandstärke")
    return [box, lid]


def _sign(v):
    txt = v["text"].strip() or "Text"
    b = geo._text_cs(txt, v["th"], "sans-bold").bounds()
    tw, th = b[2] - b[0], b[3] - b[1]
    hole = v["hole"]
    extra = hole + v["pad"] if hole > 0 else 0
    W, Hh = tw + 2 * v["pad"] + extra, th + 2 * v["pad"]
    out = [S("box", (0, 0, v["t"] / 2), {"sx": W, "sy": Hh, "sz": v["t"], "r": v["r"]}),
           S("text", (extra / 2, 0, v["t"] + v["tr"] / 2), {"text": txt, "h": v["th"], "sz": v["tr"], "font": "sans-bold"}, color=v["tc"])]
    if hole > 0:
        out.append(S("cylinder", (-W / 2 + v["pad"] + hole / 2, 0, v["t"] / 2), {"sx": hole, "sy": hole, "sz": v["t"] + 2}, hole=True))
    return out


def _label(v):
    """Schlichtes Schild: Hintergrundplatte + erhabener Text (optional zweite Zeile, beide mittig, und Rahmen), keine Löcher."""
    lines = [x.strip() for x in (v["text"], v["text2"]) if x.strip()] or ["Text"]
    th = v["th"]
    sizes = []
    for ln in lines:
        b = geo._text_cs(ln, th, "sans-bold").bounds()
        sizes.append((b[2] - b[0], b[3] - b[1]))
    gap = th * 0.45
    tw = max(w for w, _ in sizes)
    tht = sum(h for _, h in sizes) + gap * (len(lines) - 1)
    fw = 1.2 if v["frame"] else 0.0  # Rahmenbreite
    W = v["W"] or tw + 2 * (v["pad"] + fw)
    H = v["H"] or tht + 2 * (v["pad"] + fw)
    if W < tw + 2 * fw + 1 or H < tht + 2 * fw + 1:
        raise geo.ShapeError("Text passt nicht aufs Schild – Schild größer oder Schrift kleiner machen")
    t, tr = v["t"], v["tr"]
    out = [S("box", (0, 0, t / 2), {"sx": W, "sy": H, "sz": t, "r": v["r"]}, color=v["bc"])]
    y = tht / 2
    for ln, (_, h) in zip(lines, sizes):  # Zeilen von oben nach unten, jede mittig
        out.append(S("text", (0, y - h / 2, t + tr / 2), {"text": ln, "h": th, "sz": tr, "font": "sans-bold"}, color=v["tc"]))
        y -= h + gap
    if fw:
        m = min(2.0, max(0.8, min(W, H) * 0.06))  # Abstand Rahmen zum Rand
        ow, oh = W - 2 * m, H - 2 * m
        if ow - 2 * fw > tw and oh - 2 * fw > tht:
            ro = max(0.0, v["r"] - m)
            out.append(G([S("box", (0, 0, t + tr / 2), {"sx": ow, "sy": oh, "sz": tr, "r": ro}, color=v["tc"]),
                          S("box", (0, 0, t + tr / 2), {"sx": ow - 2 * fw, "sy": oh - 2 * fw, "sz": tr + 1, "r": max(0.0, ro - fw)}, hole=True)],
                         name="Rahmen", color=v["tc"]))
    return out


def _hook(v):
    w, ph, D, t, tip, d = v["w"], v["ph"], v["D"], v["t"], v["tip"], v["d"]
    D = max(D, 2 * t + 1)
    cy = D / 2  # Hakenbogen-Mitte, Unterkante des Bogens bei y=0
    out = [S("arc", (0, cy, w / 2), {"sx": D, "wall": t, "sz": w, "angle": 180}, rot=(0, 0, 180)),
           S("box", (-D / 2 + t / 2, cy + (ph - 1) / 2, w / 2), {"sx": t, "sy": ph + 1, "sz": w})]
    if tip > 0:
        out.append(S("box", (D / 2 - t / 2, cy + (tip - 1) / 2, w / 2), {"sx": t, "sy": tip + 1, "sz": w}))
    if d > 0:
        for k in (0.35, 0.8):
            out.append(S("cylinder", (-D / 2 + t / 2, cy + ph * k, w / 2), {"sx": d, "sy": d, "sz": t + 4}, rot=(0, 90, 0), hole=True))
    return out


def _stand(v):
    w, a, dt, bd, L, t, lip = v["w"], math.radians(v["a"]), v["dt"], v["bd"], v["L"], v["t"], v["lip"]
    x0 = t + dt
    out = [S("box", (bd / 2, t / 2, w / 2), {"sx": bd, "sy": t, "sz": w}),
           S("box", (t / 2, lip / 2, w / 2), {"sx": t, "sy": lip, "sz": w}),
           S("box", (x0 + math.cos(a) * L / 2 - math.sin(a) * t / 2, math.sin(a) * L / 2 + math.cos(a) * t / 2, w / 2),
             {"sx": L, "sy": t, "sz": w}, rot=(0, 0, math.degrees(a)))]
    xs = bd - t / 2
    if xs > x0 + t:
        s = (xs - x0) / math.cos(a)
        hy = min(s, L) * math.sin(a)
        out.append(S("box", (xs, hy / 2, w / 2), {"sx": t, "sy": hy, "sz": w}))
    for sh in out:
        sh["pos"][0] -= bd / 2
    return out


def _spacer(v):
    D, d, h = v["D"], v["d"], v["h"]
    out = [S("cylinder", (0, 0, h / 2), {"sx": D, "sy": D, "sz": h})]
    if d > 0:
        if d >= D - 0.8:
            raise geo.ShapeError("Innen-Ø muss kleiner als Außen-Ø sein (mind. 0,4 mm Wand)")
        out.append(S("cylinder", (0, 0, h / 2), {"sx": d, "sy": d, "sz": h + 2}, hole=True))
    return out


def _clip(v):
    cd, w, t, d = v["cd"], v["w"], v["t"], v["d"]
    D = cd + 2 * t
    gap = 70.0
    tab = max(8.0, d + 4)
    out = [S("arc", (0, 0, w / 2), {"sx": D, "wall": t, "sz": w, "angle": 360 - gap}, rot=(0, 0, 90 + gap / 2)),
           S("box", (D / 4 + tab / 2, -D / 2 + t / 2, w / 2), {"sx": D / 2 + tab, "sy": t, "sz": w})]
    if d > 0:
        out.append(S("cylinder", (D / 2 + tab / 2, -D / 2 + t / 2, w / 2), {"sx": d, "sy": d, "sz": t + 4}, rot=(90, 0, 0), hole=True))
    return out


def _keychain(v):
    from . import geo as g
    txt = v["text"].strip() or "Text"
    b = g._text_cs(txt, v["th"], "sans-bold").bounds()
    tw, th = b[2] - b[0], b[3] - b[1]
    pad = 3.0
    W, Hh = tw + 2 * pad, max(th + 2 * pad, v["ring"] + 6)
    R = v["ring"] / 2 + 2.5
    out = [S("box", (0, 0, v["t"] / 2), {"sx": W, "sy": Hh, "sz": v["t"], "r": min(4.0, Hh / 2 - 0.1)}),
           S("cylinder", (-W / 2 - R + 2, 0, v["t"] / 2), {"sx": 2 * R, "sy": 2 * R, "sz": v["t"]}),
           S("cylinder", (-W / 2 - R + 2, 0, v["t"] / 2), {"sx": v["ring"], "sy": v["ring"], "sz": v["t"] + 2}, hole=True),
           S("text", (0, 0, v["t"] + v["tr"] / 2 - 0.01), {"text": txt, "h": v["th"], "sz": v["tr"], "font": "sans-bold"}, color=v["tc"])]
    return out


def _coaster(v):
    D, n, t, rim = v["D"], int(v["n"]), v["t"], v["rim"]
    kind = "polygon" if n >= 3 else "cylinder"
    p = {"sx": D, "sy": D, "sz": t, **({"n": n} if n >= 3 else {})}
    out = [S(kind, (0, 0, t / 2), p)]
    if rim > 0:
        ring = G([S(kind, (0, 0, t + rim / 2), {**p, "sz": rim}),
                  S(kind, (0, 0, t + rim / 2), {**p, "sx": D - 6, "sy": D - 6, "sz": rim + 2}, hole=True)], color=v["tc"])
        out.append(ring)
    txt = v["text"].strip()
    if txt:
        out.append(S("text", (0, 0, t + 0.4), {"text": txt, "h": D * (0.45 if len(txt) <= 2 else 0.18), "sz": 0.8, "font": "sans-bold"}, color=v["tc"]))
    return out


def _divider(v):
    L, B, H, nx, ny, t, r = v["L"], v["B"], v["H"], int(v["nx"]), int(v["ny"]), v["t"], v["r"]
    cx, cy = (L - (nx + 1) * t) / nx, (B - (ny + 1) * t) / ny
    if cx < 3 or cy < 3:
        raise ValueError("Zu viele Fächer für diese Größe")
    out = [S("box", (0, 0, H / 2), {"sx": L, "sy": B, "sz": H, "r": r})]
    for i in range(nx):
        for j in range(ny):
            x = -L / 2 + t + cx / 2 + i * (cx + t)
            y = -B / 2 + t + cy / 2 + j * (cy + t)
            out.append(S("box", (x, y, t + H / 2), {"sx": cx, "sy": cy, "sz": H, "r": max(0.0, min(r - t, 2.0))}, hole=True))
    return out


def _gf(v, **extra):
    """Gridfinity-Box als Form; gibt (Form, Oberkante der Box ohne Stapelrand) zurück."""
    p = {"ux": int(v["ux"]), "uy": int(v["uy"]), "uh": int(v["uh"]), **{k: v[k] for k in ("lip", "magnets") if k in v}, **extra}
    top = 7 * p["uh"] + (geo.GF_LIP if p.get("lip") else 0)
    return S("gridfinity", (0, 0, top / 2), p), 7 * p["uh"]


def _gridfinity(v):
    return [_gf(v, div=int(v["div"]), divy=int(v["divy"]), wall=v["wall"], screws=v["screws"], label=v["label"], scoop=v["scoop"])[0]]


def _gfbase(v):
    t = 4.65 + (6.4 if v["magnets"] else 0)
    return [S("gfbase", (0, 0, t / 2), {"ux": int(v["ux"]), "uy": int(v["uy"]), "magnets": v["magnets"]})]


def _gf_grid(v, size, pitch, rows=None):
    """Lochraster innerhalb der Box (4 mm Rand), mittig."""
    W, D = 42 * int(v["ux"]) - 0.5 - 8, 42 * int(v["uy"]) - 0.5 - 8
    nx = max(1, int((W - size) // pitch) + 1)
    ny = max(1, int((D - size) // pitch) + 1) if rows is None else int(rows)
    if ny > 1 and (ny - 1) * pitch + size > D:
        raise geo.ShapeError("Werkzeughalter: so viele Reihen passen nicht – weniger Reihen, kleinerer Abstand oder größeres Raster")
    return [((i - (nx - 1) / 2) * pitch, (j - (ny - 1) / 2) * pitch) for i in range(nx) for j in range(ny)]


def _gf_depth(v, top):
    d = min(v["depth"], top - 4.75 - 1.2 - 0.8)
    if d < 2:
        raise geo.ShapeError("Werkzeughalter: Box zu niedrig für Löcher – Höhe erhöhen")
    return d


def _gfbits(v):
    box, top = _gf(v, solid=1)
    d = _gf_depth(v, top)
    corner = (v["sw"] + v["c"]) / math.cos(math.pi / 6)  # Sechskant: Eckmaß aus Schlüsselweite
    return [box] + [S("polygon", (x, y, top - d / 2 + 0.05), {"sx": corner, "sy": corner, "sz": d + 0.1, "n": 6}, hole=True)
                    for x, y in _gf_grid(v, corner, v["pitch"])]


def _gftools(v):
    box, top = _gf(v, solid=1)
    d = _gf_depth(v, top)
    return [box] + [S("cylinder", (x, y, top - d / 2 + 0.05), {"sx": v["d"], "sy": v["d"], "sz": d + 0.1}, hole=True)
                    for x, y in _gf_grid(v, v["d"], v["pitch"], v["rows"])]


def _penholder(v):
    D, H, n, t, b = v["D"], v["H"], int(v["n"]), v["t"], v["b"]
    kind = "polygon" if n >= 3 else "cylinder"
    extra = {"n": n} if n >= 3 else {}
    return [S(kind, (0, 0, H / 2), {"sx": D, "sy": D, "sz": H, **extra}),
            S(kind, (0, 0, b + H / 2), {"sx": D - 2 * t, "sy": D - 2 * t, "sz": H, **extra}, hole=True)]


def _gear(v):
    return [S("gear", (0, 0, v["sz"] / 2), {"n": int(v["n"]), "m": v["m"], "sz": v["sz"], "bore": v["bore"]})]


def _cablecomb(v):
    cd, n, t, d = v["cd"], int(v["count"]), v["t"], v["d"]
    pitch = cd + 4
    tab = 10 if d > 0 else 0
    L = n * pitch + 4 + 2 * tab
    W = cd + 8
    out = [S("box", (0, 0, t / 2), {"sx": L, "sy": W, "sz": t, "r": 2})]
    for i in range(n):
        x = -L / 2 + tab + 2 + pitch / 2 + i * pitch
        out.append(S("cylinder", (x, -1, t / 2), {"sx": cd, "sy": cd, "sz": t + 2}, hole=True))
        out.append(S("box", (x, W / 2 - (W / 2 + 1) / 2 + 0.5, t / 2), {"sx": cd * 0.7, "sy": W / 2 + 1, "sz": t + 2}, hole=True))
    if d > 0:
        for x in (-L / 2 + tab / 2 + 1, L / 2 - tab / 2 - 1):
            out.append(S("cylinder", (x, 0, t / 2), {"sx": d, "sy": d, "sz": t + 2}, hole=True))
    return out


def _knob(v):
    D, H, n, sh, fl, dp = v["D"], v["H"], int(v["ridges"]), v["shaft"], v["flat"], v["depth"]
    out = [S("cylinder", (0, 0, H / 2), {"sx": D, "sy": D, "sz": H}),
           S("cylinder", (0, 0, H + 0.75), {"sx": D * 0.8, "sy": D * 0.8, "sz": 1.5})]
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append(S("cylinder", (D / 2 * math.cos(a), D / 2 * math.sin(a), H / 2), {"sx": D * 0.09, "sy": D * 0.09, "sz": H + 2}, hole=True))
    r = sh / 2
    if fl > 0 and fl < r:
        a0 = math.acos((r - fl) / r)
        pts = [(r * math.cos(t_), r * math.sin(t_)) for t_ in np.linspace(math.pi / 2 + a0, math.pi / 2 - a0 + 2 * math.pi, 48)]
        out.append(S("sketch", (0, 0, dp / 2 - 0.01), {"pts": [[round(x, 3), round(y, 3)] for x, y in pts], "sz": dp}, hole=True))
    else:
        out.append(S("cylinder", (0, 0, dp / 2 - 0.01), {"sx": sh, "sy": sh, "sz": dp}, hole=True))
    return out


def _doorstop(v):
    L, W, H, grip = v["L"], v["W"], v["H"], v["grip"]
    out = [S("wedge", (0, 0, H / 2), {"sx": L, "sy": W, "sz": H}, rot=(0, 0, 180))]
    if grip > 0 and grip < H * 0.8:
        out.append(S("cylinder", (L / 2 - grip, 0, H * 0.35), {"sx": grip, "sy": grip, "sz": W + 2}, rot=(90, 0, 0), hole=True))
    return out
