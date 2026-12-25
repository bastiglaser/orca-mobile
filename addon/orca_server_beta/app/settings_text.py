"""Slice-Einstellungen als Text (Markdown mit INI-Blöcken) – zum Besprechen mit einer KI und zurück.

Export: Auswahl (Drucker, Prozess, Filamente), was vom Systemprofil abweicht (mit deutscher Bezeichnung)
und alle Werte als `schluessel = wert` je Bereich ([process], [filament 1], [machine]).
Import: liest beliebigen Text (auch eine KI-Antwort), nimmt nur Zeilen `schluessel = wert` mit bekannten
Orca-Schlüsseln, prüft Typ/Bereich/Auswahlwerte und liefert die Unterschiede zum aktuellen Stand.
Übernommen wird in der App als ungespeicherte Änderung – Systemprofile bleiben unangetastet.
"""
from __future__ import annotations

import re
import time

MARK = "orca-mobile-settings v1"
TYPE_DE = {"process": "Prozess", "filament": "Filament", "machine": "Drucker"}
# Zugangsdaten zum Drucker gehören nicht in eine Datei, die an eine KI geht
SECRET = re.compile(r"printhost_(apikey|password|user|cafile|authorization)|print_host|bbl_use_printhost|host_type|token|password|api_?key", re.I)
VEC = {"bools", "ints", "floats", "percents", "floatsorpercents", "strings", "floatsornil", "enums", "points"}
LINE = re.compile(r"^\s*(?:[-*]\s*)?`?([a-z][a-z0-9_]*)`?\s*[=:]\s*(.*?)\s*$")
SECTION = re.compile(r"^\s*\[\s*(process|prozess|filament|machine|printer|drucker)(?:\s*(\d+))?\s*\]\s*$", re.I)
# Stellt die App selbst ein (Platte, Farbe der Slots, Spülmengen) – beim Import nicht als Änderung lesen
APP_MANAGED = {"curr_bed_type", "filament_colour", "flush_volumes_matrix", "flush_multiplier", "flush_volumes_vector",
               "bed_exclude_volumes", "bed_exclude_volume_mode", "post_process"}
PART = re.compile(r"^\s*\[\s*(?:teil|part|objekt|object)\s*(\d+)\b[^\]]*\]\s*$", re.I)
SECTION_TYPE = {"process": "process", "prozess": "process", "filament": "filament",
                "machine": "machine", "printer": "machine", "drucker": "machine"}


