#!/usr/bin/env python3
"""Erzeugt app/data/orca_messages_de.json aus OrcaSlicer_de.po: englische Meldungen -> deutsch.
Genutzt für Slice-Fortschritt und Warnungen der Orca-CLI. Aufruf: extract_messages.py <OrcaSlicer_de.po> <ziel.json>"""
import json
import re
import sys


def unq(s):
    return json.loads(s) if s.startswith('"') else s


def parse(path):
    out, cur, field, fuzzy = {}, {}, None, False
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#,") and "fuzzy" in line:
            fuzzy = True
        elif line.startswith("msgid "):
            if cur.get("msgid") and cur.get("msgstr") and not cur.get("fuzzy"):
                out[cur["msgid"]] = cur["msgstr"]
            cur, field = {"msgid": unq(line[6:]), "fuzzy": fuzzy}, "msgid"
            fuzzy = False
        elif line.startswith("msgstr "):
            cur["msgstr"], field = unq(line[7:]), "msgstr"
        elif line.startswith('"') and field:
            cur[field] = cur.get(field, "") + unq(line)
        elif line.startswith("msgid_plural") or line.startswith("msgstr["):
            field = None
    if cur.get("msgid") and cur.get("msgstr") and not cur.get("fuzzy"):
        out[cur["msgid"]] = cur["msgstr"]
    # nur Sätze/Meldungen (keine einzelnen Wörter aus der Oberfläche)
    return {k: v for k, v in out.items() if len(k) >= 10 and " " in k.strip()}


if __name__ == "__main__":
    d = parse(sys.argv[1])
    json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(d), "Meldungen")
