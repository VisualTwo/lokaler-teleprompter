"""Wortverfolgung: Cursor im Skript anhand erkannter Wörter (PLAN § 5.3).

Das Skript wird in *Einheiten* zerlegt (ein gesprochenes Wort je Einheit). Die
letzten erkannten Wörter werden lokal gegen ein Fenster rund um den Cursor
ausgerichtet (Alignment mit Lücken). Vorwärts geht es nur, wenn die
Commit-Regel erfüllt ist; sonst bleibt der Cursor stehen und es wird weiter
zugehört.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..core.model import RenderedDocument
from .normalize import STOPWORDS, normalize_recognized, spoken_words


@dataclass(frozen=True)
class Unit:
    word: str
    token: int  # Token-Index im gerenderten Dokument
    weight: float  # Beitrag zur Ortsbestimmung


@dataclass(frozen=True)
class TrackerConfig:
    window_back: int = 10
    window_ahead: int = 40
    query_words: int = 8
    match_similarity: float = 0.74
    # Bis zu so vielen Einheiten gilt ein Vorrücken als „nah“ (3 Auslassungen + 1).
    near_advance: int = 5
    min_near_score: float = 1.0
    min_near_run: int = 2
    single_similarity: float = 0.9
    jump_min_run: int = 3
    jump_min_weight: float = 2.0
    jump_margin: float = 0.8
    back_min_run: int = 4
    back_min_similarity: float = 0.9
    back_confirmations: int = 2
    # Nach so vielen erkannten Wörtern ohne Fortschritt: ganzes Skript durchsuchen.
    lost_after_words: int = 9
    recovery_min_run: int = 4
    recovery_margin: float = 1.2
    distance_penalty: float = 0.04


@dataclass(frozen=True)
class Candidate:
    end: int  # Index der letzten getroffenen Einheit
    score: float
    run: int  # lückenlos getroffene Wörter am Ende
    run_weight: float
    last_similarity: float
    mean_similarity: float
    matched: int
    query_rest: int  # erkannte Wörter nach dem letzten Treffer


@dataclass(frozen=True)
class TrackerUpdate:
    moved: bool
    cursor: int  # nächste erwartete Einheit
    token: int  # erstes noch nicht gesprochenes Token
    state: str  # „following“, „searching“ oder „done“
    reason: str = ""


@dataclass(frozen=True)
class _Cell:
    score: float = 0.0
    run: int = 0
    run_weight: float = 0.0
    sim_sum: float = 0.0
    matched: int = 0
    last_sim: float = 0.0


_EMPTY = _Cell()
_GAP_UNIT = 0.35  # Skriptwort ausgelassen
_GAP_QUERY = 0.35  # zusätzliches Wort gesprochen oder falsch erkannt
_MISMATCH = 0.55


def build_units(rendered: RenderedDocument, lang: str) -> list[Unit]:
    stop = STOPWORDS.get(lang, frozenset())
    units: list[Unit] = []
    spoken = rendered.spoken_tokens()
    for position, token in enumerate(spoken):
        following = spoken[position + 1].text if position + 1 < len(spoken) else ""
        preceding = spoken[position - 1].text if position else ""
        for word in spoken_words(token.text, lang, following, preceding):
            if not word:
                continue
            if word in stop:
                weight = 0.45
            elif len(word) <= 3:
                weight = 0.7
            else:
                weight = 1.0
            units.append(Unit(word, token.index, weight))
    return units


class Tracker:
    def __init__(
        self,
        rendered: RenderedDocument,
        language: str = "de",
        config: TrackerConfig | None = None,
    ) -> None:
        self.language = language
        self.config = config or TrackerConfig()
        self.units = build_units(rendered, language)
        self.token_count = len(rendered.tokens)
        self._cache: dict[tuple[str, str], float] = {}
        self.cursor = 0
        self._final: deque[str] = deque(maxlen=self.config.query_words)
        self._partial: list[str] = []
        self._last_query: tuple[str, ...] = ()
        self._words_without_progress = 0
        self._partial_counted = 0
        self._back_pending: tuple[int, int] | None = None
        self.state = "following"

    # ----- Position ---------------------------------------------------------

    @property
    def token(self) -> int:
        if self.cursor >= len(self.units):
            return self.token_count
        return self.units[self.cursor].token

    def set_token(self, token: int) -> None:
        """Manueller Sprung; verwirft die bisher gehörten Wörter."""
        lo, hi = 0, len(self.units)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.units[mid].token < token:
                lo = mid + 1
            else:
                hi = mid
        self.cursor = lo
        self.reset_hearing()

    def reset_hearing(self) -> None:
        self._final.clear()
        self._partial = []
        self._last_query = ()
        self._words_without_progress = 0
        self._partial_counted = 0
        self._back_pending = None
        self.state = "following"

    def window_vocabulary(self) -> list[str]:
        """Wörter des aktuellen Fensters (für die optionale Vosk-Grammatik)."""
        lo = max(0, self.cursor - self.config.window_back)
        hi = min(len(self.units), self.cursor + self.config.window_ahead)
        return list(dict.fromkeys(u.word for u in self.units[lo:hi]))

    # ----- Erkennung --------------------------------------------------------

    def update(self, words: list[str], final: bool = False) -> TrackerUpdate:
        """Neues Teil- oder Endergebnis der laufenden Äußerung verarbeiten."""
        normalized = normalize_recognized(words, self.language)
        new_words = max(0, len(normalized) - self._partial_counted)
        self._partial_counted = max(self._partial_counted, len(normalized))
        if final:
            self._final.extend(normalized)
            self._partial = []
            self._partial_counted = 0
        else:
            self._partial = normalized
        query = tuple((list(self._final) + self._partial)[-self.config.query_words :])
        if not query or query == self._last_query or not self.units:
            return self._result(False, "unverändert")
        self._last_query = query
        self._words_without_progress += new_words
        return self._decide(query)

    def _result(self, moved: bool, reason: str) -> TrackerUpdate:
        if self.units and self.cursor >= len(self.units):
            self.state = "done"
        return TrackerUpdate(moved, self.cursor, self.token, self.state, reason)

    def _decide(self, query: tuple[str, ...]) -> TrackerUpdate:
        cfg = self.config
        lo = max(0, self.cursor - cfg.window_back)
        hi = min(len(self.units), self.cursor + cfg.window_ahead)
        candidates = self._align(query, lo, hi)

        forward = [c for c in candidates if c.end >= self.cursor]
        near = [c for c in forward if c.end + 1 - self.cursor <= cfg.near_advance]
        # Jede Regel prüft *alle* passenden Kandidaten: Ein älterer, hoch bewerteter
        # Treffer (Wörter von vorhin) darf frische Belege nicht verdecken.
        for candidate in sorted(near, key=self._priority, reverse=True):
            if self._near_ok(candidate):
                return self._commit(candidate.end + 1, "nah")

        far = [c for c in forward if c.end + 1 - self.cursor > cfg.near_advance]
        for candidate in sorted(far, key=self._priority, reverse=True):
            if self._jump_ok(candidate, candidates):
                return self._commit(candidate.end + 1, "sprung")

        backward = self._backward(candidates)
        if backward is not None:
            return backward

        if self._words_without_progress >= cfg.lost_after_words:
            self.state = "searching"
            recovered = self._recover(query)
            if recovered is not None:
                return recovered
        return self._result(False, "unsicher")

    def _commit(self, cursor: int, reason: str) -> TrackerUpdate:
        self.cursor = min(cursor, len(self.units))
        self._words_without_progress = 0
        self._back_pending = None
        self.state = "following"
        return self._result(True, reason)

    def _priority(self, candidate: Candidate) -> float:
        distance = abs(candidate.end - self.cursor)
        return (
            candidate.score
            - self.config.distance_penalty * min(distance, 40)
            - 0.4 * candidate.query_rest
        )

    def _best(self, candidates: list[Candidate]) -> Candidate | None:
        return max(candidates, key=self._priority, default=None)

    def _near_ok(self, c: Candidate) -> bool:
        cfg = self.config
        if c.query_rest > 1:
            return False
        advance = c.end + 1 - self.cursor
        if c.run >= cfg.min_near_run and c.score >= cfg.min_near_score:
            # Zwei reine Füllwörter reichen nicht für Auslassungen.
            return advance <= 2 or c.run_weight >= 1.4
        # Einwort-Treffer: nur direkt am Cursor und sehr genau.
        if c.last_similarity >= cfg.single_similarity and c.query_rest == 0:
            if advance == 1:
                return True
            return advance == 2 and self.units[c.end].weight >= 1.0 and len(self.units[c.end].word) >= 5
        return False

    def _jump_ok(self, c: Candidate, candidates: list[Candidate]) -> bool:
        cfg = self.config
        if c.query_rest > 0 or c.run < cfg.jump_min_run or c.run_weight < cfg.jump_min_weight:
            return False
        if c.mean_similarity < 0.82:
            return False
        return self._unambiguous(c, candidates, cfg.jump_margin)

    @staticmethod
    def _unambiguous(c: Candidate, candidates: list[Candidate], margin: float) -> bool:
        """Erklärt keine andere Stelle die *zuletzt gehörten* Wörter annähernd so gut?

        Verglichen wird die lückenlose Trefferfolge am Ende; ältere Wörter, die
        zur bisherigen Stelle passen, zählen nicht gegen einen Sprung.
        """
        others = [o.run_weight for o in candidates if abs(o.end - c.end) > 3 and o.query_rest == 0]
        return not others or c.run_weight - max(others) >= margin

    def _backward(self, candidates: list[Candidate]) -> TrackerUpdate | None:
        cfg = self.config
        behind = [
            c
            for c in candidates
            if c.end < self.cursor - 3
            and c.query_rest == 0
            and c.run >= cfg.back_min_run
            and c.run_weight >= cfg.jump_min_weight
            and c.mean_similarity >= cfg.back_min_similarity
        ]
        best = max(behind, key=lambda c: (c.score, c.end), default=None)
        if best is None or not self._unambiguous(best, candidates, cfg.jump_margin):
            self._back_pending = None
            return None
        # Verzögerung: derselbe Bereich muss sich beim Weitersprechen bestätigen.
        if self._back_pending and 0 <= best.end - self._back_pending[0] <= 3:
            count = self._back_pending[1] + 1
        else:
            count = 1
        self._back_pending = (best.end, count)
        if count >= cfg.back_confirmations:
            return self._commit(best.end + 1, "zurück")
        return None

    def _recover(self, query: tuple[str, ...]) -> TrackerUpdate | None:
        cfg = self.config
        candidates = self._align(query, 0, len(self.units))
        strong = [
            c
            for c in candidates
            if c.query_rest == 0
            and c.run >= cfg.recovery_min_run
            and c.run_weight >= cfg.jump_min_weight
            and c.mean_similarity >= 0.82
        ]
        best = max(strong, key=lambda c: c.score, default=None)
        if best is None or not self._unambiguous(best, candidates, cfg.recovery_margin):
            return None
        if best.end + 1 == self.cursor:
            return None
        return self._commit(best.end + 1, "wiedergefunden")

    # ----- Alignment --------------------------------------------------------

    def _similarity(self, heard: str, word: str) -> float:
        if heard == word:
            return 1.0
        key = (heard, word)
        cached = self._cache.get(key)
        if cached is None:
            shortest = min(len(heard), len(word))
            if shortest <= 2:
                cached = 0.0
            else:
                cached = fuzz.ratio(heard, word) / 100.0
                if shortest <= 3 and cached < 0.8:
                    cached = 0.0
                # Teilwort (laufende Erkennung, Beugungsendungen).
                if shortest >= 5 and (word.startswith(heard) or heard.startswith(word)):
                    cached = max(cached, 0.84)
            if len(self._cache) > 200_000:
                self._cache.clear()
            self._cache[key] = cached
        return cached

    def _joined_similarity(self, parts: tuple[str, ...], whole: str) -> float:
        """Zusammenziehung nur werten, wenn sie deutlich besser passt als jedes Teil.

        Ohne Teilwortbonus: Sonst zählte „guten“ schon als „guten morgen“.
        """
        score = fuzz.ratio("".join(parts), whole) / 100.0
        if score < 0.86:
            return 0.0
        alone = max(fuzz.ratio(part, whole) / 100.0 for part in parts)
        return score if score > alone + 0.02 else 0.0

    def _step(self, prev: _Cell, sim: float, weight: float, words: int) -> _Cell | None:
        if sim < self.config.match_similarity:
            return None
        gain = weight * (sim - 0.5) * 2.0
        return _Cell(
            score=prev.score + gain,
            run=prev.run + words,
            run_weight=prev.run_weight + weight,
            sim_sum=prev.sim_sum + sim,
            matched=prev.matched + 1,
            last_sim=sim,
        )

    def _align(self, query: tuple[str, ...], lo: int, hi: int) -> list[Candidate]:
        """Lokales Alignment; je Endeinheit der beste Kandidat."""
        m, n = len(query), hi - lo
        if m == 0 or n <= 0:
            return []
        units = self.units
        table = [[_EMPTY] * (n + 1) for _ in range(m + 1)]
        # Zellen, die genau mit einem Treffer enden: Endpunkte für Kandidaten.
        endings: dict[int, tuple[float, int, _Cell]] = {}
        for i in range(1, m + 1):
            heard = query[i - 1]
            for j in range(1, n + 1):
                unit = units[lo + j - 1]
                options: list[_Cell] = []
                match: _Cell | None = None

                sim = self._similarity(heard, unit.word)
                step = self._step(table[i - 1][j - 1], sim, unit.weight, 1)
                if step:
                    match = step
                else:
                    prev = table[i - 1][j - 1]
                    options.append(_Cell(prev.score - _MISMATCH * unit.weight, 0, 0.0,
                                         prev.sim_sum, prev.matched, 0.0))
                # Mehrere gehörte Wörter ergeben eine Einheit („zwei tausend sechs“).
                for count in (2, 3):
                    if i < count or len(unit.word) < 5 * (count - 1):
                        break
                    parts = query[i - count : i]
                    joined_sim = self._joined_similarity(parts, unit.word)
                    step = self._step(table[i - count][j - 1], joined_sim, unit.weight, count)
                    if step and (match is None or step.score > match.score):
                        match = step
                # Ein gehörtes Wort deckt zwei Einheiten ab („email“ für „E-Mail“).
                if j >= 2 and len(heard) >= 5:
                    first = units[lo + j - 2]
                    joined_sim = self._joined_similarity((first.word, unit.word), heard)
                    step = self._step(table[i - 1][j - 2], joined_sim,
                                      first.weight + unit.weight, 1)
                    if step and (match is None or step.score > match.score):
                        match = step

                if match:
                    options.append(match)
                    previous = endings.get(j)
                    rest = m - i
                    value = match.score - 0.4 * rest
                    if previous is None or value > previous[0]:
                        endings[j] = (value, rest, match)
                up, left = table[i - 1][j], table[i][j - 1]
                options.append(_Cell(up.score - _GAP_QUERY, 0, 0.0, up.sim_sum, up.matched, 0.0))
                options.append(
                    _Cell(left.score - _GAP_UNIT * unit.weight, 0, 0.0,
                          left.sim_sum, left.matched, 0.0)
                )
                best = max(options, key=lambda c: (c.score, c.run))
                table[i][j] = best if best.score > 0 else _EMPTY

        return [
            Candidate(
                end=lo + j - 1,
                score=cell.score,
                run=cell.run,
                run_weight=cell.run_weight,
                last_similarity=cell.last_sim,
                mean_similarity=cell.sim_sum / cell.matched,
                matched=cell.matched,
                query_rest=rest,
            )
            for j, (_, rest, cell) in endings.items()
            if cell.score > 0
        ]