def _esc(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n")


def _unesc(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s) and s[i + 1] in "n\\":
            out.append("\n" if s[i + 1] == "n" else "\\")
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def fmt(v, mtype: str = "") -> str:
    """Wert wie in OrcaSlicers config.ini: Listen mit Komma (Texte mit ;), Zeilenumbrüche als \\n."""
    if isinstance(v, list):
        if mtype == "strings" and len(v) > 1:
            return ";".join(_esc(x) for x in v)
        return ",".join(_esc(x) for x in v)
    return _esc("" if v is None else v)


def key_types(meta: dict) -> dict[str, str]:
    """Welcher Profiltyp hat welchen Schlüssel (aus den Seiten der Einstellungen)."""
    res = {}
    for t, lay in (("process", "process"), ("filament", "filament"), ("machine", "printer")):
        for p in meta["layouts"].get(lay, []):
            for g in p["groups"]:
                for o in g["options"]:
                    res.setdefault(o["key"], t)
    return res


def _label(meta: dict, key: str) -> str:
    m = meta["options"].get(key) or {}
    lbl = m.get("label_de") or m.get("label") or key
    unit = m.get("sidetext_de") or m.get("sidetext") or ""
    return f"{lbl} [{unit}]" if unit and unit not in ("%",) else lbl


def _system_base(store, t: str, name: str) -> tuple[str, dict]:
    """Nächstes Systemprofil in der Elternkette (Vergleichsbasis „geändert“)."""
    cur, seen = name, set()
    while cur and cur not in seen:
        seen.add(cur)
        try:
            data, system = store.raw(t, cur)
        except KeyError:
            break
        if system:
            return cur, store.resolve(t, cur)
        cur = data.get("inherits", "")
    return "", {}


def _ordered_keys(meta: dict, t: str, values: dict):
    """Schlüssel in der Reihenfolge der Einstellungsseiten, mit Seiten-/Gruppenüberschrift; Rest unter „Sonstiges“."""
    lay = meta["layouts"].get("printer" if t == "machine" else t, [])
    done = set()
    for p in lay:
        for g in p["groups"]:
            keys = [o["key"] for o in g["options"] if o["key"] in values and o["key"] not in done and not SECRET.search(o["key"])]
            if keys:
                yield f"{p.get('title_de') or p['title']} › {g.get('title_de') or g['title']}", keys
                done.update(keys)
    rest = sorted(k for k in values if k not in done and not k.startswith("_") and not SECRET.search(k))
    if rest:
        yield "Sonstiges", rest


def sections_current(store, sel: dict) -> list[dict]:
    """Bereiche aus der aktuellen Auswahl (Profile + ungespeicherte Änderungen/Schnellwahl)."""
    ov = sel.get("overrides") or {}
    fils = [f if isinstance(f, str) else (f or {}).get("name", "") for f in (sel.get("filaments") or [])]
    fils = [f for f in fils if f] or [sel.get("filament") or ""]
    out = []
    for t, name, o, idx in [("process", sel["process"], ov.get("process") or {}, ""),
                            *[("filament", f, (ov.get("filament") or {}) if f == (sel.get("filament") or fils[0]) else {}, str(i + 1))
                              for i, f in enumerate(fils) if f],
                            ("machine", sel["machine"], ov.get("machine") or {}, "")]:
        try:
            vals = dict(store.resolve(t, name))
        except KeyError:
            out.append({"t": t, "idx": idx, "name": name, "missing": True})
            continue
        vals.update(o)
        base_name, base = _system_base(store, t, name)
        out.append({"t": t, "idx": idx, "name": name, "vals": vals, "base_name": base_name, "base": base, "n_over": len(o)})
    return out


def sections_saved(store, saved: dict) -> list[dict]:
    """Bereiche aus einem fertigen Slice: genau die Werte, mit denen Orca den G-Code erzeugt hat."""
    sel, vals = saved["sel"], saved["values"]
    items = [("process", sel["process"], vals["process"], "")]
    items += [("filament", f["name"], v, str(i + 1)) for i, (f, v) in enumerate(zip(sel["filaments"], vals["filaments"]))]
    items.append(("machine", sel["machine"], vals["machine"], ""))
    out = []
    for t, name, v, idx in items:
        try:
            base_name, base = _system_base(store, t, name)
        except Exception:  # noqa: BLE001
            base_name, base = "", {}
        v = {k: x for k, x in v.items() if k not in ("type", "name", "from", "inherits", "compatible_printers",
                                                   "compatible_printers_condition", "compatible_prints",
                                                   "compatible_prints_condition", "print_settings_id",
                                                   "filament_settings_id", "printer_settings_id")}
        out.append({"t": t, "idx": idx, "name": name, "vals": v, "base_name": base_name, "base": base, "n_over": 0})
    return out


def _part_lines(meta: dict, parts: list[dict]) -> list[str]:
    L = ["## Teile auf der Platte", ""]
    for i, p in enumerate(parts, 1):
        sz = " × ".join(f"{x:.1f}" for x in p["size"])
        L.append(f"### Teil {i}: {p['name']}")
        L.append(f"- Größe (X × Y × Z): {sz} mm · Volumen {p['volume_cm3']:.1f} cm³ · Filament {p.get('extruder', 1)}")
        L.append(f"- Auflagefläche auf der Platte: {p['bed_contact_mm2']:.0f} mm²"
                 + (" (sehr klein – Haftung/Kippen beachten)" if p["bed_contact_mm2"] < 0.05 * max(1.0, p["size"][0] * p["size"][1]) else ""))
        L.append(f"- Überhänge flacher als 45°: {p['overhang_mm2']:.0f} mm² ({p['overhang_pct']:.0f} % der Oberfläche)")
        if p.get("painted"):
            L.append(f"- Bemalt: {', '.join(p['painted'])}")
        if p.get("settings"):
            L.append("- Eigene Einstellungen dieses Teils: " + ", ".join(f"{_label(meta, k)} (`{k}`) = {fmt(v)}" for k, v in p["settings"].items()))
        for m in p.get("modifiers") or []:
            L.append(f"- Modifier „{m.get('name') or m.get('shape')}“ ({m.get('shape')}, {' × '.join(f'{float(x):.0f}' for x in m.get('size') or [])} mm): "
                     + ", ".join(f"`{k}` = {fmt(v)}" for k, v in (m.get("settings") or {}).items()))
        for r in p.get("ranges") or []:
            L.append(f"- Höhenbereich {float(r['min_z']):.1f}–{float(r['max_z']):.1f} mm: " + ", ".join(f"`{k}` = {fmt(v)}" for k, v in (r.get("settings") or {}).items()))
        if p.get("variable_layer"):
            L.append("- Variable Schichthöhe: an")
        L.append("")
    return L


def export_text(store, meta: dict, sel: dict, version: str = "", sections: list | None = None,
                parts: list | None = None, purpose: str = "", result: dict | None = None) -> str:
    """sel: machine, process, filaments [Namen], overrides {machine, process, filament}, quick (Text), bed_type."""
    if sections is None:
        sections = sections_current(store, sel)
    fils = [f if isinstance(f, str) else (f or {}).get("name", "") for f in (sel.get("filaments") or [])]
    fils = [f for f in fils if f] or [sel.get("filament") or ""]
    L = ["# Orca Mobile – Slice-Einstellungen", f"<!-- {MARK} -->", "",
         f"Erstellt {time.strftime('%d.%m.%Y %H:%M')} · OrcaSlicer {meta.get('orca_version', '')}"
         + (f" · Orca Mobile {version}" if version else ""), ""]
    if result is not None:
        L.insert(3, f"Stand: Einstellungen des fertigen Slice „{result.get('name', '')}“ (genau diese Werte hat Orca benutzt).")
    L += ["## Auswahl", f"- Drucker: {sel['machine']}", f"- Prozess: {sel['process']}"]
    L += [f"- Filament {i + 1}: {f}" for i, f in enumerate(fils) if f]
    if sel.get("bed_type"):
        L.append(f"- Druckplatte: {sel['bed_type']}")
    L.append(f"- Schnellwahl: {sel.get('quick') or 'aus (es gilt das Prozessprofil)'}")
    L.append("")
    if purpose and purpose.strip():
        L += ["## Wofür sind die Teile? (Angabe des Nutzers)", purpose.strip()[:4000], ""]
    if result:
        st = result.get("stats") or {}
        line = []
        tm = st.get("estimated printing time (normal mode)") or st.get("total estimated time") or st.get("model printing time")
        if tm:
            line.append(f"Druckzeit {tm}")
        if result.get("grams"):
            line.append(f"Filament {sum(result['grams']):.1f} g")
        layers = st.get("total layers count") or result.get("layers")   # Orcas Zahl, ohne den Startcode
        if layers:
            line.append(f"{layers} Schichten")
        if result.get("max_z"):
            line.append(f"Höhe {float(result['max_z']):.2f} mm")
        L += ["## Ergebnis des Slice", "- " + " · ".join(line) if line else "- –"]
        L += [f"- Warnung: {w}" for w in (result.get("warnings") or [])[:10]]
        L.append("")
    if parts:
        L += _part_lines(meta, parts)
    L += ["## Hinweis für die KI",
          "Das sind die Einstellungen von OrcaSlicer (Orca Mobile). Die Schlüssel sind die Original-Schlüssel von OrcaSlicer.",
          "Bitte prüfe sie für den genannten Zweck und schlage Verbesserungen mit kurzer Begründung vor.",
          "Änderungen bitte als Codeblock im selben Format zurückgeben, nur die geänderten Zeilen. "
          "[process] gilt für die ganze Platte, [teil N] nur für Teil N (Prozess-Einstellungen), z. B.:",
          "```ini", "[process]", "wall_loops = 3", "sparse_infill_density = 20%", "", "[teil 1]", "sparse_infill_density = 40%", "```",
          "Diesen Block kann ich in Orca Mobile unter Einstellungen → ⇅ PC/Cloud → 📝 Als Text einfügen.",
          "Listen (mehrere Werte) sind mit Komma getrennt, Zeilenumbrüche in G-Code stehen als \\n.", ""]
    blocks = []
    for sx in sections:
        t, idx, name = sx["t"], sx["idx"], sx["name"]
        title = f"{TYPE_DE[t]}{(' ' + idx) if idx else ''}: {name}"
        if sx.get("missing"):
            L += [f"> {TYPE_DE[t]}profil „{name}“ nicht gefunden", ""]
            continue
        vals, base_name, base = sx["vals"], sx["base_name"], sx["base"]
        sec = f"{t} {idx}" if t == "filament" else t
        changed = [k for k in vals if not k.startswith("_") and not SECRET.search(k) and k in meta["options"]
                   and (vals[k] != base.get(k))]
        L.append(f"## {title}")
        if base_name and base_name != name:
            L.append(f"Basiert auf dem Systemprofil „{base_name}“.")
        if sx.get("n_over"):
            L.append(f"Darin {sx['n_over']} ungespeicherte Änderung(en)/Schnellwahl-Werte.")
        if changed:
            L += ["", f"Geändert gegenüber {'„' + base_name + '“' if base_name else 'Standard'}:", "",
                  "| Einstellung | Schlüssel | Wert | System |", "|---|---|---|---|"]
            for k in changed:
                mt = (meta["options"].get(k) or {}).get("type", "")
                cell = lambda v: fmt(v, mt).replace("|", "\\|")[:80] if v is not None else "–"
                L.append(f"| {_label(meta, k)} | `{k}` | {cell(vals[k])} | {cell(base.get(k))} |")
        elif base_name == name:
            L.append("Unverändertes Systemprofil.")
        L.append("")
        blk = [f"[{sec}]", f"; {title}"]
        for head, keys in _ordered_keys(meta, t, vals):
            blk.append(f"; --- {head}")
            for k in keys:
                blk.append(f"{k} = {fmt(vals[k], (meta['options'].get(k) or {}).get('type', ''))}")
        blocks.append("\n".join(blk))
    L += ["## Alle Werte", "", "```ini", "\n\n".join(blocks), "```", ""]
    return "\n".join(L)


def part_info(mesh, matrix, obj: dict | None = None) -> dict:
    """Kennzahlen eines Teils für die KI: Maße, Volumen, Auflagefläche, Überhänge (wie es auf der Platte liegt)."""
    import numpy as np
    obj = obj or {}
    mat = np.asarray(matrix, dtype=np.float64)
    v = mesh.vertices @ mat[:3, :3].T + mat[:3, 3]
    tri = v[mesh.faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    area = ln / 2
    nz = np.divide(n[:, 2], ln, out=np.zeros_like(ln), where=ln > 0)
    zmin = float(v[:, 2].min()) if len(v) else 0.0
    zmax_f = tri[:, :, 2].max(axis=1) if len(tri) else np.zeros(0)
    on_bed = (nz < -0.99) & (zmax_f < zmin + 0.05)
    over = (nz < -0.7071) & ~on_bed & (zmax_f > zmin + 0.3)
    vol = abs(float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()) / 6.0)
    total = float(area.sum()) or 1.0
    painted = [lbl for lbl, lay in (("Farbe", "color"), ("Stützen", "supports"), ("Naht", "seam")) if mesh.layer_painted(lay)]
    return {"name": mesh.name, "size": [round(float(x), 2) for x in (v.max(axis=0) - v.min(axis=0))] if len(v) else [0, 0, 0],
            "volume_cm3": round(vol / 1000, 2), "bed_contact_mm2": round(float(area[on_bed].sum()), 1),
            "overhang_mm2": round(float(area[over].sum()), 1), "overhang_pct": round(100 * float(area[over].sum()) / total, 1),
            "extruder": obj.get("extruder") or 1, "painted": painted, "uid": obj.get("uid"),
            "settings": {k: x for k, x in (obj.get("settings") or {}).items() if x not in ("", None)},
            "modifiers": obj.get("modifiers") or [], "ranges": obj.get("ranges") or [], "variable_layer": bool(obj.get("variable_layer"))}


# ---------------------------------------------------------------- Import
def _num(s: str, integer: bool) -> float:
    x = s.strip().replace(",", ".") if s.count(",") == 1 and "." not in s else s.strip()
    try:
        v = float(x)
    except ValueError:
        raise ValueError("Zahl erwartet") from None
    if integer and v != int(v):
        raise ValueError("ganze Zahl erwartet")
    return v


def check_value(m: dict, raw: str):
    """Wert prüfen und in die Form der Profile bringen (Liste bei Vektor-Typen). ValueError mit deutschem Grund."""
    t = m.get("type", "string")
    vec = t in VEC
    if t == "strings":
        items = [raw] if raw != "" else []
    elif vec:
        items = [x.strip() for x in raw.split(",")] if raw.strip() else []
    else:
        items = [raw.strip() if t not in ("string",) else raw]
    out = []
    for it in items:
        it = _unesc(it) if t in ("string", "strings") else it
        base = t[:-1] if vec and t.endswith("s") and t not in ("floatsorpercents",) else t
        if t == "floatsorpercents":
            base = "floatorpercent"
        if m.get("nullable") and it in ("nil", ""):
            out.append("nil")
            continue
        if base == "bool":
            low = it.lower()
            if low in ("1", "true", "an", "ja", "on"):
                it = "1"
            elif low in ("0", "false", "aus", "nein", "off"):
                it = "0"
            else:
                raise ValueError("nur 0 oder 1 erlaubt")
        elif base in ("int", "float"):
            v = _num(it, base == "int")
            if m.get("min") is not None and v < m["min"]:
                raise ValueError(f"kleiner als erlaubt (min. {m['min']:g})")
            if m.get("max") is not None and v > m["max"]:
                raise ValueError(f"größer als erlaubt (max. {m['max']:g})")
            it = str(int(v)) if base == "int" else (it.strip().replace(",", ".") if "," in it and "." not in it else it.strip())
        elif base in ("percent", "floatorpercent"):
            pct = it.endswith("%")
            num = it[:-1] if pct else it
            v = _num(num, False)
            if base == "percent" and not pct:
                it = f"{num.strip()}%"
            if m.get("min") is not None and v < m["min"]:
                raise ValueError(f"kleiner als erlaubt (min. {m['min']:g})")
            if base == "percent" and m.get("max") is not None and v > m["max"]:
                raise ValueError(f"größer als erlaubt (max. {m['max']:g})")
        elif base in ("enum",) and m.get("enum_values") and it not in m["enum_values"]:
            raise ValueError("unbekannter Auswahlwert, erlaubt: " + ", ".join(m["enum_values"][:12]))
        out.append(it)
    if not vec:
        return out[0] if out else ""
    return out


def parse_text(text: str, meta: dict) -> dict:
    """Text → {typ: {schlüssel: rohwert}}, dazu übersprungene Zeilen und die Auswahl aus dem Kopf (falls vorhanden)."""
    kt = key_types(meta)
    res = {"process": {}, "filament": {}, "machine": {}}
    parts: dict[int, dict] = {}
    unknown, secret, head, extra = [], [], {}, []
    cur = None
    in_code = False
    in_hint = False
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("## "):  # Beispiel im „Hinweis für die KI“ nicht als Änderung lesen
            in_hint = s.startswith("## Hinweis für die KI")
        if in_hint:
            continue
        if s.startswith("```"):
            in_code = not in_code
            continue
        hm = re.match(r"^-\s*(Drucker|Prozess|Filament 1|Filament)\s*:\s*(.+)$", s)
        if hm and not in_code:
            head[{"Drucker": "machine", "Prozess": "process"}.get(hm.group(1), "filament")] = hm.group(2).strip()
            continue
        pm = PART.match(s)
        if pm:
            cur = ("part", int(pm.group(1)))
            continue
        sm = SECTION.match(s)
        if sm:
            num = sm.group(2)
            cur = SECTION_TYPE[sm.group(1).lower()]
            cur = None if cur == "filament" and num and num != "1" else cur  # nur Filament 1 wird übernommen
            if cur is None:
                cur = "skip"
            continue
        if not s or s[0] in ";#|>":
            continue
        lm = LINE.match(line)
        if not lm:
            continue
        k, v = lm.group(1), lm.group(2)
        if k not in meta["options"]:
            if "_" in k and not SECRET.search(k):
                extra.append((cur, k, v))  # Orca-Schlüssel ohne Eingabefeld: nur melden, wenn er geändert wurde
            elif cur in res and re.fullmatch(r"[a-z]{3,40}", k) and "=" in line:
                unknown.append(k)   # vertippter oder erfundener Schlüssel
            continue
        if SECRET.search(k):
            secret.append(k)
            continue
        if cur == "skip" or k in APP_MANAGED:
            continue
        if v.startswith("`") and v.endswith("`") and len(v) > 1:
            v = v[1:-1]
        if isinstance(cur, tuple):  # [teil N]: nur Prozess-Einstellungen gibt es je Teil
            if kt.get(k) == "process":
                parts.setdefault(cur[1], {})[k] = v
            else:
                unknown.append(k)
            continue
        t = cur if cur in res and kt.get(k, cur) == cur else kt.get(k)
        if not t:
            unknown.append(k)
            continue
        if v.startswith("`") and v.endswith("`") and len(v) > 1:
            v = v[1:-1]
        res[t][k] = v
    return {"values": res, "parts": parts, "unknown": sorted(set(unknown)), "secret": sorted(set(secret)), "head": head, "extra": extra}


def _changes(t: str, vals: dict, cur: dict, meta: dict, out: dict, scalar: bool = False, nozzle: float = 0):
    for k, raw in vals.items():
        m = meta["options"][k]
        if k in cur and fmt(cur[k], m.get("type", "")) == raw.strip():
            out["same"] += 1  # unverändert (auch ältere Schreibweisen wie „zig-zag“, die Orca selbst noch annimmt)
            continue
        try:
            nv = check_value(m, raw)
            if k == "layer_height" and nozzle and float(nv) > nozzle * 0.8 + 0.001:   # Orca hat dafür keine feste Grenze
                raise ValueError(f"zu hoch für die {nozzle:g}-mm-Düse (höchstens etwa {nozzle * 0.8:.2f} mm)")
        except ValueError as ex:
            out["errors"].append({"type": t, "key": k, "label": _label(meta, k), "value": raw[:120], "reason": str(ex)})
            continue
        old = cur.get(k, m.get("default"))
        if scalar:  # Teil-Einstellungen sind in der App einfache Texte
            nv = nv[0] if isinstance(nv, list) and nv else ("" if isinstance(nv, list) else nv)
            o1 = old[0] if isinstance(old, list) and old else old
            if str(o1) == nv:
                out["same"] += 1
                continue
            yield {"type": t, "key": k, "label": _label(meta, k), "old": fmt(old, m.get("type", "")) if old is not None else "",
                   "new": nv, "value": nv}
            continue
        if isinstance(old, list) and isinstance(nv, list) and len(nv) == 1 and len(old) > 1 and t != "filament":
            nv = nv * len(old)  # ein Wert für alle (z. B. alle Extruder)
        if isinstance(old, list) and not isinstance(nv, list):
            nv = [nv]
        if not isinstance(old, list) and isinstance(nv, list):
            nv = nv[0] if nv else ""
        if old == nv:
            out["same"] += 1
            continue
        mt = m.get("type", "")
        yield {"type": t, "key": k, "label": _label(meta, k), "old": fmt(old, mt) if old is not None else "",
               "new": fmt(nv, mt), "value": nv}


def diff(parsed: dict, current: dict, meta: dict) -> dict:
    """Unterschiede zum aktuellen Stand (current: {typ: aufgelöste Werte inkl. ungespeicherter Änderungen})."""
    out = {"changes": [], "errors": [], "same": 0}
    nd = (current.get("machine") or {}).get("nozzle_diameter")
    try:
        nozzle = float(nd[0] if isinstance(nd, list) else nd)
    except (TypeError, ValueError, IndexError):
        nozzle = 0.0
    for t, k, raw in parsed.get("extra", []):
        cur = current.get(t) if t in current else {}
        if k in (cur or {}) and fmt(cur[k]) == raw:
            out["same"] += 1
        else:
            parsed["unknown"] = sorted({*parsed["unknown"], k})
    for t, vals in parsed["values"].items():
        for c in _changes(t, vals, current.get(t) or {}, meta, out, nozzle=nozzle):
            out["changes"].append(c)
    plist = current.get("parts") or []
    for n, vals in sorted((parsed.get("parts") or {}).items()):
        if not 1 <= n <= len(plist):
            out["errors"].extend({"type": "part", "key": k, "label": _label(meta, k), "value": v[:120],
                                  "reason": f"Teil {n} gibt es auf der Platte nicht"} for k, v in vals.items())
            continue
        p = plist[n - 1]
        cur = {**(current.get("process") or {}), **(p.get("settings") or {})}
        for c in _changes("process", vals, cur, meta, out, scalar=True, nozzle=nozzle):
            out["changes"].append({**c, "type": "part", "part": n, "part_name": p.get("name", ""), "uid": p.get("uid")})
    return out
