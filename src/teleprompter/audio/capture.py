"""Mikrofonaufnahme über sounddevice/PortAudio mit Wiederverbindung."""

from __future__ import annotations

import threading
import time

from ..asr.base import SAMPLE_RATE
from .vad import FRAME_BYTES

BLOCK_FRAMES = FRAME_BYTES // 2
STALL_SECONDS = 2.5
BACKOFF = (0.5, 1.0, 2.0, 4.0, 5.0)


def _sounddevice():
    import sounddevice

    return sounddevice


def input_devices(backend=None) -> list[str]:
    """Namen der Eingabegeräte der Standard-Schnittstelle, ohne Dubletten."""
    sd = backend or _sounddevice()
    try:
        default_api = sd.default.hostapi
        names = [
            d["name"]
            for d in sd.query_devices()
            if d["max_input_channels"] > 0 and (default_api < 0 or d["hostapi"] == default_api)
        ]
    except Exception:
        return []
    return list(dict.fromkeys(names))


def _find_device(sd, name: str) -> int | None:
    if not name:
        return None
    matches = [
        (index, d)
        for index, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0 and d["name"] == name
    ]
    for index, device in matches:
        if device["hostapi"] == sd.default.hostapi:
            return index
    return matches[0][0] if matches else None


class MicrophoneCapture:
    """Liefert 16-kHz-Mono-Blöcke; überwacht den Strom und öffnet ihn neu."""

    def __init__(self, on_audio, on_status, device: str = "", backend=None) -> None:
        self.on_audio = on_audio
        self.on_status = on_status
        self.device = device
        self.overflows = 0
        self.restarts = 0
        self._backend = backend
        self._stream = None
        self._last_block = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._supervise, name="mikrofon", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)
        self._close()

    def _callback(self, data, frames, timing, status) -> None:
        if status and getattr(status, "input_overflow", False):
            self.overflows += 1
        self._last_block = time.monotonic()
        self.on_audio(bytes(data))

    def _open(self, sd) -> None:
        index = _find_device(sd, self.device)
        if self.device and index is None:
            self.on_status("fallback", f"Mikrofon „{self.device}“ fehlt – Standardgerät wird verwendet.")
        extra = None
        info = sd.query_devices(index, "input")
        if "WASAPI" in sd.query_hostapis(info["hostapi"])["name"]:
            # Windows rechnet auf 16 kHz um.
            extra = sd.WasapiSettings(auto_convert=True)
        stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_FRAMES,
            device=index,
            channels=1,
            dtype="int16",
            callback=self._callback,
            extra_settings=extra,
        )
        stream.start()
        self._stream = stream
        self._last_block = time.monotonic()
        self.on_status("open", info["name"])

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            for action in (stream.abort, stream.close):
                try:
                    action()
                except Exception:
                    pass

    def _supervise(self) -> None:
        try:
            sd = self._backend or _sounddevice()
        except (ImportError, OSError) as error:
            self.on_status("error", f"Audioschnittstelle nicht verfügbar: {error}")
            return
        attempt = 0
        while not self._stop.is_set():
            if self._stream is None:
                try:
                    if attempt and hasattr(sd, "_terminate"):
                        # Geräteliste neu einlesen (an-/abgesteckte Headsets).
                        sd._terminate()
                        sd._initialize()
                    self._open(sd)
                except Exception as error:
                    self.on_status("error", f"Mikrofon nicht verfügbar: {error}")
                    delay = BACKOFF[min(attempt, len(BACKOFF) - 1)]
                    attempt += 1
                    self._stop.wait(delay)
                    continue
            if self._stop.wait(0.25):
                break
            stalled = time.monotonic() - self._last_block > STALL_SECONDS
            if self._stream is not None and (stalled or not self._stream.active):
                self.on_status("reconnect", "Mikrofon unterbrochen – neuer Versuch.")
                self._close()
                self.restarts += 1
                attempt += 1
                self._stop.wait(BACKOFF[0])
            elif attempt and not stalled and time.monotonic() - self._last_block < 0.5:
                attempt = 0
        self._close()
