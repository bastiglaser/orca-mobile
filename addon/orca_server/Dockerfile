# Fest Ubuntu 24.04: OrcaSlicer braucht glibc/GTK (das HA-Standard-Image ist Alpine)
FROM ubuntu:24.04

ARG ORCA_VERSION=v2.5.4
# SHA-256 der AppImages dieser Version (amd64, aarch64) – bei neuer ORCA_VERSION mit ändern
ARG ORCA_SHA256_AMD64=aea86c5739040cec064a9e39b60ed3ac2eaa9e8955d2f5a72a2dc021cb91f594
ARG ORCA_SHA256_AARCH64=e776090e702561546c2efb37f87de89622e966005c461285238417a09b072ec1
# vom HA-Supervisor gesetzt: amd64 (Intel/AMD, z. B. NUC) oder aarch64 (Raspberry Pi 4/5, 64 Bit)
ARG BUILD_ARCH=amd64
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8

# Laufzeit-Bibliotheken für OrcaSlicer (AppImage, ausgepackt) + Xvfb für die CLI ohne Bildschirm
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq python3 python3-venv xvfb xauth \
      libgtk-3-0t64 libwebkit2gtk-4.1-0 libgl1 libegl1 libglu1-mesa libosmesa6 \
      libgstreamer1.0-0 libgstreamer-plugins-base1.0-0 libsecret-1-0 libnotify4 libsm6 \
      locales fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# OrcaSlicer holen – passend zur Architektur. Zuerst die bekannte Release-Adresse (ohne GitHub-API, deren
# Abfragelimit sonst den Build abbrechen kann), nur wenn die nicht klappt die API nach dem Dateinamen fragen.
RUN set -eux; \
    ver="${ORCA_VERSION#v}"; \
    if [ "$BUILD_ARCH" = "aarch64" ] || [ "$(uname -m)" = "aarch64" ]; then suf="_aarch64"; sum="$ORCA_SHA256_AARCH64"; sel='test("aarch64|arm64")'; else suf=""; sum="$ORCA_SHA256_AMD64"; sel='test("aarch64|arm64") | not'; fi; \
    url="https://github.com/OrcaSlicer/OrcaSlicer/releases/download/${ORCA_VERSION}/OrcaSlicer_Linux_AppImage_Ubuntu2404${suf}_V${ver}.AppImage"; \
    if ! curl -fsSL --retry 3 "$url" -o /tmp/orca.AppImage; then \
      curl -fsSL --retry 3 "https://api.github.com/repos/OrcaSlicer/OrcaSlicer/releases/tags/${ORCA_VERSION}" -o /tmp/rel.json; \
      url=$(jq -r "[.assets[] | select((.name | test(\"Linux.*AppImage\$\")) and (.name | $sel))][0].browser_download_url // empty" /tmp/rel.json); \
      test -n "$url"; \
      curl -fsSL --retry 3 "$url" -o /tmp/orca.AppImage; \
    fi; \
    echo "Geladen: $url"; \
    echo "$sum  /tmp/orca.AppImage" | sha256sum -c -; \
    chmod +x /tmp/orca.AppImage; \
    cd /opt && /tmp/orca.AppImage --appimage-extract >/dev/null; \
    mv /opt/squashfs-root /opt/orca; \
    rm -f /tmp/orca.AppImage /tmp/rel.json; \
    true

# Profile aller Hersteller als JSON aus dem Orca-Quellcode derselben Version (das AppImage enthält sie nur
# gepackt als .opc). Geladen werden zur Laufzeit nur die Hersteller der eingerichteten Drucker.
# Mehrere Wege mit Wiederholung (git, dann Quellcode-Archiv), damit ein GitHub-Aussetzer das Update nicht abbricht.
COPY fetch-profiles.sh /usr/local/bin/fetch-profiles.sh
RUN sh /usr/local/bin/fetch-profiles.sh "${ORCA_VERSION}" /opt/orca-profiles \
    && test -f /opt/orca-profiles/Elegoo.json

COPY orca-cli /usr/local/bin/orca-cli
RUN chmod +x /usr/local/bin/orca-cli

COPY requirements.txt /srv/requirements.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r /srv/requirements.txt

COPY app /srv/app
ENV ORCA_BIN=/usr/local/bin/orca-cli ORCA_PROFILES=/opt/orca-profiles DATA_DIR=/data PYTHONUNBUFFERED=1 ORCA_PORT=8765

WORKDIR /srv
EXPOSE 8765
CMD ["/opt/venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--no-proxy-headers", "--log-config", "app/log_config.json"]
