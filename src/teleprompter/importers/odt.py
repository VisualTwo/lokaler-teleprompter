"""ODT (Stufe 2) mit schmalem eigenem Leser auf ``defusedxml``.

Der Plan nennt ``odfdo``; für reinen Textimport genügt ein kleiner Leser ohne
zusätzliche Abhängigkeit (E5).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from ..core.model import Block, Document, TextBuilder
from .safety import ImportFailure, check_zip

_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
}
MAX_DEPTH = 100


def _q(prefix: str, name: str) -> str:
    return "{%s}%s" % (_NS[prefix], name)


class _Styles:
    def __init__(self, roots) -> None:
        self.styles = {}
        for root in roots:
            for style in root.iter(_q("style", "style")):
                self.styles[style.get(_q("style", "name"))] = style

    def formatting(self, name: str | None) -> dict:
        chain, seen = [], set()
        while name and name in self.styles and name not in seen:
            seen.add(name)
            chain.append(self.styles[name])
            name = self.styles[name].get(_q("style", "parent-style-name"))
        result: dict = {}
        for style in reversed(chain):
            props = style.find(_q("style", "text-properties"))
            if props is None:
                continue
            weight = props.get(_q("fo", "font-weight"))
            if weight:
                result["bold"] = weight == "bold" or weight in ("600", "700", "800", "900")
            slant = props.get(_q("fo", "font-style"))
            if slant:
                result["italic"] = slant in ("italic", "oblique")
            line = props.get(_q("style", "text-underline-style"))
            if line:
                result["underline"] = line != "none"
            colour = props.get(_q("fo", "color"))
            if colour:
                result["color"] = colour.lower()
            back = props.get(_q("fo", "background-color"))
            if back:
                result["highlight"] = back.lower()
        return result


def _spans(formatting: dict) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = [
        (k, None) for k in ("bold", "italic", "underline") if formatting.get(k)
    ]
    if formatting.get("color") not in (None, "#000000", "transparent"):
        result.append(("color", formatting["color"]))
    if formatting.get("highlight") not in (None, "#ffffff", "transparent"):
        result.append(("highlight", formatting["highlight"]))
    return result


def _content(element, builder: TextBuilder, styles: _Styles, formatting: dict,
             notices: set[str], depth: int) -> None:
    if depth > MAX_DEPTH:
        raise ImportFailure("corrupt", "Das Dokument ist zu tief verschachtelt.")
    if element.text:
        builder.add(" ".join(element.text.split("\n")), _spans(formatting))
    for child in element:
        tag = child.tag
        if tag == _q("text", "s"):
            builder.add(" " * min(int(child.get(_q("text", "c"), "1")), 100), _spans(formatting))
        elif tag == _q("text", "tab"):
            builder.add(" ", _spans(formatting))
        elif tag == _q("text", "line-break"):
            builder.add("\n")
        elif tag == _q("text", "note"):
            notices.add("Fußnoten werden nicht übernommen.")
        elif tag == _q("office", "annotation"):
            notices.add("Kommentare werden nicht übernommen.")
        elif tag.startswith("{%s}" % _NS["draw"]):
            notices.add("Bilder und Textfelder werden nicht übernommen.")
        else:
            inner = formatting
            if tag == _q("text", "span"):
                inner = {**formatting, **styles.formatting(child.get(_q("text", "style-name")))}
            _content(child, builder, styles, inner, notices, depth + 1)
        if child.tail:
            builder.add(" ".join(child.tail.split("\n")), _spans(formatting))


def _blocks(element, styles: _Styles, blocks: list[Block], notices: set[str],
            bullet: str = "", depth: int = 0) -> None:
    if depth > MAX_DEPTH:
        raise ImportFailure("corrupt", "Das Dokument ist zu tief verschachtelt.")
    for child in element:
        tag = child.tag
        if tag in (_q("text", "p"), _q("text", "h")):
            heading = tag == _q("text", "h")
            builder = TextBuilder()
            builder.add(bullet)
            _content(child, builder, styles,
                     styles.formatting(child.get(_q("text", "style-name"))), notices, 0)
            level = int(child.get(_q("text", "outline-level"), "1")) if heading else 0
            block = builder.build("heading" if heading else "paragraph", level=level)
            if block and block.text != bullet.strip():
                blocks.append(block)
        elif tag == _q("text", "tracked-changes"):
            notices.add("Änderungsverfolgung: gelöschter Text wurde weggelassen.")
        elif tag == _q("text", "list"):
            _blocks(child, styles, blocks, notices, "• ", depth + 1)
        else:
            if tag == _q("table", "table"):
                notices.add("Tabellen werden Zelle für Zelle als Absätze dargestellt.")
            _blocks(child, styles, blocks, notices, bullet, depth + 1)


def load(path: Path, options: dict) -> Document:
    report = check_zip(path)
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "META-INF/manifest.xml" in names:
                if b"encryption-data" in archive.read("META-INF/manifest.xml"):
                    raise ImportFailure("encrypted", "Das Dokument ist mit einem Kennwort geschützt.")
            content = ElementTree.fromstring(archive.read("content.xml"), forbid_dtd=True)
            roots = [content]
            if "styles.xml" in names:
                roots.append(ElementTree.fromstring(archive.read("styles.xml"), forbid_dtd=True))
    except ImportFailure:
        raise
    except (KeyError, ElementTree.ParseError, DefusedXmlException, zipfile.BadZipFile) as error:
        raise ImportFailure("corrupt", "Das ODT-Dokument kann nicht gelesen werden.") from error
    body = content.find(f"{_q('office', 'body')}/{_q('office', 'text')}")
    if body is None:
        raise ImportFailure("corrupt", "Die Datei ist kein Textdokument.")
    blocks: list[Block] = []
    notices: set[str] = set()
    _blocks(body, _Styles(roots), blocks, notices)
    if report.external_links:
        notices.add("Externe Verknüpfungen werden nicht geöffnet.")
    return Document(blocks=blocks, notices=sorted(notices))
