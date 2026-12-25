"""Bambu-Lab-Drucker im LAN-Modus (X1, P1, A1, H2, P2 …) – UNGETESTET am echten Gerät.

Gebaut nach der öffentlichen Beschreibung des LAN-Protokolls (OpenBambuAPI, ha-bambulab):
- Status und Befehle: MQTT über TLS, Port 8883, Benutzer „bblp“, Passwort = Zugangscode,
  Themen device/<Seriennummer>/report (lesen) und device/<Seriennummer>/request (schreiben).
- Dateien: FTPS (implizites TLS), Port 990, gleiche Zugangsdaten, Dateien liegen im Hauptordner der SD-Karte.
- Druckstart: Befehl „project_file“. Dafür wird der G-Code in eine schlanke .gcode.3mf verpackt
  (Metadata/plate_1.gcode), genau wie Bambu Studio es beim Senden macht.

Neuere Firmware lässt fremde Programme nur zu, wenn am Drucker „Nur LAN“ und „Entwicklermodus“ an sind.
Das geschlossene „Bambu Network Plugin“ wird NICHT benutzt.

Die Verbindung braucht keine Zusatzbibliothek: ein kleiner MQTT-3.1.1-Client (nur QoS 0) ist hier eingebaut.
"""
from __future__ import annotations

import asyncio
import ftplib
import hashlib
import json
import os
import re
import socket
import ssl
import struct
import tempfile
import time
import uuid
import zipfile

MQTT_PORT = 8883
FTP_PORT = 990
USER = "bblp"
CLOUD_MQTT = {"global": "us.mqtt.bambulab.com", "china": "cn.mqtt.bambulab.com"}  # Bambu-Cloud-Broker

# gcode_state → Zustandscodes wie beim Elegoo (0 Bereit, 13 Druckt, 6 Pausiert, 9 Fertig, 8 Abgebrochen, 16 Heizt auf)
STATE_MAP = {"IDLE": 0, "INIT": 0, "OFFLINE": 0, "SLICING": 16, "PREPARE": 16, "RUNNING": 13,
             "PAUSE": 6, "FINISH": 9, "FAILED": 8}

# Ältere Modelle wollen beim Druckstart „file:///sdcard/<Datei>“, neuere (H2, P2 …) „ftp:///<Datei>“.
# Erkannt an den ersten drei Zeichen der Seriennummer.
LEGACY_SERIAL = ("00M", "00W", "03W", "01S", "01P", "030", "039")
MODELS = {"00M": "X1 Carbon", "00W": "X1", "03W": "X1E", "01S": "P1P", "01P": "P1S", "030": "A1 mini",
          "039": "A1", "094": "H2D", "093": "H2S", "22E": "P2S"}

HINT = ("Prüfen: IP, Seriennummer und Zugangscode (am Drucker unter Einstellungen → WLAN/Netzwerk). "
        "Bei neuerer Firmware am Drucker „Nur LAN“ und „Entwicklermodus“ einschalten – oder das optionale "
        "Signatur-Modul nutzen (sign_dir), dann bleibt die Cloud/Companion-App nutzbar (siehe docs/bambu.md).")


