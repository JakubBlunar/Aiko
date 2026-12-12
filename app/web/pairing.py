"""Authenticate private HTTP and websocket traffic on network-facing listeners."""
from __future__ import annotations

import secrets

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse

from app.core.infra.network_pairing import (
    SESSION_SECONDS, is_loopback_bind, issue_web_session, operator_key, valid_web_session,
)

CLIENT_ORIGINS = (
    "http://localhost:5173", "http://127.0.0.1:5173", "tauri://localhost",
    "https://tauri.localhost", "http://tauri.localhost",
)
COOKIE = "aiko_web_session"
PROTOCOL = "aiko.paired"
_STATUS = "/api/pairing/status"


class NetworkPairing:
    def __init__(self, app, *, host, web=False, key_path=None):
        self.app, self.host, self.web, self.key_path = app, host, web, key_path

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind not in {"http", "websocket"} or is_loopback_bind(self.host()):
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        path = scope["path"]
        if self.web and kind == "http" and scope["method"] in {"GET", "HEAD"}:
            # Only the bootstrap resources needed to render pairing are public.
            if path in {
                "/", "/index.html", "/offline.html", "/api/health", "/aiko.svg", "/favicon.ico",
                "/manifest.webmanifest", "/sw.js",
            } or (
                path.startswith(("/assets/", "/icons/", "/live2d/"))
                and ".." not in path.split("/") and "\\" not in path
            ):
                await self.app(scope, receive, send)
                return
        key = operator_key(self.key_path)
        scheme, _, header_token = conn.headers.get("authorization", "").partition(" ")
        token = header_token if scheme.lower() == "bearer" else ""
        operator = token.isascii() and secrets.compare_digest(token, key)
        granted = operator
        if self.web:
            origin = conn.headers.get("origin")
            same_origin = str(conn.base_url.replace(
                scheme={"ws": "http", "wss": "https"}.get(scope["scheme"], scope["scheme"]),
                path="/",
            )).rstrip("/")
            trusted = not origin or origin == same_origin or origin in CLIENT_ORIGINS
            if kind == "websocket" and PROTOCOL in scope.get("subprotocols", []):
                token = next((p for p in scope["subprotocols"] if p.startswith("web.")), "")
            granted = trusted and (
                operator or valid_web_session(token, key) or valid_web_session(
                    conn.cookies.get(COOKIE, ""), key,
                )
            )
            if kind == "http" and path == _STATUS and scope["method"] == "GET":
                response = JSONResponse({"required": True, "paired": granted},
                                        headers={"Cache-Control": "no-store"})
                await response(scope, receive, send)
                return
            if kind == "http" and path == "/api/pairing" and scope["method"] == "POST":
                if operator and trusted:
                    grant = issue_web_session(key)
                    response = JSONResponse({"credential": grant},
                                            headers={"Cache-Control": "no-store"})
                    response.set_cookie(COOKIE, grant, max_age=SESSION_SECONDS, httponly=True,
                                        secure=scope["scheme"] == "https", samesite="strict")
                    await response(scope, receive, send)
                    return
                granted = False
        if not granted:
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            else:
                response = JSONResponse({"detail": "Pair this device to connect to Aiko."}, 401,
                                        headers={"Cache-Control": "no-store",
                                                 "WWW-Authenticate": 'Bearer realm="Aiko"'})
                await response(scope, receive, send)
            return
        if kind == "websocket" and self.web and PROTOCOL in scope.get("subprotocols", []):
            scope["aiko.paired_protocol"] = PROTOCOL
        if kind == "http" and self.web:
            async def private_send(message):
                if message["type"] == "http.response.start":
                    MutableHeaders(scope=message)["Cache-Control"] = "private, no-store"
                await send(message)
            await self.app(scope, receive, private_send)
            return
        await self.app(scope, receive, send)
