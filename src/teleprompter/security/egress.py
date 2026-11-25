"""Laufzeitwächter gegen Netzzugriffe (H1, PLAN § 8 Nr. 3).

Ein Audit-Hook (``sys.addaudithook``) prüft jeden Socket-Aufruf, der über
Python läuft, und lässt sich nachträglich nicht entfernen. Erlaubt sind nur

* Loopback,
* während einer bewusst gestarteten Director-Sitzung zusätzlich das Binden an
  *genau* die gewählte private LAN-Adresse samt Port (E6).

Grenze: Nativer Code, der an Python vorbei Sockets öffnet (z. B. Qt-Netzwerk),
wird hier nicht gesehen. Dafür gibt es die Messung auf Betriebssystemebene
(``scripts/egress_check.py``).
"""

from __future__ import annotations

import ipaddress
import socket
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass


class EgressBlocked(OSError):
    """Netzzugriff wurde vom Wächter unterbunden."""


@dataclass(frozen=True)
class Violation:
    timestamp: float
    event: str
    target: str


class Policy:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._listen: set[tuple[str, int]] = set()
        self.violations: deque[Violation] = deque(maxlen=500)
        self.listeners: list = []

    # ----- Freigaben --------------------------------------------------------

    def allow_listen(self, host: str, port: int) -> None:
        address = ipaddress.ip_address(host)
        if not (address.is_private and not address.is_unspecified):
            raise ValueError("Nur eine konkrete private LAN-Adresse darf freigegeben werden.")
        with self._lock:
            self._listen.add((str(address), int(port)))

    def revoke_listen(self, host: str, port: int) -> None:
        with self._lock:
            self._listen.discard((str(ipaddress.ip_address(host)), int(port)))

    @property
    def open_listeners(self) -> set[tuple[str, int]]:
        with self._lock:
            return set(self._listen)

    # ----- Prüfungen --------------------------------------------------------

    @staticmethod
    def is_loopback(host: str) -> bool:
        if host.casefold() in ("localhost", "localhost."):
            return True
        try:
            address = ipaddress.ip_address(host.split("%", 1)[0])
        except ValueError:
            return False
        mapped = getattr(address, "ipv4_mapped", None)
        return (mapped or address).is_loopback

    def check_connect(self, host: str) -> bool:
        return self.is_loopback(host)

    def check_bind(self, host: str, port: int) -> bool:
        if host and self.is_loopback(host):
            return True
        return (host, port) in self.open_listeners

    def check_resolve(self, host: str) -> bool:
        """Namensauflösung ohne DNS-Anfrage: Loopback, Zahlenadressen, eigener Name."""
        if not host or self.is_loopback(host):
            return True
        try:
            ipaddress.ip_address(host.split("%", 1)[0])
            return True
        except ValueError:
            return host.casefold() == socket.gethostname().casefold()

    def block(self, event: str, target: str) -> None:
        violation = Violation(time.time(), event, target)
        self.violations.append(violation)
        for listener in list(self.listeners):
            try:
                listener(violation)
            except Exception:
                pass
        raise EgressBlocked(f"Netzzugriff gesperrt ({event}): {target}")


policy = Policy()
_installed = False
_busy = threading.local()


def _host_port(address) -> tuple[str, int] | None:
    if isinstance(address, tuple) and len(address) >= 2:
        host = address[0]
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        return str(host), int(address[1])
    return None  # AF_UNIX-Pfade u. Ä. sind lokal


def _audit(event: str, args: tuple) -> None:
    if not event.startswith(("socket.", "urllib.", "http.client.", "ftplib.", "smtplib.")):
        return
    if getattr(_busy, "active", False):
        return
    _busy.active = True
    try:
        if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
            target = _host_port(args[1]) if len(args) > 1 else None
            if target and not policy.check_connect(target[0]):
                policy.block(event, f"{target[0]}:{target[1]}")
        elif event == "socket.bind":
            target = _host_port(args[1])
            if target and not policy.check_bind(*target):
                policy.block(event, f"{target[0]}:{target[1]}")
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
            host = args[0]
            if isinstance(host, bytes):
                host = host.decode("ascii", "replace")
            if host is None:
                return
            if event == "socket.gethostbyaddr":
                allowed = policy.is_loopback(str(host))
            else:
                allowed = policy.check_resolve(str(host))
            if not allowed:
                policy.block(event, str(host))
        elif event in ("urllib.Request", "ftplib.connect", "smtplib.connect", "http.client.connect"):
            if event == "urllib.Request":
                url = str(args[0])
                if url.startswith(("file:", "data:")):
                    return
                host = url.split("//", 1)[-1].split("/", 1)[0].rsplit("@", 1)[-1]
                host = host.strip("[]") if host.startswith("[") else host.split(":", 1)[0]
            else:
                host = str(args[1])
            if not policy.check_connect(host):
                policy.block(event, host)
    finally:
        _busy.active = False


def install_guard() -> Policy:
    """Wächter einmalig aktivieren; zusätzlich Offline-Schalter für Bibliotheken."""
    global _installed
    import os

    # Vorsorglich, falls eine Abhängigkeit je huggingface_hub mitbringt [QB16].
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_UPDATE_CHECK"] = "1"
    if not _installed:
        sys.addaudithook(_audit)
        _installed = True
    return policy
