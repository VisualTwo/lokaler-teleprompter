"""PPTX-Sprechernotizen über python-pptx (MIT).

Wichtig: Der Zugriff auf ``slide.notes_slide`` *erzeugt* eine Notizfolie, wenn
keine existiert. Deshalb wird immer zuerst ``has_notes_slide`` geprüft
(PLAN § 6, Review-Korrektur 4).
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE
from pptx.oxml.ns import qn

from ..core.model import Block, Document, TextBuilder
from .safety import ImportFailure, check_zip

NO_NOTES_TEXT = "keine Notizen"


def _formatting(run) -> list[tuple[str, str | None]]:
    font = run.font
    result: list[tuple[str, str | None]] = []
    if font.bold:
        result.append(("bold", None))
    if font.italic:
        result.append(("italic", None))
    if font.underline:
        result.append(("underline", None))
    colour = font.color
    if colour.type == MSO_COLOR_TYPE.RGB and str(colour.rgb) != "000000":
        result.append(("color", "#" + str(colour.rgb).lower()))
    return result


def _notes_blocks(frame) -> list[Block]:
    blocks = []
    for paragraph in frame.paragraphs:
        builder = TextBuilder()
        runs = {id(r._r): r for r in paragraph.runs}
        by_element = {r._r: r for r in runs.values()}
        for child in paragraph._p:
            if child.tag == qn("a:r"):
                run = by_element.get(child)
                if run is None:
                    run = next((r for r in paragraph.runs if r._r is child), None)
                if run is not None:
                    builder.add(run.text, _formatting(run))
            elif child.tag == qn("a:br"):
                builder.add("\n")
            elif child.tag == qn("a:fld"):
                text = child.find(qn("a:t"))
                if text is not None and child.get("type") != "slidenum":
                    builder.add(text.text or "")
        block = builder.build()
        if block:
            blocks.append(block)
    return blocks


def _title(slide) -> str:
    shape = slide.shapes.title
    if shape is None or not shape.has_text_frame:
        return ""
    return " ".join(shape.text_frame.text.split())


def load(path: Path, options: dict) -> Document:
    report = check_zip(path)
    try:
        presentation = Presentation(str(path))
        slides = list(presentation.slides)
    except Exception as error:
        raise ImportFailure("corrupt", "Die Präsentation kann nicht gelesen werden.") from error
    skip_hidden = options.get("skip_hidden_slides", True)
    blocks: list[Block] = []
    notices: list[str] = []
    missing: list[int] = []
    hidden: list[int] = []
    for number, slide in enumerate(slides, start=1):
        is_hidden = slide._element.get("show") in ("0", "false")
        if is_hidden:
            hidden.append(number)
            if skip_hidden:
                continue
        title = _title(slide)
        label = f"Folie {number}" + (f": {title}" if title else "")
        if is_hidden:
            label += " (ausgeblendet)"
        notes: list[Block] = []
        if slide.has_notes_slide:
            frame = slide.notes_slide.notes_text_frame
            if frame is not None:
                notes = _notes_blocks(frame)
        meta = {"slide": number, "hidden": is_hidden, "notes": bool(notes)}
        if not notes:
            missing.append(number)
            label += f" – {NO_NOTES_TEXT}"
        blocks.append(Block("slide_break", label, meta=meta))
        blocks.extend(notes)
    if missing:
        notices.append("Folien ohne Notizen: " + ", ".join(map(str, missing)) + ".")
    if hidden:
        action = "übersprungen" if skip_hidden else "mit übernommen"
        notices.append(
            "Ausgeblendete Folien " + action + ": " + ", ".join(map(str, hidden)) + "."
        )
    if report.external_links:
        notices.append("Externe Verknüpfungen werden nicht geöffnet.")
    if report.has_macros:
        notices.append("Makros werden nie ausgeführt.")
    if not any(b.kind == "paragraph" for b in blocks):
        notices.append("Die Präsentation enthält keine Sprechernotizen.")
    title = (presentation.core_properties.title or "").strip()
    return Document(blocks=blocks, title=title, notices=notices)
