"""Vosk (Spur A) über eine schmale ctypes-Anbindung an ``libvosk``.

Das Python-Paket ``vosk`` enthält eine Autodownload-Funktion und zieht beim
Import ``requests``, ``tqdm`` und weitere Pakete nach. Hier wird nur die
mitgelieferte Bibliothek geladen: Modelle kommen ausschließlich über einen
lokalen Pfad, ein Download-Code läuft gar nicht erst mit (H1, E5).
"""

from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import sys
import threading
from pathlib import Path

from .base import SAMPLE_RATE, AsrEngine, AsrResult, AsrUnavailable

_library = None
_library_lock = threading.Lock()
_model_cache: dict[str, int] = {}


def _library_directory() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen and (Path(frozen) / "vosk").is_dir():
        return Path(frozen) / "vosk"
    spec = importlib.util.find_spec("vosk")  # sucht nur, importiert nicht
    if spec is None or not spec.submodule_search_locations:
        raise AsrUnavailable("Die Vosk-Bibliothek ist nicht installiert.")
    return Path(list(spec.submodule_search_locations)[0])


def _load_library():
    global _library
    with _library_lock:
        if _library is not None:
            return _library
        directory = _library_directory()
        name = {"win32": "libvosk.dll", "darwin": "libvosk.dyld"}.get(sys.platform, "libvosk.so")
        path = directory / name
        if not path.is_file():
            raise AsrUnavailable(f"Vosk-Bibliothek fehlt: {path}")
        if sys.platform == "win32":
            os.add_dll_directory(str(directory))
        try:
            # Standardsuche mit vollem Pfad: Abhängigkeiten zuerst aus dem Bibliotheksordner,
            # nie aus dem PATH (dort liegen oft fremde ``libstdc++``-Fassungen).
            lib = ctypes.CDLL(str(path))
        except OSError as error:
            raise AsrUnavailable(f"Vosk-Bibliothek lässt sich nicht laden: {error}") from error
        p, s, i, f = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_float
        for function, result, arguments in (
            ("vosk_set_log_level", None, [i]),
            ("vosk_model_new", p, [s]),
            ("vosk_model_free", None, [p]),
            ("vosk_recognizer_new", p, [p, f]),
            ("vosk_recognizer_new_grm", p, [p, f, s]),
            ("vosk_recognizer_set_grm", None, [p, s]),
            ("vosk_recognizer_set_words", None, [p, i]),
            ("vosk_recognizer_accept_waveform", i, [p, s, i]),
            ("vosk_recognizer_result", s, [p]),
            ("vosk_recognizer_partial_result", s, [p]),
            ("vosk_recognizer_final_result", s, [p]),
            ("vosk_recognizer_reset", None, [p]),
            ("vosk_recognizer_free", None, [p]),
        ):
            entry = getattr(lib, function)
            entry.restype, entry.argtypes = result, arguments
        lib.vosk_set_log_level(-1)
        _library = lib
        return lib


def _load_model(lib, directory: Path) -> int:
    key = str(directory.resolve())
    if key not in _model_cache:
        if not (directory / "am").is_dir() and not (directory / "conf").is_dir():
            raise AsrUnavailable(f"Kein Vosk-Modell in {directory}")
        # Die Bibliothek erwartet den Pfad in der lokalen Kodierung.
        try:
            encoded = key.encode("mbcs" if sys.platform == "win32" else "utf-8")
        except UnicodeEncodeError as error:
            raise AsrUnavailable("Der Modellpfad enthält nicht darstellbare Zeichen.") from error
        model = lib.vosk_model_new(encoded)
        if not model:
            raise AsrUnavailable(f"Das Vosk-Modell in {directory} ist beschädigt oder unvollständig.")
        _model_cache[key] = model
    return _model_cache[key]


class VoskEngine(AsrEngine):
    name = "vosk"

    def __init__(self, model_directory: Path | str) -> None:
        directory = Path(model_directory)
        if not directory.is_dir():
            raise AsrUnavailable(f"Modellordner nicht gefunden: {directory}")
        self._lib = _load_library()
        model = _load_model(self._lib, directory)
        self._recognizer = self._lib.vosk_recognizer_new(model, float(SAMPLE_RATE))
        if not self._recognizer:
            raise AsrUnavailable("Vosk konnte nicht gestartet werden.")
        self._model = model
        self._last_partial: list[str] = []
        self._vocabulary: tuple[str, ...] | None = None
        self._wanted: tuple[str, ...] | None = None
        # Läuft gerade eine Äußerung? Dann darf die Grammatik nicht wechseln.
        self._running = False

    @staticmethod
    def _words(payload: bytes, key: str) -> list[str]:
        try:
            return json.loads(payload.decode("utf-8")).get(key, "").split()
        except (UnicodeDecodeError, ValueError):
            return []

    def accept(self, pcm: bytes) -> AsrResult | None:
        status = self._lib.vosk_recognizer_accept_waveform(self._recognizer, pcm, len(pcm))
        if status < 0:
            raise RuntimeError("Vosk konnte den Audioblock nicht verarbeiten.")
        if status:
            words = self._words(self._lib.vosk_recognizer_result(self._recognizer), "text")
            self._last_partial = []
            self._running = False
            self._apply_vocabulary()
            return AsrResult(words, True)
        self._running = True
        words = self._words(self._lib.vosk_recognizer_partial_result(self._recognizer), "partial")
        if words == self._last_partial:
            return None
        self._last_partial = words
        return AsrResult(words, False)

    def finish(self) -> AsrResult | None:
        words = self._words(self._lib.vosk_recognizer_final_result(self._recognizer), "text")
        had_partial = bool(self._last_partial)
        self._last_partial = []
        self._running = False
        self._apply_vocabulary()
        return AsrResult(words, True) if words or had_partial else None

    def reset(self) -> None:
        self._lib.vosk_recognizer_reset(self._recognizer)
        self._last_partial = []
        self._running = False
        self._apply_vocabulary()

    def set_vocabulary(self, words: list[str] | None) -> None:
        """Grammatik aus dem Skriptfenster plus ``[unk]`` (PLAN § 5.3 Nr. 7).

        Während einer Äußerung bricht ``libvosk`` beim Wechsel den Prozess ab;
        der Wunsch wird deshalb bis zur nächsten Äußerungsgrenze vorgemerkt.
        """
        self._wanted = tuple(words) if words else None
        if not self._running:
            self._apply_vocabulary()

    def _apply_vocabulary(self) -> None:
        if self._wanted == self._vocabulary:
            return
        if self._wanted is None:
            grammar = "[]"  # leere Liste hebt die Beschränkung auf
        else:
            grammar = json.dumps([" ".join(self._wanted), "[unk]"], ensure_ascii=False)
        self._lib.vosk_recognizer_set_grm(self._recognizer, grammar.encode("utf-8"))
        self._vocabulary = self._wanted

    def close(self) -> None:
        if self._recognizer:
            self._lib.vosk_recognizer_free(self._recognizer)
            self._recognizer = None
