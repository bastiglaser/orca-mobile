"""Kamerastrom des Druckers neu verpacken.

Der Drucker liefert Motion-JPEG mit eigener Rahmung. Manche Browser (und Proxys davor) können diese Rahmung nicht
lesen, das Bild bleibt dann kaputt. Hier werden nur die JPEG-Bilder herausgeschnitten und in einem sauberen
multipart-Strom (feste Grenze, Content-Length je Bild) weitergegeben.
"""
BOUNDARY = "orcaframe"
MEDIA_TYPE = f"multipart/x-mixed-replace; boundary={BOUNDARY}"
MAX_BUF = 4_000_000


def is_jpeg_stream(first: bytes) -> bool:
    return b"\xff\xd8" in first


def frame(jpg: bytes) -> bytes:
    return (f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n").encode() + jpg + b"\r\n"


async def remux(first: bytes, it):
    """Async-Generator: nimmt die ersten Bytes und den Rest-Iterator, liefert saubere multipart-Teile."""
    buf = first
    while True:
        a = buf.find(b"\xff\xd8")
        if a < 0:
            buf = buf[-1:]  # evtl. halbe Startmarke am Ende
        else:
            b = buf.find(b"\xff\xd9", a + 2)
            if b > a:
                yield frame(buf[a:b + 2])
                buf = buf[b + 2:]
                continue
            buf = buf[a:]
        if len(buf) > MAX_BUF:
            buf = b""
        try:
            buf += await it.__anext__()
        except StopAsyncIteration:
            return


def jpeg_of(part: bytes) -> bytes:
    """Das reine JPEG aus einem von frame() erzeugten Teil."""
    return part.split(b"\r\n\r\n", 1)[1][:-2]
