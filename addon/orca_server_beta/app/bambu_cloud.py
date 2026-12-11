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

import asyncio
import base64
import binascii
import json
import logging
import re
import urllib.parse

log = logging.getLogger("orca")

# curl_cffi gibt sich beim TLS-Handshake und bei den Headern als echter Browser aus. Bambus Cloud (vor
# allem /iot-service) weist normale HTTP-Clients sonst mit HTTP 403 ab – dieselbe Hürde, die auch die
# etablierte HA-Bibliothek pybambu so nimmt. Es geht ausschließlich um den Zugriff auf das EIGENE Konto
# und die EIGENEN Drucker des Nutzers. Import weich halten (Test ersetzt _send, braucht die Lib nicht).
try:
    from curl_cffi import requests as _curl  # type: ignore
except ImportError:  # pragma: no cover
    _curl = None

_IMPERSONATE = "chrome"

# ---------------------------------------------------------------- Regionen / Endpunkte
# Global (Europa/USA) und China. Deutschland = global.
_API = {"global": "https://api.bambulab.com", "china": "https://api.bambulab.cn"}
_MQTT = {"global": "us.mqtt.bambulab.com", "china": "cn.mqtt.bambulab.com"}

# WICHTIG: Mit curl_cffi-Browser-Tarnung senden wir KEINE eigenen Agent-/X-BBL-Header mit. Die würden die
# vom „impersonate" gesetzten Browser-Header (vor allem User-Agent) überschreiben – dann erkennt Cloudflare
# uns wieder als Nicht-Browser und blockt /iot-service mit HTTP 403. Genauso macht es die HA-Bibliothek
# pybambu: beim curl_cffi-Weg nur den Authorization-Header, den Rest liefert die Tarnung. curl_cffi setzt
# den passenden Content-Type für JSON-Bodys selbst.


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


