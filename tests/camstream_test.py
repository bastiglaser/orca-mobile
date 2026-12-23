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


async def hub_test():
    """Ein Strom für alle Zuschauer, langsame überspringen Bilder, Aussetzer/Fehler/Leerlauf."""
    st = {"open": 0, "opened": 0, "mode": "ok"}

    async def opener():
        if st["mode"] == "down":
            raise RuntimeError("Kamera weg")
        st["opened"] += 1
        st["open"] += 1

        async def it():
            k = 0
            while True:
                await asyncio.sleep(0.01)
                while st["mode"] == "freeze":
                    await asyncio.sleep(0.01)
                if st["mode"] == "end":
                    st["mode"] = "ok"
                    return
                k += 1
                yield b"--x\r\n\r\n" + jpg((k % 255, 0, 0))

        async def close():
            st["open"] -= 1
        return b"\xff\xd8\xff\xd9", it().__aiter__(), close

    h = cs.Hub(opener)
    h.IDLE, h.STALL = 1.0, 0.3
    (n1, _), (n2, _) = await asyncio.gather(h.frame(), h.frame())
    assert st["opened"] == 1 and n1 == n2
    n, _ = await h.frame(n1)
    assert n > n1
    await asyncio.sleep(0.2)
    m, _ = await h.frame(n)
    assert m > n + 3, "langsamer Zuschauer bekommt das neueste Bild"
    a, b = await asyncio.gather(h.frame(viewer="v"), h.frame(viewer="v"))
    assert a[0] != b[0], "gleichzeitige Anfragen eines Zuschauers: nie dasselbe Bild"
    st["mode"] = "end"  # Strom bricht ab → still neu verbinden
    n = h.n
    assert (await h.frame(n + 2))[0] > n and st["opened"] == 2 and st["open"] == 1
    st["mode"] = "freeze"
    await asyncio.sleep(0.05)
    asyncio.get_running_loop().call_later(0.5, lambda: st.update(mode="ok"))
    n = h.n
    assert (await h.frame(n))[0] > n and st["open"] == 1, "hängender Strom wird ersetzt"
    await asyncio.sleep(1.3)
    assert st["open"] == 0 and h.task is None, "ohne Zuschauer: Kamera-Platz frei"
    st["mode"] = "down"
    try:
        await h.frame()
        raise AssertionError("Fehler erwartet")
    except RuntimeError as ex:
        assert "Kamera weg" in str(ex)
    st["mode"] = "ok"
    await h.frame()
    await h.stop(final=True)
    assert st["open"] == 0
    try:
        await h.frame()
        raise AssertionError("Fehler erwartet")
    except RuntimeError:
        pass
    b = io.BytesIO()
    Image.effect_noise((1280, 720), 80).convert("RGB").save(b, "JPEG", quality=85)
    big = b.getvalue()
    for q, w in ((1, 960), (2, 640)):
        out = cs.shrink(big, q)
        assert len(out) < len(big) and Image.open(io.BytesIO(out)).size == (w, w * 9 // 16)
    assert cs.shrink(b"kaputt", 1) == b"kaputt"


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
    await hub_test()
    print("camstream_test: OK")

asyncio.run(main())
