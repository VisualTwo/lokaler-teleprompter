"""PDF mit Textlayer über pypdf (BSD-3). Keine OCR."""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from ..core.model import Block, Document
from .safety import DEFAULT_LIMITS, ImportFailure, check_text_length
from .text import normalize_newlines

_SENTENCE_END = (".", "!", "?", ":", "…", "\"", "“", "”")
_PAGE_NUMBER = re.compile(r"^(?:Seite|Page)?\s*[-–]?\s*\d{1,4}(?:\s*(?:/|von|of)\s*\d{1,4})?\s*[-–]?$", re.I)


def reflow(pages: list[str]) -> list[Block]:
    """Harte Zeilenumbrüche des Satzspiegels zu Absätzen zusammenführen."""
    split_pages = [[l.strip() for l in normalize_newlines(p).split("\n")] for p in pages]
    repeated: set[str] = set()
    if len(split_pages) >= 3:
        counts: dict[str, int] = {}
        for lines in split_pages:
            filled = [l for l in lines if l]
            for line in {*filled[:1], *filled[-1:]}:
                counts[line] = counts.get(line, 0) + 1
        repeated = {line for line, n in counts.items() if n >= max(3, len(pages) * 0.6)}

    lengths = sorted(len(l) for lines in split_pages for l in lines if l)
    typical = lengths[int(len(lengths) * 0.8)] if lengths else 0
    blocks: list[Block] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            blocks.append(Block("paragraph", current.strip()))
        current = ""

    for lines in split_pages:
        filled = [i for i, l in enumerate(lines) if l]
        edges = {filled[0], filled[-1]} if filled else set()
        for index, line in enumerate(lines):
            if not line:
                flush()
                continue
            if index in edges and (line in repeated or _PAGE_NUMBER.match(line)):
                continue
            starts_special = line.startswith((">>>", "[", "//", "•", "- "))
            if starts_special or current.startswith((">>>", "//")) or (
                current.startswith("[") and current.endswith("]")
            ):
                flush()
            if not current:
                current = line
            elif current.endswith("-") and len(current) > 1 and current[-2].isalpha() and line[0].islower():
                current = current[:-1] + line
            else:
                current += " " + line
            # Kurze Zeile mit Satzende schließt den Absatz.
            if len(line) < typical * 0.75 and line.endswith(_SENTENCE_END):
                flush()
    flush()
    return blocks


def load(path: Path, options: dict) -> Document:
    try:
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            try:
                unlocked = reader.decrypt(options.get("password", ""))
            except Exception as error:
                raise ImportFailure(
                    "encrypted", "Das PDF ist verschlüsselt und kann nicht gelesen werden."
                ) from error
            if not unlocked:
                raise ImportFailure("encrypted", "Das PDF ist mit einem Kennwort geschützt.")
        count = len(reader.pages)
        if count > DEFAULT_LIMITS.max_pdf_pages:
            raise ImportFailure("too_long", "Das PDF hat zu viele Seiten.")
        pages, total = [], 0
        for page in reader.pages:
            text = page.extract_text() or ""
            total += len(text)
            check_text_length(total)
            pages.append(text)
    except ImportFailure:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AssertionError, OSError, RecursionError) as error:
        raise ImportFailure("corrupt", "Das PDF ist beschädigt oder wird nicht unterstützt.") from error
    if not any(p.strip() for p in pages):
        raise ImportFailure(
            "no_text",
            "Das PDF enthält keinen Text (vermutlich ein Scan oder Bild-PDF). "
            "Texterkennung ist nicht enthalten.",
        )
    notices = ["PDF: Absätze wurden aus dem Seitenlayout rekonstruiert; bitte prüfen."]
    empty = [str(i) for i, p in enumerate(pages, 1) if not p.strip()]
    if empty:
        notices.append("Seiten ohne Text: " + ", ".join(empty) + ".")
    return Document(blocks=reflow(pages), notices=notices)
