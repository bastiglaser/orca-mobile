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


def export_text(store, meta: dict, sel: dict, version: str = "") -> str:
    """sel: machine, process, filaments [Namen], overrides {machine, process, filament}, quick (Text), bed_type."""
    ov = sel.get("overrides") or {}
    fils = [f for f in (sel.get("filaments") or []) if f] or [sel.get("filament") or ""]
    parts = [("process", sel["process"], ov.get("process") or {}, ""),
             *[("filament", f, (ov.get("filament") or {}) if i == 0 else {}, str(i + 1)) for i, f in enumerate(fils) if f],
             ("machine", sel["machine"], ov.get("machine") or {}, "")]
    L = [f"# Orca Mobile – Slice-Einstellungen", f"<!-- {MARK} -->", "",
         f"Erstellt {time.strftime('%d.%m.%Y %H:%M')} · OrcaSlicer {meta.get('orca_version', '')}"
         + (f" · Orca Mobile {version}" if version else ""), "",
         "## Auswahl", f"- Drucker: {sel['machine']}", f"- Prozess: {sel['process']}"]
    L += [f"- Filament {i + 1}: {f}" for i, f in enumerate(fils) if f]
    if sel.get("bed_type"):
        L.append(f"- Druckplatte: {sel['bed_type']}")
    L.append(f"- Schnellwahl: {sel.get('quick') or 'aus (es gilt das Prozessprofil)'}")
    L += ["", "## Hinweis für die KI",
          "Das sind die Einstellungen von OrcaSlicer (Orca Mobile). Die Schlüssel sind die Original-Schlüssel von OrcaSlicer.",
          "Änderungsvorschläge bitte als Codeblock im selben Format zurückgeben, nur die geänderten Zeilen, z. B.:",
          "```ini", "[process]", "wall_loops = 3", "sparse_infill_density = 20%", "```",
          "Diesen Block kann ich in Orca Mobile unter Einstellungen → ⇅ → Text importieren einfügen.",
          "Listen (mehrere Werte) sind mit Komma getrennt, Zeilenumbrüche in G-Code stehen als \\n.", ""]
    blocks = []
    for t, name, o, idx in parts:
        try:
            vals = dict(store.resolve(t, name))
        except KeyError:
            L += [f"> {TYPE_DE[t]}profil „{name}“ nicht gefunden", ""]
            continue
        base_name, base = _system_base(store, t, name)
        vals.update(o)
        sec = f"{t} {idx}" if t == "filament" else t
        title = f"{TYPE_DE[t]}{(' ' + idx) if idx else ''}: {name}"
        changed = [k for k in vals if not k.startswith("_") and not SECRET.search(k) and k in meta["options"]
                   and (vals[k] != base.get(k))]
        L.append(f"## {title}")
        if base_name and base_name != name:
            L.append(f"Basiert auf dem Systemprofil „{base_name}“.")
        if o:
            L.append(f"Darin {len(o)} ungespeicherte Änderung(en)/Schnellwahl-Werte.")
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
    unknown, secret, head, extra = [], [], {}, []
    cur = None
    in_code = False
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        hm = re.match(r"^-\s*(Drucker|Prozess|Filament 1|Filament)\s*:\s*(.+)$", s)
        if hm and not in_code:
            head[{"Drucker": "machine", "Prozess": "process"}.get(hm.group(1), "filament")] = hm.group(2).strip()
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
            continue
        if SECRET.search(k):
            secret.append(k)
            continue
        if cur == "skip":
            continue
        t = cur if cur in res and kt.get(k, cur) == cur else kt.get(k)
        if not t:
            unknown.append(k)
            continue
        if v.startswith("`") and v.endswith("`") and len(v) > 1:
            v = v[1:-1]
        res[t][k] = v
    return {"values": res, "unknown": sorted(set(unknown)), "secret": sorted(set(secret)), "head": head, "extra": extra}


def diff(parsed: dict, current: dict, meta: dict) -> dict:
    """Unterschiede zum aktuellen Stand (current: {typ: aufgelöste Werte inkl. ungespeicherter Änderungen})."""
    out = {"changes": [], "errors": [], "same": 0}
    for t, k, raw in parsed.get("extra", []):
        cur = current.get(t) if t in current else {}
        if k in (cur or {}) and fmt(cur[k]) == raw:
            out["same"] += 1
        else:
            parsed["unknown"] = sorted({*parsed["unknown"], k})
    for t, vals in parsed["values"].items():
        cur = current.get(t) or {}
        for k, raw in vals.items():
            m = meta["options"][k]
            if k in cur and fmt(cur[k], m.get("type", "")) == raw.strip():
                out["same"] += 1  # unverändert (auch ältere Schreibweisen wie „zig-zag“, die Orca selbst noch annimmt)
                continue
            try:
                nv = check_value(m, raw)
            except ValueError as ex:
                out["errors"].append({"type": t, "key": k, "label": _label(meta, k), "value": raw[:120], "reason": str(ex)})
                continue
            old = cur.get(k, m.get("default"))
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
            out["changes"].append({"type": t, "key": k, "label": _label(meta, k), "old": fmt(old, mt) if old is not None else "",
                                   "new": fmt(nv, mt), "value": nv})
    return out
