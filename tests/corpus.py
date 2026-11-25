"""Erzeugt den Fidelity-Testkorpus (PLAN § 10, Phase 0 f) bei Bedarf neu."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import docx
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptColor
from pypdf import PdfReader, PdfWriter


def word_file(path: Path) -> Path:
    document = docx.Document()
    document.core_properties.title = "Testrede"
    document.add_heading("Begrüßung", level=1)
    paragraph = document.add_paragraph("Guten ")
    paragraph.add_run("fetten").bold = True
    paragraph.add_run(" und ")
    paragraph.add_run("kursiven").italic = True
    paragraph.add_run(" und ")
    paragraph.add_run("unterstrichenen").underline = True
    paragraph.add_run(" und ")
    paragraph.add_run("roten").font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
    paragraph.add_run(" und ")
    paragraph.add_run("markierten").font.highlight_color = WD_COLOR_INDEX.YELLOW
    paragraph.add_run(" Morgen. 🎉")
    document.add_paragraph("[lächeln]")
    document.add_paragraph("Erster Punkt", style="List Bullet")
    document.add_paragraph(">>> Hauptteil")
    document.add_paragraph("[Pause 3s]")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Zelle links"
    table.cell(0, 1).text = "Zelle rechts"

    # Änderungsverfolgung: Eingefügtes bleibt, Gelöschtes fällt weg.
    tracked = document.add_paragraph("Beständig. ")
    for tag, text_tag, text in (("w:ins", "w:t", "Neu eingefügt."), ("w:del", "w:delText", "Weg damit.")):
        wrapper = OxmlElement(tag)
        wrapper.set(qn("w:id"), "1")
        wrapper.set(qn("w:author"), "Test")
        run = OxmlElement("w:r")
        node = OxmlElement(text_tag)
        node.text = text
        run.append(node)
        wrapper.append(run)
        tracked._p.append(wrapper)
    document.save(path)
    return path


def powerpoint_file(path: Path) -> Path:
    presentation = Presentation()
    layout = presentation.slide_layouts[1]

    first = presentation.slides.add_slide(layout)
    first.shapes.title.text = "Einstieg"
    frame = first.notes_slide.notes_text_frame
    frame.text = "Willkommen zur ersten Folie."
    run = frame.add_paragraph().add_run()
    run.text = "Wichtig ist die Farbe."
    run.font.bold = True
    run.font.color.rgb = PptColor(0x00, 0x80, 0x00)

    second = presentation.slides.add_slide(layout)  # ohne Notizfolie
    second.shapes.title.text = "Ohne Notizen"

    third = presentation.slides.add_slide(layout)  # leere Notizen
    third.notes_slide.notes_text_frame.text = ""

    fourth = presentation.slides.add_slide(layout)  # gelöschter Notizplatzhalter
    placeholder = fourth.notes_slide.notes_placeholder
    placeholder._element.getparent().remove(placeholder._element)

    fifth = presentation.slides.add_slide(layout)  # ausgeblendet
    fifth.notes_slide.notes_text_frame.text = "Diese Folie ist ausgeblendet."
    fifth._element.set("show", "0")

    sixth = presentation.slides.add_slide(layout)
    sixth.notes_slide.notes_text_frame.text = "Zum Schluss. [winken]\n//pause\nAuf Wiedersehen."
    presentation.save(path)
    return path


def rtf_file(path: Path) -> Path:
    path.write_bytes(
        rb"{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0 Arial;}}"
        rb"{\colortbl;\red255\green0\blue0;\red255\green255\blue0;}"
        rb"{\*\generator Test;}"
        rb"\pard Gr\'fc\'dfe aus M\'fcnchen mit {\b fett}, {\i kursiv}, {\ul unterstrichen} "
        rb"und {\cf1 rot} sowie {\highlight2 gelb}.\par"
        rb"\pard Euro: \u8364? und Gedankenstrich \emdash  fertig.\par"
        rb"[Regie]\par >>> Teil zwei\par}"
    )
    return path


def pdf_bytes(pages: list[list[str]]) -> bytes:
    """Kleines PDF mit Textlayer, ohne weitere Bibliothek."""
    objects: list[bytes] = []
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(len(pages)))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for i, lines in enumerate(pages):
        stream = b"BT /F1 12 Tf 72 760 Td 16 TL\n"
        for line in lines:
            escaped = line.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            stream += b"(" + escaped + b") Tj T*\n"
        stream += b"ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + i * 2} 0 R >>".encode()
        )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(output.tell())
        output.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        output.write(f"{offset:010d} 00000 n \n".encode())
    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return output.getvalue()


def pdf_file(path: Path) -> Path:
    path.write_bytes(
        pdf_bytes(
            [
                [
                    "Sehr geehrte Damen und Herren, wir freuen uns, dass Sie heute so zahl-",
                    "reich erschienen sind und mit uns auf das vergangene Jahr zurückblicken.",
                    "Es war bewegt.",
                    "",
                    "Ein neuer Absatz beginnt hier.",
                    "1",
                ],
                ["Zweite Seite mit weiterem Text für die Rede.", "2"],
            ]
        )
    )
    return path


def encrypted_pdf(path: Path) -> Path:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(pdf_bytes([["Geheim"]]))).pages:
        writer.add_page(page)
    writer.encrypt("kennwort", algorithm="RC4-128")
    with open(path, "wb") as stream:
        writer.write(stream)
    return path


def image_pdf(path: Path) -> Path:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    with open(path, "wb") as stream:
        writer.write(stream)
    return path


_ODT_NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"'
)


def odt_file(path: Path) -> Path:
    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-content {_ODT_NS} office:version="1.2">
<office:automatic-styles>
<style:style style:name="T1" style:family="text"><style:text-properties fo:font-weight="bold" fo:color="#0000ff"/></style:style>
</office:automatic-styles>
<office:body><office:text>
<text:h text:outline-level="1">Überschrift</text:h>
<text:p>Hallo <text:span text:style-name="T1">blaue</text:span><text:s/>Welt.</text:p>
<text:list><text:list-item><text:p>Listenpunkt</text:p></text:list-item></text:list>
<text:p>[Regie]</text:p>
</office:text></office:body></office:document-content>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        archive.writestr("content.xml", content)
    return path


SRT = """1
00:00:01,000 --> 00:00:03,000
Hallo und willkommen.

