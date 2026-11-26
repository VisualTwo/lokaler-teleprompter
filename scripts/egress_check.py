"""Offline-Nachweis (H1, PLAN § 8 Nr. 4).

    python scripts/egress_check.py static [Paketordner]
    python scripts/egress_check.py session --minutes 10
    python scripts/egress_check.py monitor -- dist/.../Teleprompter.exe --smoke-test ordner

``static`` sucht URLs, Updater- und Telemetriespuren in Quelltext und Paket.
``session`` fährt die echte Anwendung ohne sichtbare Fenster durch ein
Szenario (Import, Wortverfolgung mit Audiodatei statt Mikrofon, Director) und
beobachtet währenddessen auf Betriebssystemebene alle Sockets des Prozessbaums.
``monitor`` beobachtet ein beliebiges Kommando. Jede Verbindung außer Loopback
lässt die Prüfung scheitern.
"""

from __future__ import annotations

import argparse
import ast
import ctypes
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ----- Statische Prüfung ----------------------------------------------------------

_URL = re.compile(r"(?:https?|wss?|ftp)://[^\s\"'<>)\]]+")
_SUSPICIOUS = re.compile(
    r"\b(urlopen|urlretrieve|requests\.|httpx|aiohttp|check_?for_?updates?|telemetry|analytics|"
    r"sentry|huggingface_hub|opentelemetry|QNetworkAccessManager|XMLHttpRequest)\b",
    re.IGNORECASE,
)
# Geprüfte Fundstellen: reine XML-Namensräume, eigene Adressen, Texte.
_ALLOWED_URL = re.compile(
    r"^(urn:|https?://\{|https?://127\.0\.0\.1|ws://\{|ws://\$\{|http://www\.w3\.org|"
    r"https?://schemas\.|https?://example\.invalid|\{origin|http://\$)"
)
_ALLOWED_FILES = {"egress.py": ("telemetry", "huggingface_hub", "urllib.Request"),
                  "i18n.py": ("telemetrie", "telemetry"), "app.js": ()}
FORBIDDEN_PACKAGES = (
    "requests", "urllib3", "certifi", "huggingface_hub", "opentelemetry", "sentry_sdk",
    "httpx", "aiohttp", "posthog", "pydantic", "tqdm", "vosk/__init__",
)


def static_source() -> list[str]:
    findings = []
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in (".py", ".js", ".html", ".css", ".qml", ".json"):
            continue
        if path.name == "model_catalog.json":
            continue  # Herkunftsangaben der Modelle; die App ruft sie nie auf
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for url in _URL.findall(line):
                if not _ALLOWED_URL.match(url):
                    findings.append(f"{path.relative_to(ROOT)}:{number}: URL {url}")
            for word in _SUSPICIOUS.findall(line):
                allowed = [a.lower() for a in _ALLOWED_FILES.get(path.name, ())]
                if not any(word.lower() in a or a in line.lower() for a in allowed):
                    findings.append(f"{path.relative_to(ROOT)}:{number}: {word}")
    return findings


def static_package(folder: Path) -> list[str]:
    findings = []
    names = [p.relative_to(folder).as_posix().lower() for p in folder.rglob("*")]
    # Reine Python-Module stecken im Archiv der exe; PyInstaller listet sie hier.
    listing = ROOT / "build" / "teleprompter" / "PYZ-00.toc"
    if listing.is_file():
        entries = ast.literal_eval(listing.read_text(encoding="utf-8"))[1]
        tops = {name.split(".")[0] for name, _, _ in entries}
        for forbidden in FORBIDDEN_PACKAGES:
            if forbidden.split("/")[0] in tops and "/" not in forbidden:
                findings.append(f"Programmarchiv enthält das Modul {forbidden}")
        if "vosk" in tops:
            findings.append("Programmarchiv enthält das Python-Paket vosk (Autodownload)")
    else:
        findings.append("Modulliste des Pakets fehlt (build/teleprompter/PYZ-00.toc)")
    for forbidden in FORBIDDEN_PACKAGES:
        key = forbidden.lower()
        hits = [n for n in names if re.search(rf"(^|/){re.escape(key)}([-./]|$)", n)]
        if hits:
            findings.append(f"Paket enthält {forbidden}: {hits[0]}")
    for name in names:
        if re.search(r"(plugins/tls|plugins/networkinformation|-asio\.dll|webengine)", name):
            findings.append(f"Paket enthält {name}")
    return findings


# ----- Beobachtung auf Betriebssystemebene ------------------------------------------


