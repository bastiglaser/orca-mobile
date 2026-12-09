# Schlank: nur Python + manifold3d (kein OrcaSlicer). Läuft auf amd64 und aarch64 (Raspberry Pi).
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "fastapi>=0.110" "uvicorn[standard]>=0.29" python-multipart httpx numpy "manifold3d>=3.1,<4" fonttools pillow

COPY app /srv/app
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
WORKDIR /srv
EXPOSE 8767
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8767", "--proxy-headers", "--forwarded-allow-ips", "*"]
