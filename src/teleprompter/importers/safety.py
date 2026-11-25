"""Regeln für nicht vertrauenswürdige Eingaben (PLAN § 6.1)."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


class ImportFailure(Exception):
    """Verständliche Fehlermeldung für die Oberfläche."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Limits:
    max_file_bytes: int = 30 * 1024 * 1024
    max_zip_members: int = 3000
    max_unpacked_bytes: int = 200 * 1024 * 1024
    max_member_bytes: int = 60 * 1024 * 1024
    max_ratio: int = 120
    ratio_floor_bytes: int = 1024 * 1024
    max_text_chars: int = 600_000
    max_pdf_pages: int = 600
    timeout_seconds: float = 30.0
    memory_bytes: int = 1024 * 1024 * 1024


DEFAULT_LIMITS = Limits()

_OLE_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")
_XML_SUFFIXES = (".xml", ".rels", ".vml")
_FORBIDDEN_XML = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_EXTERNAL_REL = re.compile(rb"TargetMode\s*=\s*[\"']External[\"']")


def check_file(path: Path, limits: Limits = DEFAULT_LIMITS) -> None:
    if not path.is_file():
        raise ImportFailure("not_found", "Datei nicht gefunden.")
    size = path.stat().st_size
    if size == 0:
        raise ImportFailure("empty", "Die Datei ist leer.")
    if size > limits.max_file_bytes:
        raise ImportFailure(
            "too_large",
            f"Die Datei ist größer als {limits.max_file_bytes // (1024 * 1024)} MB.",
        )


@dataclass
class ZipReport:
    external_links: int = 0
    has_macros: bool = False


def check_zip(path: Path, limits: Limits = DEFAULT_LIMITS) -> ZipReport:
    """ZIP-Container (OOXML/ODF) prüfen, bevor eine Bibliothek ihn öffnet.

    Die angegebenen Größen werden durch tatsächliches, gedeckeltes Entpacken
    nachgeprüft – ein gefälschtes Inhaltsverzeichnis hilft damit nicht.
    """
    with open(path, "rb") as stream:
        if stream.read(8) == _OLE_MAGIC:
            raise ImportFailure(
                "encrypted",
                "Die Datei ist verschlüsselt oder im alten Office-Format (.doc/.ppt). "
                "Bitte ohne Kennwort als .docx/.pptx speichern.",
            )
    report = ZipReport()
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > limits.max_zip_members:
                raise ImportFailure("zip_members", "Das Archiv enthält zu viele Einträge.")
            declared = sum(m.file_size for m in members)
            if declared > limits.max_unpacked_bytes:
                raise ImportFailure("zip_bomb", "Das Archiv wäre entpackt zu groß.")
            total = 0
            for member in members:
                name = member.filename.replace("\\", "/")
                parts = PurePosixPath(name).parts
                if name.startswith("/") or ".." in parts or (parts and ":" in parts[0]):
                    raise ImportFailure("zip_traversal", "Das Archiv enthält unzulässige Pfade.")
                if member.flag_bits & 0x1:
                    raise ImportFailure("encrypted", "Die Datei ist verschlüsselt.")
                if member.file_size > limits.max_member_bytes:
                    raise ImportFailure("zip_bomb", "Ein Archiv-Eintrag ist zu groß.")
                if (
                    member.file_size > limits.ratio_floor_bytes
                    and member.file_size > limits.max_ratio * max(member.compress_size, 1)
                ):
                    raise ImportFailure(
                        "zip_bomb", "Verdächtiges Kompressionsverhältnis (ZIP-Bombe)."
                    )
                if name.lower().endswith("vbaproject.bin"):
                    report.has_macros = True
                is_xml = name.lower().endswith(_XML_SUFFIXES)
                size, tail = 0, b""
                with archive.open(member) as handle:
                    while chunk := handle.read(65536):
                        size += len(chunk)
                        total += len(chunk)
                        if size > limits.max_member_bytes or total > limits.max_unpacked_bytes:
                            raise ImportFailure("zip_bomb", "Das Archiv wäre entpackt zu groß.")
                        if is_xml:
                            window = tail + chunk
                            # UTF-16-kodiertes XML würde die Bytesuche umgehen.
                            if size == len(chunk) and chunk[:2] in (b"\xff\xfe", b"\xfe\xff"):
                                raise ImportFailure("xml_encoding", "Unzulässige XML-Kodierung.")
                            if _FORBIDDEN_XML.search(window):
                                raise ImportFailure(
                                    "xml_entities", "Die Datei enthält unzulässige XML-Definitionen."
                                )
                            if name.endswith(".rels"):
                                report.external_links += len(_EXTERNAL_REL.findall(window))
                                report.external_links -= len(_EXTERNAL_REL.findall(tail))
                            tail = window[-64:]
    except zipfile.BadZipFile as error:
        raise ImportFailure("corrupt", "Die Datei ist beschädigt oder kein gültiges Dokument.") from error
    except (NotImplementedError, RuntimeError, OSError, EOFError) as error:
        raise ImportFailure("corrupt", "Das Archiv kann nicht gelesen werden.") from error
    return report


def check_text_length(total: int, limits: Limits = DEFAULT_LIMITS) -> None:
    if total > limits.max_text_chars:
        raise ImportFailure("too_long", "Das Skript ist zu lang für den Prompter.")
