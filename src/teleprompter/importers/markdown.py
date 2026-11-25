"""Markdown über markdown-it-py (MIT); Roh-HTML ist abgeschaltet."""

from __future__ import annotations

import re
from pathlib import Path

from markdown_it import MarkdownIt

from ..core.model import Block, Document, TextBuilder
from .text import normalize_newlines, read_text

# „>>> Marke“ wäre in Markdown ein dreifaches Zitat.
_MARKER_RE = re.compile(r"^([ ]{0,3})>>>", re.MULTILINE)
_INLINE_STYLES = {"strong": "bold", "em": "italic", "s": None}


def _parser() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")


def _inline(builder: TextBuilder, token, notices: set[str]) -> None:
    active: list[tuple[str, str | None]] = []
    struck = 0
    for child in token.children or []:
        kind = child.type
        if kind in ("strong_open", "em_open"):
            active.append((_INLINE_STYLES[kind[:-5]], None))
        elif kind in ("strong_close", "em_close"):
            style = _INLINE_STYLES[kind[:-6]]
            for i in range(len(active) - 1, -1, -1):
                if active[i][0] == style:
                    del active[i]
                    break
        elif kind == "s_open":
            struck += 1
        elif kind == "s_close":
            struck -= 1
        elif kind in ("text", "code_inline"):
            if struck:
                notices.add("Durchgestrichener Text wurde weggelassen.")
            else:
                builder.add(child.content, list(active))
        elif kind in ("softbreak", "hardbreak"):
            builder.add("\n")
        elif kind == "image":
            notices.add("Bilder werden nicht übernommen.")


def parse(source: str) -> tuple[list[Block], list[str]]:
    prepared = _MARKER_RE.sub(r"\1\\>>>", normalize_newlines(source))
    tokens = _parser().parse(prepared)
    blocks: list[Block] = []
    notices: set[str] = set()
    heading_level = 0
    lists: list[list] = []  # [geordnet, laufende Nummer]
    marker = ""
    row: list[str] | None = None
    for token in tokens:
        kind = token.type
        if kind == "heading_open":
            heading_level = int(token.tag[1])
        elif kind == "heading_close":
            heading_level = 0
        elif kind in ("bullet_list_open", "ordered_list_open"):
            start = int(token.attrGet("start") or 1)
            lists.append([kind.startswith("ordered"), start])
        elif kind in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif kind == "list_item_open" and lists:
            ordered, number = lists[-1]
            marker = f"{number}. " if ordered else "• "
            lists[-1][1] += 1
        elif kind == "tr_open":
            row = []
        elif kind == "tr_close" and row is not None:
            if any(row):
                blocks.append(Block("paragraph", " | ".join(c for c in row if c)))
            row = None
            notices.add("Tabellen werden zeilenweise als Text dargestellt.")
        elif kind == "inline":
            if row is not None:
                cell = TextBuilder()
                _inline(cell, token, notices)
                row.append(cell.text.strip())
                continue
            builder = TextBuilder()
            builder.add(marker)
            marker = ""
            _inline(builder, token, notices)
            block = builder.build(
                "heading" if heading_level else "paragraph", level=heading_level
            )
            if block:
                blocks.append(block)
        elif kind in ("fence", "code_block"):
            content = token.content.strip()
            if content:
                blocks.append(Block("paragraph", content))
    if "<" in source and any("<" in b.text and ">" in b.text for b in blocks):
        notices.add("HTML wird nicht ausgewertet, sondern als Text angezeigt.")
    return blocks, sorted(notices)


def load(path: Path, options: dict) -> Document:
    text, notices = read_text(path, options.get("encoding"))
    blocks, more = parse(text)
    return Document(blocks=blocks, notices=notices + more)
