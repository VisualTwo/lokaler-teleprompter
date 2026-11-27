"""Netzwächter und Director-Sitzung (H1, PLAN § 7 und § 8)."""

import http.client
import json
import socket
import time

import pytest
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from teleprompter.director.server import DirectorServer, validate_command
from teleprompter.director.session import MAX_FAILURES, DirectorSession, is_lan_address
from teleprompter.security.egress import EgressBlocked, Policy, install_guard

policy = install_guard()


# ----- Netzwächter -------------------------------------------------------------


@pytest.mark.enable_socket
@pytest.mark.allow_hosts(["127.0.0.1", "203.0.113.5", "192.168.200.7"])
@pytest.mark.parametrize("address", [("203.0.113.5", 80), ("192.168.200.7", 443)])
def test_guard_blocks_outgoing_connections(address):
    before = len(policy.violations)
    sock = socket.socket()
    sock.settimeout(0.2)
    with pytest.raises(EgressBlocked):
        sock.connect(address)
    sock.close()
    assert len(policy.violations) == before + 1


@pytest.mark.enable_socket
def test_guard_blocks_dns_udp_and_foreign_binds():
    with pytest.raises(EgressBlocked):
        socket.getaddrinfo("example.invalid", 80)
    with pytest.raises(EgressBlocked):
        socket.gethostbyname("telemetry.example.invalid")
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    with pytest.raises(EgressBlocked):
        udp.sendto(b"x", ("203.0.113.5", 9))
    udp.close()
    sock = socket.socket()
    for host in ("0.0.0.0", "", "192.168.1.50"):
        with pytest.raises(EgressBlocked):
            sock.bind((host, 0))
    sock.close()


@pytest.mark.enable_socket
def test_guard_blocks_urllib():
    import urllib.request

    with pytest.raises((EgressBlocked, OSError)) as caught:
        urllib.request.urlopen("http://example.invalid/modell.zip", timeout=1)
    assert "gesperrt" in str(caught.value)


@pytest.mark.enable_socket
def test_guard_allows_loopback():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    client = socket.create_connection(server.getsockname(), timeout=2)
    client.close()
    server.close()


def test_listen_permission_is_narrow():
    fresh = Policy()
    for bad in ("0.0.0.0", "8.8.8.8", "::"):
        with pytest.raises(ValueError):
            fresh.allow_listen(bad, 5000)
    fresh.allow_listen("192.168.1.20", 50000)
    assert fresh.check_bind("192.168.1.20", 50000)
    assert not fresh.check_bind("192.168.1.20", 50001)
    assert not fresh.check_bind("192.168.1.21", 50000)
    assert not fresh.check_connect("192.168.1.20")  # nur Lauschen, nie hinaus
    fresh.revoke_listen("192.168.1.20", 50000)
    assert not fresh.check_bind("192.168.1.20", 50000)


# ----- Sitzungsregeln ----------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def make_session(host="192.168.1.20", **kwargs):
    session = DirectorSession(host, **kwargs)
    session.port = 50000
    return session


def test_only_loopback_or_private_addresses():
    for host in ("0.0.0.0", "8.8.8.8", "169.254.1.1", "example.invalid", ""):
        with pytest.raises(ValueError):
            DirectorSession(host)
    assert is_lan_address("10.1.2.3") and is_lan_address("172.31.0.1")
    assert not is_lan_address("172.32.0.1") and not is_lan_address("127.0.0.1")


def test_token_is_single_use_and_bound_to_one_device(tmp_path):
    log = tmp_path / "director.log"
    session = make_session(log_file=log)
    cookie = session.redeem(session.token, "192.168.1.33", "Handy")
    assert cookie
    assert session.redeem(session.token, "192.168.1.44", "Fremd") is None
    assert session.authorized(cookie, "192.168.1.33")
    assert not session.authorized(cookie, "192.168.1.44")
    assert not session.authorized("falsch", "192.168.1.33")
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert entries[0]["ereignis"] == "verbunden"
    assert entries[0]["ip"] == "192.168.1.33" and entries[0]["ablauf"] and entries[0]["token"]
    assert session.token not in log.read_text(encoding="utf-8")


def test_expiry_and_end():
    clock = Clock()
    session = make_session(lifetime=60, clock=clock)
    cookie = session.redeem(session.token, "192.168.1.33", "x")
    clock.now += 59
    assert session.authorized(cookie, "192.168.1.33")
    clock.now += 2
    assert not session.authorized(cookie, "192.168.1.33")
    assert session.remaining == 0 or not session.active

    other = make_session()
    other.end()
    assert other.redeem(other.token, "192.168.1.33", "x") is None


def test_guessing_gets_blocked():
    session = make_session()
    for _ in range(MAX_FAILURES):
        assert session.redeem("falsch", "192.168.1.66", "x") is None
    assert session.blocked("192.168.1.66")
    assert session.redeem(session.token, "192.168.1.66", "x") is None
    assert session.redeem(session.token, "192.168.1.33", "x")


