"""Mikrofonblöcke → Sprachtor → Erkennung, in einem eigenen Thread."""

from __future__ import annotations

import queue
import threading
from collections import deque
from dataclasses import dataclass

from ..asr.base import AsrEngine, AsrResult
from .vad import FRAME_BYTES, FRAME_MS, SpeechGate, level

# Vorlauf, damit der Wortanfang nicht am Sprachtor hängen bleibt.
PREROLL_MS = 300
CHUNK_MS = 90
MAX_BACKLOG_BLOCKS = 200


@dataclass(frozen=True)
class SpeechEvent:
    speaking: bool


@dataclass(frozen=True)
class LevelEvent:
    level: float


class Processor:
    """Zustandsmaschine ohne Thread – auch für Messungen und Tests."""

    def __init__(self, engine: AsrEngine | None, gate: SpeechGate | None = None) -> None:
        self.engine = engine
        self.gate = gate or SpeechGate()
        self._rest = bytearray()
        self._preroll: deque[bytes] = deque(maxlen=PREROLL_MS // FRAME_MS)
        self._chunk = bytearray()
        self._speaking = False
        self._frames = 0

    def feed(self, pcm: bytes) -> list:
        events: list = []
        self._rest += pcm
        while len(self._rest) >= FRAME_BYTES:
            frame = bytes(self._rest[:FRAME_BYTES])
            del self._rest[:FRAME_BYTES]
            self._frames += 1
            if self._frames % 4 == 0:
                events.append(LevelEvent(level(frame)))
            is_open = self.gate.process(frame)
            if is_open and not self._speaking:
                self._speaking = True
                events.append(SpeechEvent(True))
                self._chunk += b"".join(self._preroll)
                self._preroll.clear()
            if self._speaking:
                self._chunk += frame
                if len(self._chunk) >= FRAME_BYTES * (CHUNK_MS // FRAME_MS) or not is_open:
                    self._recognize(events)
                if not is_open:
                    self._speaking = False
                    result = self.engine.finish() if self.engine else None
                    if result:
                        events.append(result)
                    events.append(SpeechEvent(False))
            else:
                self._preroll.append(frame)
        return events

    def _recognize(self, events: list) -> None:
        chunk = bytes(self._chunk)
        self._chunk.clear()
        if self.engine and chunk:
            result: AsrResult | None = self.engine.accept(chunk)
            if result:
                events.append(result)

    def reset(self) -> None:
        self._rest.clear()
        self._preroll.clear()
        self._chunk.clear()
        self._speaking = False
        self.gate.reset()
        if self.engine:
            self.engine.reset()


class RecognitionPipeline:
    """Verarbeitet Blöcke im Hintergrund und meldet Ereignisse per Rückruf."""

    def __init__(self, engine: AsrEngine | None, on_event, on_error,
                 gate: SpeechGate | None = None) -> None:
        self.processor = Processor(engine, gate)
        self.on_event = on_event
        self.on_error = on_error
        self.dropped_blocks = 0
        self._queue: queue.Queue = queue.Queue(maxsize=MAX_BACKLOG_BLOCKS)
        self._commands: queue.SimpleQueue = queue.SimpleQueue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="erkennung", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def push(self, pcm: bytes) -> None:
        """Aus dem Audio-Callback: nie blockieren."""
        while True:
            try:
                self._queue.put_nowait(pcm)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                    self.dropped_blocks += 1
                except queue.Empty:
                    pass

    def set_vocabulary(self, words: list[str] | None) -> None:
        self._commands.put(("vocabulary", words))

    def reset(self) -> None:
        self._commands.put(("reset", None))

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)
        if self.processor.engine and not self._thread.is_alive():
            self.processor.engine.close()

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            try:
                while not self._commands.empty():
                    name, value = self._commands.get()
                    if name == "reset":
                        while not self._queue.empty():
                            self._queue.get_nowait()
                        self.processor.reset()
                    elif self.processor.engine:
                        self.processor.engine.set_vocabulary(value)
                try:
                    block = self._queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                for event in self.processor.feed(block):
                    self.on_event(event)
                failures = 0
            except Exception as error:  # Erkennung darf die Anzeige nie mitreißen
                failures += 1
                self.on_error(f"Spracherkennung: {error}")
                if failures >= 5:
                    return
