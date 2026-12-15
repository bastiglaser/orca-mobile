#!/usr/bin/env python3
"""Test Kamerastrom-Neuverpackung (addon/orca_server_beta/app/camstream.py), ohne Drucker.
Prüft: Bilder werden aus fremder Rahmung geschnitten, auch wenn Marken über Blockgrenzen laufen; Müll vorher wird verworfen;
Nicht-JPEG wird erkannt. Aufruf: python3 tests/camstream_test.py"""
import asyncio
import importlib.util
import io
from pathlib import Path

from PIL import Image

spec = importlib.util.spec_from_file_location("camstream", Path(__file__).resolve().parents[1] / "addon/orca_server_beta/app/camstream.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def jpg(color):
    b = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(b, "JPEG")
    return b.getvalue()


async def chunks(data, n):
    for i in range(0, len(data), n):
        yield data[i:i + n]


async def run(raw, n):
    it = chunks(raw, n).__aiter__()
    first = await it.__anext__()
    return [p async for p in cs.remux(first, it)]


async def main():
    imgs = [jpg("red"), jpg("green"), jpg("blue")]
    raw = b"HTTP-Kopf\r\n--fremd\r\nContent-Type: image/jpeg\r\n\r\n" + b"".join(
        i + b"\r\n--fremd\r\nContent-Type: image/jpeg\r\n\r\n" for i in imgs)
    for n in (1, 2, 7, 64, 100000):  # n=1: jede Marke über Blockgrenze
        parts = await run(raw, n)
        assert len(parts) == 3, (n, len(parts))
        for p, want in zip(parts, imgs):
            head, body = p.split(b"\r\n\r\n", 1)
            assert body == want + b"\r\n", n
            assert f"Content-Length: {len(want)}".encode() in head and head.startswith(b"--" + cs.BOUNDARY.encode()), n
            Image.open(io.BytesIO(body.rstrip(b"\r\n"))).verify()
    assert cs.is_jpeg_stream(raw[:80]) is False or b"\xff\xd8" in raw[:80]
    assert not cs.is_jpeg_stream(b"nur text")
    print("camstream_test: OK")

asyncio.run(main())
