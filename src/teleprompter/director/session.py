"""Zustand einer Director-Sitzung: Token, Ablauf, ein gebundenes Gerät, Protokoll.

Ohne Netzwerkcode, damit sich die Sicherheitsregeln einzeln prüfen lassen
(PLAN § 7).
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from pathlib import Path

DEFAULT_LIFETIME = 60 * 60
MAX_LIFETIME = 8 * 60 * 60
MAX_FAILURES = 10
_PRIVATE_V4 = tuple(
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def is_lan_address(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.version == 4 and any(address in n for n in _PRIVATE_V4)


def lan_addresses() -> list[str]:
    """Eigene private IPv4-Adressen; ohne Netzverkehr ermittelt."""
    try:
        found = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return sorted({item[4][0] for item in found if is_lan_address(item[4][0])})


class DirectorSession:
    def __init__(self, host: str, lifetime: int = DEFAULT_LIFETIME,
                 log_file: Path | None = None, clock=time.time) -> None:
        if host != "127.0.0.1" and not is_lan_address(host):
            raise ValueError("Erlaubt sind nur 127.0.0.1 oder eine private LAN-Adresse.")
        self.host = host
        self.port = 0
        self._clock = clock
        self.created = clock()
        self.expires = self.created + min(max(lifetime, 30), MAX_LIFETIME)
        self.token = secrets.token_urlsafe(24)
        self._token_used = False
        self._cookie_digest: bytes | None = None
        self.device_ip = ""
        self.device_agent = ""
        self.ended = False
        self._failures: dict[str, int] = {}
        self._lock = threading.Lock()
        self.log_file = log_file
        self.events: list[dict] = []

    # ----- Angaben ----------------------------------------------------------

    @property
    def lan(self) -> bool:
        return self.host != "127.0.0.1"

    @property
    def authority(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def origin(self) -> str:
        return f"http://{self.authority}"

    @property
    def link(self) -> str:
        # Der Server führt kein Zugriffsprotokoll; die Seite entfernt das Token
        # nach dem Koppeln aus Adresszeile und Verlauf.
        return f"{self.origin}/?t={self.token}"

    @property
    def token_fingerprint(self) -> str:
        return hashlib.sha256(self.token.encode()).hexdigest()[:10]

    @property
    def active(self) -> bool:
        return not self.ended and self._clock() < self.expires

    @property
    def remaining(self) -> int:
        return max(0, int(self.expires - self._clock())) if not self.ended else 0

    # ----- Prüfungen --------------------------------------------------------

    def peer_allowed(self, peer: str) -> bool:
        if not self.lan:
            return peer in ("127.0.0.1", "::1")
        return is_lan_address(peer) or peer == "127.0.0.1"

    def blocked(self, peer: str) -> bool:
        return self._failures.get(peer, 0) >= MAX_FAILURES

    def host_allowed(self, host_header: str) -> bool:
        return host_header == self.authority

    def origin_allowed(self, origin: str) -> bool:
        return origin == self.origin

    def redeem(self, token: str, peer: str, agent: str) -> str | None:
        """Einmal-Token gegen eine Sitzungskennung für *ein* Gerät tauschen."""
        with self._lock:
            if not self.active or self.blocked(peer):
                return None
            valid = hmac.compare_digest(token.encode("utf-8", "replace"), self.token.encode())
            if not valid or self._token_used:
                self._failures[peer] = self._failures.get(peer, 0) + 1
                reason = "bereits benutzt" if valid else "falsch"
                self.record("abgelehnt", ip=peer, grund=f"Token {reason}")
                return None
            self._token_used = True
            cookie = secrets.token_urlsafe(32)
            self._cookie_digest = hashlib.sha256(cookie.encode()).digest()
            self.device_ip = peer
            self.device_agent = agent[:200]
            self.record("verbunden", ip=peer, geraet=self.device_agent)
            return cookie

    def authorized(self, cookie: str | None, peer: str) -> bool:
        if not self.active or not cookie or self._cookie_digest is None:
            return False
        digest = hashlib.sha256(cookie.encode("utf-8", "replace")).digest()
        return peer == self.device_ip and hmac.compare_digest(digest, self._cookie_digest)

    @property
    def connected(self) -> bool:
        return self.active and self._cookie_digest is not None

    def end(self, reason: str = "beendet") -> None:
        if not self.ended:
            self.ended = True
            self._cookie_digest = None
            self.record("ende", grund=reason)

    # ----- Protokoll --------------------------------------------------------

    def record(self, event: str, **details) -> None:
        """Sichtbares Protokoll von Zielgerät, IP, Token-Kennung und Ablauf (E6)."""
        entry = {
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._clock())),
            "ereignis": event,
            "adresse": self.authority,
            "token": self.token_fingerprint,
            "ablauf": time.strftime("%H:%M:%S", time.localtime(self.expires)),
            **details,
        }
        self.events.append(entry)
        del self.events[:-100]
        if self.log_file:
            try:
                self.log_file.parent.mkdir(parents=True, exist_ok=True)
                with open(self.log_file, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                pass
