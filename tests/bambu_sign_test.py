#!/usr/bin/env python3
"""Test des optionalen Bambu-Signatur-Moduls (app/bambu_sign.py) – ohne echten Drucker.

Erzeugt Wegwerf-Schlüssel (Slicer + Drucker), signiert einen print-Befehl und prüft:
- Signatur stimmt (mit dem öffentlichen Slicer-Schlüssel über das kompakte JSON ohne header),
- url_enc/param_enc lassen sich mit dem privaten Druckerschlüssel wieder entschlüsseln,
- ohne hinterlegte Schlüssel bleibt alles inaktiv.

Übersprungen (Exit 0), wenn „cryptography" nicht installiert ist.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addon" / "orca_server_beta"))
from app import bambu_sign  # noqa: E402

if not bambu_sign.available():
    print("cryptography fehlt – Test übersprungen.")
    sys.exit(0)

import datetime  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402


def make_key_and_cert(cn: str):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .sign(key, hashes.SHA256()))
    return key, cert


def pem_priv(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def pem_cert(cert):
    return cert.public_bytes(serialization.Encoding.PEM)


def main():
    slicer_key, slicer_cert = make_key_and_cert("orca-slicer-test")
    device_key, device_cert = make_key_and_cert("printer-test")

    with tempfile.TemporaryDirectory() as d:
        dd = Path(d)
        (dd / "slicer_key.pem").write_bytes(pem_priv(slicer_key))
        (dd / "slicer_cert.pem").write_bytes(pem_cert(slicer_cert))
        (dd / "device.pem").write_bytes(pem_cert(device_cert))

        signer = bambu_sign.Signer(str(d))
        assert signer.has_device_key(), "Druckerschlüssel aus device.pem nicht geladen"

        body = {"command": "project_file", "param": "Metadata/plate_1.gcode",
                "url": "ftp:///Teil.gcode.3mf", "file": "Teil.gcode.3mf", "use_ams": False}
        wrapped = signer.wrap_print(body)

        # 1) Original bleibt unverändert
        assert "header" not in body and "url_enc" not in body, "Original wurde verändert"
        print("1) Original bleibt unverändert: OK")

        # 2) Header vollständig
        h = wrapped["header"]
        assert h["sign_ver"] == "v1.0" and h["sign_alg"] == "RSA_SHA256"
        assert h["sign_string"] and h["cert_id"] and h["payload_len"] > 0
        print("2) Header vollständig: OK")

        # 3) Signatur stimmt über das kompakte JSON ohne header
        payload = dict(wrapped)
        payload.pop("header")
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        assert len(raw) == h["payload_len"], (len(raw), h["payload_len"])
        import base64
        slicer_cert.public_key().verify(base64.b64decode(h["sign_string"]), raw,
                                         padding.PKCS1v15(), hashes.SHA256())
        print("3) Signatur verifiziert: OK")

        # 4) url_enc/param_enc mit dem privaten Druckerschlüssel entschlüsselbar
        url = device_key.decrypt(base64.b64decode(wrapped["url_enc"]), padding.PKCS1v15()).decode()
        param = device_key.decrypt(base64.b64decode(wrapped["param_enc"]), padding.PKCS1v15()).decode()
        assert url == body["url"] and param == body["param"], (url, param)
        print("4) url_enc/param_enc entschlüsselt: OK")

        # 5) Ohne device.pem: wartet auf Druckerschlüssel (set_device_key per TLS-Zertifikat)
        (dd / "device.pem").unlink()
        signer2 = bambu_sign.Signer(str(d))
        assert not signer2.has_device_key()
        try:
            signer2.wrap_print(body)
            raise AssertionError("Hätte ohne Druckerschlüssel scheitern müssen")
        except RuntimeError as ex:
            assert "Drucker" in str(ex), ex
        signer2.set_device_key(pem_cert(device_cert))
        assert signer2.has_device_key()
        print("5) Druckerschlüssel per Zertifikat nachgereicht: OK")

    # 6) Ohne Schlüsseldateien: klare Fehlermeldung
    with tempfile.TemporaryDirectory() as empty:
        try:
            bambu_sign.Signer(empty)
            raise AssertionError("Hätte ohne Schlüssel scheitern müssen")
        except RuntimeError as ex:
            assert "slicer_key.pem" in str(ex), ex
    print("6) Fehlende Schlüssel gemeldet: OK")

    print("Alle Signatur-Tests bestanden.")


def test_safety_stop():
    """SICHERHEIT: Lehnt der Drucker den signierten Druckbefehl ab, muss Orca sofort einen Stopp senden
    und einen Fehler werfen – statt den Drucker still weiterlaufen zu lassen."""
    import asyncio

    from app import printers

    dev = printers.Bambu.__new__(printers.Bambu)
    dev.cfg = {"user": "01P00A000000000"}   # serial-Präfix 01P = X1/P1/A1 (legacy)
    dev.code, dev.raw, dev._ams_count, dev._sign_error = 0, {}, {}, ""

    class FakeSigner:
        def has_device_key(self):
            return True

        def wrap_print(self, body):
            return dict(body, header={"sign_string": "x"})

    dev._signer = FakeSigner()
    calls = []

    async def fake_request(payload, wait=True, timeout=6):
        calls.append(payload)
        cmd = payload[next(iter(payload))].get("command")
        if cmd == "project_file":
            raise RuntimeError("Drucker hat abgelehnt (mqtt message verify failed).")
        return None

    dev._request = fake_request

    try:
        asyncio.run(dev.start_print("Teil.gcode"))
        raise AssertionError("start_print hätte scheitern müssen")
    except RuntimeError as ex:
        assert "STOPP" in str(ex) or "Stopp" in str(ex), ex

    cmds = [p[next(iter(p))].get("command") for p in calls]
    assert "project_file" in cmds, cmds
    assert "stop" in cmds, f"kein Sicherheits-Stopp gesendet: {cmds}"
    assert dev.code == 0, "Zustand nicht zurückgesetzt"
    print("7) Sicherheit: Ablehnung → Stopp + Fehler: OK")


if __name__ == "__main__":
    main()
    test_safety_stop()
    print("Alle Sicherheits-Tests bestanden.")
