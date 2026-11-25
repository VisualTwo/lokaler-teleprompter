"""Bindeglied zwischen Oberfläche (QML) und Kern."""

from __future__ import annotations

import logging
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, QUrl, Property, Signal, Slot
from PySide6.QtGui import QGuiApplication

from .. import __version__
from ..asr import models
from ..asr.base import AsrResult, AsrUnavailable
from ..audio.capture import MicrophoneCapture, input_devices
from ..audio.pipeline import LevelEvent, RecognitionPipeline, SpeechEvent
from ..core import paths, project, settings as settings_module
from ..core.cues import apply_cues
from ..core.model import Document
from ..core.session import PrompterSession
from ..director.session import DirectorSession, lan_addresses
from ..importers import clipboard, runner
from ..importers.safety import ImportFailure
from ..importers.text import ENCODINGS, paragraphs
from ..platforms.base import CaptureStatus, get_adapter
from ..security.egress import policy
from . import i18n
from .document_view import DocumentView

log = logging.getLogger("teleprompter")

COLOR_SCHEMES = {
    "dark": ("#101010", "#f4f4f4", "#6d6d6d", "#37c2b4"),
    "black": ("#000000", "#ffffff", "#6a6a6a", "#00e5ff"),
    "yellow": ("#000000", "#ffe45c", "#7a6f35", "#7fd4ff"),
    "light": ("#fafafa", "#141414", "#9a9a9a", "#0b6e66"),
}
_RESTART_RECOGNITION = {"mode", "microphone", "engine", "script_language"}
_RERENDER = {"background_color", "text_color", "spoken_color", "marker_color", "line_spacing"}
_RELOAD_SESSION = {"speak_headings", "script_language"}


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, controller: "Controller") -> None:
        super().__init__()
        self.controller = controller

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            action = self.controller.adapter.hotkey_action(int(message))
            if action:
                QTimer.singleShot(0, lambda: self.controller.action(action))
                return True, 0
        return False, 0


