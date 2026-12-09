"""Optionales Modul: Druckbefehle für Bambu-Drucker mit „Secure Firmware" signieren.

Hintergrund (Stand 2026-12, EXPERIMENTELL, nur mit echtem Drucker zu bestätigen):
Neuere Bambu-Firmware nimmt einen Druckbefehl (project_file) nur an, wenn am Drucker der
Entwicklermodus (= „Nur LAN") an ist – ODER wenn der Befehl kryptografisch signiert ist.
Mit Signatur bleibt die Bambu-Cloud/Companion-App weiter nutzbar; der Entwicklermodus nicht.

So macht es das Add-on, wenn der Nutzer die Schlüssel bereitstellt (siehe unten):
- Die Felder `url` und `param` des print-Befehls werden mit dem ÖFFENTLICHEN Schlüssel des
  DRUCKERS verschlüsselt (RSA, PKCS#1 v1.5) → `url_enc` / `param_enc`.
- Der ganze Befehl (ohne `header`) wird kompakt als JSON serialisiert und mit dem PRIVATEN
  Slicer-Schlüssel signiert (RSA, PKCS#1 v1.5 über SHA-256) → `header.sign_string`.
- Der Header nennt zusätzlich `sign_ver`, `sign_alg`, `cert_id`, `payload_len`.

WICHTIG, LIZENZ/RECHT:
- Die Schlüssel `slicer_key.pem` + `slicer_cert.pem` stammen aus Bambus eigener Software und
  werden hier NICHT mitgeliefert. Der Nutzer muss sie selbst in einen Ordner legen. Secrets
  gehören nie ins Repo. Der öffentliche Druckerschlüssel kann aus dem Drucker gelesen werden.
- Ohne hinterlegte Schlüssel ist dieses Modul komplett inaktiv; das Add-on verhält sich dann
  wie bisher (LAN-/Entwicklermodus).

Dateien im Signatur-Ordner (per Drucker-Option `sign_dir` gesetzt, z. B. /share/orca/bambu):
- slicer_key.pem   – privater Slicer-Schlüssel (PEM)              [Pflicht]
- slicer_cert.pem  – zugehöriges Zertifikat (PEM)                 [Pflicht]
- device.pem       – öffentliches Zertifikat/Schlüssel des Druckers (PEM)   [optional]
- cert_id.txt      – überschreibt die berechnete cert_id, falls nötig       [optional]
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

try:  # „cryptography" ist im Image vorhanden; falls nicht, bleibt das Modul inaktiv.
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    _HAVE_CRYPTO = True
except Exception:  # noqa: BLE001
    _HAVE_CRYPTO = False

SIGN_VER = "v1.0"
SIGN_ALG = "RSA_SHA256"


def available() -> bool:
    return _HAVE_CRYPTO


def _compact(obj: dict) -> bytes:
    """Kompaktes JSON ohne Leerzeichen, Reihenfolge wie eingefügt – so signiert auch der Slicer."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _load_public_key(data: bytes):
    """Öffentlichen RSA-Schlüssel aus PEM lesen – egal ob Zertifikat oder reiner Public Key."""
    try:
        return x509.load_pem_x509_certificate(data).public_key()
    except Exception:  # noqa: BLE001
        return serialization.load_pem_public_key(data)


class Signer:
    """Signiert Bambu-Druckbefehle. Wird nur gebaut, wenn Schlüssel vorhanden sind."""

    def __init__(self, directory: str):
        if not _HAVE_CRYPTO:
            raise RuntimeError("Signatur nicht möglich: „cryptography“ fehlt im Image.")
        d = Path(directory)
        key_file, cert_file = d / "slicer_key.pem", d / "slicer_cert.pem"
        if not key_file.is_file() or not cert_file.is_file():
            raise RuntimeError(
                f"Im Ordner {directory} fehlen slicer_key.pem und/oder slicer_cert.pem. "
                "Diese Schlüssel kommen aus Bambus Software und müssen selbst hinterlegt werden.")
        self.dir = d
        self._priv = serialization.load_pem_private_key(key_file.read_bytes(), password=None)
        if not isinstance(self._priv, rsa.RSAPrivateKey):
            raise RuntimeError("slicer_key.pem ist kein RSA-Schlüssel.")
        self._cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
        cid = d / "cert_id.txt"
        self.cert_id = cid.read_text().strip() if cid.is_file() else self._default_cert_id()
        # Öffentlicher Druckerschlüssel: aus device.pem, sonst später per set_device_key() vom Drucker.
        self._dev_pub = None
        dev = d / "device.pem"
        if dev.is_file():
            self._dev_pub = _load_public_key(dev.read_bytes())

    def _default_cert_id(self) -> str:
        """cert_id = „aussteller:seriennummer" (Kleinbuchstaben) – gängige Form, per cert_id.txt überschreibbar."""
        issuer = self._cert.issuer.rfc4514_string()
        return f"{issuer}:{self._cert.serial_number:x}".lower()

    def set_device_key(self, cert_der_or_pem: bytes):
        """Öffentlichen Schlüssel des Druckers aus dessen TLS-Zertifikat übernehmen (falls kein device.pem)."""
        if self._dev_pub is not None:
            return
        try:
            try:
                cert = x509.load_der_x509_certificate(cert_der_or_pem)
            except Exception:  # noqa: BLE001
                cert = x509.load_pem_x509_certificate(cert_der_or_pem)
            self._dev_pub = cert.public_key()
        except Exception:  # noqa: BLE001
            self._dev_pub = None

    def has_device_key(self) -> bool:
        return self._dev_pub is not None

    def _enc(self, text: str) -> str:
        if self._dev_pub is None:
            raise RuntimeError("Öffentlicher Schlüssel des Druckers unbekannt – device.pem hinterlegen.")
        ct = self._dev_pub.encrypt(text.encode("utf-8"), padding.PKCS1v15())
        return base64.b64encode(ct).decode()

    def _sign(self, payload: bytes) -> str:
        sig = self._priv.sign(payload, padding.PKCS1v15(), hashes.SHA256())
        return base64.b64encode(sig).decode()

    def wrap_print(self, body: dict) -> dict:
        """Nimmt das innere print-Objekt, verschlüsselt url/param und hängt den signierten Header an.
        Gibt eine NEUE Kopie zurück; das Original bleibt unverändert."""
        cmd = dict(body)
        cmd.pop("header", None)
        if cmd.get("url"):
            cmd["url_enc"] = self._enc(cmd["url"])
        if cmd.get("param"):
            cmd["param_enc"] = self._enc(cmd["param"])
        payload = _compact(cmd)
        cmd["header"] = {
            "sign_ver": SIGN_VER, "sign_alg": SIGN_ALG, "cert_id": self.cert_id,
            "payload_len": len(payload), "sign_string": self._sign(payload)}
        return cmd
