"""Projektdatei ``.tprompt.json`` sowie Export als Markdown/TXT (PLAN § 3.1)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .model import BLOCK_KINDS, SPAN_STYLES, Block, Document, Span

SCHEMA = "tprompt"
SCHEMA_VERSION = 1
SUFFIX = ".tprompt.json"
MAX_PROJECT_BYTES = 10 * 1024 * 1024


class ProjectError(ValueError):
    pass


def to_dict(document: Document) -> dict:
    return {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "title": document.title,
        "language": document.language,
        "source_format": document.source_format,
        "notices": list(document.notices),
        "blocks": [
            {
                "kind": b.kind,
                "text": b.text,
                "level": b.level,
                "meta": b.meta,
                "spans": [[s.start, s.end, s.style, s.value] for s in b.spans],
            }
            for b in document.blocks
        ],
    }


def from_dict(data: object) -> Document:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ProjectError("Keine Teleprompter-Projektdatei.")
    version = data.get("version")
    if not isinstance(version, int) or version < 1:
        raise ProjectError("Projektdatei ohne gültige Schema-Version.")
    if version > SCHEMA_VERSION:
        raise ProjectError(
            f"Projektdatei stammt aus einer neueren Version (Schema {version})."
        )
    try:
        blocks = []
        for raw in data["blocks"]:
            kind = raw["kind"]
            text = raw.get("text", "")
            if kind not in BLOCK_KINDS or not isinstance(text, str):
                raise ProjectError("Projektdatei enthält einen ungültigen Block.")
            spans = []
            for start, end, style, value in raw.get("spans", []):
                if style not in SPAN_STYLES or not 0 <= int(start) < int(end) <= len(text):
                    continue
                spans.append(Span(int(start), int(end), style, None if value is None else str(value)))
            meta = raw.get("meta", {})
            blocks.append(
                Block(kind, text, spans, int(raw.get("level", 0)), meta if isinstance(meta, dict) else {})
            )
        return Document(
            blocks=blocks,
            title=str(data.get("title", "")),
            source_format=str(data.get("source_format", "")),
            language="en" if data.get("language") == "en" else "de",
            notices=[str(n) for n in data.get("notices", [])],
        )
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, ProjectError):
            raise
        raise ProjectError("Projektdatei ist beschädigt.") from error


def write_atomic(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".tp-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def save(document: Document, path: Path) -> None:
    write_atomic(path, json.dumps(to_dict(document), ensure_ascii=False, indent=1))


def load(path: Path) -> Document:
    path = Path(path)
    if path.stat().st_size > MAX_PROJECT_BYTES:
        raise ProjectError("Projektdatei ist zu groß.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ProjectError("Projektdatei ist kein gültiges JSON.") from error
    return from_dict(data)


# ----- Export ---------------------------------------------------------------


def _source_line(block: Block) -> str:
    """Block in der Cue-Konvention, sodass ein Re-Import ihn wiedererkennt."""
    if block.kind == "cue":
        return f"[{block.text}]"
    if block.kind == "pause":
        return f"[Pause {block.meta.get('seconds', 2.0):g}s]"
    if block.kind == "marker":
        return f">>> {block.text}".rstrip()
    if block.kind == "slide_break":
        return f">>> {block.text or 'Folie'}"
    return block.text


def export_text(document: Document) -> str:
    return "\n\n".join(_source_line(b) for b in document.blocks).strip() + "\n"


_MD_WRAP = {"bold": "**", "italic": "*"}


def _markdown_inline(block: Block) -> str:
    marks: list[tuple[int, int, str]] = []
    for span in block.spans:
        wrap = _MD_WRAP.get(span.style)
        if not wrap:
            continue
        segment = block.text[span.start : span.end]
        start = span.start + len(segment) - len(segment.lstrip())
        end = span.end - (len(segment) - len(segment.rstrip()))
        if start < end:
            marks.append((start, end, wrap))
    out: list[str] = []
    for pos in range(len(block.text) + 1):
        # Zuerst innere Auszeichnungen schließen, dann äußere öffnen.
        for start, end, wrap in sorted(marks, key=lambda m: -m[0]):
            if end == pos:
                out.append(wrap)
        for start, end, wrap in sorted(marks, key=lambda m: -m[1]):
            if start == pos:
                out.append(wrap)
        if pos < len(block.text):
            char = block.text[pos]
            out.append("\\" + char if char in "*_`" else char)
    return "".join(out)


def export_markdown(document: Document) -> str:
    parts = []
    for block in document.blocks:
        if block.kind == "heading":
            parts.append("#" * min(max(block.level, 1), 6) + " " + block.text)
        elif block.kind == "paragraph":
            parts.append(_markdown_inline(block).replace("\n", "  \n"))
        elif block.kind == "marker":
            parts.append(f"\\>>> {block.text}".rstrip())
        elif block.kind == "slide_break":
            parts.append(f"\\>>> {block.text or 'Folie'}")
        else:
            parts.append(_source_line(block))
    return "\n\n".join(parts).strip() + "\n"
