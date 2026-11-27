"""Oberfläche ohne sichtbare Fenster: Controller, QML und Selbsttest."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


@pytest.fixture(scope="module")
def ui(tmp_path_factory):
    os.environ["TELEPROMPTER_HOME"] = str(tmp_path_factory.mktemp("profil"))
    from teleprompter.ui.app import create

    application, controller, engine, warnings = create([], skip_welcome=True)
    assert engine.rootObjects(), warnings
    yield application, controller, engine, warnings
    controller.shutdown()
    del os.environ["TELEPROMPTER_HOME"]


def document(text, title="Test"):
    from teleprompter.core.cues import apply_cues
    from teleprompter.core.model import Document
    from teleprompter.importers.text import paragraphs

    return Document(blocks=apply_cues(paragraphs(text)), title=title, source_format="txt")


def test_utf16_positions():
    from teleprompter.ui.document_view import Utf16Map

    mapping = Utf16Map("a🎉b🎉c")
    assert [mapping.to_qt(i) for i in range(6)] == [0, 1, 3, 4, 6, 7]
    assert [mapping.from_qt(mapping.to_qt(i)) for i in range(6)] == list(range(6))


def test_colors_stay_readable():
    from PySide6.QtGui import QColor

    from teleprompter.ui.document_view import contrast, readable

    background = QColor("#101010")
    for name in ("#000080", "#000000", "#800000", "#ffff00"):
        assert contrast(readable(QColor(name), background), background) >= 4.5


def test_icon_file_matches_templates():
    """``icon.ico`` ist erzeugt, enthält alle Größen und passt zu den SVG-Vorlagen."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from PySide6.QtGui import QGuiApplication

    import make_icon

    QGuiApplication.instance() or QGuiApplication([])
    data = (ROOT / "src/teleprompter/assets/icon.ico").read_bytes()
    count = int.from_bytes(data[4:6], "little")
    sizes = [data[6 + 16 * i] or 256 for i in range(count)]
    assert sizes == list(make_icon.SIZES)
    assert data == make_icon.build_ico(), "Nach Änderungen scripts/make_icon.py ausführen"


def test_window_has_icon(ui):
    application, *_ = ui
    icon = application.windowIcon()
    assert not icon.isNull()
    assert {16, 32, 256} <= {s.width() for s in icon.availableSizes()}


def test_every_string_has_both_languages():
    from teleprompter.ui import i18n

    assert all(len(v) == 2 and all(v) for v in i18n.STRINGS.values())
    sources = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.qml"))
    sources += (ROOT / "src/teleprompter/ui/controller.py").read_text(encoding="utf-8")
    import re

    used = set(re.findall(r'backend\.t\["([\w.]+)"\]', sources))
    used |= set(re.findall(r'_tr\("([\w.]+)"\)', sources))
    used |= set(re.findall(r'"(status\.\w+|capture\.[\w.]+)"', sources))
    platforms = "".join(
        p.read_text(encoding="utf-8") for p in (ROOT / "src/teleprompter/platforms").glob("*.py")
    )
    used |= set(re.findall(r'"(capture\.[\w.]+)"', platforms))
    assert not used - set(i18n.STRINGS)


def test_document_view_dims_and_restores(ui):
    _, controller, _, warnings = ui
    controller.set_document(document("Eins zwei **drei** vier 🎉 fünf sechs."))
    from PySide6.QtGui import QTextCursor

    def color_at(position):
        cursor = QTextCursor(controller.view.target)
        cursor.setPosition(position + 1)
        return cursor.charFormat().foreground().color().name()

    assert controller.view.target.toPlainText().startswith("Eins zwei")
    controller.seekToken(3)
    assert color_at(0) == controller.config.spoken_color
    assert color_at(controller.cursorStart) == controller.config.text_color
    controller.seekToken(0)
    assert color_at(0) == controller.config.text_color
    controller.seekToken(6)
    # Emoji zählt in Qt doppelt: Cursor muss trotzdem auf „fünf“ bzw. „sechs.“ stehen.
    text = controller.view.target.toPlainText()
    utf16 = text.encode("utf-16-le")
    assert utf16[controller.cursorStart * 2 :].decode("utf-16-le").startswith("sechs.")
    assert not warnings


def test_word_mode_follows_recognition_events(ui, monkeypatch):
    _, controller, _, _ = ui
    from teleprompter.asr.base import AsrResult
    from teleprompter.audio.pipeline import SpeechEvent

    monkeypatch.setattr(controller, "_start_recognition", lambda: None)
    controller.setSetting("mode", "word")
    controller.set_document(document("Heute beginnen wir mit einem kurzen Überblick über alles."))
    controller.play()
    generation = controller._generation
    controller._on_recognition_event(generation, SpeechEvent(True))
    controller._on_recognition_event(generation, AsrResult("heute beginnen wir mit".split(), True))
    assert controller.session.token == 4
    # Ereignisse einer beendeten Aufnahme werden verworfen.
    controller.pause()
    controller._on_recognition_event(generation, AsrResult("einem kurzen".split(), True))
    assert controller.session.token == 4


def test_stays_awake_only_while_playing(ui, monkeypatch):
    _, controller, _, _ = ui
    states = []
    monkeypatch.setattr(controller.adapter, "keep_awake", states.append)
    controller.setSetting("mode", "classic")
    controller.set_document(document("eins zwei drei vier"))
    controller.play()
    assert states[-1] is True
    controller.pause()
    assert states[-1] is False
    controller.setSetting("mode", "word")


def test_settings_change_keeps_position(ui):
    _, controller, _, _ = ui
    controller.set_document(document("eins zwei drei vier fünf sechs"))
    controller.seekToken(3)
    controller.setSetting("script_language", "en")
    controller.setSetting("speak_headings", True)
    controller.setSetting("font_size", 999)
    assert controller.session.token == 3 and controller.config.font_size == 160
    controller.setSetting("script_language", "de")
    controller.setSetting("speed_wps", "quatsch")
    assert controller.config.speed_wps > 0


def test_reloading_setting_while_playing_restarts(ui, monkeypatch):
    _, controller, _, _ = ui
    started = []
    monkeypatch.setattr(controller, "_start_recognition", lambda: started.append(True))
    controller.setSetting("mode", "word")
    controller.set_document(document("eins zwei drei vier fünf sechs"))
    controller.play()
    controller.setSetting("speak_headings", not controller.config.speak_headings)
    assert controller.session.playing and len(started) == 2
    controller.pause()


def test_remote_commands_need_active_session(ui):
    _, controller, _, _ = ui
    controller.set_document(document("alter text hier"))
    controller._on_remote_command({"type": "set_script", "value": "neu"})
    assert controller.session.document.blocks[0].text == "alter text hier"
    controller.startDirector("127.0.0.1", 5)
    try:
        controller._on_remote_command({"type": "set_script", "value": "Ganz neuer Text."})
        assert controller.script_text().strip() == "Ganz neuer Text."
        assert controller.snapshot()["after"] == "Ganz neuer Text."
    finally:
        controller.stopDirector()


def test_smoke_run_as_program(tmp_path):
    environment = dict(os.environ, TELEPROMPTER_HOME=str(tmp_path / "heim"),
                       PYTHONPATH=str(ROOT / "src"), QT_QPA_PLATFORM="offscreen")
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "teleprompter", "--smoke-test", str(tmp_path / "s")],
        env=environment, timeout=90, capture_output=True, text=True,
    )
    report = json.loads((tmp_path / "s" / "bericht.json").read_text(encoding="utf-8"))
    assert result.returncode == 0, report
    assert report["bestanden"] and report["schritte"]["position_nach_2_5s"] > 5
