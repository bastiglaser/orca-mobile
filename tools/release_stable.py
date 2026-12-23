#!/usr/bin/env python3
"""Beta → stabile Version: kopiert addon/orca_server_beta nach addon/orca_server und stellt Name, Slug, Port und Version um.
Ist die Orca CAD Beta (addon/orca_cad_beta) neuer als Orca CAD, wird sie gleich mit freigegeben (→ addon/orca_cad).

Aufruf: python3 tools/release_stable.py [VERSION]   (ohne VERSION: Beta-Version ohne „-beta.N“, z. B. 0.9.0-beta.3 → 0.9.0)
Wird von der GitHub-Aktion „Stabile Version freigeben“ ausgeführt.
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BETA, STABLE = ROOT / "addon/orca_server_beta", ROOT / "addon/orca_server"
CAD_BETA, CAD = ROOT / "addon/orca_cad_beta", ROOT / "addon/orca_cad"


def _ver(cfg: str) -> str:
    return re.search(r'^version:\s*"?([^"\n]+)"?', cfg, re.M).group(1)


def merge_changelog(path: Path, version: str):
    """Beta-Abschnitte seit der letzten stabilen Version zu einem Abschnitt zusammenfassen.
    Gibt es schon einen von Hand geschriebenen Abschnitt „## VERSION“, gilt dieser. Ältere Beta-Abschnitte entfallen."""
    ch = path.read_text(encoding="utf-8")
    head, _, rest = ch.partition("\n## ")
    sections = [(s.split("\n", 1)[0].strip(), s.partition("\n")[2].strip()) for s in ("\n" + "## " + rest).split("\n## ")[1:]]
    stable = [(t, b) for t, b in sections if "-beta" not in t]
    body = next((b for t, b in stable if t == version), None)
    if body is None:
        new = []
        for t, b in sections:  # nur die Betas oberhalb der letzten stabilen Version
            if "-beta" not in t:
                break
            new.append(b)
        lines = [l for b in new for l in b.splitlines()
                 if l.strip() and "getrennte **Beta**" not in l and "Erste **Orca CAD Beta**" not in l]
        body = "\n".join(lines) or "- Stabile Freigabe der Beta"
    out = [(version, body)] + [(t, b) for t, b in stable if t != version]
    path.write_text(head.rstrip() + "\n\n" + "\n\n".join(f"## {t}\n{b}" for t, b in out) + "\n", encoding="utf-8")


def release_cad():
    """Orca CAD Beta → Orca CAD, wenn die Beta neuer ist (sonst bleibt Orca CAD, wie es ist)."""
    if not CAD_BETA.exists():
        return
    beta_ver = _ver((CAD_BETA / "config.yaml").read_text(encoding="utf-8"))
    version = re.sub(r"-beta.*$", "", beta_ver)
    old = _ver((CAD / "config.yaml").read_text(encoding="utf-8"))
    if tuple(map(int, version.split("."))) <= tuple(map(int, old.split("."))):
        print(f"Orca CAD bleibt {old} (Beta {beta_ver} ist nicht neuer)")
        return
    tmp = ROOT / "addon/.cad_new"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(CAD_BETA, tmp, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("icon.png", "logo.png"):
        src = ROOT / "tools/assets" / ("cad_" + name.replace(".png", "_stable.png"))
        if src.exists():
            shutil.copy(src, tmp / name)
    cfg = (tmp / "config.yaml").read_text(encoding="utf-8")
    cfg = re.sub(r"^name:.*$", "name: Orca CAD", cfg, count=1, flags=re.M)
    cfg = re.sub(r"^version:.*$", f'version: "{version}"', cfg, count=1, flags=re.M)
    cfg = re.sub(r"^slug:.*$", "slug: orca_cad", cfg, count=1, flags=re.M)
    cfg = cfg.replace('description: "BETA – neue CAD-Funktionen zum Testen, arbeitet mit Orca Server Beta. ', 'description: "')
    cfg = re.sub(r"^ingress_port:.*$", "ingress_port: 8767", cfg, count=1, flags=re.M)
    cfg = re.sub(r"^panel_title:.*$", "panel_title: Orca CAD", cfg, count=1, flags=re.M)
    (tmp / "config.yaml").write_text(cfg, encoding="utf-8")
    df = (tmp / "Dockerfile").read_text(encoding="utf-8")
    (tmp / "Dockerfile").write_text(df.replace("EXPOSE 8768", "EXPOSE 8767").replace('"--port", "8768"', '"--port", "8767"'), encoding="utf-8")
    mp = tmp / "app/main.py"
    mp.write_text(re.sub(r'^VERSION = ".*"$', f'VERSION = "{version}"', mp.read_text(encoding="utf-8"), count=1, flags=re.M), encoding="utf-8")
    for t in (tmp / "translations").glob("*.yaml"):
        t.write_text(t.read_text(encoding="utf-8").replace("8768", "8767"), encoding="utf-8")
    docs = (tmp / "DOCS.md").read_text(encoding="utf-8")
    docs = re.sub(r"\n> \*\*Beta-Version\*\*.*?\n", "", docs, count=1, flags=re.S)
    docs = docs.replace(":8768`", ":8767`").replace("Port 8768", "Port 8767").replace("**„Orca CAD Beta“**", "**„Orca CAD“**")
    (tmp / "DOCS.md").write_text(docs, encoding="utf-8")
    merge_changelog(tmp / "CHANGELOG.md", version)
    shutil.rmtree(CAD)
    tmp.rename(CAD)
    print(f"Orca CAD {version} aus Beta {beta_ver} erstellt")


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
    # Die Beta zieht ihr fertiges Image (orca-server-beta-{arch}). Stable bekommt ein eigenes: orca-server-{arch}
    # (wird von release-stable.yml VOR dem Einchecken gebaut und veröffentlicht). Nie das Beta-Image übernehmen.
    cfg = cfg.replace("orca-server-beta-{arch}", "orca-server-{arch}")
    cfg = cfg.replace("(wird von addon.yml nach den Tests gebaut)", "(wird von release-stable.yml gebaut)")
    assert "image: ghcr.io/bastiglaser/orca-server-{arch}" in cfg, "image:-Zeile fehlt in der Beta-config.yaml"
    assert "orca-server-beta" not in cfg.split("image:", 1)[1].split("\n", 1)[0]
    (tmp / "config.yaml").write_text(cfg, encoding="utf-8")

    df = (tmp / "Dockerfile").read_text(encoding="utf-8")
    df = df.replace("EXPOSE 8766", "EXPOSE 8765").replace('"--port", "8766"', '"--port", "8765"').replace("ORCA_PORT=8766", "ORCA_PORT=8765")
    (tmp / "Dockerfile").write_text(df, encoding="utf-8")

    docs = (tmp / "DOCS.md").read_text(encoding="utf-8")
    docs = re.sub(r"^> \*\*Beta-Version\*\*.*?\n\n", "", docs, count=1, flags=re.S)
    docs = docs.replace(":8766`", ":8765`").replace("Port 8766", "Port 8765")
    (tmp / "DOCS.md").write_text(docs, encoding="utf-8")

    merge_changelog(tmp / "CHANGELOG.md", version)
    (tmp / "VERSION").write_text(version + "\n", encoding="utf-8")

    shutil.rmtree(STABLE)
    tmp.rename(STABLE)
    print(f"Stabile Version {version} aus Beta {beta_ver} erstellt")
    release_cad()


if __name__ == "__main__":
    main()
