#!/usr/bin/env python3
"""Beta → stabile Version: kopiert addon/orca_server_beta nach addon/orca_server und stellt Name, Slug, Port und Version um.

Aufruf: python3 tools/release_stable.py [VERSION]   (ohne VERSION: Beta-Version ohne „-beta.N“, z. B. 0.9.0-beta.3 → 0.9.0)
Wird von der GitHub-Aktion „Stabile Version freigeben“ ausgeführt.
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BETA, STABLE = ROOT / "addon/orca_server_beta", ROOT / "addon/orca_server"


def main():
    beta_cfg = (BETA / "config.yaml").read_text(encoding="utf-8")
    beta_ver = re.search(r'^version:\s*"?([^"\n]+)"?', beta_cfg, re.M).group(1)
    version = (sys.argv[1].strip() if len(sys.argv) > 1 and sys.argv[1].strip() else re.sub(r"-beta.*$", "", beta_ver))
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"Ungültige Version „{version}“ (erwartet z. B. 0.9.0)")
    old = re.search(r'^version:\s*"?([^"\n]+)"?', (STABLE / "config.yaml").read_text(encoding="utf-8"), re.M).group(1)
    if tuple(map(int, version.split("."))) <= tuple(map(int, old.split("."))):
        sys.exit(f"Version {version} ist nicht neuer als die stabile {old}")

    tmp = ROOT / "addon/.stable_new"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(BETA, tmp, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    # Icon/Logo der stabilen Version (ohne β-Abzeichen)
    for name in ("icon.png", "logo.png"):
        src = ROOT / "tools/assets" / name.replace(".png", "_stable.png")
        if src.exists():
            shutil.copy(src, tmp / name)

    cfg = (tmp / "config.yaml").read_text(encoding="utf-8")
    cfg = re.sub(r"^name:.*$", "name: Orca Server", cfg, count=1, flags=re.M)
    cfg = re.sub(r"^version:.*$", f'version: "{version}"', cfg, count=1, flags=re.M)
    cfg = re.sub(r"^slug:.*$", "slug: orca_server", cfg, count=1, flags=re.M)
    cfg = re.sub(r"^description:.*$", "description: OrcaSlicer als Server – slicen und drucken per Handy (Elegoo, Klipper, OctoPrint, PrusaLink)",
                 cfg, count=1, flags=re.M)
    cfg = re.sub(r"^ingress_port:.*$", "ingress_port: 8765", cfg, count=1, flags=re.M)
    cfg = re.sub(r"^panel_title:.*$", "panel_title: Orca", cfg, count=1, flags=re.M)
    (tmp / "config.yaml").write_text(cfg, encoding="utf-8")

    df = (tmp / "Dockerfile").read_text(encoding="utf-8")
    df = df.replace("EXPOSE 8766", "EXPOSE 8765").replace('"--port", "8766"', '"--port", "8765"').replace("ORCA_PORT=8766", "ORCA_PORT=8765")
    (tmp / "Dockerfile").write_text(df, encoding="utf-8")

    docs = (tmp / "DOCS.md").read_text(encoding="utf-8")
    docs = re.sub(r"^> \*\*Beta-Version\*\*.*?\n\n", "", docs, count=1, flags=re.S)
    docs = docs.replace(":8766`", ":8765`").replace("Port 8766", "Port 8765")
    (tmp / "DOCS.md").write_text(docs, encoding="utf-8")

    # Changelog: alle Beta-Abschnitte seit der letzten stabilen Version zu einem Abschnitt zusammenfassen
    ch = (tmp / "CHANGELOG.md").read_text(encoding="utf-8")
    head, _, rest = ch.partition("\n## ")
    sections = ("## " + rest).split("\n## ")
    sections = [s if s.startswith("## ") else "## " + s for s in sections]
    new, older = [], []
    for s in sections:
        (new if "-beta" in s.split("\n", 1)[0] else older).append(s)
    lines = [l for s in new for l in s.split("\n", 1)[1].strip().splitlines()
             if l.strip() and "getrennte **Beta**" not in l]
    body = f"## {version}\n" + ("\n".join(lines) if lines else "- Stabile Freigabe der Beta") + "\n"
    (tmp / "CHANGELOG.md").write_text(head.rstrip() + "\n\n" + body + "\n" + "\n".join(older).strip() + "\n", encoding="utf-8")

    shutil.rmtree(STABLE)
    tmp.rename(STABLE)
    print(f"Stabile Version {version} aus Beta {beta_ver} erstellt")


if __name__ == "__main__":
    main()
