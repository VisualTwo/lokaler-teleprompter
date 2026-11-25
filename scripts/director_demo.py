"""Director-Oberfläche ohne Prompter ausprobieren (nur Loopback).

    python scripts/director_demo.py --port 50321
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from teleprompter.director.server import DirectorServer  # noqa: E402
from teleprompter.director.session import DirectorSession  # noqa: E402
from teleprompter.security.egress import install_guard  # noqa: E402

WORDS = "Guten Morgen zusammen und herzlich willkommen zur Vorführung der Fernsteuerung".split()


class DemoBackend:
    def __init__(self) -> None:
        self.state = {"playing": False, "mode": "classic", "speed": 2.3, "token": 3}
        self.script = " ".join(WORDS)

    def snapshot(self) -> dict:
        token = self.state["token"]
        words = self.script.split()
        return {
            **self.state, "title": "Probeskript", "lang": "de",
            "progress": token / max(len(words), 1),
            "markers": [[0, "Begrüßung"], [6, "Hauptteil"]],
            "before": " ".join(words[:token]), "after": " ".join(words[token : token + 18]),
        }

    def script_text(self) -> str:
        return self.script

    def command(self, command: dict) -> None:
        print("Befehl:", command, flush=True)
        kind, value = command["type"], command.get("value")
        if kind == "toggle":
            self.state["playing"] = not self.state["playing"]
        elif kind in ("speed", "mode"):
            self.state[kind] = value
        elif kind == "seek":
            self.state["token"] = value
        elif kind in ("sentence", "marker"):
            self.state["token"] = max(0, self.state["token"] + value)
        elif kind == "set_script":
            self.script = value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    arguments = parser.parse_args()
    install_guard()
    server = DirectorServer(DirectorSession("127.0.0.1"), DemoBackend(), port=arguments.port)
    server.start()
    print("Kopplungslink:", server.session.link, flush=True)
    try:
        while server.running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
