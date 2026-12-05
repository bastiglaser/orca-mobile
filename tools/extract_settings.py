#!/usr/bin/env python3
"""Extrahiert alle Einstellungen (Seiten -> Gruppen -> Optionen) aus dem OrcaSlicer-Quellcode.

Quelle:
  src/libslic3r/PrintConfig.cpp  -> Option-Definitionen (Typ, Label, Tooltip, Min/Max, Enums, Default)
  src/slic3r/GUI/Tab.cpp          -> Aufbau der Einstellungs-Seiten wie in der Orca-Oberfläche
  localization/i18n/de/*.po       -> deutsche Übersetzungen

Aufruf: python3 extract_settings.py <orca-src> <ausgabe.json>
"""
import json
import re
import sys
from pathlib import Path

try:
    import polib
except ImportError:  # Übersetzung optional
    polib = None

SRC = Path(sys.argv[1])
OUT = Path(sys.argv[2])

# ---------------------------------------------------------------- C-Strings
STR = r'"((?:[^"\\]|\\.)*)"'


def cstr(s):
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), s)


def join_strings(expr):
    """L("a" "b") / "a" "b" -> "ab"."""
    parts = re.findall(STR, expr)
    return cstr("".join(parts)) if parts else None


def strip_comment(line):
    out, in_str, i = [], False, 0
    while i < len(line):
        c = line[i]
        if c == '"' and (i == 0 or line[i - 1] != "\\"):
            in_str = not in_str
        if not in_str and line.startswith("//", i):
            break
        out.append(c)
        i += 1
    return "".join(out)


# ---------------------------------------------------------------- PrintConfig.cpp
def parse_defs(text):
    defs = {}
    # Statements bis ';' zusammenfassen (mehrzeilige Tooltips)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    lines = [strip_comment(l) for l in text.splitlines()]
    stmts, buf = [], ""
    for l in lines:
        buf += " " + l.strip()
        if buf.rstrip().endswith(";") or buf.rstrip().endswith("{") or buf.rstrip().endswith("}"):
            stmts.append(buf.strip())
            buf = ""
    cur, aliases = None, {}
    for s in stmts:
        m = re.match(r'(?:auto\s+(\w+)\s*=\s*)?def\s*=\s*this->add(?:_nullable)?\("([^"]+)",\s*(co\w+)\)', s)
        if m:
            var, key, typ = m.groups()
            cur = defs[key] = {"key": key, "type": typ[2:].lower()}
            if var:
                aliases[var] = cur
            continue
        m = re.match(r"def->enum_(values|labels)\s*=\s*(\w+)->enum_(values|labels);$", s)
        if m and m.group(2) in aliases and cur is not None:
            src = aliases[m.group(2)].get("enum_" + m.group(3))
            if src:
                cur["enum_" + m.group(1)] = list(src)
            continue
        if cur is None:
            continue
        m = re.match(r"def->(\w+)\s*=\s*(.*);$", s)
        if m:
            attr, val = m.groups()
            if attr in ("enum_values", "enum_labels") and val.strip().startswith("{"):
                items = re.findall(r'(?:L\(\s*)?' + STR, val)
                cur[attr] = [cstr(x) for x in items]
            elif attr in ("label", "full_label", "tooltip", "sidetext", "category"):
                mctx = re.match(r'\s*L_CONTEXT\(\s*' + STR, val)
                v = cstr(mctx.group(1)) if mctx else join_strings(val)
                if v is not None:
                    cur[attr] = v
            elif attr in ("min", "max"):
                try:
                    cur[attr] = float(val.strip().rstrip("f"))
                except ValueError:
                    pass
            elif attr == "mode":
                cur["mode"] = val.strip().replace("com", "").lower()
            elif attr in ("multiline", "full_width", "readonly", "nullable"):
                cur[attr] = val.strip() == "true"
            elif attr == "gui_type":
                cur["gui_type"] = val.strip().split("::")[-1]
            elif attr == "ratio_over":
                v = join_strings(val)
                if v:
                    cur["ratio_over"] = v
            elif attr == "height":
                try:
                    cur["height"] = int(val.strip())
                except ValueError:
                    pass
            continue
        m = re.match(r"def->enum_values\.(?:push_back|emplace_back)\((.*)\);$", s)
        if m:
            cur.setdefault("enum_values", []).append(join_strings(m.group(1)))
            continue
        m = re.match(r"def->enum_labels\.(?:push_back|emplace_back)\((.*)\);$", s)
        if m:
            cur.setdefault("enum_labels", []).append(join_strings(m.group(1)))
            continue
        m = re.match(r"def->set_default_value\(new\s+(ConfigOption\w+)(?:<[^>]*>)?\s*(.*)\);$", s)
        if m:
            cur["default_raw"] = m.group(2).strip()
            cur["option_class"] = m.group(1)
    return defs


