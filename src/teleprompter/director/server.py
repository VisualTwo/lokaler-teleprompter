"""Director-Mode: kleine Web-Oberfläche per HTTP und WebSocket (PLAN § 7).

* standardmäßig aus; Start nur durch eine bewusste Aktion
* Bindung an genau eine Adresse (Loopback oder gewählte private LAN-Adresse)
* Token-Prüfung vor HTTP *und* WebSocket, Einmal-Token, Ablaufzeit
* strenge Host- und Origin-Prüfung, keine Doku-Routen, keine externen Assets
"""

from __future__ import annotations

import asyncio
import base64
import json
import random
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import Protocol

import uvicorn
from starlette.applications import Starlette
from starlette.datastructures import MutableHeaders
from starlette.middleware import Middleware
from starlette.requests import HTTPConnection, Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from ..security.egress import policy
from .session import DirectorSession

WEB_DIR = Path(__file__).with_name("web")
ICON_FILE = Path(__file__).resolve().parents[1] / "assets" / "icon.svg"
COOKIE = "tp_session"
MAX_MESSAGE = 1_500_000
MAX_SCRIPT_CHARS = 300_000
TICK_SECONDS = 0.25


class DirectorBackend(Protocol):
    def snapshot(self) -> dict: ...

    def script_text(self) -> str: ...

    def command(self, command: dict) -> None: ...


def validate_command(data: object) -> dict | None:
    """Nur bekannte Befehle mit passenden Werten durchlassen."""
    if not isinstance(data, dict):
        return None
    kind = data.get("type")
    if kind in ("play", "pause", "toggle", "get_script", "end"):
        return {"type": kind}
    value = data.get("value")
    number = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
    if kind == "speed" and number and 0.5 <= value <= 8:
        return {"type": kind, "value": float(value)}
    if kind == "seek" and number and 0 <= value <= 10_000_000:
        return {"type": kind, "value": int(value)}
    if kind in ("step", "sentence", "marker") and value in (-1, 1) and number:
        return {"type": kind, "value": int(value)}
    if kind == "mode" and value in ("word", "classic", "voice"):
        return {"type": kind, "value": value}
    if kind == "set_script" and isinstance(value, str) and value.strip() and len(value) <= MAX_SCRIPT_CHARS:
        return {"type": kind, "value": value}
    return None


def render_page(nonce: str) -> str:
    page = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    style = (WEB_DIR / "app.css").read_text(encoding="utf-8")
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    page = page.replace("/*STYLE*/", style).replace("/*SCRIPT*/", script).replace("NONCE", nonce)
    # Zuletzt eingesetzt, damit die Ersetzungen oben das kodierte Bild nie treffen.
    icon = base64.b64encode(ICON_FILE.read_bytes()).decode("ascii")
    return page.replace("__ICON__", "data:image/svg+xml;base64," + icon)


