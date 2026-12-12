#!/bin/sh
# Holt die Hersteller-Profile (JSON) von OrcaSlicer <Version> nach <Ziel>.
# Mehrere Wege, damit der Add-on-Build nicht an einem einzelnen GitHub-Aussetzer scheitert:
#   1. git, nur die Profil-Dateien (klein, schnell)          – 3 Versuche
#   2. git, flacher Klon ohne Teil-Klon-Filter               – 2 Versuche
#   3. Quellcode-Archiv (tar.gz) von GitHub, nur Profile entpacken – 3 Versuche
# Aufruf: fetch-profiles.sh v2.5.3 /opt/orca-profiles
set -u
VER="$1"; DEST="$2"
REPO=https://github.com/OrcaSlicer/OrcaSlicer
TMP=/tmp/orca-profiles-src
export GIT_TERMINAL_PROMPT=0

ok() { [ -f "$1/Elegoo.json" ] && [ -d "$1/Elegoo" ]; }

take() {  # $1 = Ordner mit resources/profiles
  mkdir -p "$DEST" && cp -r "$1"/resources/profiles/. "$DEST"/ && ok "$DEST"
}

try_git() {  # $1 = zusätzliche Klon-Optionen
  rm -rf "$TMP"
  # shellcheck disable=SC2086
  git -c advice.detachedHead=false clone -q --depth 1 --branch "$VER" $1 --sparse "$REPO" "$TMP" \
    && git -C "$TMP" sparse-checkout set --no-cone '/resources/profiles/*.json' '/resources/profiles/**/*.json' \
    && take "$TMP"
}

try_tar() {
  rm -rf "$TMP"; mkdir -p "$TMP"
  curl -fsSL --retry 3 --retry-delay 5 "$REPO/archive/refs/tags/$VER.tar.gz" \
    | tar -xz -C "$TMP" --strip-components=1 --wildcards '*/resources/profiles/*.json' \
    && take "$TMP"
}

n=0
for opts in "--filter=blob:none" "--filter=blob:none" "--filter=blob:none" "" ""; do
  n=$((n+1))
  echo "Profile: Versuch $n per git ${opts:-(ohne Filter)}"
  if try_git "$opts"; then rm -rf "$TMP"; echo "Profile geladen (git)"; exit 0; fi
  rm -rf "$DEST"; sleep $((n*5))
done
for i in 1 2 3; do
  echo "Profile: Versuch $i per Quellcode-Archiv"
  if try_tar; then rm -rf "$TMP"; echo "Profile geladen (Archiv)"; exit 0; fi
  rm -rf "$DEST"; sleep $((i*10))
done
echo "FEHLER: Orca-Profile ($VER) konnten nicht von GitHub geladen werden – Internet/DNS des HA-Hosts prüfen und Update erneut starten." >&2
exit 1
