"""Orca Cloud (cloud.orcaslicer.com): eigene Profile abgleichen – BETA, inoffiziell.

Nachgebaut nach OrcaSlicer 2.5.3 (src/slic3r/Utils/OrcaCloudServiceAgent.cpp):
- Anmeldung: Supabase/GoTrue unter auth.orcaslicer.com (E-Mail+Passwort oder Google/Apple/GitHub per PKCE)
- Abgleich:  GET  api.orcaslicer.com/api/v1/sync/pull   → {upserts: [{id, name, content, updated_time}], deletes, next_cursor}
             POST api.orcaslicer.com/api/v1/sync/push   ← {id, name, content, original_updated_time?}
- Profil-ID: UUIDv5(Orca-Namensraum, "<user_id>/<Name>") – identisch zu OrcaSlicer, damit es keine Doppelten gibt
- Inhalt:    flache Tabelle Schlüssel → Text (Orca-Serialisierung), dazu name, inherits, type (print|filament|printer)

Sicherheitsregeln: nie in der Cloud löschen, nie „force-push“; neuere Cloud-Stände werden nicht überschrieben (409).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

API = os.environ.get("ORCA_CLOUD_API", "https://api.orcaslicer.com")
AUTH = os.environ.get("ORCA_CLOUD_AUTH", "https://auth.orcaslicer.com")
PUB_KEY = "sb_publishable_lvVe_whOi80SU9BPSxM1kA_tbt9AbR_"   # öffentlicher Client-Schlüssel aus OrcaSlicer (kein Geheimnis)
NAMESPACE = uuid.UUID("f47ac10b-58cc-4372-a567-0e02b2c3d479")
REDIRECT = "http://localhost:41172/callback"                  # wie OrcaSlicer (Loopback); der Browser landet dort ins Leere
TYPE_TO_CLOUD = {"process": "print", "filament": "filament", "machine": "printer"}
CLOUD_TO_TYPE = {v: k for k, v in TYPE_TO_CLOUD.items()}
SKIP_CONTENT = {"setting_id", "user_id", "updated_time", "base_id", "filament_id", "version", "type", "name", "inherits",
                "from", "instantiation", "is_custom_defined", "print_settings_id", "filament_settings_id", "printer_settings_id"}
VECTOR_TYPES = {"floats", "ints", "percents", "bools", "floatsorpercents", "enums", "points"}


class CloudError(Exception):
    pass


# ---------------------------------------------------------------- Orca-Textformat ↔ JSON
def _split_strings(s: str) -> list[str]:
    """Gegenstück zu Orcas escape_strings_cstyle: "a";b;"c\\"d" → [a, b, c"d]."""
    out, i, n = [], 0, len(s)
    if s == "":
        return []
    while i <= n:
        if i < n and s[i] == '"':
            i += 1
            buf = []
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n:
                    i += 1
                    buf.append({"n": "\n", "r": "\r"}.get(s[i], s[i]))
                else:
                    buf.append(s[i])
                i += 1
            out.append("".join(buf))
            i += 1  # schließendes "
            if i < n and s[i] == ";":
                i += 1
            elif i >= n:
                break
        else:
            j = s.find(";", i)
            if j < 0:
                out.append(s[i:])
                break
            out.append(s[i:j])
            i = j + 1
            if i == n:
                out.append("")
                break
    return out


def _join_strings(vals: list[str]) -> str:
    parts = []
    for v in vals:
        v = str(v)
        if (len(vals) == 1 and v == "") or any(c in v for c in ' \t;\\"\r\n'):
            parts.append('"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n") + '"')
        else:
            parts.append(v)
    return ";".join(parts)


def _unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            i += 1
            out.append({"n": "\n", "r": "\r"}.get(s[i], s[i]))
        else:
            out.append(s[i])
        i += 1
    return "".join(out)


def from_cloud_value(v, typ: str | None):
    """Text aus der Cloud → Wert wie in Orcas Profil-JSON (Listen als JSON-Liste)."""
    if not isinstance(v, str):
        return v
    if typ == "strings":
        return _split_strings(v)
    if typ in VECTOR_TYPES:
        return [x for x in v.split(",")] if v != "" else []
    if typ == "string":
        return _unescape(v)
    return v


def to_cloud_value(v, typ: str | None) -> str:
    if isinstance(v, list):
        if typ == "strings":
            return _join_strings(v)
        return ",".join(str(x) for x in v)
    if typ == "string":
        s = str(v)
        return s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")
    return str(v)


def setting_id(name: str, user_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{user_id}/{name}" if user_id else name))


# ---------------------------------------------------------------- Sitzung
class OrcaCloud:
    def __init__(self, data_dir: Path, option_types: dict[str, str]):
        self.file = Path(data_dir) / "orca_cloud.json"
        self.types = option_types
        self.s = self._load()

    def _load(self) -> dict:
        try:
            return json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self):
        self.file.write_text(json.dumps(self.s, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(self.file, 0o600)
        except OSError:
            pass

    # Zustand für die App (ohne Token)
    def status(self) -> dict:
        return {"logged_in": bool(self.s.get("refresh_token")), "email": self.s.get("email", ""),
                "name": self.s.get("name", ""), "last_pull": self.s.get("last_pull", 0), "last_push": self.s.get("last_push", 0),
                "pending_oauth": bool(self.s.get("pkce"))}

    def _headers(self, token: str | None = None) -> dict:
        h = {"apikey": PUB_KEY, "Content-Type": "application/json", "User-Agent": "OrcaMobile/1.0 (Home Assistant)"}
        if token:
            h["Authorization"] = f"Bearer {token}"
        return h

    def _take_session(self, r: httpx.Response):
        if r.status_code >= 400:
            try:
                d = r.json()
                msg = d.get("error_description") or d.get("msg") or d.get("message") or d.get("error") or r.text
            except ValueError:
                msg = r.text
            if "invalid" in str(msg).lower() and "credential" in str(msg).lower():
                msg = "E-Mail oder Passwort falsch"
            raise CloudError(f"Anmeldung fehlgeschlagen: {msg}")
        d = r.json()
        u = d.get("user") or {}
        meta = u.get("user_metadata") or {}
        self.s.update({"access_token": d["access_token"], "refresh_token": d["refresh_token"],
                       "expires_at": time.time() + float(d.get("expires_in") or 3600), "user_id": u.get("id", ""),
                       "email": u.get("email", ""), "name": meta.get("username") or meta.get("full_name") or meta.get("name") or ""})
        self.s.pop("pkce", None)
        self._save()

    async def login_password(self, email: str, password: str):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{AUTH}/auth/v1/token?grant_type=password", headers=self._headers(),
                             json={"email": email.strip(), "password": password})
        self._take_session(r)

    def oauth_start(self, provider: str) -> str:
        if provider not in ("google", "github", "apple"):
            raise CloudError("Unbekannter Anbieter")
        verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.s["pkce"] = {"verifier": verifier, "t": time.time()}
        self._save()
        q = urlencode({"provider": provider, "redirect_to": REDIRECT, "code_challenge": challenge, "code_challenge_method": "s256"})
        return f"{AUTH}/auth/v1/authorize?{q}"

    async def oauth_finish(self, pasted: str):
        pk = self.s.get("pkce")
        if not pk:
            raise CloudError("Bitte die Anmeldung zuerst starten")
        p = urlparse(pasted.strip())
        q = parse_qs(p.query) or parse_qs(p.fragment)
        if q.get("error_description") or q.get("error"):
            raise CloudError("Anmeldung abgebrochen: " + (q.get("error_description") or q.get("error"))[0])
        code = (q.get("code") or [""])[0] or (pasted.strip() if "=" not in pasted and len(pasted.strip()) > 10 else "")
        if not code:
            raise CloudError("In der kopierten Adresse steht kein Anmelde-Code (…/callback?code=…)")
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{AUTH}/auth/v1/token?grant_type=pkce", headers=self._headers(),
                             json={"auth_code": code, "code_verifier": pk["verifier"]})
        self._take_session(r)

    def logout(self):
        self.s = {}
        self.file.unlink(missing_ok=True)

    async def _token(self, c: httpx.AsyncClient) -> str:
        if not self.s.get("refresh_token"):
            raise CloudError("Nicht bei Orca Cloud angemeldet")
        if time.time() < float(self.s.get("expires_at", 0)) - 900 and self.s.get("access_token"):
            return self.s["access_token"]
        r = await c.post(f"{AUTH}/auth/v1/token?grant_type=refresh_token", headers=self._headers(),
                         json={"refresh_token": self.s["refresh_token"]})
        if r.status_code >= 400:
            self.s.pop("refresh_token", None)
            self._save()
            raise CloudError("Anmeldung abgelaufen – bitte neu bei Orca Cloud anmelden")
        email, name = self.s.get("email"), self.s.get("name")
        self._take_session(r)
        self.s["email"] = self.s.get("email") or email
        self.s["name"] = self.s.get("name") or name
        self._save()
        return self.s["access_token"]

    # ---------------------------------------------------------------- Abgleich
    async def pull(self) -> list[tuple[str, dict, str]]:
        """Alle eigenen Profile aus der Cloud – als (Typ, Orca-Profil-JSON, Herkunft) für profile_io.import_profiles."""
        async with httpx.AsyncClient(timeout=60) as c:
            tok = await self._token(c)
            r = await c.get(f"{API}/api/v1/sync/pull", headers=self._headers(tok))
        if r.status_code == 401:
            raise CloudError("Anmeldung abgelaufen – bitte neu bei Orca Cloud anmelden")
        if r.status_code >= 400:
            raise CloudError(f"Orca Cloud antwortet mit Fehler {r.status_code}")
        data = r.json() if r.status_code != 304 else {}
        out, ids = [], self.s.setdefault("ids", {})
        for up in data.get("upserts") or []:
            content = up.get("content") or {}
            if isinstance(content, str):
                try:
                    content = json.loads(content)
                except ValueError:
                    continue
            t = CLOUD_TO_TYPE.get(str(content.get("type", "")))
            name = content.get("name") or up.get("name")
            if not t or not name:
                continue
            prof = {"name": name, "inherits": content.get("inherits", "") or ""}
            for k, v in content.items():
                if k in SKIP_CONTENT:
                    continue
                prof[k] = from_cloud_value(v, self.types.get(k))
            ids[f"{t}/{name}"] = {"id": up.get("id"), "updated_time": up.get("updated_time") or content.get("updated_time") or 0}
            out.append((t, prof, "Orca Cloud"))
        self.s["last_pull"] = time.time()
        self._save()
        return out

    def needs_push(self, t: str, name: str, mtime: float) -> bool:
        """Neu auf dem Handy angelegt oder seit dem letzten Abgleich hier geändert?"""
        k = (self.s.get("ids") or {}).get(f"{t}/{name}")
        return not k or abs(mtime - float(k.get("mtime", -1))) > 1e-6

    def mark_synced(self, t: str, name: str, mtime: float):
        k = self.s.setdefault("ids", {}).setdefault(f"{t}/{name}", {})
        k["mtime"] = mtime
        self._save()

    async def push(self, profiles: list[tuple[str, dict]]) -> dict:
        """Eigene Profile hochladen. profiles: (Typ, gespeichertes Profil-JSON mit inherits + eigenen Werten)."""
        ok, conflicts, failed = [], [], []
        ids = self.s.setdefault("ids", {})
        async with httpx.AsyncClient(timeout=60) as c:
            tok = await self._token(c)
            for t, d in profiles:
                name = d.get("name")
                content = {"name": name, "inherits": d.get("inherits", "") or "", "type": TYPE_TO_CLOUD[t],
                           "version": "2.5.0.0"}
                for k, v in d.items():
                    if k.startswith("_") or k in SKIP_CONTENT or k in ("compatible_printers_condition",):
                        continue
                    content[k] = to_cloud_value(v, self.types.get(k))
                known = ids.get(f"{t}/{name}") or {}
                body = {"id": known.get("id") or setting_id(name, self.s.get("user_id", "")), "name": name, "content": content}
                if known.get("updated_time"):
                    body["original_updated_time"] = str(known["updated_time"])
                if len(json.dumps(body)) > 1048576:
                    failed.append({"name": name, "reason": "größer als 1 MB"})
                    continue
                r = await c.post(f"{API}/api/v1/sync/push", headers=self._headers(tok), json=body)
                if r.status_code == 200:
                    try:
                        ut = r.json().get("updated_time") or 0
                    except ValueError:
                        ut = 0
                    ids[f"{t}/{name}"] = {"id": body["id"], "updated_time": ut}
                    ok.append(name)
                elif r.status_code == 409:
                    code = 0
                    try:
                        code = (r.json() or {}).get("code", 0)
                    except ValueError:
                        pass
                    if code == -2 and not known.get("updated_time"):
                        ok.append(name)  # gibt es schon mit derselben ID (wie in OrcaSlicer: kein Fehler)
                    else:
                        conflicts.append({"name": name, "reason": "in der Cloud gibt es einen neueren Stand – erst „Cloud → Handy“"})
                else:
                    failed.append({"name": name, "reason": f"Fehler {r.status_code}"})
        self.s["last_push"] = time.time()
        self._save()
        return {"pushed": ok, "conflicts": conflicts, "failed": failed}
