"""Sprachaktivitätserkennung (PLAN § 5.1).

``webrtcvad`` (MIT, WebRTC-BSD) statt Silero: kein ONNX-Laufzeitpaket und kein
weiteres Modell nötig (E5). Fehlt es, hilft ein Pegelvergleich weiter.
"""

from __future__ import annotations

from array import array
from collections import deque

from ..asr.base import SAMPLE_RATE

FRAME_MS = 30
FRAME_BYTES = SAMPLE_RATE * FRAME_MS // 1000 * 2


def level(frame: bytes) -> float:
    """Effektivwert zwischen 0 und 1."""
    samples = array("h")
    samples.frombytes(frame[: len(frame) // 2 * 2])
    if not samples:
        return 0.0
    return min(1.0, (sum(s * s for s in samples) / len(samples)) ** 0.5 / 32768.0)


class EnergyDetector:
    """Einfacher Ersatz mit mitlaufendem Grundrauschen."""

    def __init__(self) -> None:
        self._floor = 0.01

    def is_speech(self, frame: bytes) -> bool:
        value = level(frame)
        if value < self._floor:
            self._floor = value
        else:
            self._floor = min(self._floor * 1.002 + 1e-6, 0.05)
        return value > max(self._floor * 3.0, 0.008)


class WebRtcDetector:
    def __init__(self, aggressiveness: int = 2) -> None:
        import webrtcvad

        self._vad = webrtcvad.Vad(aggressiveness)

    def is_speech(self, frame: bytes) -> bool:
        return self._vad.is_speech(frame, SAMPLE_RATE)


def create_detector(aggressiveness: int = 2):
    try:
        return WebRtcDetector(aggressiveness)
    except ImportError:
        return EnergyDetector()


class SpeechGate:
    """Glättet Einzelentscheidungen: schnelles Öffnen, verzögertes Schließen."""

    def __init__(self, detector=None, onset_frames: int = 3, window: int = 5,
                 hangover_ms: int = 700) -> None:
        self.detector = detector or create_detector()
        self.onset_frames = onset_frames
        self._recent: deque[bool] = deque(maxlen=window)
        self.hangover_frames = max(1, hangover_ms // FRAME_MS)
        self._silence = 0
        self.open = False

    def process(self, frame: bytes) -> bool:
        speech = self.detector.is_speech(frame)
        self._recent.append(speech)
        if self.open:
            self._silence = 0 if speech else self._silence + 1
            if self._silence >= self.hangover_frames:
                self.open = False
                self._recent.clear()
        elif sum(self._recent) >= self.onset_frames:
            self.open = True
            self._silence = 0
        return self.open

    def reset(self) -> None:
        self._recent.clear()
        self._silence = 0
        self.open = False