2
00:00:03,200 --> 00:00:05,000
Heute geht es um <i>Untertitel</i>.

3
00:00:12,500 --> 00:00:14,000
Nach der Pause geht es weiter.
"""

VTT = """WEBVTT - Beispiel

NOTE Diese Notiz darf nie erscheinen.

STYLE
::cue { color: lime }

intro
00:00.500 --> 00:02.000 align:start
<v Anna>Guten Tag!

00:02.100 --> 00:04.000
<v Ben>Hallo Anna &amp; alle anderen.
"""

FOUNTAIN = """Title: Probeszene
Author: Test

INT. STUDIO - TAG

Die Kamera läuft. /* gestrichen */

ANNA
(freundlich)
Willkommen zu unserer **Sendung**.
Schön, dass du da bist.

BEN
Danke!

CUT TO:

[[Notiz an die Regie]]
"""

MARKDOWN = """# Videoskript

Hallo **alle** und *herzlich* willkommen. [in die Kamera schauen]

- Erster Punkt
- Zweiter Punkt

>>> Demo

//pause

<script>alert(1)</script>

![Bild](https://example.invalid/bild.png) und ein [Link](https://example.invalid/).
"""


def zip_bomb(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", b"\0" * (80 * 1024 * 1024))
    return path


def rewrite_zip(source: Path, target: Path, changes: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as copy:
        for member in original.infolist():
            if member.filename not in changes:
                copy.writestr(member, original.read(member))
        for name, data in changes.items():
            copy.writestr(name, data)
    return target