# ---------------------------------------------------------------- Tab.cpp
FUNCS = {
    "process": ["TabPrint::build()"],
    "filament": ["TabFilament::build()"],
    "printer": ["TabPrinter::build_fff()", "TabPrinter::build_kinematics_page()", "TabPrinter::build_unregular_pages("],
}


def function_body(text, signature):
    idx = text.find(signature)
    while idx != -1 and not re.search(r"\n[\w:<>\s\*&]*$", text[max(0, idx - 80):idx]):
        idx = text.find(signature, idx + 1)
    if idx == -1:
        raise SystemExit(f"Funktion nicht gefunden: {signature}")
    start = text.index("{", idx)
    depth, i = 0, start
    while True:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start:i]
        i += 1


def publishable_lists():
    """Optionslisten aus PublishSettings.cpp (Rückzug / Z-Hop werden in Tab.cpp per Schleife eingefügt)."""
    f = SRC / "src/libslic3r/PublishSettings.cpp"
    res = {}
    if f.exists():
        t = f.read_text(encoding="utf-8")
        for name in ("publishable_printer_retraction_options", "publishable_printer_z_hop_options"):
            m = re.search(name + r"\(\)\s*\{(.*?)\};", t, re.S)
            if m:
                res[name] = re.findall(r'\{\s*"([a-z0-9_]+)"', m.group(1))
    return res


def parse_layout(text, signatures):
    pages, page, group, pending, line = [], None, None, None, None
    pub = publishable_lists()

    def add(key, line_label=None):
        if group is None or key in group["_seen"]:
            return
        group["_seen"].add(key)
        group["options"].append({"key": key, **({"line": line_label} if line_label else {})})

    for sig in signatures:
        body = function_body(text, sig)
        if "add_filament_overrides_page();" in body:  # Seite "Einstellungen überschreiben" an der Aufrufstelle einfügen
            body = body.replace("add_filament_overrides_page();", function_body(text, "TabFilament::add_filament_overrides_page()"))
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
        in_list = False
        for raw in body.splitlines():
            l = strip_comment(raw)
            if in_list or re.search(r"for \(const std::string\s+\w+\s*:\s*\{", l):
                for k in re.findall(r'"([a-z0-9_]+)"', l):
                    add(k)
                in_list = "})" not in l
                continue
            m = re.search(r'add_options_page\(L\("([^"]+)"\)', l)
            if m:
                title = m.group(1)
                page = next((p for p in pages if p["title"] == title), None)
                if page is None:
                    page = {"title": title, "groups": []}
                    pages.append(page)
                group = None
                continue
            m = re.search(r'new_optgroup\(L\("([^"]+)"\)', l)
            if m and page is not None:
                title = m.group(1)
                group = next((g for g in page["groups"] if g["title"] == title), None)
                if group is None:
                    group = {"title": title, "options": [], "_seen": set()}
                    page["groups"].append(group)
                continue
            m = re.search(r'Line\s+\w+\s*=\s*\{\s*L\("([^"]+)"\)', l) or re.search(r'^\s*line\s*=\s*\{\s*L\("([^"]+)"\)', l)
            if m:
                line = m.group(1)
                continue
            for m in re.finditer(r'line\.append_option\(\s*optgroup->get_option\("([^"]+)"', l):
                add(m.group(1), line)
            m = re.search(r'for \(const PublishablePrinterOption&\s*\w+\s*:\s*(\w+)\(\)\)', l)
            if m:
                for k in pub.get(m.group(1), []):
                    add(k)
                continue
            m = re.search(r'append_single_option_line\("([^"]+)"', l)
            if m:
                add(m.group(1))
                continue
            m = re.search(r'get_option\("([^"]+)"', l)
            if m and "append_option" not in l:
                pending = m.group(1)
            if re.search(r"append_single_option_line\(\s*option\b", l) and pending:
                add(pending)
                continue
            m = re.search(r'create_line_with_widget\(\s*optgroup\.get\(\),\s*"([^"]+)"', l)
            if m:
                add(m.group(1))
    for p in pages:
        for g in p["groups"]:
            g.pop("_seen")
        p["groups"] = [g for g in p["groups"] if g["options"]]
    return [p for p in pages if p["groups"]]


