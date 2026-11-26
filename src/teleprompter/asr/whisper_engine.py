"""whisper.cpp (Spur B) mit Commit-Schicht nach LocalAgreement (PLAN § 5.2).

Nur für Messungen (``scripts/measure.py``): In Phase 0 verfehlte die Spur die
Zielwerte für Deutsch, deshalb bietet die Anwendung sie nicht an.

Whisper streamt nicht von selbst. Der wachsende Audiopuffer wird in festen
Abständen neu transkribiert; bestätigt gilt der gemeinsame Anfang zweier
aufeinanderfolgender Hypothesen. Es wird nur eine lokale Modelldatei geladen:
``pywhispercpp`` würde bei einem Modell*namen* herunterladen, deshalb wird die
Datei vorher geprüft.
"""

from __future__ import annotations

from pathlib import Path

from .base import SAMPLE_RATE, AsrEngine, AsrResult, AsrUnavailable

BYTES_PER_SECOND = SAMPLE_RATE * 2
# Der Encoder rechnet ohne Begrenzung immer über 30 s (1500 Schritte, 50 je Sekunde).
CONTEXT_PER_SECOND = 50
CONTEXT_MARGIN = 128
CONTEXT_MINIMUM = 384
CONTEXT_FULL = 1500


def audio_context(seconds: float) -> int:
    """Encoder-Länge passend zum Puffer: spart auf CPUs den größten Teil der Zeit."""
    wanted = int(seconds * CONTEXT_PER_SECOND) + CONTEXT_MARGIN
    return min(max(wanted, CONTEXT_MINIMUM), CONTEXT_FULL)


class LocalAgreement:
    """Bestätigt Wörter, die zwei Hypothesen in Folge gleich sehen."""

    def __init__(self) -> None:
        self.committed = 0
        self._previous: list[str] = []

    def update(self, words: list[str]) -> int:
        agreed = 0
        for old, new in zip(self._previous, words):
            if old.casefold().strip(".,!?;:") != new.casefold().strip(".,!?;:"):
                break
            agreed += 1
        self._previous = list(words)
        self.committed = max(self.committed, agreed)
        return self.committed

    def reset(self) -> None:
        self.committed = 0
        self._previous = []


class WhisperEngine(AsrEngine):
    name = "whisper"

    def __init__(
        self,
        model_file: Path | str,
        language: str = "de",
        threads: int = 4,
        step_seconds: float = 1.0,
        max_buffer_seconds: float = 8.0,
        transcriber=None,
    ) -> None:
        if transcriber is None:
            path = Path(model_file)
            if not path.is_file():
                raise AsrUnavailable(f"Whisper-Modelldatei nicht gefunden: {path}")
            try:
                from pywhispercpp.model import Model
            except ImportError as error:
                raise AsrUnavailable(
                    "Das Zusatzpaket für Whisper (pywhispercpp) ist nicht installiert."
                ) from error
            import numpy

            model = Model(
                str(path.resolve()),
                n_threads=threads,
                language=language,
                print_progress=False,
                print_realtime=False,
                redirect_whispercpp_logs_to=None,
            )

            def transcriber(pcm: bytes) -> list[tuple[float, str]]:
                audio = numpy.frombuffer(pcm, dtype=numpy.int16).astype(numpy.float32) / 32768.0
                if len(audio) < SAMPLE_RATE * 1.1:  # whisper.cpp verlangt mindestens 1 s
                    audio = numpy.pad(audio, (0, int(SAMPLE_RATE * 1.1) - len(audio)))
                segments = model.transcribe(
                    audio, no_context=True, single_segment=False,
                    audio_ctx=audio_context(len(audio) / SAMPLE_RATE),
                )
                return [(segment.t1 / 100.0, segment.text) for segment in segments]

        self._transcribe = transcriber
        self.step_bytes = int(step_seconds * BYTES_PER_SECOND)
        self.max_bytes = int(max_buffer_seconds * BYTES_PER_SECOND)
        self._buffer = bytearray()
        self._since_run = 0
        self._agreement = LocalAgreement()

    def accept(self, pcm: bytes) -> AsrResult | None:
        self._buffer += pcm
        self._since_run += len(pcm)
        if self._since_run < self.step_bytes:
            return None
        self._since_run = 0
        segments = self._run()
        words = [w for _, text in segments for w in text.split()]
        self._agreement.update(words)
        if len(self._buffer) > self.max_bytes:
            return self._trim(segments, words)
        return AsrResult(words, False)

    def _run(self) -> list[tuple[float, str]]:
        segments = self._transcribe(bytes(self._buffer))
        # Reine Geräuschbeschreibungen („[Musik]“, „(Husten)“) verwerfen.
        return [
            (end, text) for end, text in segments
            if not text.strip().startswith(("[", "(", "*"))
        ]

    def _trim(self, segments, words) -> AsrResult:
        """Abgeschlossene Segmente festschreiben und aus dem Puffer entfernen."""
        done = segments[:-1] if len(segments) > 1 else segments
        cut = int(done[-1][0] * SAMPLE_RATE) * 2 if done else len(self._buffer)
        cut = min(max(cut, 0), len(self._buffer))
        if cut == 0:
            cut = len(self._buffer)
        final = [w for _, text in done for w in text.split()] or words
        del self._buffer[:cut]
        self._agreement.reset()
        return AsrResult(final, True)

    def finish(self) -> AsrResult | None:
        if len(self._buffer) < BYTES_PER_SECOND // 4:
            self.reset()
            return None
        words = [w for _, text in self._run() for w in text.split()]
        self.reset()
        return AsrResult(words, True)

    def reset(self) -> None:
        self._buffer.clear()
        self._since_run = 0
        self._agreement.reset()
