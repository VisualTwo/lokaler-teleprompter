"""Session-Steuerung für die drei Betriebsarten (H4), unabhängig von der UI.

Die Position ist ein gleitender Wert in *Token-Einheiten* des gerenderten
Dokuments: ``3.5`` liegt auf halbem Weg zwischen Token 3 und Token 4. Die
Anzeige interpoliert damit ruckfrei.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right

from ..tracking.tracker import Tracker, TrackerUpdate
from .model import Document, RenderedDocument

MIN_SPEED = 0.5
MAX_SPEED = 8.0


class PrompterSession:
    def __init__(
        self,
        document: Document,
        mode: str = "word",
        speed_wps: float = 2.3,
        speak_headings: bool = False,
    ) -> None:
        self.mode = mode
        self.speed_wps = speed_wps
        self.speak_headings = speak_headings
        self.playing = False
        self.load(document)

    def load(self, document: Document) -> None:
        self.document = document
        self.rendered: RenderedDocument = document.render(self.speak_headings)
        self.tracker = Tracker(self.rendered, document.language)
        self._spoken = [t.index for t in self.rendered.spoken_tokens()]
        # Erstes Token jedes Pausenblocks: dort hält der Classic-Modus.
        self._pauses: dict[int, float] = {}
        self._marker_tokens: list[tuple[int, str]] = []
        first_token_of_block: dict[int, int] = {}
        for token in self.rendered.tokens:
            first_token_of_block.setdefault(token.block, token.index)
        for index, block in enumerate(document.blocks):
            if index not in first_token_of_block:
                continue
            token = first_token_of_block[index]
            if block.kind in ("marker", "slide_break", "heading"):
                self._marker_tokens.append((token, block.text or block.kind))
            if block.kind == "pause":
                self._pauses[token] = float(block.meta.get("seconds", 2.0))
        self._pause_tokens = sorted(self._pauses)
        self.pause_remaining = 0.0
        self._done_pauses: set[int] = set()
        self.position = float(self._spoken[0]) if self._spoken else 0.0
        self.playing = False

    # ----- Position ---------------------------------------------------------

    @property
    def token(self) -> int:
        """Erstes noch nicht gelesenes Token."""
        return int(self.position)

    @property
    def spoken_index(self) -> int:
        return bisect_left(self._spoken, self.token)

    @property
    def progress(self) -> float:
        if not self._spoken:
            return 0.0
        return min(1.0, self.spoken_index / len(self._spoken))

    @property
    def finished(self) -> bool:
        return bool(self._spoken) and self.token >= len(self.rendered.tokens)

    @property
    def markers(self) -> list[tuple[int, str]]:
        return list(self._marker_tokens)

    def seek_token(self, token: int) -> None:
        token = min(max(int(token), 0), len(self.rendered.tokens))
        self.position = float(token)
        self.pause_remaining = 0.0
        self._done_pauses = {t for t in self._pauses if t < token}
        self.tracker.set_token(token)

    def step_words(self, count: int) -> None:
        if not self._spoken:
            return
        index = min(max(self.spoken_index + count, 0), len(self._spoken))
        target = self._spoken[index] if index < len(self._spoken) else len(self.rendered.tokens)
        self.seek_token(target)

    def step_sentence(self, direction: int) -> None:
        """Zum Anfang des vorherigen oder nächsten Satzes."""
        starts = self.sentence_starts()
        if not starts:
            return
        if direction < 0:
            index = bisect_left(starts, self.token) - 1
            self.seek_token(starts[max(index, 0)])
        else:
            index = bisect_right(starts, self.token)
            self.seek_token(starts[index] if index < len(starts) else len(self.rendered.tokens))

    def sentence_starts(self) -> list[int]:
        starts: list[int] = []
        new_sentence, block = True, -1
        for token in self.rendered.spoken_tokens():
            if new_sentence or token.block != block:
                starts.append(token.index)
            block = token.block
            new_sentence = token.text.rstrip("\"'”“»«)").endswith((".", "!", "?", "…"))
        return starts

    def next_marker(self) -> None:
        for token, _ in self._marker_tokens:
            if token > self.token:
                self.seek_token(token)
                return

    def previous_marker(self) -> None:
        for token, _ in reversed(self._marker_tokens):
            # Direkt hinter einer Marke springt „zurück“ zur vorherigen.
            if token < self.token - 2:
                self.seek_token(token)
                return
        self.seek_token(0)

    # ----- Betrieb ----------------------------------------------------------

    def set_speed(self, speed_wps: float) -> None:
        self.speed_wps = min(max(speed_wps, MIN_SPEED), MAX_SPEED)

    def play(self) -> None:
        if self.finished:
            self.seek_token(0)
        self.tracker.reset_hearing()
        self.playing = True

    def pause(self) -> None:
        self.playing = False

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    def tick(self, seconds: float, speaking: bool = False) -> bool:
        """Zeit fortschreiben (Classic und sprachaktiviert). ``True`` bei Bewegung."""
        if not self.playing or self.mode == "word" or seconds <= 0:
            return False
        if self.mode == "voice" and not speaking:
            return False
        before = self.position
        remaining = min(seconds, 1.0)
        end = len(self.rendered.tokens)
        while remaining > 1e-9 and self._spoken:
            if self.pause_remaining > 0:
                used = min(self.pause_remaining, remaining)
                self.pause_remaining -= used
                remaining -= used
                continue
            index = bisect_right(self._spoken, int(self.position))
            following = self._spoken[index] if index < len(self._spoken) else end
            previous = self._spoken[index - 1] if index else int(self.position)
            # Ein gesprochenes Wort je 1/Tempo Sekunden; Cues werden mitüberfahren.
            rate = self.speed_wps * max(following - previous, 1)
            stop = following
            if self.mode == "classic":
                ahead = bisect_right(self._pause_tokens, int(self.position))
                while ahead < len(self._pause_tokens) and self._pause_tokens[ahead] in self._done_pauses:
                    ahead += 1
                if ahead < len(self._pause_tokens):
                    stop = min(stop, self._pause_tokens[ahead])
            needed = max(stop - self.position, 0.0) / rate
            if needed > remaining:
                self.position += remaining * rate
                break
            remaining -= needed
            self.position = float(stop)
            if self.mode == "classic" and stop in self._pauses and stop not in self._done_pauses:
                self._done_pauses.add(stop)
                self.pause_remaining = self._pauses[stop]
            if stop >= end:
                self.playing = False
                break
        return self.position != before

    def hear(self, words: list[str], final: bool = False) -> TrackerUpdate | None:
        """Erkennungsergebnis im Wortverfolgungsmodus verarbeiten."""
        if not self.playing or self.mode != "word":
            return None
        update = self.tracker.update(words, final)
        if update.moved:
            self.position = float(update.token)
            if update.state == "done":
                self.playing = False
        return update
