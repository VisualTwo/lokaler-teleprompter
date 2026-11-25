"""Zuordnung Dateiendung → Importer. Bibliotheken werden erst bei Bedarf geladen."""

from __future__ import annotations

import importlib
from pathlib import Path

from ..core import project
from ..core.cues import apply_cues
from ..core.model import Document
from .safety import DEFAULT_LIMITS, ImportFailure, check_file, check_text_length

FORMATS: dict[str, str] = {
    ".txt": "text",
    ".md": "markdown",
    ".markdown": "markdown",
    ".docx": "word",
    ".docm": "word",
    ".pptx": "powerpoint",
    ".pptm": "powerpoint",
    ".rtf": "rtf",
    ".pdf": "pdf",
    ".odt": "odt",
    ".vtt": "subtitles",
    ".srt": "subtitles",
    ".fountain": "fountain",
}
UNSUPPORTED = {
    ".doc": "Bitte in Word als .docx speichern.",
    ".ppt": "Bitte in PowerPoint als .pptx speichern.",
    ".key": "Bitte in Keynote als PowerPoint-Datei (.pptx) exportieren.",
    ".pages": "Bitte in Pages als Word-Datei (.docx) exportieren.",
    ".odp": "Bitte als PowerPoint-Datei (.pptx) exportieren.",
    ".fdx": "Final-Draft-Dateien bitte als Fountain oder PDF exportieren.",
}


def supported_suffixes() -> list[str]:
    return sorted(FORMATS) + [project.SUFFIX]


def load_in_process(path: Path | str, options: dict | None = None) -> Document:
    """Import ohne Prozessgrenze – für Tests und den Hilfsprozess selbst."""
    path = Path(path)
    options = options or {}
    check_file(path, DEFAULT_LIMITS)
    if path.name.lower().endswith(project.SUFFIX):
        try:
            return project.load(path)
        except project.ProjectError as error:
            raise ImportFailure("corrupt", str(error)) from error
    suffix = path.suffix.lower()
    if suffix in UNSUPPORTED:
        raise ImportFailure("unsupported", f"Format {suffix} wird nicht unterstützt. {UNSUPPORTED[suffix]}")
    module_name = FORMATS.get(suffix)
    if module_name is None:
        raise ImportFailure("unsupported", f"Format {suffix or '(ohne Endung)'} wird nicht unterstützt.")
    module = importlib.import_module(f".{module_name}", __package__)
    document = module.load(path, options)
    check_text_length(sum(len(b.text) for b in document.blocks))
    # Drehbücher und Untertitel bringen ihre eigene Struktur mit.
    if module_name not in ("fountain", "subtitles"):
        document.blocks = apply_cues(document.blocks)
    document.source_format = suffix.lstrip(".")
    document.title = document.title or path.stem
    document.language = "en" if options.get("language") == "en" else "de"
    if document.is_empty():
        raise ImportFailure(
            "no_text",
            "In der Datei wurde kein Skripttext gefunden. " + " ".join(document.notices),
        )
    return document
