"""Reiner Text mit Zeichensatzerkennung (PLAN § 6, MVP)."""

from __future__ import annotations

import codecs
import re
from pathlib import Path

from ..core.model import Block, Document
from .safety import ImportFailure

_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
# Für den manuellen Override in der Oberfläche.
ENCODINGS = ("utf-8", "cp1252", "iso-8859-15", "utf-16", "cp850", "mac-roman")


def decode(data: bytes, encoding: str | None = None) -> tuple[str, str, str]:
    """Liefert (Text, Kodierung, Herkunft: „vorgabe“/„bom“/„utf-8“/„erkannt“)."""
    if encoding:
        try:
            return data.decode(encoding), encoding, "vorgabe"
        except (UnicodeDecodeError, LookupError) as error:
            raise ImportFailure(
                "encoding", f"Die Datei lässt sich nicht als {encoding} lesen."
            ) from error
    for bom, name in _BOMS:
        if data.startswith(bom):
            try:
                return data.decode(name), name, "bom"
            except UnicodeDecodeError as error:
                raise ImportFailure("encoding", "Beschädigte Zeichenkodierung.") from error
    if b"\x00" not in data:
        try:
            return data.decode("utf-8"), "utf-8", "utf-8"
        except UnicodeDecodeError:
            pass
    guessed = _guess(data)
    try:
        text = data.decode(guessed)
    except (UnicodeDecodeError, LookupError):
        guessed, text = "cp1252", data.decode("cp1252", errors="replace")
    if "\x00" in text:
        raise ImportFailure("binary", "Die Datei enthält keinen lesbaren Text.")
    return text, guessed, "erkannt"


def _guess(data: bytes) -> str:
    sample = data[:200_000]
    if sample.count(0) > len(sample) // 5:
        even = sample[0::2].count(0)
        return "utf-16-be" if even > sample[1::2].count(0) else "utf-16-le"
    # Westeuropäischer Normalfall: Umlaute in cp1252 haben Vorrang vor der
    # statistischen Erkennung, die bei kurzen Texten oft danebenliegt.
    try:
        decoded = sample.decode("cp1252")
        high = [c for c in decoded if ord(c) > 127]
        plausible = sum(c in "äöüÄÖÜßéèàáçñ€„“”‚‘’–—…§°·•½¼²³µ×«»" for c in high)
        if high and plausible / len(high) >= 0.9:
            return "cp1252"
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(sample).best()
        if best:
            return best.encoding
    except ImportError:
        pass
    return "cp1252"


def normalize_newlines(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n")
    text = text.replace("\u2029", "\n\n").replace("\t", " ").replace("\x0b", "\n").replace("\x0c", "\n\n")
    return "".join(c for c in text if c == "\n" or c.isprintable() or c in "\xa0\xad\u200d\u202f")


def paragraphs(text: str) -> list[Block]:
    """Leerzeilen trennen Absätze; einfache Umbrüche bleiben erhalten."""
    blocks = []
    for chunk in re.split(r"\n[ \t\xa0]*\n", normalize_newlines(text)):
        lines = [line.strip() for line in chunk.split("\n")]
        joined = "\n".join(line for line in lines if line)
        if joined:
            blocks.append(Block("paragraph", joined))
    return blocks


def read_text(path: Path, encoding: str | None = None) -> tuple[str, list[str]]:
    text, used, origin = decode(Path(path).read_bytes(), encoding)
    notices = []
    if origin in ("erkannt", "vorgabe"):
        word = "erkannt" if origin == "erkannt" else "vorgegeben"
        notices.append(f"Zeichenkodierung {word}: {used}. Bei falschen Umlauten Kodierung manuell wählen.")
    return text, notices


def load(path: Path, options: dict) -> Document:
    text, notices = read_text(path, options.get("encoding"))
    return Document(blocks=paragraphs(text), notices=notices)
