#!/usr/bin/env python3
"""Test der Bambu-Cloud-Anmeldung (ohne echtes Konto, ohne echten Netzwerkverkehr).

Prüft: Passwort-Login, E-Mail-Code-Ablauf (anfordern + einlösen), falscher/abgelaufener Code,
Geräteliste, Benutzer-ID aus dem Token, China-/Global-Region.

Statt eines echten HTTP-Clients wird BambuCloud._send ersetzt (die einzige Stelle mit Netzwerk);
curl_cffi muss dafür nicht installiert sein. Routen liefern (HTTP-Status, Antwort) je (Methode, Pfad).
"""
import asyncio
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "addon" / "orca_server_beta"))
from app import bambu_cloud as bc  # noqa: E402


def _jwt(username="u_12345"):
    head = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps({"username": username}).encode()).decode().rstrip("=")
    return f"{head}.{body}.sig"


TOKEN = _jwt()


def _route(cloud, routes):
    """Ersetzt cloud._send durch eine Fake-Variante, die je (Methode, Pfad) eine Route aufruft.
    Eine Route bekommt (body, cloud) und liefert (status, payload); payload darf dict oder str sein."""
    async def _send(method, path, body=None):
        bare = path.split("?", 1)[0]  # Query für den Routen-Abgleich abtrennen
        fn = routes.get((method, path)) or routes.get((method, bare)) or routes.get(path) or routes.get(bare)
        if fn is None:
            raise AssertionError(f"unerwartet: {method} {path} {body}")
        status, payload = fn(body, cloud)
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return bc._Resp(status, text)
    cloud._send = _send
    return cloud


async def test_password_login():
    def login(body, cloud):
        assert body["account"] == "max@example.com"
        assert cloud._headers() == {}  # vor Login kein Token → nur Browser-Tarnung, keine eigenen Header
        return 200, {"accessToken": TOKEN, "refreshToken": "r"}

    c = _route(bc.BambuCloud("max@example.com"),
               {("POST", "/v1/user-service/user/login"): login})
    assert await c.login("geheim") == "ok"
    assert c.token == TOKEN
    assert c.username == "u_12345"  # aus JWT
    print("1) Passwort-Login + Benutzer-ID aus Token: OK")


async def test_code_flow():
    state = {"code_sent": False}

    def login(body, cloud):
        if "password" in body:
            return 200, {"success": False, "loginType": "verifyCode"}
        assert state["code_sent"] and body["code"] == "123456"
        return 200, {"accessToken": TOKEN}

    def sendcode(body, cloud):
        assert body == {"email": "max@example.com", "type": "codeLogin"}
        state["code_sent"] = True
        return 200, {"success": True}

    c = _route(bc.BambuCloud("max@example.com"), {
        ("POST", "/v1/user-service/user/login"): login,
        ("POST", "/v1/user-service/user/sendemail/code"): sendcode,
    })
    try:
        await c.login("geheim")
        raise AssertionError("CodeRequired erwartet")
    except bc.CodeRequired:
        pass
    await c.request_code()
    assert await c.submit_code("123456") == "ok"
    assert c.token == TOKEN
    print("2) E-Mail-Code-Ablauf (anfordern + einlösen): OK")


async def test_wrong_and_expired_code():
    login = "/v1/user-service/user/login"
    c = _route(bc.BambuCloud("max@example.com"), {("POST", login): lambda b, cl: (400, {"code": 2})})
    try:
        await c.submit_code("000000")
        raise AssertionError("CodeIncorrect erwartet")
    except bc.CodeIncorrect:
        pass
    c2 = _route(bc.BambuCloud("max@example.com"), {("POST", login): lambda b, cl: (400, {"code": 1})})
    try:
        await c2.submit_code("000000")
        raise AssertionError("CodeExpired erwartet")
    except bc.CodeExpired:
        pass
    print("3) Falscher + abgelaufener Code werden erkannt: OK")


async def test_devices():
    def bind(body, cloud):
        assert cloud._headers() == {"Authorization": f"Bearer {TOKEN}"}  # nur Auth, keine X-BBL-Header
        return 200, {"devices": [
            {"dev_id": "00M00A2B0803759", "name": "X1C", "online": True, "dev_model_name": "BL-P001"}]}

    c = _route(bc.BambuCloud("max@example.com", token=TOKEN),
               {("GET", "/v1/iot-service/api/user/bind"): bind})
    devs = await c.devices()
    assert len(devs) == 1 and devs[0]["dev_id"] == "00M00A2B0803759"
    print("4) Geräteliste des Kontos: OK")


