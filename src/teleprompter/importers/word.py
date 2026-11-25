"""DOCX über python-docx (MIT).

Gelesen werden Absätze und Tabellen in Dokumentreihenfolge mit Fett, Kursiv,
Unterstreichen, Textfarbe und Hervorhebung. Alles, was nicht übernommen wird,
erscheint als Hinweis (Fidelity, PLAN § 6).
"""

from __future__ import annotations

from pathlib import Path

from docx import Document as open_docx
from docx.oxml.ns import qn

from ..core.model import Block, Document, TextBuilder
from .safety import ImportFailure, check_zip

_HIGHLIGHTS = {
    "yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff",
    "blue": "#0000ff", "red": "#ff0000", "darkBlue": "#000080", "darkCyan": "#008080",
    "darkGreen": "#008000", "darkMagenta": "#800080", "darkRed": "#800000",
    "darkYellow": "#808000", "darkGray": "#808080", "lightGray": "#c0c0c0",
    "black": "#000000", "white": "#ffffff",
}
_OFF = ("0", "false", "off", "none")
# Elemente, deren Textläufe nicht zum Fließtext gehören.
_SKIP = {qn("w:del"), qn("w:moveFrom"), qn("w:txbxContent"), qn("w:pPr"), qn("w:rPr")}
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _toggle(properties, tag: str) -> bool | None:
    if properties is None:
        return None
    element = properties.find(qn(tag))
    if element is None:
        return None
    value = element.get(qn("w:val"))
    return value is None or value not in _OFF


class _Styles:
    """Auszeichnungen entlang der Vererbungskette von Formatvorlagen."""

    def __init__(self, document) -> None:
        self.by_id = {}
        styles = document.styles.element
        for style in styles.findall(qn("w:style")):
            self.by_id[style.get(qn("w:styleId"))] = style

    def chain(self, style_id: str | None):
        seen = set()
        while style_id and style_id not in seen and style_id in self.by_id:
            seen.add(style_id)
            style = self.by_id[style_id]
            yield style
            based = style.find(qn("w:basedOn"))
            style_id = based.get(qn("w:val")) if based is not None else None

    def name(self, style_id: str | None) -> str:
        for style in self.chain(style_id):
            name = style.find(qn("w:name"))
            return (name.get(qn("w:val")) if name is not None else "") or ""
        return ""

    def is_list(self, style_id: str | None) -> bool:
        for style in self.chain(style_id):
            properties = style.find(qn("w:pPr"))
            if properties is not None and properties.find(qn("w:numPr")) is not None:
                return True
        return False

    def outline_level(self, style_id: str | None) -> int:
        for style in self.chain(style_id):
            properties = style.find(qn("w:pPr"))
            if properties is not None:
                level = properties.find(qn("w:outlineLvl"))
                if level is not None:
                    value = int(level.get(qn("w:val"), "9"))
                    return value + 1 if value < 9 else 0
        return 0


def _heading_level(paragraph, styles: _Styles) -> int:
    properties = paragraph.find(qn("w:pPr"))
    style_id = None
    if properties is not None:
        style = properties.find(qn("w:pStyle"))
        style_id = style.get(qn("w:val")) if style is not None else None
        direct = properties.find(qn("w:outlineLvl"))
        if direct is not None and int(direct.get(qn("w:val"), "9")) < 9:
            return int(direct.get(qn("w:val"))) + 1
    if not style_id:
        return 0
    name = styles.name(style_id).casefold()
    if name.startswith(("heading ", "überschrift ")):
        digits = name.rsplit(" ", 1)[-1]
        if digits.isdigit():
            return int(digits)
    if name in ("title", "titel"):
        return 1
    return styles.outline_level(style_id)


def _run_styles(run, paragraph_style: str | None, styles: _Styles) -> list[tuple[str, str | None]]:
    properties = run.find(qn("w:rPr"))
    run_style = None
    if properties is not None:
        element = properties.find(qn("w:rStyle"))
        run_style = element.get(qn("w:val")) if element is not None else None
    sources = [properties]
    for style_id in (run_style, paragraph_style):
        sources += [s.find(qn("w:rPr")) for s in styles.chain(style_id)]

    def first(getter):
        for source in sources:
            if source is not None:
                value = getter(source)
                if value is not None:
                    return value
        return None

    def underline(source):
        element = source.find(qn("w:u"))
        if element is None:
            return None
        return element.get(qn("w:val"), "single") not in _OFF

    def colour(source):
        element = source.find(qn("w:color"))
        if element is None:
            return None
        value = element.get(qn("w:val"), "auto")
        return "" if value == "auto" or len(value) != 6 else "#" + value.lower()

    def highlight(source):
        element = source.find(qn("w:highlight"))
        if element is not None:
            return _HIGHLIGHTS.get(element.get(qn("w:val")), "")
        shading = source.find(qn("w:shd"))
        if shading is not None:
            fill = shading.get(qn("w:fill"), "auto")
            return "" if fill in ("auto", "FFFFFF", "ffffff") or len(fill) != 6 else "#" + fill.lower()
        return None

    result: list[tuple[str, str | None]] = []
    if first(lambda s: _toggle(s, "w:b")):
        result.append(("bold", None))
    if first(lambda s: _toggle(s, "w:i")):
        result.append(("italic", None))
    if first(underline):
        result.append(("underline", None))
    value = first(colour)
    if value and value != "#000000":
        result.append(("color", value))
    value = first(highlight)
    if value:
        result.append(("highlight", value))
    return result


