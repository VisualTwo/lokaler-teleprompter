"""Fountain-Drehbücher (Stufe 2), schmaler Parser nach fountain.io.

Gesprochen wird nur der Dialog; Szenenüberschriften, Figurennamen,
Handlung und Klammeranweisungen erscheinen als Überschrift bzw. Cue.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.model import Block, Document
from .text import normalize_newlines, read_text

_SCENE = re.compile(r"^(?:INT|EXT|EST|INT\./EXT|INT/EXT|I/E)[. ]", re.IGNORECASE)
_TRANSITION = re.compile(r"^[A-ZÄÖÜ ]+TO:$")
_TITLE_KEY = re.compile(r"^(title|credit|author|authors|source|draft date|contact|copyright|notes):", re.I)
_BONEYARD = re.compile(r"/\*.*?\*/", re.DOTALL)
_NOTE = re.compile(r"\[\[.*?\]\]", re.DOTALL)
_EMPHASIS = re.compile(r"(\*{1,3}|_)(?=\S)(.+?)(?<=\S)\1")


def _plain(text: str) -> str:
    while True:
        reduced = _EMPHASIS.sub(r"\2", text)
        if reduced == text:
            return reduced.replace("\\*", "*").replace("\\_", "_")
        text = reduced


def _is_character(line: str) -> bool:
    if line.startswith("@"):
        return True
    name = re.sub(r"\([^)]*\)", "", line).replace("^", "").strip()
    return bool(name) and name == name.upper() and any(c.isalpha() for c in name)


def parse(source: str) -> tuple[list[Block], str]:
    text = _NOTE.sub("", _BONEYARD.sub("", normalize_newlines(source)))
    lines = text.split("\n")
    title = ""
    if lines and _TITLE_KEY.match(lines[0].strip()):
        end = next((i for i, l in enumerate(lines) if not l.strip()), len(lines))
        head = lines[:end]
        for i, line in enumerate(head):
            if line.lower().startswith("title:"):
                title = line[6:].strip() or (head[i + 1].strip() if i + 1 < len(head) else "")
        lines = lines[end:]
    blocks: list[Block] = []
    i = 0
    previous_blank = True
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if not line:
            previous_blank = True
            continue
        next_filled = i < len(lines) and bool(lines[i].strip())
        if line.startswith("#"):
            blocks.append(Block("marker", line.lstrip("# ")))
        elif line.startswith("="):
            if not line.startswith("==="):
                blocks.append(Block("cue", line.lstrip("= ")))
        elif previous_blank and (_SCENE.match(line) or re.match(r"^\.[^.]", line)):
            heading = line[1:] if line.startswith(".") else line
            blocks.append(Block("heading", re.sub(r"\s*#[^#]*#$", "", heading), level=2))
        elif line.startswith(">") and line.endswith("<"):
            blocks.append(Block("cue", _plain(line[1:-1].strip())))
        elif line.startswith(">") or (previous_blank and not next_filled and _TRANSITION.match(line)):
            blocks.append(Block("cue", line.lstrip("> ")))
        elif previous_blank and next_filled and not line.startswith("!") and _is_character(line):
            blocks.append(Block("cue", line.lstrip("@").replace("^", "").strip()))
            speech: list[str] = []

            def flush() -> None:
                if speech:
                    blocks.append(Block("paragraph", _plain("\n".join(speech))))
                    speech.clear()

            # Ein Dialog endet an der ersten wirklich leeren Zeile.
            while i < len(lines) and lines[i] != "" and (lines[i].strip() or lines[i] == "  "):
                part = lines[i].strip()
                i += 1
                if part.startswith("(") and part.endswith(")"):
                    flush()
                    blocks.append(Block("cue", part[1:-1].strip()))
                elif part:
                    speech.append(part.lstrip("~ "))
            flush()
        else:
            action = [line.lstrip("!~ ")]
            while i < len(lines) and lines[i].strip():
                action.append(lines[i].strip())
                i += 1
            blocks.append(Block("cue", _plain(" ".join(action))))
        previous_blank = False
    return [b for b in blocks if b.text], title


def load(path: Path, options: dict) -> Document:
    source, notices = read_text(path, options.get("encoding"))
    blocks, title = parse(source)
    notices.append("Fountain: Mitgesprochen wird nur der Dialog.")
    return Document(blocks=blocks, title=title, notices=notices)
