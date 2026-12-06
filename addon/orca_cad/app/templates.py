"""Vorlagen mit Schiebereglern: jede erzeugt normale Formen (Körper/Löcher), die man danach frei weiterbearbeiten kann.
Koordinaten: Mitte ungefähr bei (0,0), Boden bei z=0."""
from __future__ import annotations

import math

from . import geo


def S(kind, pos, p, rot=(0, 0, 0), hole=False, color=1):
    return {"kind": kind, "pos": [float(x) for x in pos], "rot": [float(x) for x in rot], "p": p, "hole": hole, "color": color}


def G(children, **kw):
    return {"kind": "group", "children": children, "hole": False, "color": 0, **kw}


def num(k, label, v, lo, hi, step=1, unit="mm"):
    return {"k": k, "label": label, "type": "num", "v": v, "min": lo, "max": hi, "step": step, "unit": unit}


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
}


def listing() -> list[dict]:
    return [{"id": k, "name": v["name"], "icon": v["icon"], "params": v["params"]} for k, v in TEMPLATES.items()]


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
        if d["type"] == "color":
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
