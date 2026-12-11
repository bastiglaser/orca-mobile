#!/usr/bin/env python3
"""Test der Bambu-Cloud-Anmeldung (ohne echtes Konto, mit httpx-MockTransport).

Prüft: Passwort-Login, E-Mail-Code-Ablauf (anfordern + einlösen), falscher/abgelaufener Code,
Geräteliste, Benutzer-ID aus dem Token, China-/Global-Region.
"""
import asyncio
import base64
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addon" / "orca_server_beta"))
from app import bambu_cloud as bc  # noqa: E402


def _jwt(username="u_12345"):
    head = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps({"username": username}).encode()).decode().rstrip("=")
    return f"{head}.{body}.sig"


TOKEN = _jwt()


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_password_login():
    def h(req):
        assert req.url.path == "/v1/user-service/user/login"
        assert json.loads(req.content)["account"] == "max@example.com"
        assert req.headers["X-BBL-Client-Name"] == "OrcaSlicer"
        return httpx.Response(200, json={"accessToken": TOKEN, "refreshToken": "r"})

    c = bc.BambuCloud("max@example.com")
    async with _client(h) as cl:
        assert await c.login("geheim", cl) == "ok"
    assert c.token == TOKEN
    assert c.username == "u_12345"  # aus JWT
    print("1) Passwort-Login + Benutzer-ID aus Token: OK")


async def test_code_flow():
    state = {"step": 0}

    def h(req):
        p = req.url.path
        body = json.loads(req.content) if req.content else {}
        if p == "/v1/user-service/user/login" and "password" in body:
            return httpx.Response(200, json={"success": False, "loginType": "verifyCode"})
        if p == "/v1/user-service/user/sendemail/code":
            assert body == {"email": "max@example.com", "type": "codeLogin"}
            state["step"] = 1
            return httpx.Response(200, json={"success": True})
        if p == "/v1/user-service/user/login" and "code" in body:
            assert state["step"] == 1 and body["code"] == "123456"
            return httpx.Response(200, json={"accessToken": TOKEN})
        raise AssertionError(f"unerwartet: {p} {body}")

    c = bc.BambuCloud("max@example.com")
    async with _client(h) as cl:
        try:
            await c.login("geheim", cl)
            raise AssertionError("CodeRequired erwartet")
        except bc.CodeRequired:
            pass
        await c.request_code(cl)
        assert await c.submit_code("123456", cl) == "ok"
    assert c.token == TOKEN
    print("2) E-Mail-Code-Ablauf (anfordern + einlösen): OK")


async def test_wrong_and_expired_code():
    def wrong(req):
        return httpx.Response(400, json={"code": 2})

    def expired(req):
        return httpx.Response(400, json={"code": 1})

    c = bc.BambuCloud("max@example.com")
    async with _client(wrong) as cl:
        try:
            await c.submit_code("000000", cl)
            raise AssertionError("CodeIncorrect erwartet")
        except bc.CodeIncorrect:
            pass
    async with _client(expired) as cl:
        try:
            await c.submit_code("000000", cl)
            raise AssertionError("CodeExpired erwartet")
        except bc.CodeExpired:
            pass
    print("3) Falscher + abgelaufener Code werden erkannt: OK")


async def test_devices():
    def h(req):
        assert req.url.path == "/v1/iot-service/api/user/bind"
        assert req.headers["Authorization"] == f"Bearer {TOKEN}"
        return httpx.Response(200, json={"devices": [
            {"dev_id": "00M00A2B0803759", "name": "X1C", "online": True, "dev_model_name": "BL-P001"}]})

    c = bc.BambuCloud("max@example.com", token=TOKEN)
    async with _client(h) as cl:
        devs = await c.devices(cl)
    assert len(devs) == 1 and devs[0]["dev_id"] == "00M00A2B0803759"
    print("4) Geräteliste des Kontos: OK")


async def test_region_and_token_401():
    c = bc.BambuCloud("x@y.cn", region="China", token=TOKEN)
    assert c.mqtt_host == "cn.mqtt.bambulab.com"
    assert c._url("/a").startswith("https://api.bambulab.cn")

    def h(req):
        return httpx.Response(401)

    g = bc.BambuCloud("x@y.com", token=TOKEN)
    assert g.mqtt_host == "us.mqtt.bambulab.com"
    async with _client(h) as cl:
        try:
            await g.devices(cl)
            raise AssertionError("CloudError (abgelaufen) erwartet")
        except bc.CloudError as ex:
            assert "abgelaufen" in str(ex)
    print("5) Region (global/China) + abgelaufener Token: OK")


async def test_uid_decode_variants():
    payload = json.dumps({"username": "u_999"}).encode()
    seg_url = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    seg_std = base64.standard_b64encode(payload).decode().rstrip("=")
    assert bc._uid_from_token(f"h.{seg_url}.s") == "u_999"
    assert bc._uid_from_token(f"h.{seg_std}.s") == "u_999"  # auch Standard-Base64
    seg_uid = base64.urlsafe_b64encode(json.dumps({"uid": 42}).encode()).decode().rstrip("=")
    assert bc._uid_from_token(f"h.{seg_uid}.s") == "u_42"  # uid-Feld statt username
    assert bc._uid_from_token("kein.jwt") is None
    print("6) uid-Dekodierung (url-/Standard-Base64, uid-Feld): OK")


def test_find_devices_shapes():
    d = {"dev_id": "1"}
    assert bc._find_devices({"devices": [d]}) == [d]           # Normalfall
    assert bc._find_devices({"bindList": [d]}) == [d]          # alternativer Schlüssel
    assert bc._find_devices({"data": {"devices": [d]}}) == [d]  # verschachtelt
    assert bc._find_devices({"result": [d]}) == [d]            # Liste unter result
    assert bc._find_devices({"message": "success"}) == []      # keine Geräte
    assert bc._find_devices({}) == []
    print("7) Geräteliste-Parsen (abweichende Antwort-Formen): OK")


async def main():
    await test_password_login()
    await test_code_flow()
    await test_wrong_and_expired_code()
    await test_devices()
    await test_region_and_token_401()
    await test_uid_decode_variants()
    test_find_devices_shapes()
    print("Alle Bambu-Cloud-Tests bestanden.")


if __name__ == "__main__":
    asyncio.run(main())
