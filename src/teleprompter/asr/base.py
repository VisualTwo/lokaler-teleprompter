"""Schnittstelle der Erkennungs-Engines (PLAN § 3, ``AsrEngine``)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

SAMPLE_RATE = 16_000


class AsrUnavailable(RuntimeError):
    """Engine oder Modell fehlt; die Meldung ist für die Oberfläche gedacht."""


@dataclass(frozen=True)
class AsrResult:
    words: list[str]
    final: bool


class AsrEngine(ABC):
    name: str = ""

    @abstractmethod
    def accept(self, pcm: bytes) -> AsrResult | None:
        """16-kHz-Mono-PCM (int16) verarbeiten; ggf. Teil- oder Endergebnis."""

    @abstractmethod
    def finish(self) -> AsrResult | None:
        """Laufende Äußerung abschließen."""

    @abstractmethod
    def reset(self) -> None: ...

    def set_vocabulary(self, words: list[str] | None) -> None:
        """Optionaler Erkennungsbias; Standard: ignorieren."""

    def close(self) -> None: ...
