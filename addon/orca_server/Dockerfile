# Fest Ubuntu 24.04: OrcaSlicer braucht glibc/GTK (das HA-Standard-Image ist Alpine)
FROM ubuntu:24.04

ARG ORCA_VERSION=v2.5.3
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

# OrcaSlicer holen – passend zur Architektur (Asset-Name wird über die GitHub-API ermittelt)
RUN set -eux; \
    api="https://api.github.com/repos/OrcaSlicer/OrcaSlicer/releases/tags/${ORCA_VERSION}"; \
    curl -fsSL "$api" -o /tmp/rel.json; \
    arch="$(uname -m)"; \
    if [ "$BUILD_ARCH" = "aarch64" ] || [ "$arch" = "aarch64" ]; then sel='test("aarch64|arm64")'; else sel='test("aarch64|arm64") | not'; fi; \
    jq -r '.assets[].name' /tmp/rel.json; \
    url=$(jq -r "[.assets[] | select((.name | test(\"Linux.*Ubuntu2404.*AppImage\$\")) and (.name | $sel))][0].browser_download_url // empty" /tmp/rel.json); \
    if [ -z "$url" ]; then url=$(jq -r "[.assets[] | select((.name | test(\"Linux.*AppImage\$\")) and (.name | $sel))][0].browser_download_url // empty" /tmp/rel.json); fi; \
    test -n "$url"; \
    echo "Lade $url"; \
    curl -fsSL "$url" -o /tmp/orca.AppImage; \
    chmod +x /tmp/orca.AppImage; \
    cd /opt && /tmp/orca.AppImage --appimage-extract >/dev/null; \
    mv /opt/squashfs-root /opt/orca; \
    rm -f /tmp/orca.AppImage /tmp/rel.json; \
    true

# Profile aller Hersteller als JSON aus dem Orca-Quellcode derselben Version (das AppImage enthält sie nur
# gepackt als .opc). Geladen werden zur Laufzeit nur die Hersteller der eingerichteten Drucker.
RUN set -eux; \
    git clone -q --depth 1 --branch "${ORCA_VERSION}" --filter=blob:none --sparse https://github.com/OrcaSlicer/OrcaSlicer /tmp/src; \
    cd /tmp/src; \
    git sparse-checkout set --no-cone '/resources/profiles/*.json' '/resources/profiles/**/*.json'; \
    mkdir -p /opt/orca-profiles; \
    cp -r resources/profiles/* /opt/orca-profiles/; \
    rm -rf /tmp/src; \
    test -f /opt/orca-profiles/Elegoo.json

COPY orca-cli /usr/local/bin/orca-cli
RUN chmod +x /usr/local/bin/orca-cli

RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir \
      "fastapi>=0.110" "uvicorn[standard]>=0.29" python-multipart httpx websockets numpy manifold3d pillow

COPY app /srv/app
ENV ORCA_BIN=/usr/local/bin/orca-cli ORCA_PROFILES=/opt/orca-profiles DATA_DIR=/data PYTHONUNBUFFERED=1

WORKDIR /srv
EXPOSE 8765
CMD ["/opt/venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--proxy-headers", "--forwarded-allow-ips", "*"]
