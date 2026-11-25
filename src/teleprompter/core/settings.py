"""Lokale Einstellungen als JSON im Benutzerprofil."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import paths
from .project import write_atomic

MODES = ("word", "classic", "voice")
DISPLAY_MODES = ("overlay", "floating", "fullscreen")
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class Settings:
    ui_language: str = "de"
    script_language: str = "de"
    mode: str = "word"
    display_mode: str = "floating"
    engine: str = "vosk"
    microphone: str = ""  # Gerätename; leer = Systemstandard
    speed_wps: float = 2.3
    font_size: int = 36
    font_family: str = ""
    line_width: float = 0.9  # Anteil der Fensterbreite
    line_spacing: float = 1.15
    reading_line: float = 0.28  # Lage der Lesemarke (Anteil der Höhe)
    background_color: str = "#101010"
    text_color: str = "#f4f4f4"
    spoken_color: str = "#6d6d6d"
    marker_color: str = "#37c2b4"
    opacity: float = 0.94
    mirrored: bool = False
    screen: str = ""
    overlay_offset_x: int = 0
    overlay_offset_y: int = 0
    overlay_width: int = 760
    overlay_height: int = 260
    floating_x: int = -1
    floating_y: int = -1
    floating_width: int = 900
    floating_height: int = 520
    click_through: bool = False
    exclude_from_capture: bool = True
    global_hotkeys: bool = False
    speak_headings: bool = False
    skip_hidden_slides: bool = True
    use_grammar: bool = False
    debug_log: bool = False
    debug_log_transcripts: bool = False
    first_run_done: bool = False

    def validated(self) -> "Settings":
        defaults = Settings()
        for spec in fields(self):
            value, default = getattr(self, spec.name), getattr(defaults, spec.name)
            if isinstance(default, bool):
                valid = isinstance(value, bool)
            elif isinstance(default, float):
                valid = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
            else:
                valid = type(value) is type(default)
            if not valid:
                setattr(self, spec.name, default)

        def clamp(name: str, low: float, high: float) -> None:
            value = min(max(getattr(self, name), low), high)
            setattr(self, name, type(getattr(defaults, name))(value))

        clamp("speed_wps", 0.5, 8.0)
        clamp("font_size", 12, 160)
        clamp("line_width", 0.3, 1.0)
        clamp("line_spacing", 1.0, 2.0)
        clamp("reading_line", 0.05, 0.8)
        clamp("opacity", 0.2, 1.0)
        clamp("overlay_width", 320, 4000)
        clamp("overlay_height", 120, 2000)
        clamp("floating_width", 320, 8000)
        clamp("floating_height", 160, 5000)
        clamp("overlay_offset_x", -8000, 8000)
        clamp("overlay_offset_y", -200, 4000)
        for name, allowed in (
            ("mode", MODES),
            ("display_mode", DISPLAY_MODES),
            ("ui_language", ("de", "en")),
            ("script_language", ("de", "en")),
            ("engine", ("vosk", "whisper")),
        ):
            if getattr(self, name) not in allowed:
                setattr(self, name, getattr(defaults, name))
        for name in ("background_color", "text_color", "spoken_color", "marker_color"):
            if not _COLOR_RE.match(getattr(self, name)):
                setattr(self, name, getattr(defaults, name))
        return self


def settings_path() -> Path:
    return paths.data_dir() / "settings.json"


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Settings)}
        return Settings(**{k: v for k, v in data.items() if k in known}).validated()
    except (OSError, ValueError, TypeError, AttributeError):
        return Settings()


def save(settings: Settings, path: Path | None = None) -> None:
    write_atomic(path or settings_path(), json.dumps(asdict(settings), indent=1, ensure_ascii=False))
