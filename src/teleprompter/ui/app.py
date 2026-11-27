"""Programmstart."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

QML_DIR = Path(__file__).with_name("qml")
ICON_FILE = Path(__file__).resolve().parents[1] / "assets" / "icon.ico"


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="teleprompter", description="Lokaler Teleprompter")
    parser.add_argument("file", nargs="?", help="Skript, das beim Start geöffnet wird")
    parser.add_argument("--smoke-test", metavar="BERICHT", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def create(argv: list[str], settings_file: Path | None = None, skip_welcome: bool = False):
    """Anwendung, Controller und QML-Engine aufbauen (auch für Tests)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle

    from .controller import Controller

    # Vor dem Laden der Oberfläche – auch wenn es die Anwendung schon gibt.
    QQuickStyle.setStyle("Fusion")
    application = QGuiApplication.instance() or QGuiApplication(["teleprompter", *argv])
    application.setApplicationName("LokalerTeleprompter")
    application.setApplicationDisplayName("Lokaler Teleprompter")
    application.setWindowIcon(QIcon(str(ICON_FILE)))
    application.setQuitOnLastWindowClosed(True)
    controller = Controller(settings_file)
    if skip_welcome:
        controller.config.first_run_done = True
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda items: warnings.extend(item.toString() for item in items))
    engine.rootContext().setContextProperty("backend", controller)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    return application, controller, engine, warnings


def main(argv: list[str] | None = None) -> int:
    from ..security.egress import install_guard

    install_guard()  # vor allem anderen: ab hier ist das Netz gesperrt
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)
    application, controller, engine, warnings = create([], skip_welcome=bool(arguments.smoke_test))
    if not engine.rootObjects():
        print("Die Oberfläche konnte nicht geladen werden:", *warnings, sep="\n", file=sys.stderr)
        return 2
    window = engine.rootObjects()[0]
    controller.set_hotkey_window(int(window.winId()))
    application.aboutToQuit.connect(controller.shutdown)
    if arguments.file:
        controller.open_path(Path(arguments.file))
    if arguments.smoke_test:
        from .smoke import run_smoke_test

        return run_smoke_test(application, controller, window, warnings, Path(arguments.smoke_test))
    result = application.exec()
    del engine  # vor dem Controller freigeben, sonst meldet QML fehlende Objekte
    return result