def process_tree(root: int) -> set[int]:
    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong), ("pid", ctypes.c_ulong),
            ("heap", ctypes.c_size_t), ("module", ctypes.c_ulong), ("threads", ctypes.c_ulong),
            ("parent", ctypes.c_ulong), ("priority", ctypes.c_long), ("flags", ctypes.c_ulong),
            ("name", ctypes.c_char * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.Process32First.argtypes = kernel32.Process32Next.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    entry = Entry()
    entry.dwSize = ctypes.sizeof(entry)
    children: dict[int, list[int]] = {}
    more = kernel32.Process32First(snapshot, ctypes.byref(entry))
    while more:
        children.setdefault(entry.parent, []).append(entry.pid)
        more = kernel32.Process32Next(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    found, queue = set(), [root]
    while queue:
        pid = queue.pop()
        if pid not in found:
            found.add(pid)
            queue += children.get(pid, [])
    return found


def sockets() -> list[tuple[int, str, str, str, str]]:
    """(PID, Protokoll, lokal, fern, Zustand) aus ``netstat -ano``."""
    output = subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                            encoding="oem", errors="replace").stdout
    rows = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] in ("TCP", "UDP"):
            state = parts[3] if parts[0] == "TCP" else ""
            rows.append((int(parts[-1]), parts[0], parts[1], parts[2], state))
    return rows


def _is_loopback(endpoint: str) -> bool:
    host = endpoint.rsplit(":", 1)[0].strip("[]").split("%")[0]
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _is_idle(endpoint: str) -> bool:
    return endpoint in ("0.0.0.0:0", "[::]:0", "*:*")


def violation(row) -> bool:
    _, protocol, local, remote, state = row
    if protocol == "UDP":
        return not _is_loopback(local)
    if state in ("ABHÖREN", "LISTENING") or _is_idle(remote):
        return not _is_loopback(local)
    return not (_is_loopback(local) and _is_loopback(remote))


def monitor(command: list[str], environment: dict | None = None, timeout: float = 3600) -> dict:
    process = subprocess.Popen(command, cwd=ROOT, env=environment)
    seen: set = set()
    bad: set = set()
    samples = 0
    pids: set[int] = {process.pid}
    started = time.monotonic()
    while process.poll() is None:
        pids |= process_tree(process.pid)
        for row in sockets():
            if row[0] in pids:
                seen.add(row[1:])
                if violation(row):
                    bad.add(row[1:])
        samples += 1
        if time.monotonic() - started > timeout:
            process.kill()
            break
        time.sleep(0.25)
    return {
        "kommando": command, "rueckgabe": process.wait(), "dauer_s": round(time.monotonic() - started),
        "stichproben": samples, "prozesse": len(pids),
        "sockets_gesamt": len(seen), "verstoesse": sorted(" ".join(v) for v in bad),
        "beispiele": sorted(" ".join(s) for s in seen)[:12],
    }


# ----- Szenario in der echten Anwendung -----------------------------------------------