def _walk_runs(element, notices: set[str]):
    for child in element:
        if child.tag in _SKIP or child.tag == _FALLBACK:
            continue
        if child.tag == qn("w:r"):
            yield child
        else:
            yield from _walk_runs(child, notices)


def _paragraph(paragraph, styles: _Styles, notices: set[str]) -> Block | None:
    properties = paragraph.find(qn("w:pPr"))
    style_id = None
    is_list = False
    if properties is not None:
        style = properties.find(qn("w:pStyle"))
        style_id = style.get(qn("w:val")) if style is not None else None
        is_list = properties.find(qn("w:numPr")) is not None
    is_list = is_list or styles.is_list(style_id)
    level = _heading_level(paragraph, styles)
    # Vorlagenfett und -farbe von Überschriften sind keine Auszeichnung im Text.
    inherited = None if level else style_id
    builder = TextBuilder()
    field_depth: list[bool] = []  # True, solange die Feldanweisung läuft
    for run in _walk_runs(paragraph, notices):
        formatting = _run_styles(run, inherited, styles)
        hidden = _toggle(run.find(qn("w:rPr")), "w:vanish")
        for node in run:
            if node.tag == qn("w:fldChar"):
                kind = node.get(qn("w:fldCharType"))
                if kind == "begin":
                    field_depth.append(True)
                elif kind == "separate" and field_depth:
                    field_depth[-1] = False
                elif kind == "end" and field_depth:
                    field_depth.pop()
                continue
            if any(field_depth):
                continue
            if hidden:
                if node.tag == qn("w:t") and (node.text or "").strip():
                    notices.add("Ausgeblendeter Text wurde weggelassen.")
                continue
            if node.tag == qn("w:t"):
                builder.add(node.text or "", formatting)
            elif node.tag == qn("w:tab"):
                builder.add(" ", formatting)
            elif node.tag in (qn("w:br"), qn("w:cr")):
                if node.get(qn("w:type")) not in ("page", "column"):
                    builder.add("\n")
            elif node.tag == qn("w:noBreakHyphen"):
                builder.add("-", formatting)
            elif node.tag == qn("w:sym"):
                notices.add("Sonderzeichen aus Symbolschriften fehlen.")
    if is_list and not level and builder.text.strip():
        prefixed = TextBuilder()
        prefixed.add("• ")
        prefixed.add(builder.text)
        shifted = [type(s)(s.start + 2, s.end + 2, s.style, s.value) for s in builder.spans]
        prefixed.spans = shifted
        builder = prefixed
        notices.add("Listennummern werden als Aufzählungspunkte dargestellt.")
    return builder.build("heading" if level else "paragraph", level=level)


def _body(element, styles: _Styles, notices: set[str], blocks: list[Block]) -> None:
    for child in element:
        if child.tag == qn("w:p"):
            block = _paragraph(child, styles, notices)
            if block:
                blocks.append(block)
        elif child.tag == qn("w:tbl"):
            notices.add("Tabellen werden Zelle für Zelle als Absätze dargestellt.")
            for row in child.iter(qn("w:tr")):
                for cell in row.findall(qn("w:tc")):
                    _body(cell, styles, notices, blocks)
        elif child.tag in (qn("w:sdt"), qn("w:sdtContent"), qn("w:customXml"), qn("w:ins")):
            _body(child, styles, notices, blocks)


def _loss_notices(document, path_report, notices: set[str]) -> None:
    body = document.element.body
    checks = (
        ("w:txbxContent", "Textfelder werden nicht übernommen."),
        ("w:footnoteReference", "Fußnoten werden nicht übernommen."),
        ("w:endnoteReference", "Endnoten werden nicht übernommen."),
        ("w:commentRangeStart", "Kommentare werden nicht übernommen."),
        ("w:del", "Änderungsverfolgung: gelöschter Text wurde weggelassen."),
        ("w:ins", "Änderungsverfolgung: eingefügter Text wurde übernommen."),
        ("w:drawing", "Bilder und Zeichnungen werden nicht übernommen."),
        ("w:object", "Eingebettete Objekte werden nicht übernommen."),
    )
    for tag, message in checks:
        if next(body.iter(qn(tag)), None) is not None:
            notices.add(message)
    for section in document.sections:
        for part in (section.header, section.footer):
            if not part.is_linked_to_previous and any(p.text.strip() for p in part.paragraphs):
                notices.add("Kopf- und Fußzeilen werden nicht übernommen.")
    if path_report.external_links:
        notices.add("Externe Verknüpfungen werden nicht geöffnet.")
    if path_report.has_macros:
        notices.add("Makros werden nie ausgeführt.")


def load(path: Path, options: dict) -> Document:
    report = check_zip(path)
    try:
        source = open_docx(str(path))
    except Exception as error:  # python-docx wirft sehr verschiedene Typen
        raise ImportFailure("corrupt", "Das Word-Dokument kann nicht gelesen werden.") from error
    styles = _Styles(source)
    notices: set[str] = set()
    blocks: list[Block] = []
    _body(source.element.body, styles, notices, blocks)
    _loss_notices(source, report, notices)
    title = (source.core_properties.title or "").strip()
    return Document(blocks=blocks, title=title, notices=sorted(notices))
