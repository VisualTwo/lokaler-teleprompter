"""Kanonisches Dokumentmodell (PLAN § 3.1).

Ein Dokument besteht aus semantischen Blöcken mit Inline-Auszeichnungen. Für
Anzeige und Wortverfolgung wird es in *einen* Text gerendert; jedes Token
behält seinen Zeichenoffset in genau diesem Text, damit Cursor und Anzeige
deckungsgleich bleiben.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

BLOCK_KINDS = ("heading", "paragraph", "cue", "pause", "slide_break", "marker")
SPAN_STYLES = ("bold", "italic", "underline", "color", "highlight", "cue")

BLOCK_SEPARATOR = "\n\n"

# Mehrteilige Abkürzungen müssen als *ein* Token erhalten bleiben.
_TOKEN_RE = re.compile(
    r"(?<!\w)(?:[zZ]\.[ \xa0\u202f]?B\.|[dD]\.[ \xa0\u202f]?h\.|[uU]\.[ \xa0\u202f]?a\."
    r"|[zZ]\.[ \xa0\u202f]?T\.|[uU]\.[ \xa0\u202f]?U\.|[iI]\.[ \xa0\u202f]?d\.[ \xa0\u202f]?R\.)"
    r"|\S+"
)


@dataclass(frozen=True)
class Span:
    """Auszeichnung innerhalb eines Blocks; Offsets relativ zum Blocktext."""

    start: int
    end: int
    style: str
    value: str | None = None


@dataclass
class Block:
    kind: str
    text: str = ""
    spans: list[Span] = field(default_factory=list)
    level: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in BLOCK_KINDS:
            raise ValueError(f"Unbekannte Blockart: {self.kind}")

    def display_text(self) -> str:
        """Text, wie er im Prompter erscheint."""
        if self.kind == "cue":
            return f"[{self.text}]"
        if self.kind == "pause":
            return f"‖ {self.text or 'Pause'}"
        if self.kind == "marker":
            return f"▶ {self.text or 'Marke'}"
        if self.kind == "slide_break":
            return f"— {self.text or 'Folie'} —"
        return self.text

    @property
    def display_prefix(self) -> int:
        """Zeichen, die ``display_text`` dem Blocktext voranstellt."""
        return {"cue": 1, "pause": 2, "marker": 2, "slide_break": 2}.get(self.kind, 0)


@dataclass(frozen=True)
class Token:
    index: int
    start: int
    end: int
    text: str
    block: int
    spoken: bool


@dataclass
class RenderedDocument:
    text: str
    block_ranges: list[tuple[int, int]]
    tokens: list[Token]

    def spoken_tokens(self) -> list[Token]:
        return [t for t in self.tokens if t.spoken]

    def token_at(self, offset: int) -> int:
        """Index des ersten Tokens, das bei oder nach ``offset`` endet."""
        lo, hi = 0, len(self.tokens)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.tokens[mid].end <= offset:
                lo = mid + 1
            else:
                hi = mid
        return min(lo, max(len(self.tokens) - 1, 0))


@dataclass
class Document:
    blocks: list[Block] = field(default_factory=list)
    title: str = ""
    source_format: str = ""
    language: str = "de"
    # Hinweise zu Verlusten und Besonderheiten beim Import (Fidelity).
    notices: list[str] = field(default_factory=list)

    def render(self, speak_headings: bool = False) -> RenderedDocument:
        parts: list[str] = []
        ranges: list[tuple[int, int]] = []
        tokens: list[Token] = []
        pos = 0
        for block_index, block in enumerate(self.blocks):
            shown = block.display_text()
            if parts:
                pos += len(BLOCK_SEPARATOR)
            start = pos
            parts.append(shown)
            pos += len(shown)
            ranges.append((start, pos))

            block_spoken = block.kind == "paragraph" or (block.kind == "heading" and speak_headings)
            prefix = block.display_prefix
            cue_spans = [
                (s.start + prefix + start, s.end + prefix + start)
                for s in block.spans
                if s.style == "cue"
            ]
            for match in _TOKEN_RE.finditer(shown):
                t_start, t_end = start + match.start(), start + match.end()
                in_cue = any(t_start < c_end and t_end > c_start for c_start, c_end in cue_spans)
                # Reine Satzzeichen (Gedankenstrich u. ä.) werden nie gesprochen.
                has_content = any(ch.isalnum() or ch in "%&§€$" for ch in match.group())
                tokens.append(
                    Token(
                        index=len(tokens),
                        start=t_start,
                        end=t_end,
                        text=match.group(),
                        block=block_index,
                        spoken=block_spoken and not in_cue and has_content,
                    )
                )
        return RenderedDocument(BLOCK_SEPARATOR.join(parts), ranges, tokens)

    def is_empty(self) -> bool:
        return not any(b.text.strip() for b in self.blocks if b.kind in ("heading", "paragraph", "cue"))

    def markers(self) -> list[int]:
        """Blockindizes, die als Sprungziel dienen."""
        return [i for i, b in enumerate(self.blocks) if b.kind in ("marker", "slide_break", "heading")]


def slice_spans(spans: list[Span], start: int, end: int) -> list[Span]:
    """Auszeichnungen auf den Ausschnitt ``[start, end)`` zuschneiden und verschieben."""
    result = []
    for span in spans:
        s, e = max(span.start, start), min(span.end, end)
        if s < e:
            result.append(Span(s - start, e - start, span.style, span.value))
    return result


class TextBuilder:
    """Baut Blocktext aus Läufen mit Auszeichnungen zusammen."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._length = 0
        self.spans: list[Span] = []

    def add(self, text: str, styles: list[tuple[str, str | None]] | None = None) -> None:
        if not text:
            return
        start = self._length
        self._parts.append(text)
        self._length += len(text)
        for style, value in styles or []:
            # Direkt anschließende gleiche Auszeichnungen zusammenfassen.
            for i in range(len(self.spans) - 1, -1, -1):
                prev = self.spans[i]
                if prev.style == style and prev.value == value and prev.end == start:
                    self.spans[i] = Span(prev.start, self._length, style, value)
                    break
            else:
                self.spans.append(Span(start, self._length, style, value))

    @property
    def text(self) -> str:
        return "".join(self._parts)

    def build(self, kind: str = "paragraph", level: int = 0, meta: dict | None = None) -> Block | None:
        """Block mit beschnittenen Rändern; ``None``, wenn nichts übrig bleibt."""
        raw = self.text
        stripped = raw.strip()
        if not stripped:
            return None
        offset = len(raw) - len(raw.lstrip())
        spans = slice_spans(self.spans, offset, offset + len(stripped))
        return Block(kind=kind, text=stripped, spans=spans, level=level, meta=meta or {})
