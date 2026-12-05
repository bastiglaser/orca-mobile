ARG BUILD_FROM=ubuntu:24.04
FROM ${BUILD_FROM}

ARG ORCA_VERSION=v2.5.3
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8

# Laufzeit-Bibliotheken für OrcaSlicer (AppImage, ausgepackt) + Xvfb für die CLI ohne Bildschirm
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl jq python3 python3-venv xvfb xauth \
      libgtk-3-0t64 libwebkit2gtk-4.1-0 libgl1 libegl1 libglu1-mesa libosmesa6 \
      libgstreamer1.0-0 libgstreamer-plugins-base1.0-0 libsecret-1-0 libnotify4 libsm6 \
      locales fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# OrcaSlicer holen (Asset-Name wird über die GitHub-API ermittelt)
RUN set -eux; \
    api="https://api.github.com/repos/OrcaSlicer/OrcaSlicer/releases/tags/${ORCA_VERSION}"; \
    curl -fsSL "$api" -o /tmp/rel.json; \
    url=$(jq -r '[.assets[] | select((.name | test("Linux.*Ubuntu2404.*AppImage$")) and (.name | test("aarch64|arm64") | not))][0].browser_download_url // empty' /tmp/rel.json); \
    if [ -z "$url" ]; then url=$(jq -r '[.assets[] | select((.name | test("Linux.*AppImage$")) and (.name | test("aarch64|arm64") | not))][0].browser_download_url' /tmp/rel.json); fi; \
    echo "Lade $url"; \
    curl -fsSL "$url" -o /tmp/orca.AppImage; \
    chmod +x /tmp/orca.AppImage; \
    cd /opt && /tmp/orca.AppImage --appimage-extract >/dev/null; \
    mv /opt/squashfs-root /opt/orca; \
    rm -f /tmp/orca.AppImage /tmp/rel.json; \
    ls /opt/orca/resources; ls /opt/orca/resources/profiles | head -30 || true; \
    find /opt/orca -iname '*elegoo*' | head -20; \
    prof=$(find /opt/orca -path '*profiles/Elegoo.json' | head -n1); \
    echo "Profile: $prof"; test -n "$prof"; \
    ln -s "$(dirname "$prof")" /opt/orca-profiles; \
    ls /opt/orca-profiles | head

COPY orca-cli /usr/local/bin/orca-cli
RUN chmod +x /usr/local/bin/orca-cli

RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir \
      "fastapi>=0.110" "uvicorn[standard]>=0.29" python-multipart httpx websockets numpy

COPY app /srv/app
ENV ORCA_BIN=/usr/local/bin/orca-cli ORCA_PROFILES=/opt/orca-profiles DATA_DIR=/data PYTHONUNBUFFERED=1

WORKDIR /srv
EXPOSE 8765
CMD ["/opt/venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--proxy-headers", "--forwarded-allow-ips", "*"]
