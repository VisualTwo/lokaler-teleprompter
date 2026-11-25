"""Einfügen aus der Zwischenablage: HTML wird bereinigt, nichts nachgeladen."""

from __future__ import annotations

from html.parser import HTMLParser

from ..core.cues import apply_cues
from ..core.model import Block, Document, TextBuilder
from .safety import check_text_length
from .text import paragraphs

_BLOCK_TAGS = frozenset("p div li tr h1 h2 h3 h4 h5 h6 blockquote pre section article table ul ol".split())
_STYLES = {"b": "bold", "strong": "bold", "i": "italic", "em": "italic", "u": "underline"}
_SKIP = frozenset("script style head title template iframe object svg math noscript".split())


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self.builder = TextBuilder()
        self.styles: list[str] = []
        self.skip = 0
        self.level = 0
        self.bullet = False

    def flush(self) -> None:
        block = self.builder.build("heading" if self.level else "paragraph", level=self.level)
        if block:
            self.blocks.append(block)
        self.builder = TextBuilder()

    def handle_starttag(self, tag, attrs) -> None:
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK_TAGS:
            self.flush()
            if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit():
                self.level = int(tag[1])
            self.bullet = tag == "li" or (self.bullet and tag == "p")
        elif tag == "br":
            self.builder.add("\n")
        elif tag in _STYLES:
            self.styles.append(_STYLES[tag])

    def handle_endtag(self, tag) -> None:
        if tag in _SKIP:
            self.skip = max(self.skip - 1, 0)
        elif tag in _BLOCK_TAGS:
            self.flush()
            self.level = 0
        elif tag in _STYLES and _STYLES[tag] in self.styles:
            self.styles.remove(_STYLES[tag])

    def handle_data(self, data) -> None:
        if self.skip:
            return
        text = " ".join(data.split())
        if not text:
            if self.builder.text and not self.builder.text.endswith((" ", "\n")):
                self.builder.add(" ")
            return
        if data[0].isspace() and self.builder.text and not self.builder.text.endswith((" ", "\n")):
            self.builder.add(" ")
        if self.bullet and not self.builder.text:
            self.builder.add("• ")
            self.bullet = False
        self.builder.add(text, [(s, None) for s in dict.fromkeys(self.styles)])
        if data[-1].isspace():
            self.builder.add(" ")


def from_clipboard(text: str = "", html: str = "") -> Document:
    check_text_length(max(len(text), len(html) // 8))
    blocks: list[Block] = []
    if html.strip():
        collector = _Collector()
        collector.feed(html[:4_000_000])
        collector.close()
        collector.flush()
        blocks = collector.blocks
    # Reiner Text behält Cue-Zeilen zuverlässiger, wenn HTML nichts Zusätzliches bietet.
    if not blocks or not any(b.spans or b.kind == "heading" for b in blocks):
        blocks = paragraphs(text) or blocks
    return Document(blocks=apply_cues(blocks), source_format="clipboard", title="Zwischenablage")
