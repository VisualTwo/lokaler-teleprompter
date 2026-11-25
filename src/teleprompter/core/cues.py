"""Cue-Konvention (PLAN § 3.1).

* ``[Regieanweisung]``   – eigene Zeile: Cue-Block, im Satz: Cue-Auszeichnung
* ``>>> Name``           – Sprungmarke (am Zeilenanfang)
* ``//pause``/``[Pause]`` – Pause, optional mit Sekunden (``[Pause 3s]``)
"""

from __future__ import annotations

import re

from .model import Block, Span, slice_spans

DEFAULT_PAUSE_SECONDS = 2.0

_MARKER_RE = re.compile(r"^\s*>>>\s*(?P<label>.*?)\s*$")
_PAUSE_RE = re.compile(
    r"^\s*(?://\s*pause(?P<a>\b[^\n]*)?|\[\s*pause(?P<b>\b[^\[\]]*)?\])\s*$", re.IGNORECASE
)
_CUE_LINE_RE = re.compile(r"^\s*\[(?P<cue>[^\[\]]*)\]\s*$")
_INLINE_RE = re.compile(r"\[[^\[\]\n]*\]|(?<!:)//pause\b(?:\s+\d+(?:[.,]\d+)?\s*s\b)?", re.IGNORECASE)
_SECONDS_RE = re.compile(r"(\d+(?:[.,]\d+)?)")


def _pause_block(argument: str) -> Block:
    found = _SECONDS_RE.search(argument or "")
    seconds = float(found.group(1).replace(",", ".")) if found else DEFAULT_PAUSE_SECONDS
    seconds = min(max(seconds, 0.0), 600.0)
    label = "Pause" if not found else f"Pause {seconds:g} s"
    return Block("pause", label, meta={"seconds": seconds})


def inline_cue_spans(text: str) -> list[Span]:
    return [Span(m.start(), m.end(), "cue") for m in _INLINE_RE.finditer(text)]


def apply_cues(blocks: list[Block]) -> list[Block]:
    """Cue-Zeilen aus Absätzen herauslösen und Inline-Cues markieren."""
    result: list[Block] = []
    for block in blocks:
        if block.kind != "paragraph":
            result.append(block)
            continue
        pending: list[tuple[int, int]] = []

        def flush() -> None:
            if not pending:
                return
            start, end = pending[0][0], pending[-1][1]
            segment = block.text[start:end]
            stripped = segment.strip()
            if stripped:
                begin = start + len(segment) - len(segment.lstrip())
                spans = slice_spans(block.spans, begin, begin + len(stripped))
                spans = [s for s in spans if s.style != "cue"] + inline_cue_spans(stripped)
                result.append(Block("paragraph", stripped, spans, block.level, dict(block.meta)))
            pending.clear()

        offset = 0
        for line in block.text.split("\n"):
            start, end = offset, offset + len(line)
            offset = end + 1
            marker = _MARKER_RE.match(line)
            pause = _PAUSE_RE.match(line)
            cue = _CUE_LINE_RE.match(line)
            if marker:
                flush()
                result.append(Block("marker", marker.group("label")))
            elif pause:
                flush()
                result.append(_pause_block(pause.group("a") or pause.group("b") or ""))
            elif cue:
                flush()
                result.append(Block("cue", cue.group("cue").strip()))
            else:
                pending.append((start, end))
        flush()
    return result