def test_host_origin_peer():
    session = make_session()
    assert session.host_allowed("192.168.1.20:50000")
    assert not session.host_allowed("evil.example.invalid:50000")
    assert session.origin_allowed("http://192.168.1.20:50000")
    assert not session.origin_allowed("null") and not session.origin_allowed("")
    assert session.peer_allowed("192.168.1.99") and not session.peer_allowed("8.8.8.8")
    local = make_session("127.0.0.1")
    assert not local.peer_allowed("192.168.1.99")


@pytest.mark.parametrize(
    "command",
    [None, [], {"type": "shutdown"}, {"type": "speed", "value": 99}, {"type": "speed", "value": True},
     {"type": "speed", "value": float("nan")}, {"type": "step", "value": 5},
     {"type": "mode", "value": "x"}, {"type": "set_script", "value": "   "},
     {"type": "set_script", "value": "a" * 300_001}, {"type": "seek", "value": -1}],
)
def test_invalid_commands(command):
    assert validate_command(command) is None


# ----- Echter Server auf Loopback ------------------------------------------------


class Backend:
    def __init__(self):
        self.commands = []

    def snapshot(self):
        return {"title": "Probe", "playing": False}

    def script_text(self):
        return "Skripttext"

    def command(self, command):
        self.commands.append(command)


@pytest.fixture
def server(socket_enabled):
    backend = Backend()
    instance = DirectorServer(DirectorSession("127.0.0.1"), backend)
    instance.start()
    yield instance, backend
    instance.stop()


def request(instance, method, path, headers=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", instance.session.port, timeout=5)
    connection.request(method, path, body=body, headers=headers or {})
    response = connection.getresponse()
    data = response.read().decode("utf-8", "replace")
    result = response.status, dict(response.getheaders()), data
    connection.close()
    return result


def pair(instance):
    session = instance.session
    status, headers, _ = request(
        instance, "POST", "/api/connect",
        {"Origin": session.origin, "Content-Type": "application/json"},
        json.dumps({"token": session.token}),
    )
    assert status == 200
    cookie = headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    return cookie.split(";")[0]


def test_http_requires_token_and_has_no_docs(server):
    instance, _ = server
    session = instance.session
    assert request(instance, "GET", "/")[0] == 403
    assert request(instance, "GET", "/?t=falsch")[0] == 403
    for path in ("/docs", "/redoc", "/openapi.json", "/app.js", "/static/x"):
        assert request(instance, "GET", path)[0] == 404, path
    assert session.link.startswith(session.origin + "/?t=")
    status, headers, page = request(instance, "GET", session.link.removeprefix(session.origin))
    assert status == 200
    assert "default-src 'none'" in headers["content-security-policy"]
    assert "http://" not in page.replace("http://www.w3.org", "") and "https://" not in page
    assert "NONCE" not in page and session.token not in page
    assert 'href="data:image/svg+xml;base64,' in page and "__ICON__" not in page


def test_wrong_host_and_origin_are_rejected(server):
    instance, _ = server
    session = instance.session
    path = f"/?t={session.token}"
    assert request(instance, "GET", path, {"Host": "evil.example.invalid"})[0] == 400
    body = json.dumps({"token": session.token})
    for origin in ("http://evil.example.invalid", ""):
        status = request(instance, "POST", "/api/connect", {"Origin": origin}, body)[0]
        assert status == 403
    assert not session.connected


def test_websocket_flow(server):
    instance, backend = server
    session = instance.session
    url = f"ws://{session.authority}/ws"
    with pytest.raises((InvalidStatus, ConnectionClosed)):
        connect(url, origin=session.origin, proxy=None).recv(timeout=2)
    cookie = pair(instance)
    with pytest.raises((InvalidStatus, ConnectionClosed)):
        connect(url, origin="http://evil.example.invalid", additional_headers={"Cookie": cookie},
                proxy=None).recv(timeout=2)
    with connect(url, origin=session.origin, additional_headers={"Cookie": cookie}, proxy=None) as ws:
        state = json.loads(ws.recv(timeout=3))
        assert state["type"] == "state" and state["title"] == "Probe" and state["remaining"] > 0
        ws.send(json.dumps({"type": "speed", "value": 3}))
        ws.send("kein json")
        ws.send(json.dumps({"type": "get_script"}))
        seen = {}
        deadline = time.monotonic() + 5
        while {"script", "error"} - set(seen) and time.monotonic() < deadline:
            message = json.loads(ws.recv(timeout=3))
            seen[message["type"]] = message
        assert seen["script"]["value"] == "Skripttext"
        assert backend.commands == [{"type": "speed", "value": 3.0}]
        session.end("Test")
        with pytest.raises(ConnectionClosed):
            for _ in range(50):
                ws.recv(timeout=3)
    # Nach dem Ende ist der Port geschlossen.
    deadline = time.monotonic() + 8
    while instance.running and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not instance.running
    with pytest.raises(OSError):
        request(instance, "GET", "/")


def test_second_device_cannot_reuse_token(server):
    instance, _ = server
    pair(instance)
    status = request(
        instance, "POST", "/api/connect", {"Origin": instance.session.origin},
        json.dumps({"token": instance.session.token}),
    )[0]
    assert status == 403
