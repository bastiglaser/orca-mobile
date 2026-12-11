"""Bambu-Cloud-Anbindung: Druck ohne Entwicklermodus über das Bambu-Konto.

Der Drucker bleibt im normalen Cloud-Modus (Bambu Handy/Companion-App laufen weiter). Orca meldet sich
einmal am Bambu-Konto an und bekommt einen Zugangs-Token (wird wie ein Passwort als Secret gespeichert).
Der eigentliche Druckbefehl wird über Bambus eigene Cloud ausgelöst – die Cloud signiert ihn selbst, der
Drucker akzeptiert ihn. Dadurch entfällt das Signatur-/Entwicklermodus-Problem des LAN-Wegs komplett.

Dieses Modul kümmert sich NUR um die Cloud-REST-Schnittstelle (Login, Verifizierungscode, Geräteliste,
Token). Status und Befehle laufen über die Cloud-MQTT (siehe bambu.py / printers.py).

Quellen (öffentlich dokumentiert, Reverse-Engineering durch die Community):
  - greghesp/ha-bambulab  (pybambu/bambu_cloud.py) – Login-/Code-/2FA-Ablauf, Header
  - Doridian/OpenBambuAPI  – REST-Endpunkte (login, user/bind, my/task)
  - coelacant1/Bambu-Lab-Cloud-API – Datei-Upload + Druckstart

WICHTIG: Es werden ausschließlich eigene, offene Aufrufe benutzt – KEIN geschlossenes Bambu-Plugin. Es ist
das eigene Konto und der eigene Drucker des Nutzers. Die AGB-Grauzone ist in der Doku vermerkt.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging

import httpx

log = logging.getLogger("orca")

# ---------------------------------------------------------------- Regionen / Endpunkte
# Global (Europa/USA) und China. Deutschland = global.
_API = {"global": "https://api.bambulab.com", "china": "https://api.bambulab.cn"}
_MQTT = {"global": "us.mqtt.bambulab.com", "china": "cn.mqtt.bambulab.com"}

# Header wie der Bambu-Netzwerk-Agent / OrcaSlicer sie sendet (sonst weist die Cloud den Login ab).
_HEADERS = {
    "User-Agent": "bambu_network_agent/01.09.05.01",
    "X-BBL-Client-Name": "OrcaSlicer",
    "X-BBL-Client-Type": "slicer",
    "X-BBL-Client-Version": "01.09.05.51",
    "X-BBL-Language": "en-US",
    "X-BBL-OS-Type": "linux",
    "X-BBL-OS-Version": "6.2.0",
    "X-BBL-Agent-Version": "01.09.05.01",
    "X-BBL-Executable-info": "{}",
    "X-BBL-Agent-OS-Type": "linux",
    "accept": "application/json",
    "Content-Type": "application/json",
}


class CloudError(RuntimeError):
    """Allgemeiner Cloud-Fehler mit verständlicher deutscher Meldung."""


class CodeRequired(CloudError):
    """Das Konto verlangt einen Verifizierungscode per E-Mail – Code anfordern und erneut anmelden."""


class CodeIncorrect(CloudError):
    """Der eingegebene Verifizierungscode ist falsch."""


class CodeExpired(CloudError):
    """Der Verifizierungscode ist abgelaufen – ein neuer wurde angefordert."""


class TfaRequired(CloudError):
    """Das Konto verlangt eine Zwei-Faktor-Bestätigung (Authenticator-App)."""


def _region(region: str | None) -> str:
    return "china" if (region or "").lower() in ("china", "cn", "chinese") else "global"


def _uid_from_token(token: str) -> str | None:
    """Benutzer-ID (für Cloud-MQTT: Benutzername „u_<id>") aus dem JWT-Token lesen, ohne Signaturprüfung.
    Robust: probiert base64url UND Standard-Base64 (Bambu-Token sind nicht immer rein url-sicher kodiert)."""
    parts = (token or "").split(".")
    if len(parts) != 3:
        return None
    seg = parts[1]
    pad = seg + "=" * (-len(seg) % 4)
    payload = None
    for dec in (base64.urlsafe_b64decode, base64.b64decode):
        try:
            payload = json.loads(dec(pad))
            break
        except (binascii.Error, ValueError, json.JSONDecodeError):
            continue
    if not isinstance(payload, dict):
        return None
    name = payload.get("username") or ""
    if isinstance(name, str) and name.startswith("u_"):
        return name
    uid = payload.get("uid") or payload.get("userId") or payload.get("sub")
    return f"u_{uid}" if uid else (name or None)


class BambuCloud:
    """Ein angemeldetes Bambu-Konto. token/username nach erfolgreichem Login gesetzt."""

    def __init__(self, email: str, region: str | None = None, token: str = ""):
        self.email = (email or "").strip()
        self.region = _region(region)
        self.token = token or ""
        self.username = _uid_from_token(self.token) or ""

    # ---------- Endpunkt-Helfer
    def _url(self, path: str) -> str:
        return _API[self.region] + path

    @property
    def mqtt_host(self) -> str:
        return _MQTT[self.region]

    def _headers(self) -> dict:
        h = dict(_HEADERS)
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    async def _post(self, client: httpx.AsyncClient, path: str, body: dict) -> httpx.Response:
        return await client.post(self._url(path), json=body, headers=self._headers())

    # ---------- Anmeldung
    async def login(self, password: str, client: httpx.AsyncClient | None = None) -> str:
        """Mit E-Mail + Passwort anmelden. Liefert bei Erfolg „ok". Verlangt das Konto einen Code,
        wird CodeRequired ausgelöst (dann request_code + submit_code aufrufen)."""
        async with _session(client) as c:
            try:
                r = await self._post(c, "/v1/user-service/user/login",
                                     {"account": self.email, "password": password, "apiError": ""})
            except httpx.HTTPError as ex:
                raise CloudError(f"Bambu-Cloud nicht erreichbar: {ex}") from ex
            return self._handle_login(r)

    async def request_code(self, client: httpx.AsyncClient | None = None) -> None:
        """Verifizierungscode per E-Mail anfordern."""
        async with _session(client) as c:
            try:
                r = await self._post(c, "/v1/user-service/user/sendemail/code",
                                     {"email": self.email, "type": "codeLogin"})
            except httpx.HTTPError as ex:
                raise CloudError(f"Bambu-Cloud nicht erreichbar: {ex}") from ex
            if r.status_code >= 400:
                raise CloudError(f"Code konnte nicht angefordert werden (HTTP {r.status_code}).")

    async def submit_code(self, code: str, client: httpx.AsyncClient | None = None) -> str:
        """Angeforderten E-Mail-Code einlösen. Liefert bei Erfolg „ok"."""
        code = (code or "").strip()
        async with _session(client) as c:
            try:
                r = await self._post(c, "/v1/user-service/user/login", {"account": self.email, "code": code})
            except httpx.HTTPError as ex:
                raise CloudError(f"Bambu-Cloud nicht erreichbar: {ex}") from ex
            if r.status_code == 400:
                err = _json(r).get("code")
                if err == 1:
                    raise CodeExpired("Der Code ist abgelaufen. Bitte einen neuen anfordern.")
                if err == 2:
                    raise CodeIncorrect("Der Verifizierungscode ist falsch.")
                raise CloudError("Anmeldung mit Code fehlgeschlagen.")
            return self._handle_login(r)

    def _handle_login(self, r: httpx.Response) -> str:
        data = _json(r)
        token = data.get("accessToken") or ""
        if token:
            self.token = token
            self.username = _uid_from_token(token) or self.username
            return "ok"
        lt = data.get("loginType")
        if lt == "verifyCode":
            raise CodeRequired("Dieses Konto verlangt einen Code per E-Mail.")
        if lt == "tfa":
            raise TfaRequired("Dieses Konto verlangt eine Zwei-Faktor-Bestätigung (noch nicht unterstützt).")
        msg = data.get("error") or data.get("message") or "unbekannter Fehler"
        raise CloudError(f"Anmeldung fehlgeschlagen: {msg}")

    # ---------- Geräte
    async def devices(self, client: httpx.AsyncClient | None = None) -> list[dict]:
        """Gebundene Drucker des Kontos: [{dev_id, name, online, dev_model_name, dev_access_code}]."""
        if not self.token:
            raise CloudError("Nicht angemeldet.")
        async with _session(client) as c:
            try:
                r = await c.get(self._url("/v1/iot-service/api/user/bind"), headers=self._headers())
            except httpx.HTTPError as ex:
                raise CloudError(f"Bambu-Cloud nicht erreichbar: {ex}") from ex
            if r.status_code == 401:
                raise CloudError("Token abgelaufen – bitte erneut am Bambu-Konto anmelden.")
            if r.status_code >= 400:
                raise CloudError(f"Geräteliste nicht abrufbar (HTTP {r.status_code}).")
            data = _json(r)
            devs = _find_devices(data)
            # Diagnose ins Add-on-Log: was liefert die Bambu-Cloud wirklich? (hilft, wenn 0 Geräte kommen)
            log.info("Bambu-Cloud bind: HTTP %s, Antwort-Schlüssel %s, %d Gerät(e)",
                     r.status_code, sorted(data.keys()), len(devs))
            if not devs:
                # Rohauszug (gekürzt) nur ins Add-on-Log des Nutzers – zeigt z. B. eine Cloudflare-/Fehlerseite.
                log.info("Bambu-Cloud bind: leere Geräteliste, Antwort-Auszug: %s", (r.text or "")[:300])
            return devs

    async def ensure_uid(self, client: httpx.AsyncClient | None = None) -> str:
        """Benutzername „u_<id>" für Cloud-MQTT sicherstellen (aus Token, sonst über die Konto-Einstellungen)."""
        if self.username:
            return self.username
        async with _session(client) as c:
            try:
                r = await c.get(self._url("/v1/design-user-service/my/preference"), headers=self._headers())
                uid = _json(r).get("uid")
                if uid:
                    self.username = f"u_{uid}"
            except httpx.HTTPError:
                pass
        return self.username


def _session(client: httpx.AsyncClient | None):
    """Mitgelieferten Client nutzen (Tests) oder einen eigenen mit Zeitlimit aufmachen."""
    if client is not None:
        return _Borrow(client)
    return httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8))


class _Borrow:
    """Hält einen fremden Client offen (kein Schließen im async-with)."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def __aenter__(self):
        return self.client

    async def __aexit__(self, *a):
        return False


def _find_devices(data: dict) -> list[dict]:
    """Geräteliste aus der bind-Antwort holen – robust gegen abweichende Formen.
    Normalfall: {"devices": [...]}. Fallbacks: verschachtelt unter data/result, oder Schlüssel „bindList"."""
    if not isinstance(data, dict):
        return []
    for key in ("devices", "bindList", "device_list"):
        v = data.get(key)
        if isinstance(v, list):
            return v
    for outer in ("data", "result"):
        inner = data.get(outer)
        if isinstance(inner, dict):
            for key in ("devices", "bindList", "device_list"):
                v = inner.get(key)
                if isinstance(v, list):
                    return v
        if isinstance(inner, list):
            return inner
    return []


def _json(r: httpx.Response) -> dict:
    try:
        d = r.json()
        return d if isinstance(d, dict) else {}
    except (json.JSONDecodeError, ValueError):
        return {}
