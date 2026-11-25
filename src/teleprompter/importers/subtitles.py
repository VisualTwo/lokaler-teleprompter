"""SRT und WebVTT (Stufe 2): eigener Parser, Zeitcodes bleiben als Metadaten.

``pysrt`` scheidet wegen GPLv3 aus; für VTT genügt derselbe Parser, sodass
``webvtt-py`` nicht gebraucht wird (E5).
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from ..core.model import Block, Document
from .safety import ImportFailure
from .text import normalize_newlines, read_text

_TIMING = re.compile(
    r"^(?P<start>(?:\d{1,3}:)?\d{1,2}:\d{2}[.,]\d{1,3})\s+-->\s+"
    r"(?P<end>(?:\d{1,3}:)?\d{1,2}:\d{2}[.,]\d{1,3})"
)
_TAG = re.compile(r"<[^<>]*>|\{\\[^{}]*\}")
_VOICE = re.compile(r"<v(?:\.[^\s>]*)?\s+([^>]+)>")
# Pausen ab dieser Länge beginnen einen neuen Absatz.
PARAGRAPH_GAP = 2.0
MAX_PARAGRAPH_CHARS = 600


def _seconds(value: str) -> float:
    total = 0.0
    for part in value.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def parse(source: str) -> list[tuple[float, float, str, str]]:
    """Liefert (Start, Ende, Sprecher, Text) je Untertitel."""
    cues = []
    for chunk in re.split(r"\n\s*\n", normalize_newlines(source)):
        lines = [l.strip() for l in chunk.split("\n") if l.strip()]
        if not lines or lines[0].startswith(("NOTE", "STYLE", "REGION", "WEBVTT")) and not any(
            _TIMING.match(l) for l in lines
        ):
            continue
        if lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        for index, line in enumerate(lines):
            timing = _TIMING.match(line)
            if timing:
                break
        else:
            continue
        raw = " ".join(lines[index + 1 :])
        voice = _VOICE.search(raw)
        text = " ".join(html.unescape(_TAG.sub("", raw)).split())
        if text:
            cues.append(
                (
                    _seconds(timing.group("start")),
                    _seconds(timing.group("end")),
                    voice.group(1).strip() if voice else "",
                    text,
                )
            )
    return cues


def _timecode(seconds: float) -> str:
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def to_blocks(cues: list[tuple[float, float, str, str]]) -> list[Block]:
    blocks: list[Block] = []
    current: list[str] = []
    start_time = last_end = 0.0
    speaker = ""
    last_text = ""

    def flush() -> None:
        if current:
            blocks.append(Block("marker", _timecode(start_time), meta={"time": start_time}))
            if speaker:
                blocks.append(Block("cue", speaker))
            blocks.append(Block("paragraph", " ".join(current), meta={"time": start_time}))
            current.clear()

    for start, end, voice, text in cues:
        if text == last_text and start - last_end < PARAGRAPH_GAP:
            last_end = end
            continue  # rollende Untertitel wiederholen Zeilen
        joined = sum(len(c) for c in current)
        sentence_done = bool(current) and current[-1].endswith((".", "!", "?", "…"))
        if current and (
            start - last_end >= PARAGRAPH_GAP
            or voice != speaker
            or (joined >= MAX_PARAGRAPH_CHARS / 2 and sentence_done)
            or joined >= MAX_PARAGRAPH_CHARS
        ):
            flush()
        if not current:
            start_time, speaker = start, voice
        current.append(text)
        last_end, last_text = end, text
    flush()
    return blocks


def load(path: Path, options: dict) -> Document:
    source, notices = read_text(path, options.get("encoding"))
    cues = parse(source)
    if not cues:
        raise ImportFailure("no_text", "Die Datei enthält keine Untertitel mit Zeitcodes.")
    notices.append("Zeitcodes wurden als Sprungmarken übernommen.")
    return Document(blocks=to_blocks(cues), notices=notices)