def child_session(minutes: float, report: Path) -> int:
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
    from teleprompter.security.egress import install_guard, policy

    install_guard()
    import json as json_module
    import threading
    import wave

    import corpus
    from PySide6.QtCore import QTimer
    from websockets.sync.client import connect

    from teleprompter.ui import controller as controller_module
    from teleprompter.ui.app import create

    audio_files = sorted((ROOT / "messdaten" / "audio").glob("de*.wav"))
    if not audio_files:
        raise SystemExit("Zuerst Testaudio erzeugen: python scripts/measure.py audio")
    fed = {"bloecke": 0, "dateien": 0, "bewegungen": 0, "befehle": 0, "importe": 0}

    class WavMicrophone:
        """Statt Mikrofon: Audiodatei in Echtzeit."""

        current = audio_files[0]

        def __init__(self, on_audio, on_status, device=""):
            self.on_audio, self.on_status = on_audio, on_status
            self.stop_event = threading.Event()
            self.thread = threading.Thread(target=self.run, daemon=True)

        def start(self):
            self.thread.start()

        def run(self):
            self.on_status("open", "Testdatei")
            with wave.open(str(WavMicrophone.current), "rb") as stream:
                next_time = time.monotonic()
                while not self.stop_event.is_set() and (data := stream.readframes(480)):
                    self.on_audio(data)
                    fed["bloecke"] += 1
                    next_time += 0.03
                    self.stop_event.wait(max(0.0, next_time - time.monotonic()))

        def stop(self):
            self.stop_event.set()
            self.thread.join(2)

    controller_module.MicrophoneCapture = WavMicrophone
    work = Path(tempfile.mkdtemp(prefix="egress-"))
    imports = [
        corpus.word_file(work / "a.docx"), corpus.powerpoint_file(work / "b.pptx"),
        corpus.pdf_file(work / "c.pdf"), corpus.rtf_file(work / "d.rtf"),
        corpus.odt_file(work / "e.odt"),
    ]
    (work / "f.md").write_text(corpus.MARKDOWN, encoding="utf-8")
    imports.append(work / "f.md")

    application, controller, engine, warnings = create([], work / "settings.json", skip_welcome=True)
    remote_stop = threading.Event()

    def remote_client(session):
        """Gekoppeltes „Handy“ auf Loopback, das Befehle schickt."""
        import http.client

        connection = http.client.HTTPConnection("127.0.0.1", session.port, timeout=5)
        connection.request("POST", "/api/connect", json_module.dumps({"token": session.token}),
                           {"Origin": session.origin})
        cookie = connection.getresponse().getheader("set-cookie").split(";")[0]
        for path in ("/docs", "/redoc", "/openapi.json"):
            connection.close()
            connection.request("GET", path, headers={"Cookie": cookie})
            response = connection.getresponse()
            assert response.status == 404, (path, response.status)
            response.read()
        connection.close()
        with connect(f"ws://{session.authority}/ws", origin=session.origin,
                     additional_headers={"Cookie": cookie}, proxy=None) as socket_:
            while not remote_stop.is_set():
                socket_.recv(timeout=5)
                socket_.send(json_module.dumps({"type": "get_script"}))
                fed["befehle"] += 1
                remote_stop.wait(1.0)

    deadline = time.monotonic() + minutes * 60

    def scenario():
        for path in imports:
            controller.open_path(path)
            yield 200
            while controller.busy:
                yield 200
            fed["importe"] += 1
        controller.startDirector("127.0.0.1", int(minutes) + 5)
        client = threading.Thread(target=remote_client, args=(controller._director.session,), daemon=True)
        client.start()
        index = 0
        while time.monotonic() < deadline:
            audio = audio_files[index % len(audio_files)]
            WavMicrophone.current = audio
            controller.open_path(ROOT / "testskripte" / f"{audio.stem}.txt")
            yield 200
            while controller.busy:
                yield 200
            controller.setSetting("mode", "word")
            controller.showPrompter()
            controller.play()
            with wave.open(str(audio), "rb") as stream:
                length = stream.getnframes() / stream.getframerate()
            end = min(time.monotonic() + length + 1, deadline)
            while time.monotonic() < end:
                yield 500
            fed["bewegungen"] += controller.session.token
            controller.pause()
            fed["dateien"] += 1
            index += 1
        remote_stop.set()
        controller.stopDirector()
        yield 1500

    steps = scenario()
    failure: list[str] = []

    def advance():
        try:
            QTimer.singleShot(next(steps), advance)
        except StopIteration:
            controller.shutdown()
            application.quit()
        except Exception as error:
            failure.append(repr(error))
            application.quit()

    QTimer.singleShot(200, advance)
    application.exec()
    report.write_text(json_module.dumps({
        **fed, "fehler": failure, "qml_warnungen": warnings,
        "gesperrt_vom_waechter": [f"{v.event} {v.target}" for v in policy.violations],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if failure or policy.violations or not fed["bewegungen"] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="mode", required=True)
    static = commands.add_parser("static")
    static.add_argument("package", nargs="?", type=Path)
    session = commands.add_parser("session")
    session.add_argument("--minutes", type=float, default=10)
    session.add_argument("--report", type=Path, default=ROOT / "build" / "egress")
    watch = commands.add_parser("monitor")
    watch.add_argument("--report", type=Path, default=ROOT / "build" / "egress")
    watch.add_argument("command", nargs=argparse.REMAINDER)
    child = commands.add_parser("child")
    child.add_argument("minutes", type=float)
    child.add_argument("report", type=Path)
    arguments = parser.parse_args()

    if arguments.mode == "child":
        return child_session(arguments.minutes, arguments.report)
    if arguments.mode == "static":
        findings = static_source()
        if arguments.package:
            findings += static_package(arguments.package)
        print("\n".join(findings) or "Keine Funde.")
        return 1 if findings else 0

    folder = arguments.report
    folder.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ)
    if arguments.mode == "session":
        environment.update(QT_QPA_PLATFORM="offscreen", QT_QPA_FONTDIR=r"C:\Windows\Fonts",
                           TELEPROMPTER_HOME=str(folder / "profil"))
        inner = folder / "szenario.json"
        command = [sys.executable, "-X", "utf8", str(Path(__file__)), "child",
                   str(arguments.minutes), str(inner)]
        result = monitor(command, environment, arguments.minutes * 60 + 300)
        if inner.is_file():
            result["szenario"] = json.loads(inner.read_text(encoding="utf-8"))
    else:
        command = [c for c in arguments.command if c != "--"]
        command[0] = str(Path(command[0]).resolve())
        result = monitor(command, environment, 900)
    (folder / f"{arguments.mode}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not result["verstoesse"] and result["rueckgabe"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