class Controller(QObject):
    settingsChanged = Signal()
    stringsChanged = Signal()
    documentChanged = Signal()
    stateChanged = Signal()
    cursorChanged = Signal()
    levelChanged = Signal()
    captureChanged = Signal()
    devicesChanged = Signal()
    directorChanged = Signal()
    guardChanged = Signal()
    message = Signal(str, str)  # Überschrift, Text
    prompterRequested = Signal(bool)

    # Aus Hintergrund-Threads in den Oberflächen-Thread.
    _recognitionEvent = Signal(int, object)
    _recognitionStarted = Signal(int, object)
    _imported = Signal(object, object, str)
    _remoteCommand = Signal(object)
    _directorEnded = Signal(str)
    _modelInstalled = Signal(str, str)
    _blocked = Signal()

    def __init__(self, settings_file: Path | None = None, adapter=None, parent=None) -> None:
        super().__init__(parent)
        self.settings_file = settings_file
        self.config = settings_module.load(settings_file)
        self.adapter = adapter or get_adapter(sys.platform)
        self.session = PrompterSession(
            Document(), self.config.mode, self.config.speed_wps, self.config.speak_headings
        )
        self.view: DocumentView | None = None
        self._source: Path | None = None
        self._busy = False
        self._status = "status.ready"
        self._status_detail = ""
        self._speaking = False
        self._level = 0.0
        self._capture_status = CaptureStatus("off", "capture.waiting")
        self._devices: list[str] = []
        self._prompter_visible = False
        self._pipeline: RecognitionPipeline | None = None
        self._capture: MicrophoneCapture | None = None
        self._generation = 0
        self._director = None
        self._director_info: dict = {}
        self._snapshot: dict = {}
        self._script_export = ""
        self._hotkey_filter = None
        self._hotkey_window = 0
        self._hotkey_note = ""
        self._blocked_count = 0

        self._tick = QTimer(self, interval=16)
        self._tick.timeout.connect(self._on_tick)
        self._last_tick = 0.0
        self._save_timer = QTimer(self, singleShot=True, interval=600)
        self._save_timer.timeout.connect(self._save_settings)
        self._director_timer = QTimer(self, interval=1000)
        self._director_timer.timeout.connect(self._refresh_director)

        self._recognitionEvent.connect(self._on_recognition_event)
        self._recognitionStarted.connect(self._on_recognition_started)
        self._imported.connect(self._on_imported)
        self._remoteCommand.connect(self._on_remote_command)
        self._directorEnded.connect(self._on_director_ended)
        self._modelInstalled.connect(self._on_model_installed)
        self._blocked.connect(self._on_blocked)
        policy.listeners.append(lambda violation: self._blocked.emit())
        self._setup_logging()
        self.refreshDevices()
        self._update_snapshot()

    # ----- Eigenschaften für QML ---------------------------------------------

    def _tr(self, key: str) -> str:
        entry = i18n.STRINGS.get(key)
        return entry[1 if self.config.ui_language == "en" else 0] if entry else key

    t = Property("QVariantMap", lambda self: i18n.table(self.config.ui_language), notify=stringsChanged)
    settings = Property("QVariantMap", lambda self: asdict(self.config), notify=settingsChanged)
    version = Property(str, lambda self: __version__, constant=True)
    encodings = Property("QVariantList", lambda self: list(ENCODINGS), constant=True)

    hasDocument = Property(bool, lambda self: bool(self.session.document.blocks), notify=documentChanged)
    busy = Property(bool, lambda self: self._busy, notify=documentChanged)
    documentTitle = Property(str, lambda self: self.session.document.title, notify=documentChanged)
    documentInfo = Property(
        str,
        lambda self: (
            f"{self.session.document.source_format.upper()} · "
            f"{len(self.session.rendered.spoken_tokens())} {self._tr('words')}"
            if self.session.document.blocks else ""
        ),
        notify=documentChanged,
    )
    notices = Property("QVariantList", lambda self: list(self.session.document.notices), notify=documentChanged)
    canChooseEncoding = Property(
        bool,
        lambda self: bool(self._source) and self._source.suffix.lower() in
        (".txt", ".md", ".markdown", ".srt", ".vtt", ".fountain"),
        notify=documentChanged,
    )
    markers = Property(
        "QVariantList",
        lambda self: [{"token": t, "label": label} for t, label in self.session.markers],
        notify=documentChanged,
    )

    playing = Property(bool, lambda self: self.session.playing, notify=stateChanged)
    progress = Property(float, lambda self: self.session.progress, notify=cursorChanged)
    status = Property(
        str, lambda self: self._tr(self._status) + (f" – {self._status_detail}" if self._status_detail else ""),
        notify=stateChanged,
    )
    speaking = Property(bool, lambda self: self._speaking, notify=stateChanged)
    micLevel = Property(float, lambda self: self._level, notify=levelChanged)
    prompterVisible = Property(bool, lambda self: self._prompter_visible, notify=stateChanged)

    def _qt_position(self, token: int) -> int:
        tokens = self.session.rendered.tokens
        if not tokens or not self.view:
            return 0
        offset = tokens[token].start if token < len(tokens) else tokens[-1].end
        return self.view.map.to_qt(offset)

    cursorStart = Property(int, lambda self: self._qt_position(self.session.token), notify=cursorChanged)
    cursorNext = Property(int, lambda self: self._qt_position(self.session.token + 1), notify=cursorChanged)
    cursorFraction = Property(
        float, lambda self: self.session.position - self.session.token, notify=cursorChanged
    )

    captureText = Property(str, lambda self: self._tr(self._capture_status.message_key), notify=captureChanged)
    captureState = Property(str, lambda self: self._capture_status.state, notify=captureChanged)
    microphones = Property("QVariantList", lambda self: list(self._devices), notify=devicesChanged)
    microphoneDenied = Property(
        bool, lambda self: self.adapter.microphone_access() == "denied", notify=devicesChanged
    )
    hotkeyNote = Property(str, lambda self: self._hotkey_note, notify=settingsChanged)
    director = Property("QVariantMap", lambda self: dict(self._director_info), notify=directorChanged)
    lanAddresses = Property("QVariantList", lambda self: lan_addresses(), notify=devicesChanged)
    blockedCount = Property(int, lambda self: self._blocked_count, notify=guardChanged)

    # ----- Dokumente ---------------------------------------------------------

    @Slot(QUrl)
    def openFile(self, url: QUrl) -> None:
        if url.isLocalFile():
            self.open_path(Path(url.toLocalFile()))

    def open_path(self, path: Path, encoding: str = "") -> None:
        if self._busy:
            return
        self._busy = True
        self.documentChanged.emit()
        options = {
            "language": self.config.script_language,
            "skip_hidden_slides": self.config.skip_hidden_slides,
        }
        if encoding:
            options["encoding"] = encoding

        def work() -> None:
            try:
                self._imported.emit(runner.import_file(path, options), path, "")
            except ImportFailure as error:
                self._imported.emit(None, path, error.message)
            except Exception as error:
                log.error("Import: %s", type(error).__name__)
                self._imported.emit(None, path, str(error))

        threading.Thread(target=work, name="import", daemon=True).start()

    @Slot(str)
    def reopenWithEncoding(self, encoding: str) -> None:
        if self._source:
            self.open_path(self._source, encoding)

    def _on_imported(self, document, path, error: str) -> None:
        self._busy = False
        if document is None:
            self.documentChanged.emit()
            self.message.emit(self._tr("import.failed"), error)
            return
        self._source = path
        self.set_document(document)

    def set_document(self, document: Document) -> None:
        self.pause()
        document.language = self.config.script_language
        self.session.speak_headings = self.config.speak_headings
        self.session.load(document)
        self._script_export = project.export_text(document) if document.blocks else ""
        self._status, self._status_detail = "status.ready", ""
        self._render()
        self.documentChanged.emit()
        self.stateChanged.emit()
        self._cursor_changed()

    @Slot()
    def pasteClipboard(self) -> None:
        data = QGuiApplication.clipboard().mimeData()
        try:
            document = clipboard.from_clipboard(
                data.text() if data.hasText() else "", data.html() if data.hasHtml() else ""
            )
        except ImportFailure as error:
            self.message.emit(self._tr("import.failed"), error.message)
            return
        if document.is_empty():
            return
        self._source = None
        self.set_document(document)

    @Slot(QUrl)
    def saveProject(self, url: QUrl) -> None:
        path = Path(url.toLocalFile())
        if not path.name.lower().endswith(project.SUFFIX):
            path = path.with_name(path.name.removesuffix(".json") + project.SUFFIX)
        self._write(path, lambda: project.save(self.session.document, path))

    @Slot(QUrl)
    def exportFile(self, url: QUrl) -> None:
        path = Path(url.toLocalFile())
        if path.suffix.lower() not in (".md", ".txt"):
            path = path.with_name(path.name + ".txt")
        render = project.export_markdown if path.suffix.lower() == ".md" else project.export_text
        self._write(path, lambda: project.write_atomic(path, render(self.session.document)))

    def _write(self, path: Path, action) -> None:
        try:
            action()
        except OSError as error:
            self.message.emit(self._tr("error"), str(error))
            return
        self._status, self._status_detail = "saved", path.name
        self.stateChanged.emit()

    # ----- Anzeige -----------------------------------------------------------

    @Slot(QObject)
    def attachView(self, quick_document) -> None:
        self.view = DocumentView(quick_document)
        self._render()
        self._cursor_changed()

    def _render(self) -> None:
        if not self.view:
            return
        colors = {
            "background": self.config.background_color, "text": self.config.text_color,
            "spoken": self.config.spoken_color, "marker": self.config.marker_color,
        }
        self.view.render(self.session.document, self.session.rendered, colors, self.config.line_spacing)

    def _cursor_changed(self) -> None:
        if self.view:
            tokens = self.session.rendered.tokens
            token = self.session.token
            offset = tokens[token].start if token < len(tokens) else len(self.session.rendered.text)
            self.view.dim_until(offset if tokens else 0)
        self.cursorChanged.emit()
        self._update_snapshot()

    @Slot(int)
    def seekCharacter(self, qt_position: int) -> None:
        if self.view and self.session.rendered.tokens:
            offset = self.view.map.from_qt(qt_position)
            self._seek(self.session.rendered.token_at(offset))

    @Slot(str, result="QVariantMap")
    def prompterGeometry(self, screen_name: str) -> dict:
        """Lage des Prompterfensters im jeweiligen Anzeigemodus."""
        screens = QGuiApplication.screens()
        screen = next((s for s in screens if s.name() == screen_name), QGuiApplication.primaryScreen())
        config = self.config
        if config.display_mode == "fullscreen":
            area = screen.geometry()
            return {"x": area.x(), "y": area.y(), "width": area.width(), "height": area.height()}
        area = screen.availableGeometry()
        if config.display_mode == "overlay":
            width = min(config.overlay_width, area.width())
            height = min(config.overlay_height, area.height())
            x, y = self.adapter.camera_anchor(area.x(), area.y(), area.width(), width)
            x = min(max(x + config.overlay_offset_x, area.x()), area.x() + area.width() - width)
            y = min(max(y + config.overlay_offset_y, area.y()), area.y() + area.height() - height)
        else:
            width = min(config.floating_width, area.width())
            height = min(config.floating_height, area.height() - 40)
            x, y = config.floating_x, config.floating_y
            visible = any(s.availableGeometry().contains(x + 40, y + 10) for s in screens)
            if not visible:
                x = area.x() + (area.width() - width) // 2
                y = area.y() + max(40, (area.height() - height) // 2)
        return {"x": x, "y": y, "width": width, "height": height}

    @Slot(int, int, int, int)
    def rememberGeometry(self, x: int, y: int, width: int, height: int) -> None:
        if self.config.display_mode == "floating":
            values = {"floating_x": x, "floating_y": y, "floating_width": width, "floating_height": height}
        elif self.config.display_mode == "overlay":
            values = {"overlay_width": width, "overlay_height": height}
        else:
            return
        for name, value in values.items():
            setattr(self.config, name, value)
        self.config.validated()
        self._save_timer.start()
        self.settingsChanged.emit()

    @Slot(QObject)
    def applyWindow(self, window) -> None:
        """Nach jedem (Neu-)Anzeigen: Ausblendung setzen und Rückmeldung merken."""
        if window is None or not window.isVisible():
            return
        self._capture_status = self.adapter.set_capture_exclusion(
            int(window.winId()), self.config.exclude_from_capture
        )
        self.captureChanged.emit()

    @Slot(bool)
    def setPrompterVisible(self, visible: bool) -> None:
        if visible != self._prompter_visible:
            self._prompter_visible = visible
            if not visible:
                self._capture_status = CaptureStatus("off", "capture.waiting")
                self.captureChanged.emit()
            self.stateChanged.emit()

    @Slot()
    def showPrompter(self) -> None:
        self.prompterRequested.emit(True)

    # ----- Bedienung ---------------------------------------------------------

    @Slot(str)
    def action(self, name: str) -> None:
        config = self.config
        simple = {
            "toggle": self.toggle, "play": self.play, "pause": self.pause,
            "faster": lambda: self.setSetting("speed_wps", round(config.speed_wps + 0.2, 1)),
            "slower": lambda: self.setSetting("speed_wps", round(config.speed_wps - 0.2, 1)),
            "back": lambda: self._move(lambda: self.session.step_sentence(-1)),
            "forward": lambda: self._move(lambda: self.session.step_sentence(1)),
            "previous_marker": lambda: self._move(self.session.previous_marker),
            "next_marker": lambda: self._move(self.session.next_marker),
            "start": lambda: self._seek(0),
            "mirror": lambda: self.setSetting("mirrored", not config.mirrored),
            "bigger": lambda: self.setSetting("font_size", config.font_size + 2),
            "smaller": lambda: self.setSetting("font_size", config.font_size - 2),
            "click_through": lambda: self.setSetting("click_through", not config.click_through),
        }
        if name in simple:
            simple[name]()

    @Slot(int)
    def stepWords(self, count: int) -> None:
        self._move(lambda: self.session.step_words(count))

    @Slot(int)
    def seekToken(self, token: int) -> None:
        self._seek(token)

    def _seek(self, token: int) -> None:
        self._move(lambda: self.session.seek_token(token))

    def _move(self, action) -> None:
        action()
        if self._pipeline:
            self._pipeline.reset()
            self._update_vocabulary()
        self._cursor_changed()

    @Slot()
    def toggle(self) -> None:
        self.pause() if self.session.playing else self.play()

    @Slot()
    def play(self) -> None:
        if not self.session.document.blocks or self.session.playing:
            return
        if not self._prompter_visible:
            self.prompterRequested.emit(True)
        self.session.set_speed(self.config.speed_wps)
        self.session.play()
        self._cursor_changed()
        if self.config.mode in ("word", "voice"):
            self._start_recognition()
        if self.config.mode in ("classic", "voice"):
            self._last_tick = time.monotonic()
            self._tick.start()
        if self.config.mode == "classic":
            self._status, self._status_detail = "status.ready", ""
        self.stateChanged.emit()
        self._update_snapshot()

    @Slot()
    def pause(self) -> None:
        was = self.session.playing
        self.session.pause()
        self._tick.stop()
        self._stop_recognition()
        if was:
            self._status, self._status_detail = "status.ready", ""
        self.stateChanged.emit()
        self._update_snapshot()

    def _on_tick(self) -> None:
        now = time.monotonic()
        elapsed, self._last_tick = now - self._last_tick, now
        if self.session.tick(elapsed, self._speaking):
            self._cursor_changed()
        if not self.session.playing:
            self._status, self._status_detail = "status.done", ""
            self.pause()

    # ----- Spracherkennung ---------------------------------------------------

    def _start_recognition(self) -> None:
        self._stop_recognition()
        generation = self._generation
        mode, engine_name = self.config.mode, self.config.engine
        language, microphone = self.config.script_language, self.config.microphone
        self._status, self._status_detail = "status.starting", ""

        def work() -> None:
            engine = None
            try:
                if mode == "word":
                    engine = self._create_engine(engine_name, language)
                self._recognitionStarted.emit(generation, (engine, microphone))
            except AsrUnavailable as error:
                self._recognitionStarted.emit(generation, str(error))
            except Exception as error:
                log.exception("Erkennung konnte nicht starten")
                self._recognitionStarted.emit(generation, str(error))

        threading.Thread(target=work, name="erkennung-start", daemon=True).start()

    def _create_engine(self, name: str, language: str):
        model = models.find_model(name, language)
        if model is None:
            raise AsrUnavailable(self._tr("model.missing"))
        if name == "whisper":
            from ..asr.whisper_engine import WhisperEngine

            return WhisperEngine(model, language)
        from ..asr.vosk_engine import VoskEngine

        return VoskEngine(model)

    def _on_recognition_started(self, generation: int, payload) -> None:
        current = generation == self._generation and self.session.playing
        if isinstance(payload, str):
            if current:
                self.pause()
                self.message.emit(self._tr("error"), payload)
            return
        engine, microphone = payload
        if not current:
            if engine:
                engine.close()
            return
        if engine and self.config.use_grammar:
            engine.set_vocabulary(self.session.tracker.window_vocabulary())
        self._pipeline = RecognitionPipeline(
            engine,
            lambda event: self._recognitionEvent.emit(generation, event),
            lambda text: self._recognitionEvent.emit(generation, ("error", text)),
        )
        self._pipeline.start()
        self._capture = MicrophoneCapture(
            self._pipeline.push,
            lambda state, text: self._recognitionEvent.emit(generation, (state, text)),
            microphone,
        )
        self._capture.start()

    def _stop_recognition(self) -> None:
        self._generation += 1
        capture, self._capture = self._capture, None
        pipeline, self._pipeline = self._pipeline, None
        if capture:
            capture.stop()
        if pipeline:
            pipeline.stop()
        self._speaking, self._level = False, 0.0
        self.levelChanged.emit()

    def _update_vocabulary(self) -> None:
        if self._pipeline and self.config.use_grammar and self.config.mode == "word":
            self._pipeline.set_vocabulary(self.session.tracker.window_vocabulary())

    def _listening_status(self) -> str:
        if self.config.mode == "voice":
            return "status.speaking" if self._speaking else "status.silent"
        if self.session.tracker.state == "searching":
            return "status.searching"
        return "status.listening"

    def _on_recognition_event(self, generation: int, event) -> None:
        if generation != self._generation:
            return
        if isinstance(event, LevelEvent):
            self._level = min(1.0, event.level * 6)
            self.levelChanged.emit()
            return
        if isinstance(event, SpeechEvent):
            self._speaking = event.speaking
        elif isinstance(event, AsrResult):
            if self.config.debug_log and self.config.debug_log_transcripts:
                log.info("gehört%s: %s", " (fertig)" if event.final else "", " ".join(event.words))
            update = self.session.hear(event.words, event.final)
            if update and update.moved:
                self._cursor_changed()
                self._update_vocabulary()
                if update.state == "done":
                    self._status, self._status_detail = "status.done", ""
                    self.pause()
                    return
        else:
            state, text = event
            log.info("Mikrofon/Erkennung: %s %s", state, text)
            if state == "open":
                self._status_detail = text
            else:
                self._status, self._status_detail = "error", text
                self.stateChanged.emit()
                return
        status = self._listening_status()
        if status != self._status or isinstance(event, (SpeechEvent, tuple)):
            self._status = status
            self.stateChanged.emit()

    # ----- Einstellungen -----------------------------------------------------

    @Slot(str, "QVariant")
    def setSetting(self, name: str, value) -> None:
        if not hasattr(self.config, name):
            return
        current = getattr(self.config, name)
        try:
            if isinstance(current, bool):
                value = bool(value)
            elif isinstance(current, int):
                value = int(round(float(value)))
            elif isinstance(current, float):
                value = float(value)
            else:
                value = str(value)
        except (TypeError, ValueError):
            return
        if value == current:
            return
        setattr(self.config, name, value)
        self.config.validated()
        if getattr(self.config, name) == current:
            self.settingsChanged.emit()
            return
        self._apply_setting(name)
        self._save_timer.start()
        self.settingsChanged.emit()

    def _apply_setting(self, name: str) -> None:
        config = self.config
        was_playing = self.session.playing
        if name == "speed_wps":
            self.session.set_speed(config.speed_wps)
        if name in _RESTART_RECOGNITION and was_playing:
            self.pause()
        if name == "mode":
            self.session.mode = config.mode
        if name in _RELOAD_SESSION:
            token = self.session.token
            self.session.speak_headings = config.speak_headings
            self.session.document.language = config.script_language
            self.session.load(self.session.document)
            self.session.seek_token(token)
            self.documentChanged.emit()
        if name in _RERENDER or name in _RELOAD_SESSION:
            self._render()
            self._cursor_changed()
        if name == "ui_language":
            self.stringsChanged.emit()
            self.documentChanged.emit()
            self.stateChanged.emit()
            self.captureChanged.emit()
        if name == "global_hotkeys":
            self._apply_hotkeys()
        if name in ("debug_log", "debug_log_transcripts"):
            self._setup_logging()
        if name in _RESTART_RECOGNITION and was_playing:
            self.play()
        self._update_snapshot()

    @Slot(str)
    def setColorScheme(self, name: str) -> None:
        if name not in COLOR_SCHEMES:
            return
        names = ("background_color", "text_color", "spoken_color", "marker_color")
        for key, value in zip(names, COLOR_SCHEMES[name]):
            setattr(self.config, key, value)
        self._render()
        self._cursor_changed()
        self._save_timer.start()
        self.settingsChanged.emit()

    def _save_settings(self) -> None:
        try:
            settings_module.save(self.config, self.settings_file)
        except OSError as error:
            log.error("Einstellungen nicht gespeichert: %s", error)

    def _setup_logging(self) -> None:
        """Optionales Protokoll im Benutzerprofil; Skripttexte stehen nie darin."""
        for handler in list(log.handlers):
            log.removeHandler(handler)
            handler.close()
        log.propagate = False
        if not self.config.debug_log:
            log.addHandler(logging.NullHandler())
            return
        folder = paths.data_dir() / "logs"
        folder.mkdir(exist_ok=True)
        handler = logging.FileHandler(folder / "debug.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)

    # ----- Mikrofon, Modelle, Kürzel -------------------------------------------

    @Slot()
    def refreshDevices(self) -> None:
        try:
            self._devices = input_devices()
        except (ImportError, OSError):
            self._devices = []
        self.devicesChanged.emit()

    @Slot()
    def openMicrophoneSettings(self) -> None:
        self.adapter.open_microphone_settings()

    @Slot(QUrl)
    def installModel(self, url: QUrl) -> None:
        package = Path(url.toLocalFile())

        def work() -> None:
            try:
                self._modelInstalled.emit(models.install(package).name, "")
            except Exception as error:
                self._modelInstalled.emit("", str(error))

        threading.Thread(target=work, name="modell", daemon=True).start()

    def _on_model_installed(self, name: str, error: str) -> None:
        if error:
            self.message.emit(self._tr("error"), error)
        else:
            self.message.emit(self._tr("model.install"), self._tr("model.installed") + name)

    def set_hotkey_window(self, window_id: int) -> None:
        self._hotkey_window = window_id
        self._apply_hotkeys()

    def _apply_hotkeys(self) -> None:
        if not hasattr(self.adapter, "register_hotkeys") or not self._hotkey_window:
            return
        self._hotkey_note = ""
        if self.config.global_hotkeys:
            if self._hotkey_filter is None:
                self._hotkey_filter = _HotkeyFilter(self)
                QGuiApplication.instance().installNativeEventFilter(self._hotkey_filter)
            failed = self.adapter.register_hotkeys(self._hotkey_window)
            if failed:
                self._hotkey_note = self._tr("hotkeys.failed") + ", ".join(failed)
        else:
            self.adapter.unregister_hotkeys(self._hotkey_window)

    def _on_blocked(self) -> None:
        self._blocked_count += 1
        violation = policy.violations[-1]
        log.warning("Netzzugriff gesperrt: %s %s", violation.event, violation.target)
        self.guardChanged.emit()

    # ----- Director ----------------------------------------------------------

    @Slot(str, int)
    def startDirector(self, host: str, minutes: int) -> None:
        if self._director:
            return
        try:
            from ..director.server import DirectorServer

            session = DirectorSession(host, minutes * 60, paths.data_dir() / "director.log")
            server = DirectorServer(session, self, on_ended=self._directorEnded.emit)
            server.start()
        except (OSError, ValueError, ImportError) as error:
            self.message.emit(self._tr("error"), str(error))
            return
        self._director = server
        self._update_snapshot()
        self._director_matrix = self._qr_matrix(session.link)
        self._director_timer.start()
        self._refresh_director()

    @staticmethod
    def _qr_matrix(text: str) -> list[str]:
        import qrcode

        code = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
        code.add_data(text)
        code.make(fit=True)
        return ["".join("1" if cell else "0" for cell in row) for row in code.get_matrix()]

    def _refresh_director(self) -> None:
        server = self._director
        if not server:
            return
        session = server.session
        minutes, seconds = divmod(session.remaining, 60)
        self._director_info = {
            "active": session.active, "lan": session.lan, "link": session.link,
            "matrix": self._director_matrix, "connected": session.connected,
            "device": f"{session.device_ip} ({session.device_agent[:60]})" if session.connected else "",
            "remaining": f"{minutes}:{seconds:02d}",
            "log": [
                " · ".join(str(v) for k, v in entry.items() if v) for entry in session.events[-8:]
            ],
        }
        self.directorChanged.emit()

    @Slot()
    def stopDirector(self) -> None:
        if self._director:
            self._director.stop("am Teleprompter beendet")

    @Slot()
    def copyDirectorLink(self) -> None:
        if self._director:
            QGuiApplication.clipboard().setText(self._director.session.link)

    def _on_director_ended(self, reason: str) -> None:
        server, self._director = self._director, None
        self._director_timer.stop()
        entries = self._director_info.get("log", [])
        if server:
            entries = [" · ".join(str(v) for v in e.values() if v) for e in server.session.events[-8:]]
        self._director_info = {"active": False, "log": entries}
        self.directorChanged.emit()

    # Schnittstelle DirectorBackend – Aufrufe kommen aus dem Server-Thread.
    def snapshot(self) -> dict:
        return self._snapshot

    def script_text(self) -> str:
        return self._script_export

    def command(self, command: dict) -> None:
        self._remoteCommand.emit(command)

    def _update_snapshot(self) -> None:
        """Zustand für die Fernsteuerung; nur während einer Sitzung nötig."""
        if not self._director:
            return
        session = self.session
        rendered = session.rendered
        token = session.token
        words = rendered.tokens
        self._snapshot = {
            "title": session.document.title,
            "playing": session.playing,
            "mode": self.config.mode,
            "speed": round(self.config.speed_wps, 1),
            "progress": round(session.progress, 4),
            "token": token,
            "markers": [[t, label[:80]] for t, label in session.markers],
            "before": " ".join(t.text for t in words[max(token - 12, 0) : token]),
            "after": " ".join(t.text for t in words[token : token + 18]),
            "lang": self.config.ui_language,
        }

    def _on_remote_command(self, command: dict) -> None:
        if not self._director or not self._director.session.active:
            return
        kind, value = command["type"], command.get("value")
        if kind in ("play", "pause", "toggle"):
            self.action(kind)
        elif kind == "speed":
            self.setSetting("speed_wps", value)
        elif kind == "mode":
            self.setSetting("mode", value)
        elif kind == "seek":
            self._seek(value)
        elif kind == "step":
            self.stepWords(value)
        elif kind == "sentence":
            self.action("forward" if value > 0 else "back")
        elif kind == "marker":
            self.action("next_marker" if value > 0 else "previous_marker")
        elif kind == "set_script":
            document = Document(
                blocks=apply_cues(paragraphs(value)),
                title=self.session.document.title or "Director",
                source_format="director",
            )
            if not document.is_empty():
                token = self.session.token
                self._source = None
                self.set_document(document)
                self._seek(min(token, len(self.session.rendered.tokens)))
        elif kind == "end":
            self._director.stop("vom Gerät beendet")

    # ----- Ende --------------------------------------------------------------

    @Slot()
    def shutdown(self) -> None:
        self.pause()
        if self._director:
            self._director.stop("Programmende")
        if self._hotkey_window and hasattr(self.adapter, "unregister_hotkeys"):
            self.adapter.unregister_hotkeys(self._hotkey_window)
        self._save_timer.stop()
        self._save_settings()