def tls_context() -> ssl.SSLContext:
    """Der Drucker nutzt ein eigenes, nicht prüfbares Zertifikat – im Heimnetz ohne Prüfung verbinden."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def model_of(serial: str) -> str:
    return MODELS.get((serial or "")[:3].upper(), "")


def print_url(serial: str, name: str) -> str:
    return (f"file:///sdcard/{name}" if (serial or "")[:3].upper() in LEGACY_SERIAL else f"ftp:///{name}")


def threemf_name(filename: str) -> str:
    """„Teil.gcode“ → „Teil.gcode.3mf“ (so heißen auch die Dateien aus Bambu Studio)."""
    n = filename.split("/")[-1]
    return n if n.lower().endswith(".3mf") else n + ".3mf"


def _tools(gcode: bytes) -> set[int]:
    return {int(m) for m in re.findall(rb"^\s*T(\d+)\b", gcode, re.M) if int(m) < 64}


def wrap_file(path, block: int = 1 << 20):
    """Schlanke .gcode.3mf mit einer Platte bauen (Metadata/plate_1.gcode + MD5), stückweise, damit große Drucke
    nicht ganz im Speicher liegen. Liefert (offene Datei am Anfang, Größe, Anzahl Filamente); eine .3mf geht unverändert durch."""
    if str(path).lower().endswith(".3mf"):
        f = open(path, "rb")
        return f, os.fstat(f.fileno()).st_size, 1
    ct = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
          '<Default Extension="gcode" ContentType="text/x.gcode"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel-1" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             '<metadata name="Application">Orca Mobile</metadata><resources/><build/></model>')
    info = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <plate>\n'
            '    <metadata key="index" value="1"/>\n'
            '    <metadata key="printer_model_id" value=""/>\n    <metadata key="label_object_enabled" value="false"/>\n'
            '  </plate>\n</config>\n')
    out = tempfile.SpooledTemporaryFile(max_size=4 << 20)   # Kleines im Speicher, Großes als Zwischendatei
    try:
        md5, tools, rest = hashlib.md5(), set(), b""
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z, open(path, "rb") as src:
            z.writestr("[Content_Types].xml", ct)
            z.writestr("_rels/.rels", rels)
            z.writestr("3D/3dmodel.model", model)
            info_g = zipfile.ZipInfo("Metadata/plate_1.gcode", time.localtime()[:6])
            info_g.compress_type, info_g.external_attr = zipfile.ZIP_DEFLATED, 0o600 << 16
            info_g.file_size = os.fstat(src.fileno()).st_size
            with z.open(info_g, "w") as dst:
                while chunk := src.read(block):
                    dst.write(chunk)
                    md5.update(chunk)
                    head, nl, tail = chunk.rpartition(b"\n")   # nur ganze Zeilen nach T0, T1 … durchsuchen
                    if nl:
                        tools |= _tools(rest + head)
                        rest = tail
                    else:
                        rest += chunk
            tools |= _tools(rest)
            z.writestr("Metadata/plate_1.gcode.md5", md5.hexdigest().upper())
            z.writestr("Metadata/slice_info.config", info)
        size = out.tell()
        out.seek(0)
        return out, size, max(tools) + 1 if tools else 1
    except BaseException:
        out.close()
        raise


# ---------------------------------------------------------------- FTPS (implizites TLS)
class ImplicitFTPS(ftplib.FTP_TLS):
    """FTP_TLS, bei dem schon die Steuerverbindung verschlüsselt ist (Port 990).
    Die Datenverbindung übernimmt die TLS-Sitzung der Steuerverbindung – das verlangt der Drucker."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._sock = None

    @property
    def sock(self):
        return self._sock

    @sock.setter
    def sock(self, value):
        if value is not None and not isinstance(value, ssl.SSLSocket):
            value = self.context.wrap_socket(value)
        self._sock = value

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            conn = self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session)
        return conn, size

    def store(self, name: str, fp, size: int, progress=None, block=65536):
        """Hochladen ohne TLS-Abbau am Ende (manche Drucker hängen sonst) – Antwort 426 am Schluss ist harmlos."""
        self.voidcmd("TYPE I")
        sent = 0
        with self.transfercmd(f"STOR {name}") as conn:
            while chunk := fp.read(block):
                conn.sendall(chunk)
                sent += len(chunk)
                if progress and size:
                    progress(min(sent / size, 0.99))
            # Erst nur die eigene Richtung schließen und warten, bis der Drucker auflegt. Sofortiges Schließen mit
            # ungelesenen Bytes (TLS-1.3-Sitzungsdaten) schickt einen Abbruch, und das Ende der Datei kann verloren gehen.
            try:
                conn.settimeout(3)
                conn.shutdown(socket.SHUT_WR)
                while conn.recv(4096):
                    pass
            except OSError:   # Drucker legt nicht auf oder bricht ab: die Antwort unten entscheidet
                pass
        try:
            self.voidresp()
        except ftplib.error_temp as ex:
            if "426" not in str(ex):
                raise


# ---------------------------------------------------------------- MQTT 3.1.1 (nur das Nötigste)
def _str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("!H", len(b)) + b