# ---------------------------------------------------------------- Defaults
def default_value(d):
    raw, cls = d.get("default_raw"), d.get("option_class", "")
    if raw is None:
        return None
    raw = raw.strip()
    if "Bool" in cls:
        vals = re.findall(r"\b(true|false)\b", raw)
        vals = [v == "true" for v in vals]
        return vals if "Bools" in cls else (vals[0] if vals else False)
    if "Enum" in cls:
        code = raw.strip("() ").split("::")[-1]
        vals = d.get("enum_values") or []
        norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
        cand = [code, re.sub(r"^[a-z]+(?=[A-Z0-9])", "", code)]
        for c in cand:
            for v in vals:
                if norm(v) == norm(c):
                    return v
        return None
    if "String" in cls:
        s = re.findall(STR, raw)
        if "Strings" in cls:
            return [cstr(x) for x in s]
        return cstr("".join(s)) if s else ""
    if re.search(r"[A-Z_]{3,}", raw) and not re.search(r"\d", raw):
        return None  # Konstante wie (INITIAL_LAYER_HEIGHT) – unbekannt
    nums = re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", raw)
    if "Percent" in cls and "FloatOrPercent" not in cls:
        return [f"{n}%" for n in nums] if "Percents" in cls else (f"{nums[0]}%" if nums else None)
    if "FloatOrPercent" in cls:
        pct = "true" in raw
        return f"{nums[0]}%" if (nums and pct) else (nums[0] if nums else None)
    if nums:
        if cls.endswith("s") or "Points" in cls:
            return nums
        return nums[0]
    return raw


def main():
    pc = (SRC / "src/libslic3r/PrintConfig.cpp").read_text(encoding="utf-8")
    tab = (SRC / "src/slic3r/GUI/Tab.cpp").read_text(encoding="utf-8")
    defs = parse_defs(pc)

    tr = {}
    po_path = SRC / "localization/i18n/de/OrcaSlicer_de.po"
    if polib and po_path.exists():
        for e in polib.pofile(str(po_path)):
            if e.msgstr and not e.obsolete and "fuzzy" not in e.flags:
                tr[e.msgid] = e.msgstr

    def t(s):
        return tr.get(s, s) if s else s

    layouts = {kind: parse_layout(tab, sigs) for kind, sigs in FUNCS.items()}

    used = set()
    for kind, pages in layouts.items():
        for p in pages:
            p["title_de"] = t(p["title"])
            for g in p["groups"]:
                g["title_de"] = t(g["title"])
                for o in g["options"]:
                    used.add(o["key"])
                    if "line" in o:
                        o["line_de"] = t(o["line"])

    options = {}
    for key in sorted(used | set(defs)):
        d = defs.get(key)
        if not d:
            continue
        o = {"type": d["type"]}
        for k in ("label", "full_label", "tooltip", "sidetext", "category"):
            if d.get(k):
                o[k] = d[k]
                if k != "category":
                    o[k + "_de"] = t(d[k])
        for k in ("min", "max", "mode", "multiline", "full_width", "readonly", "gui_type", "ratio_over", "height", "nullable"):
            if k in d:
                o[k] = d[k]
        if d.get("enum_values"):
            o["enum_values"] = d["enum_values"]
            labels = d.get("enum_labels") or d["enum_values"]
            o["enum_labels"] = labels
            o["enum_labels_de"] = [t(x) for x in labels]
        dv = default_value(d)
        if dv is not None:
            o["default"] = dv
        options[key] = o

    # Filament-Überschreibungen ("filament_retraction_length" ...) erzeugt Orca per Schleife aus den Druckeroptionen
    for key in used:
        if key not in options and key.startswith("filament_") and key[9:] in options:
            o = dict(options[key[9:]])
            o["nullable"] = True
            o["override_of"] = key[9:]
            o.pop("default", None)
            options[key] = o
    missing = sorted(k for k in used if k not in options)
    out = {
        "orca_version": re.search(r'SoftFever_VERSION "([^"]+)"', (SRC / "version.inc").read_text()).group(1),
        "layouts": layouts,
        "options": options,
        "missing_defs": missing,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    n = {k: sum(len(g["options"]) for p in v for g in p["groups"]) for k, v in layouts.items()}
    print(f"Optionen gesamt: {len(options)}, in Seiten: {n}, ohne Definition: {missing}")


if __name__ == "__main__":
    main()