class _Resp:
    """Schlanke HTTP-Antwort (status_code, text, json) – unabhängig vom HTTP-Client, im Test leicht zu bauen."""

    def __init__(self, status_code: int, text: str = ""):
        self.status_code = status_code
        self.text = text or ""

    def json(self) -> dict:
        d = json.loads(self.text) if self.text else {}
        return d if isinstance(d, dict) else {}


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
        self.uid_error = ""  # Klartext-Grund, falls die Benutzer-ID nicht ermittelbar war

    # ---------- Endpunkt-Helfer
    def _url(self, path: str) -> str:
        return _API[self.region] + path

    @property
    def mqtt_host(self) -> str:
        return _MQTT[self.region]

    def _headers(self) -> dict:
        # Nur der Auth-Header – die Browser-Header kommen aus der curl_cffi-Tarnung (siehe Hinweis oben).
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    async def _send(self, method: str, path: str, body: dict | None = None) -> _Resp:
        """Eine HTTP-Anfrage mit Browser-Tarnung (curl_cffi) – im Thread, damit der Server nicht blockiert.
        Im Test wird diese Methode ersetzt, daher läuft hier im Test kein echter Netzwerkverkehr."""
        if _curl is None:  # pragma: no cover
            raise CloudError("Cloud-Client nicht verfügbar (curl_cffi fehlt).")
        url, headers = self._url(path), self._headers()

        def _do() -> _Resp:
            r = _curl.request(method, url, headers=headers, json=body, timeout=20, impersonate=_IMPERSONATE)
            return _Resp(r.status_code, r.text)

        try:
            return await asyncio.to_thread(_do)
        except CloudError:
            raise
        except Exception as ex:  # curl_cffi / Netzwerk  # pragma: no cover
            raise CloudError(f"Bambu-Cloud nicht erreichbar: {ex}") from ex

    # ---------- Anmeldung
    async def login(self, password: str) -> str:
        """Mit E-Mail + Passwort anmelden. Liefert bei Erfolg „ok". Verlangt das Konto einen Code,
        wird CodeRequired ausgelöst (dann request_code + submit_code aufrufen)."""
        r = await self._send("POST", "/v1/user-service/user/login",
                             {"account": self.email, "password": password, "apiError": ""})
        return self._handle_login(r)

    async def request_code(self) -> None:
        """Verifizierungscode per E-Mail anfordern."""
        r = await self._send("POST", "/v1/user-service/user/sendemail/code",
                             {"email": self.email, "type": "codeLogin"})
        if r.status_code >= 400:
            raise CloudError(f"Code konnte nicht angefordert werden (HTTP {r.status_code}).")

    async def submit_code(self, code: str) -> str:
        """Angeforderten E-Mail-Code einlösen. Liefert bei Erfolg „ok"."""
        code = (code or "").strip()
        r = await self._send("POST", "/v1/user-service/user/login", {"account": self.email, "code": code})
        if r.status_code == 400:
            err = _json(r).get("code")
            if err == 1:
                raise CodeExpired("Der Code ist abgelaufen. Bitte einen neuen anfordern.")
            if err == 2:
                raise CodeIncorrect("Der Verifizierungscode ist falsch.")
            raise CloudError("Anmeldung mit Code fehlgeschlagen.")
        return self._handle_login(r)

    def _handle_login(self, r: _Resp) -> str:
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
    async def devices(self) -> list[dict]:
        """Gebundene Drucker des Kontos: [{dev_id, name, online, dev_model_name, dev_access_code}]."""
        if not self.token:
            raise CloudError("Nicht angemeldet.")
        r = await self._send("GET", "/v1/iot-service/api/user/bind")
        if r.status_code >= 400:
            # Fehler-Rohtext (gekürzt) ins Add-on-Log – zeigt, ob es Cloudflare oder die Bambu-API ist.
            log.warning("Bambu-Cloud bind: HTTP %s, Antwort-Auszug: %s", r.status_code, (r.text or "")[:300])
            if r.status_code == 401:
                raise CloudError("Token abgelaufen – bitte erneut am Bambu-Konto anmelden.")
            if r.status_code == 403:
                if "cloudflare" in (r.text or "").lower():
                    raise CloudError("Bambu-Cloud (Cloudflare) hat die Geräteabfrage als Bot blockiert (HTTP 403).")
                raise CloudError("Bambu-Cloud hat die Geräteabfrage abgewiesen (HTTP 403).")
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

    async def ensure_uid(self) -> str:
        """Benutzername „u_<id>" für Cloud-MQTT sicherstellen. Quelle 1: JWT-Token. Ist der Token kein JWT
        (manche Konten liefern einen undurchsichtigen Token), über die Konto-Endpunkte nachholen:
        /my/preference (design-user-service) und als Alternative /my/profile (user-service). Scheitert alles,
        bleibt in self.uid_error ein Klartext-Grund stehen (fürs Add-on-Protokoll UND die Anzeige in der App)."""
        if self.username:
            return self.username
        uid = await self._fetch_uid("/v1/design-user-service/my/preference")
        if not uid:
            uid = await self._fetch_uid("/v1/user-service/my/profile")
        if uid:
            self.username, self.uid_error = f"u_{uid}", ""
        elif not self.uid_error:
            self.uid_error = "Token ist kein JWT und die Konto-Endpunkte lieferten keine Benutzer-ID."
        return self.username

    async def _fetch_uid(self, path: str):
        """Benutzer-ID von einem Konto-Endpunkt holen (mehrere mögliche Feldnamen). Setzt bei Misserfolg
        self.uid_error mit Klartext-Grund (HTTP-Status bzw. welche Schlüssel kamen)."""
        label = path.rsplit("/", 1)[-1]
        try:
            r = await self._send("GET", path)
        except CloudError as ex:
            self.uid_error = f"{label}: {ex}"
            log.warning("Bambu-Cloud uid: %s", self.uid_error)
            return None
        if r.status_code >= 400:
            self.uid_error = f"{label} HTTP {r.status_code}"
            log.warning("Bambu-Cloud uid: %s", self.uid_error)
            return None
        data = _json(r)
        if not isinstance(data, dict):
            self.uid_error = f"{label}: unerwartete Antwort"
            return None
        uid = (data.get("uid") or data.get("userId") or data.get("user_id")
               or (data.get("result") or {}).get("uid") or (data.get("data") or {}).get("uid"))
        if not uid:
            self.uid_error = f"{label}: keine uid (Schlüssel {sorted(data.keys())})"
            log.warning("Bambu-Cloud uid: %s", self.uid_error)
            return None
        return uid

    # ---------- Datei-Upload in die Cloud (für den Druckstart)
    async def upload(self, filename: str, data: bytes) -> dict:
        """3MF in die Bambu-Cloud laden. Ablauf: presigned Upload-Adresse holen, Datei per PUT hochladen.
        Liefert {"name", "url"} – url zeigt auf die abgelegte Datei (für den project_file-Druckbefehl)."""
        if not self.token:
            raise CloudError("Nicht angemeldet.")
        q = urllib.parse.urlencode({"filename": filename, "size": len(data)})
        r = await self._send("GET", f"/v1/iot-service/api/user/upload?{q}")
        if r.status_code >= 400:
            log.warning("Bambu-Cloud Upload-Adresse: HTTP %s, Auszug: %s", r.status_code, (r.text or "")[:300])
            if r.status_code == 403 and "cloudflare" in (r.text or "").lower():
                raise CloudError("Bambu-Cloud (Cloudflare) hat den Upload blockiert (HTTP 403).")
            raise CloudError(f"Upload-Adresse nicht erhalten (HTTP {r.status_code}).")
        info = _json(r)
        put_url, size_url = info.get("upload_url") or "", ""
        if not put_url:  # alternative Form: Liste von URLs mit „type"
            for u in info.get("urls") or []:
                if u.get("type") == "filename":
                    put_url = u.get("url") or put_url
                elif u.get("type") == "size":
                    size_url = u.get("url") or size_url
            if not put_url and info.get("urls"):
                put_url = (info["urls"][0] or {}).get("url") or ""
        if not put_url:
            log.warning("Bambu-Cloud Upload: keine Adresse in der Antwort: %s", json.dumps(info)[:300])
            raise CloudError("Bambu-Cloud lieferte keine Upload-Adresse.")
        await self._put(put_url, data)
        if size_url:  # manche Konten erwarten die Größe als zweiten PUT (Fehler hier nicht kritisch)
            try:
                await self._put(size_url, str(len(data)).encode(), content_type="text/plain")
            except CloudError:
                pass
        return {"name": filename, "url": put_url.split("?", 1)[0]}

    async def start_print(self, dev_id: str, name: str, url: str, *, ams_mapping: list[int] | None = None,
                          use_ams: bool = False, leveling: bool = True, timelapse: bool = False) -> dict:
        """Druck über die Bambu-CLOUD-REST-Schnittstelle starten (POST /v1/iot-service/api/user/print).
        Anders als ein direkt per MQTT gesendeter Befehl signiert Bambus Server den Druckbefehl selbst und
        schickt ihn an den Drucker – kein Entwicklermodus, keine eigene Signatur nötig (so macht es Bambu Handy).
        Die volle Server-Antwort wird protokolliert, damit sich der Payload bei Bedarf nachjustieren lässt."""
        if not self.token:
            raise CloudError("Nicht angemeldet.")
        subtask = re.sub(r"\.gcode\.3mf$|\.3mf$", "", name)
        body: dict = {
            "dev_id": dev_id,
            "task_id": "0", "project_id": "0", "subtask_id": "0", "profile_id": "0",
            "subtask_name": subtask,
            "url": url, "file": name, "md5": "",
            "bed_type": "auto",
            "timelapse": bool(timelapse),
            "bed_leveling": bool(leveling),
            "flow_cali": False, "vibration_cali": True, "layer_inspect": False,
            "use_ams": bool(use_ams),
        }
        if use_ams:
            body["ams_mapping"] = ams_mapping or []
        r = await self._send("POST", "/v1/iot-service/api/user/print", body)
        log.info("Bambu-Cloud Druckstart: HTTP %s %s", r.status_code, (r.text or "")[:500])
        if r.status_code >= 400:
            if r.status_code == 403 and "cloudflare" in (r.text or "").lower():
                raise CloudError("Bambu-Cloud (Cloudflare) hat den Druckstart blockiert (HTTP 403).")
            raise CloudError(f"Druckstart von der Cloud abgelehnt (HTTP {r.status_code}): {(r.text or '').strip()[:200]}")
        data = _json(r)
        # Bambu meldet Erfolg meist als code 0 / „success". Ein von 0 abweichender code (bzw. ein error-Feld)
        # bedeutet Ablehnung – dann mit Klartext-Grund scheitern, statt einen nicht gestarteten Druck zu melden.
        code = data.get("code")
        if (code not in (0, None)) or data.get("error"):
            msg = data.get("message") or data.get("error") or f"code {code}"
            raise CloudError(f"Druckstart abgelehnt: {msg}")
        return data

    async def _put(self, url: str, data: bytes, content_type: str | None = None) -> None:
        """Rohdaten per PUT hochladen. WICHTIG: KEINE Browser-Tarnung/Zusatz-Header – presigned S3-URLs
        brechen sonst (die Signatur deckt nur bestimmte Felder ab)."""
        if _curl is None:  # pragma: no cover
            raise CloudError("Cloud-Client nicht verfügbar (curl_cffi fehlt).")
        headers = {"Content-Type": content_type} if content_type else {}

        def _do() -> _Resp:
            rr = _curl.request("PUT", url, data=data, headers=headers, timeout=300)
            return _Resp(rr.status_code, rr.text)

        try:
            rr = await asyncio.to_thread(_do)
        except CloudError:
            raise
        except Exception as ex:  # pragma: no cover
            raise CloudError(f"Datei-Upload fehlgeschlagen: {ex}") from ex
        if rr.status_code >= 400:
            raise CloudError(f"Datei-Upload fehlgeschlagen (HTTP {rr.status_code}).")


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


def _json(r: _Resp) -> dict:
    try:
        d = r.json()
        return d if isinstance(d, dict) else {}
    except (json.JSONDecodeError, ValueError):
        return {}