async def test_region_and_token_401_403():
    c = bc.BambuCloud("x@y.cn", region="China", token=TOKEN)
    assert c.mqtt_host == "cn.mqtt.bambulab.com"
    assert c._url("/a").startswith("https://api.bambulab.cn")

    bind = ("GET", "/v1/iot-service/api/user/bind")
    g = bc.BambuCloud("x@y.com", token=TOKEN)
    assert g.mqtt_host == "us.mqtt.bambulab.com"
    _route(g, {bind: lambda b, cl: (401, "")})
    try:
        await g.devices()
        raise AssertionError("CloudError (abgelaufen) erwartet")
    except bc.CloudError as ex:
        assert "abgelaufen" in str(ex)

    # 403 allgemein – klare Meldung (nicht als generischer Fehler)
    g2 = _route(bc.BambuCloud("x@y.com", token=TOKEN), {bind: lambda b, cl: (403, "<html>blocked</html>")})
    try:
        await g2.devices()
        raise AssertionError("CloudError (403) erwartet")
    except bc.CloudError as ex:
        assert "403" in str(ex) and "Cloudflare" not in str(ex)
    # 403 mit Cloudflare im Body → als Bot-Block benannt
    g3 = _route(bc.BambuCloud("x@y.com", token=TOKEN),
                {bind: lambda b, cl: (403, "<html>Attention Required! | Cloudflare</html>")})
    try:
        await g3.devices()
        raise AssertionError("CloudError (Cloudflare-403) erwartet")
    except bc.CloudError as ex:
        assert "Cloudflare" in str(ex)
    print("5) Region + abgelaufener Token (401) + 403 + Cloudflare-Block: OK")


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


async def test_ensure_uid_fallback():
    pref = "/v1/design-user-service/my/preference"
    prof = "/v1/user-service/my/profile"
    # Token ohne lesbare uid → über die Konto-Einstellungen nachholen
    c = _route(bc.BambuCloud("m@e.com", token="kein.jwt.hier"),
               {("GET", pref): lambda b, cl: (200, {"uid": 777})})
    assert await c.ensure_uid() == "u_777"
    # verschachtelte Antwort (uid unter data/result)
    c2 = _route(bc.BambuCloud("m@e.com", token="kein.jwt.hier"),
                {("GET", pref): lambda b, cl: (200, {"result": {"uid": 55}})})
    assert await c2.ensure_uid() == "u_55"
    # /my/preference ohne uid → Ausweichen auf /my/profile (user_id)
    c3 = _route(bc.BambuCloud("m@e.com", token="kein.jwt.hier"),
                {("GET", pref): lambda b, cl: (200, {"name": "Max"}),
                 ("GET", prof): lambda b, cl: (200, {"user_id": 909})})
    assert await c3.ensure_uid() == "u_909"
    # beide ohne uid → leer, kein Absturz, Grund gemerkt
    c4 = _route(bc.BambuCloud("m@e.com", token="kein.jwt.hier"),
                {("GET", pref): lambda b, cl: (403, "blocked"),
                 ("GET", prof): lambda b, cl: (200, {"name": "Max"})})
    assert await c4.ensure_uid() == ""
    assert c4.uid_error  # Klartext-Grund gesetzt (für Anzeige in der App)
    print("9) uid-Fallback (/my/preference + /my/profile, Grund gemerkt): OK")


async def test_upload():
    puts = []

    def up(body, cloud):
        return 200, {"upload_url": "https://s3.example/or-cloud-upload-prod/abc.3mf?AWSAccessKeyId=x&Signature=y&Expires=1"}

    c = _route(bc.BambuCloud("m@e.com", token=TOKEN),
               {("GET", "/v1/iot-service/api/user/upload"): up})

    async def fake_put(url, data, content_type=None):
        puts.append((url, len(data), content_type))
    c._put = fake_put

    res = await c.upload("teil.gcode.3mf", b"XYZ")
    assert res["name"] == "teil.gcode.3mf"
    assert res["url"] == "https://s3.example/or-cloud-upload-prod/abc.3mf"  # ohne Query
    assert puts and puts[0][1] == 3  # Datei wurde per PUT hochgeladen

    # alternative Antwortform: urls-Liste mit type
    def up2(body, cloud):
        return 200, {"urls": [{"type": "filename", "url": "https://s3/x?sig"}, {"type": "size", "url": "https://s3/size?sig"}]}
    c2 = _route(bc.BambuCloud("m@e.com", token=TOKEN), {("GET", "/v1/iot-service/api/user/upload"): up2})
    puts2 = []
    async def fake_put2(url, data, content_type=None):
        puts2.append(url)
    c2._put = fake_put2
    res2 = await c2.upload("t.3mf", b"AB")
    assert res2["url"] == "https://s3/x"
    assert any("size" in u for u in puts2)  # auch der Größen-PUT wird gesendet
    print("8) 3MF-Upload (presigned PUT, beide Antwortformen): OK")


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
    await test_region_and_token_401_403()
    await test_uid_decode_variants()
    await test_ensure_uid_fallback()
    await test_upload()
    test_find_devices_shapes()
    print("Alle Bambu-Cloud-Tests bestanden.")


if __name__ == "__main__":
    asyncio.run(main())