def create_app(session: DirectorSession, backend: DirectorBackend) -> Starlette:
    """Starlette statt FastAPI: keine Doku-Routen mit CDN-Dateien, kein
    Telemetrie-Paket im Abhängigkeitsbaum, und es gibt nur drei Wege."""

    def peer_of(connection) -> str:
        return connection.client.host if connection.client else ""

    def gate(connection) -> tuple[int, str] | None:
        peer = peer_of(connection)
        if not session.active:
            return 403, "Die Sitzung ist beendet oder abgelaufen."
        if not session.peer_allowed(peer) or session.blocked(peer):
            return 403, "Zugriff verweigert."
        if not session.host_allowed(connection.headers.get("host", "")):
            return 400, "Unerwarteter Host."
        return None

    async def index(request: Request):
        peer = peer_of(request)
        token = request.query_params.get("t", "")
        known = session.authorized(request.cookies.get(COOKIE), peer)
        if not known and not secrets.compare_digest(token.encode(), session.token.encode()):
            if token:
                session.redeem(token, peer, request.headers.get("user-agent", ""))
            return PlainTextResponse("Zugriff nur über den QR-Code der laufenden Sitzung.", 403)
        nonce = secrets.token_urlsafe(16)
        csp = (
            f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
            f"connect-src 'self' ws://{session.authority}; img-src data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'"
        )
        return HTMLResponse(render_page(nonce), headers={"Content-Security-Policy": csp})

    async def connect(request: Request):
        if not session.origin_allowed(request.headers.get("origin", "")):
            return PlainTextResponse("Unerwartete Herkunft.", 403)
        if int(request.headers.get("content-length") or 0) > 1000:
            return PlainTextResponse("Anfrage zu groß.", 413)
        try:
            token = str((await request.json())["token"])
        except (ValueError, KeyError, TypeError):
            return PlainTextResponse("Ungültige Anfrage.", 400)
        cookie = session.redeem(token, peer_of(request), request.headers.get("user-agent", ""))
        if cookie is None:
            return PlainTextResponse("Token ungültig oder bereits verwendet.", 403)
        response = JSONResponse({"ok": True})
        response.set_cookie(
            COOKIE, cookie, max_age=session.remaining, httponly=True, samesite="strict", path="/"
        )
        return response

    async def stream(socket_: WebSocket):
        if (
            gate(socket_)
            or not session.origin_allowed(socket_.headers.get("origin", ""))
            or not session.authorized(socket_.cookies.get(COOKIE), peer_of(socket_))
        ):
            await socket_.close(code=1008)
            return
        await socket_.accept()

        async def send_state() -> None:
            previous, last = "", 0.0
            while session.active:
                state = {"type": "state", "remaining": session.remaining, **backend.snapshot()}
                encoded = json.dumps({k: v for k, v in state.items() if k != "remaining"})
                if encoded != previous or time.monotonic() - last > 2:
                    await socket_.send_text(json.dumps(state))
                    previous, last = encoded, time.monotonic()
                await asyncio.sleep(TICK_SECONDS)

        async def receive() -> None:
            while session.active:
                text = await socket_.receive_text()
                if len(text) > MAX_MESSAGE:
                    return
                try:
                    command = validate_command(json.loads(text))
                except (ValueError, RecursionError):
                    command = None
                if command is None:
                    await socket_.send_text(json.dumps({"type": "error", "message": "invalid"}))
                    continue
                if not session.active:
                    return
                if command["type"] == "get_script":
                    await socket_.send_text(
                        json.dumps({"type": "script", "value": backend.script_text()})
                    )
                else:
                    backend.command(command)

        tasks = [asyncio.create_task(send_state()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                error = task.exception()
                if error and not isinstance(error, (WebSocketDisconnect, RuntimeError, KeyError)):
                    raise error
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await socket_.close(code=1000)
            except (RuntimeError, WebSocketDisconnect):
                pass

    security_headers = {
        "content-security-policy": "default-src 'none'",
        "x-content-type-options": "nosniff",
        "referrer-policy": "no-referrer",
        "cache-control": "no-store",
        "x-frame-options": "DENY",
    }

    class Protect:
        """Prüft jede Anfrage vor dem Routing und setzt Sicherheitskopfzeilen."""

        def __init__(self, app) -> None:
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] == "lifespan":
                return await self.app(scope, receive, send)
            if scope["type"] == "websocket":
                # Prüfung im Handler: dort wird vor dem Annehmen geschlossen.
                return await self.app(scope, receive, send)

            async def hardened(message):
                if message["type"] == "http.response.start":
                    headers = MutableHeaders(scope=message)
                    for name, value in security_headers.items():
                        headers.setdefault(name, value)
                await send(message)

            refusal = gate(HTTPConnection(scope))
            if refusal:
                response = PlainTextResponse(refusal[1], status_code=refusal[0])
                return await response(scope, receive, hardened)
            return await self.app(scope, receive, hardened)

    return Starlette(
        routes=[
            Route("/", index, methods=["GET"]),
            Route("/api/connect", connect, methods=["POST"]),
            WebSocketRoute("/ws", stream),
        ],
        middleware=[Middleware(Protect)],
    )


def _bind(host: str, wanted: int = 0) -> socket.socket:
    """Freien Port suchen; der Netzwächter erlaubt nur das jeweils versuchte Paar."""
    last: OSError | None = None
    for attempt in range(20):
        port = wanted if wanted and not attempt else random.SystemRandom().randint(49200, 65000)
        if host != "127.0.0.1":
            policy.allow_listen(host, port)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, port))
            return sock
        except OSError as error:
            sock.close()
            if host != "127.0.0.1":
                policy.revoke_listen(host, port)
            last = error
    raise OSError(f"Kein freier Port auf {host}: {last}")


class DirectorServer:
    def __init__(self, session: DirectorSession, backend: DirectorBackend, on_ended=None,
                 port: int = 0) -> None:
        self.wanted_port = port
        self.session = session
        self.backend = backend
        self.on_ended = on_ended
        self._server: uvicorn.Server | None = None
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._watch: threading.Thread | None = None
        self._stopping = threading.Event()

    def start(self, timeout: float = 10.0) -> None:
        self._socket = _bind(self.session.host, self.wanted_port)
        self.session.port = self._socket.getsockname()[1]
        config = uvicorn.Config(
            create_app(self.session, self.backend),
            log_config=None,
            access_log=False,
            lifespan="off",
            proxy_headers=False,
            server_header=False,
            ws_max_size=MAX_MESSAGE,
            timeout_graceful_shutdown=2,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._socket]}, name="director", daemon=True
        )
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                self.stop("Start fehlgeschlagen")
                raise OSError("Der Director-Server konnte nicht gestartet werden.")
            time.sleep(0.02)
        self.session.record("freigegeben" if self.session.lan else "lokal gestartet")
        self._watch = threading.Thread(target=self._expire, name="director-ablauf", daemon=True)
        self._watch.start()

    def _expire(self) -> None:
        while not self._stopping.wait(0.5):
            if not self.session.active:
                self.stop("abgelaufen" if not self.session.ended else "vom Gerät beendet")
                return

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def stop(self, reason: str = "beendet") -> None:
        if self._stopping.is_set():
            return
        self._stopping.set()
        self.session.end(reason)
        if self._server:
            self._server.should_exit = True
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=8)
            if self._thread.is_alive() and self._server:
                self._server.force_exit = True
                self._thread.join(timeout=3)
        if self._socket:
            self._socket.close()
            if self.session.lan:
                policy.revoke_listen(self.session.host, self.session.port)
        if self.on_ended:
            self.on_ended(reason)
