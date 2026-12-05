#!/usr/bin/env python3
"""Simulator für Orca Cloud (Anmeldung + Profil-Abgleich) nach dem Verhalten in OrcaSlicers OrcaCloudServiceAgent.

Start: python3 mock_orca_cloud.py 8799   – Konto: test@example.com / geheim123, PKCE-Code: CODE123
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PUB_KEY = "sb_publishable_lvVe_whOi80SU9BPSxM1kA_tbt9AbR_"
USER = {"id": "u-1234", "email": "test@example.com", "user_metadata": {"username": "basti"}}
PROFILES = {
    "11111111-1111-5111-8111-111111111111": {
        "id": "11111111-1111-5111-8111-111111111111", "name": "Cloud PLA Silk", "updated_time": 1700000000,
        "content": {"name": "Cloud PLA Silk", "inherits": "Elegoo PLA @ECC", "type": "filament", "version": "2.5.0.0",
                    "nozzle_temperature": "221", "filament_flow_ratio": "0.96",
                    "compatible_printers": '"Elegoo Centauri Carbon 0.4 nozzle"',
                    "filament_start_gcode": '"; Silk\\nM900 K0.03"'}},
    "22222222-2222-5222-8222-222222222222": {
        "id": "22222222-2222-5222-8222-222222222222", "name": "Cloud 0.16 fein", "updated_time": 1700000001,
        "content": {"name": "Cloud 0.16 fein", "inherits": "0.20mm Standard @Elegoo CC 0.4 nozzle", "type": "print",
                    "layer_height": "0.16", "wall_loops": "3", "seam_position": "back"}},
}
STATE = {"pushes": []}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _authed(self):
        return self.headers.get("Authorization", "").startswith("Bearer at-") and self.headers.get("apikey") == PUB_KEY

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/v1/sync/pull":
            if not self._authed():
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {"upserts": list(PROFILES.values()), "deletes": [], "next_cursor": int(time.time())})
        if u.path == "/_pushes":
            return self._send(200, STATE["pushes"])
        self._send(404, {})

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/auth/v1/token":
            if self.headers.get("apikey") != PUB_KEY:
                return self._send(401, {"msg": "No API key found in request"})
            b, g = self._body(), (q.get("grant_type") or [""])[0]
            ok = (g == "password" and b.get("email") == USER["email"] and b.get("password") == "geheim123") \
                or (g == "refresh_token" and str(b.get("refresh_token", "")).startswith("rt-")) \
                or (g == "pkce" and b.get("auth_code") == "CODE123" and len(b.get("code_verifier", "")) >= 43)
            if not ok:
                return self._send(400, {"error": "invalid_grant", "error_description": "Invalid login credentials"})
            return self._send(200, {"access_token": f"at-{time.time()}", "refresh_token": f"rt-{time.time()}", "expires_in": 3600, "user": USER})
        if u.path == "/_touch":
            PROFILES[self._body()["id"]]["updated_time"] = int(time.time() * 1000) + 5
            return self._send(200, {})
        if u.path == "/api/v1/sync/push":
            if not self._authed():
                return self._send(401, {})
            b = self._body()
            STATE["pushes"].append(b)
            cur = PROFILES.get(b["id"])
            if cur and not b.get("original_updated_time"):
                return self._send(409, {"code": -2, "server_profile": cur})
            if cur and str(cur["updated_time"]) != str(b.get("original_updated_time")):
                return self._send(409, {"code": -1, "server_profile": cur})
            t = int(time.time() * 1000)
            PROFILES[b["id"]] = {"id": b["id"], "name": b["name"], "content": b["content"], "updated_time": t}
            return self._send(200, {"updated_time": t})
        self._send(404, {})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1] if len(sys.argv) > 1 else 8799)), H).serve_forever()
