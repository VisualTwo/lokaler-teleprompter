"""RTF mit eigenem Tokenizer: Text, Fett, Kursiv, Unterstreichen, Farben.

Der Plan sah für den MVP ``striprtf`` und Farberhalt erst in Stufe 2 vor. Da
Stufe 2 ohnehin einen eigenen Tokenizer verlangt, deckt dieser beides ab und
spart eine Abhängigkeit (E5).
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.model import Block, Document, TextBuilder
from .safety import ImportFailure

_TOKEN = re.compile(
    r"\\(?P<word>[a-zA-Z]{1,32})(?P<arg>-?\d{1,10})? ?"
    r"|\\'(?P<hex>[0-9a-fA-F]{2})"
    r"|\\(?P<symbol>[^a-zA-Z])"
    r"|(?P<open>\{)|(?P<close>\})"
    r"|(?P<newline>[\r\n]+)"
    r"|(?P<text>[^\\{}\r\n]+)"
)
# Gruppen, deren Inhalt nie zum Text gehört.
_DESTINATIONS = frozenset(
    "fonttbl colortbl stylesheet info pict object header headerl headerr headerf footer "
    "footerl footerr footerf footnote annotation atnid atnauthor fldinst listtable "
    "listoverridetable revtbl rsidtbl generator themedata colorschememapping datastore "
    "latentstyles xmlnstbl shppict nonshppict bkmkstart bkmkend listtext pntext".split()
)
_SPECIAL = {
    "emdash": "—", "endash": "–", "bullet": "•", "lquote": "‘", "rquote": "’",
    "ldblquote": "“", "rdblquote": "”", "emspace": " ", "enspace": " ", "tab": " ",
}
_CODEPAGES = {10000: "mac-roman", 437: "cp437", 850: "cp850", 65001: "utf-8"}
MAX_DEPTH = 200


class _State:
    __slots__ = ("bold", "italic", "underline", "colour", "highlight", "skip", "uc", "hidden", "colortbl")

    def __init__(self, other: "_State | None" = None) -> None:
        for name in self.__slots__:
            default = 1 if name == "uc" else (0 if name in ("colour", "highlight") else False)
            setattr(self, name, getattr(other, name) if other else default)


def parse(data: str) -> tuple[list[Block], list[str]]:
    if not data.lstrip().startswith("{\\rtf"):
        raise ImportFailure("corrupt", "Die Datei ist kein RTF-Dokument.")
    stack: list[_State] = []
    state = _State()
    colours: list[str] = []
    rgb = [0, 0, 0]
    rgb_set = False
    codepage = "cp1252"
    builder = TextBuilder()
    blocks: list[Block] = []
    notices: set[str] = set()
    pending_bytes = bytearray()
    skip_chars = 0
    star = False

    def formatting() -> list[tuple[str, str | None]]:
        result: list[tuple[str, str | None]] = []
        for flag in ("bold", "italic", "underline"):
            if getattr(state, flag):
                result.append((flag, None))
        for attr, style in (("colour", "color"), ("highlight", "highlight")):
            index = getattr(state, attr)
            if 0 < index < len(colours) and colours[index] not in ("", "#000000"):
                result.append((style, colours[index]))
        return result

    def flush_bytes() -> None:
        if pending_bytes:
            emit(pending_bytes.decode(codepage, errors="replace"), flush=False)
            pending_bytes.clear()

    def emit(text: str, flush: bool = True) -> None:
        if flush:
            flush_bytes()
        if not state.skip and not state.hidden:
            builder.add(text, formatting())

    def end_paragraph() -> None:
        nonlocal builder
        flush_bytes()
        block = builder.build()
        if block:
            blocks.append(block)
        builder = TextBuilder()

    position = 0
    for match in _TOKEN.finditer(data):
        position = match.end()
        kind = match.lastgroup
        if kind == "arg":
            kind = "word"
        if kind == "open":
            flush_bytes()
            if len(stack) >= MAX_DEPTH:
                raise ImportFailure("corrupt", "Das RTF-Dokument ist zu tief verschachtelt.")
            stack.append(state)
            state = _State(state)
            skip_chars = 0
        elif kind == "close":
            flush_bytes()
            if stack:
                state = stack.pop()
            skip_chars = 0
        elif kind == "newline":
            continue
        elif kind == "hex":
            if skip_chars:
                skip_chars -= 1
            else:
                pending_bytes.append(int(match.group("hex"), 16))
        elif kind == "symbol":
            symbol = match.group("symbol")
            if symbol == "*":
                star = True
                continue
            if skip_chars:
                skip_chars -= 1
            elif symbol in "\\{}":
                emit(symbol)
            elif symbol == "~":
                emit("\u00a0")
            elif symbol == "_":
                emit("-")
            elif symbol in "\r\n":
                end_paragraph()
        elif kind == "text":
            text = match.group("text")
            if state.colortbl:
                for char in text:
                    if char == ";":
                        colours.append("#%02x%02x%02x" % tuple(rgb) if rgb_set else "")
                        rgb, rgb_set = [0, 0, 0], False
                continue
            if skip_chars:
                dropped = min(skip_chars, len(text))
                text, skip_chars = text[dropped:], skip_chars - dropped
            if text:
                emit(text)
        else:
            word, arg = match.group("word"), match.group("arg")
            number = int(arg) if arg is not None else None
            on = number != 0
            if word == "bin":
                raise ImportFailure("corrupt", "RTF mit eingebetteten Binärdaten wird nicht unterstützt.")
            if word in _DESTINATIONS or star:
                flush_bytes()
                state.skip = True
                state.colortbl = word == "colortbl"
                if word == "pict":
                    notices.add("Bilder werden nicht übernommen.")
                if word == "footnote":
                    notices.add("Fußnoten werden nicht übernommen.")
                if word == "annotation":
                    notices.add("Kommentare werden nicht übernommen.")
            elif state.colortbl and word in ("red", "green", "blue"):
                rgb[("red", "green", "blue").index(word)] = min(max(number or 0, 0), 255)
                rgb_set = True
            elif word == "ansicpg" and number:
                codepage = _CODEPAGES.get(number, f"cp{number}")
                try:
                    "".encode(codepage)
                except LookupError:
                    codepage = "cp1252"
            elif word == "mac":
                codepage = "mac-roman"
            elif word == "uc":
                state.uc = max(number or 0, 0)
            elif word == "u" and number is not None:
                flush_bytes()
                code = number + 65536 if number < 0 else number
                if 0 <= code <= 0x10FFFF:
                    emit(chr(code))
                skip_chars = state.uc
            elif word in ("par", "sect", "page", "row"):
                if not state.skip:
                    end_paragraph()
            elif word == "line":
                emit("\n")
            elif word == "cell":
                emit(" ")
                notices.add("Tabellen werden zeilenweise als Text dargestellt.")
            elif word in _SPECIAL:
                emit(_SPECIAL[word])
            elif word == "b":
                flush_bytes()
                state.bold = on
            elif word == "i":
                flush_bytes()
                state.italic = on
            elif word == "ul":
                flush_bytes()
                state.underline = on
            elif word == "ulnone":
                flush_bytes()
                state.underline = False
            elif word == "cf":
                flush_bytes()
                state.colour = number or 0
            elif word in ("highlight", "cb", "chcbpat"):
                flush_bytes()
                state.highlight = number or 0
            elif word == "v":
                flush_bytes()
                state.hidden = on
            elif word == "plain":
                flush_bytes()
                state.bold = state.italic = state.underline = state.hidden = False
                state.colour = state.highlight = 0
            star = False
    if position < len(data.rstrip("\x00 \r\n")):
        notices.add("Teile der Datei konnten nicht gelesen werden.")
    end_paragraph()
    # Surrogatpaare aus aufeinanderfolgenden \u-Angaben zusammensetzen.
    for block in blocks:
        if any("\ud800" <= c <= "\udfff" for c in block.text):
            block.text = block.text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
            block.spans = []
    return blocks, sorted(notices)


def load(path: Path, options: dict) -> Document:
    blocks, notices = parse(Path(path).read_bytes().decode("latin-1"))
    return Document(blocks=blocks, notices=notices)
