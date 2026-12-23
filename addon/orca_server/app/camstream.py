"""Kamerastrom des Druckers neu verpacken.

Der Drucker liefert Motion-JPEG mit eigener Rahmung. Manche Browser (und Proxys davor) können diese Rahmung nicht
lesen, das Bild bleibt dann kaputt. Hier werden nur die JPEG-Bilder herausgeschnitten und in einem sauberen
multipart-Strom (feste Grenze, Content-Length je Bild) weitergegeben.
"""
import asyncio
import io
import time

BOUNDARY = "orcaframe"
MEDIA_TYPE = f"multipart/x-mixed-replace; boundary={BOUNDARY}"
MAX_BUF = 4_000_000


def is_jpeg_stream(first: bytes) -> bool:
    return b"\xff\xd8" in first


def frame(jpg: bytes) -> bytes:
    return (f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n").encode() + jpg + b"\r\n"


async def jpegs(first: bytes, it):
    """Async-Generator: schneidet die JPEG-Bilder aus dem Strom (erste Bytes + Rest-Iterator)."""
    buf = bytearray(first)
    seen = 0  # bis hierhin wurde schon nach der Endmarke gesucht – nicht bei jedem Netzpaket von vorn
    while True:
        if buf[:2] != b"\xff\xd8":
            a = buf.find(b"\xff\xd8")
            del buf[:a if a >= 0 else max(len(buf) - 1, 0)]  # evtl. halbe Startmarke am Ende behalten
            seen = 0
        if len(buf) > 3:
            b = buf.find(b"\xff\xd9", max(2, seen - 1))
            if b > 0:
                jpg = bytes(buf[:b + 2])
                del buf[:b + 2]
                seen = 0
                yield jpg
                continue
            seen = len(buf)
        if len(buf) > MAX_BUF:
            buf.clear()
            seen = 0
        try:
            buf += await it.__anext__()
        except StopAsyncIteration:
            return


async def remux(first: bytes, it):
    """Wie jpegs(), aber als saubere multipart-Teile."""
    async for jpg in jpegs(first, it):
        yield frame(jpg)


def shrink(jpg: bytes, q: int) -> bytes:
    """Kleineres Bild für langsame Verbindungen (VPN, Mobilfunk): 1 = mittel, 2 = klein. Im Zweifel das Original."""
    from PIL import Image
    width, quality = {1: (960, 65), 2: (640, 50)}[q]
    try:
        im = Image.open(io.BytesIO(jpg))
        size = (min(width, im.width), max(1, round(im.height * min(width, im.width) / im.width)))
        im.draft("RGB", size)  # verkleinert schon beim Entpacken – spart viel Rechenzeit
        out = io.BytesIO()
        im.convert("RGB").resize(size, Image.BILINEAR).save(out, "JPEG", quality=quality)
        return out.getvalue() if out.tell() < len(jpg) else jpg
    except (OSError, ValueError):
        return jpg


class NotJpeg(RuntimeError):
    """Kamera liefert keinen JPEG-Strom (dann wird er unverändert durchgereicht)."""


class Hub:
    """EIN Strom vom Drucker für alle Zuschauer (der CC hat meist nur einen Kamera-Platz). Es zählt immer nur das neueste
    Bild: Wer langsam ist, überspringt Bilder, statt immer weiter hinterherzuhinken.
    opener() → (Bytes, Iterator, Schließen-Funktion)."""

    IDLE = 6     # s ohne Zuschauer → Kamera-Platz am Drucker freigeben
    STALL = 8    # s ohne Daten → Strom hängt, neu verbinden

    def __init__(self, opener):
        self.opener = opener
        self.jpg, self.n, self.t = None, 0, 0.0
        self.error: Exception | None = None
        self.task = None
        self.last_req = 0.0
        self._new = asyncio.Event()
        self.closed = False
        self._given: dict = {}  # Zuschauer → zuletzt gelieferte Bildnummer (mehrere Anfragen gleichzeitig bekommen nie dasselbe Bild)
        self._small: dict = {}  # Stufe → (Bildnummer, laufende/fertige Verkleinerung) – für alle Zuschauer nur einmal rechnen

    def _wake(self):
        ev, self._new = self._new, asyncio.Event()
        ev.set()

    async def _read(self):
        fails = 0
        try:
            while True:
                close = None
                got = False
                try:
                    first, it, close = await self.opener()
                    if not is_jpeg_stream(first):
                        raise NotJpeg("kein JPEG-Strom")

                    async def chunks():
                        while True:
                            try:
                                yield await asyncio.wait_for(it.__anext__(), self.STALL)
                            except StopAsyncIteration:
                                return
                    async for jpg in jpegs(first, chunks()):
                        self.jpg, self.t, self.n = jpg, time.time(), self.n + 1
                        got, fails = True, 0
                        self._wake()
                        if time.time() - self.last_req > self.IDLE:
                            return
                    raise RuntimeError("Kamerastrom wurde beendet")
                except NotJpeg:
                    raise
                except Exception as ex:  # noqa: BLE001
                    fails += 1
                    # lief schon: einmal still neu verbinden (kurzer Aussetzer). Sonst Grund an die Zuschauer melden.
                    if not got and fails != 2 or fails > 2 or time.time() - self.last_req > self.IDLE:
                        raise RuntimeError(str(ex) or "Kamera antwortet nicht mehr") from ex
                    await asyncio.sleep(0.5)
                finally:
                    if close:
                        await close()
        except Exception as ex:  # noqa: BLE001
            self.error = ex
        finally:
            if self.task is asyncio.current_task():
                self.task, self.jpg = None, None
            self._wake()

    async def stop(self, final: bool = False):
        self.closed = final
        t, self.task = self.task, None
        self.jpg = None
        if t:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)

    async def frame(self, after: int = 0, timeout: float = 25, viewer: str = "") -> tuple[int, bytes]:
        """Neuestes Bild mit Nummer > after; wartet darauf, startet den Strom bei Bedarf."""
        end = time.time() + timeout
        if after > self.n + 5:  # Zähler begann neu (Add-on-Neustart)
            after = 0
        while True:
            if self.closed:
                raise RuntimeError("Drucker gewechselt")
            self.last_req = now = time.time()
            # kein altes Bild zeigen, wenn der Strom gerade hängt
            if self.jpg is not None and now - self.t < 3 and self.n > max(after, self._given.get(viewer, 0)):
                if viewer:
                    self._given.pop(viewer, None)
                    self._given[viewer] = self.n
                    if len(self._given) > 50:
                        del self._given[next(iter(self._given))]
                return self.n, self.jpg
            if self.task is None:
                self.error = None
                self.task = asyncio.create_task(self._read())
            ev = self._new
            try:
                await asyncio.wait_for(ev.wait(), max(0.01, min(2, end - time.time())))
            except asyncio.TimeoutError:
                if time.time() >= end:
                    raise RuntimeError("Kein Kamerabild erhalten") from None
                continue
            if self.task is None and self.error:
                raise self.error

    async def small(self, n: int, jpg: bytes, q: int) -> bytes:
        cur = self._small.get(q)
        if not cur or cur[0] != n:
            cur = self._small[q] = (n, asyncio.ensure_future(asyncio.to_thread(shrink, jpg, q)))
        return await asyncio.shield(cur[1])