def _packet(ptype: int, body: bytes) -> bytes:
    n, rl = len(body), bytearray()
    while True:
        d, n = n % 128, n // 128
        rl.append(d | (0x80 if n else 0))
        if not n:
            break
    return bytes([ptype]) + bytes(rl) + body


async def _read_packet(r: asyncio.StreamReader) -> tuple[int, bytes]:
    head = (await r.readexactly(1))[0]
    mult, n = 1, 0
    for _ in range(4):
        d = (await r.readexactly(1))[0]
        n += (d & 0x7F) * mult
        mult *= 128
        if not d & 0x80:
            break
    if n > 16 * 1024 * 1024:   # echte Meldungen sind wenige KB groß
        raise ConnectionError("Drucker schickt ungültige Daten")
    return head, (await r.readexactly(n)) if n else b""


def _merge(dst: dict, src: dict):
    """P1/A1 schicken nur Änderungen – in den bisherigen Stand einarbeiten."""
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v


def cloud_tls_context() -> ssl.SSLContext:
    """Für die Bambu-Cloud (us/cn.mqtt.bambulab.com): normale, geprüfte TLS-Verbindung."""
    return ssl.create_default_context()


class Mqtt:
    def __init__(self, host: str, port: int, password: str, serial: str, user: str = USER, ssl_ctx: ssl.SSLContext | None = None):
        self.host, self.port, self.password, self.serial = host, port, password, serial
        self.user = user  # LAN: „bblp"; Cloud: „u_<id>"
        self._ssl = ssl_ctx  # None = LAN (selbstsigniert); Cloud übergibt geprüftes TLS
        self.r: asyncio.StreamReader | None = None
        self.w: asyncio.StreamWriter | None = None
        self.peer_cert: bytes | None = None  # TLS-Zertifikat des Druckers (für optionale Signatur)

    async def connect(self, timeout=10):
        ctx = self._ssl or tls_context()
        self.r, self.w = await asyncio.wait_for(asyncio.open_connection(self.host, self.port, ssl=ctx), timeout)
        try:  # Öffentlichen Schlüssel des Druckers für das optionale Signatur-Modul mitnehmen
            ssl_obj = self.w.get_extra_info("ssl_object")
            if ssl_obj:
                self.peer_cert = ssl_obj.getpeercert(binary_form=True)
        except Exception:  # noqa: BLE001
            self.peer_cert = None
        body = _str("MQTT") + bytes([4, 0xC2]) + struct.pack("!H", 60) + _str(f"orca-mobile-{uuid.uuid4().hex[:8]}") \
            + _str(self.user) + _str(self.password)
        self.w.write(_packet(0x10, body))
        await self.w.drain()
        head, data = await asyncio.wait_for(_read_packet(self.r), timeout)
        if head >> 4 != 2 or len(data) < 2:
            raise RuntimeError("Drucker hat unerwartet geantwortet.")
        if data[1] in (4, 5):
            raise RuntimeError("Zugangscode abgelehnt. " + HINT)
        if data[1]:
            raise RuntimeError(f"Drucker lehnt die Verbindung ab (Code {data[1]}).")
        topic = f"device/{self.serial}/report"
        self.w.write(_packet(0x82, struct.pack("!H", 1) + _str(topic) + b"\x00"))
        await self.w.drain()

    async def publish(self, payload: dict):
        self.w.write(_packet(0x30, _str(f"device/{self.serial}/request") + json.dumps(payload).encode()))
        await self.w.drain()

    async def ping(self):
        self.w.write(b"\xc0\x00")
        await self.w.drain()

    async def messages(self):
        """Liefert die JSON-Meldungen des Druckers, bis die Verbindung abbricht."""
        while True:
            head, data = await _read_packet(self.r)
            if head >> 4 != 3:
                continue
            tl = struct.unpack("!H", data[:2])[0]
            payload = data[2 + tl + (2 if (head >> 1) & 3 else 0):]
            try:
                msg = json.loads(payload)
            except ValueError:
                continue
            if isinstance(msg, dict):
                yield msg

    def close(self):
        if self.w:
            try:
                self.w.close()
            except Exception:  # noqa: BLE001
                pass
        self.w = self.r = None
