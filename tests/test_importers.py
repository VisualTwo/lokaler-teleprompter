import time
import zipfile

import corpus
import pytest

from teleprompter.core import project
from teleprompter.importers import clipboard, runner
from teleprompter.importers.registry import load_in_process
from teleprompter.importers.safety import ImportFailure


def kinds(document):
    return [b.kind for b in document.blocks]


def full_text(document):
    return "\n".join(b.text for b in document.blocks)


def styled(document, style):
    return [b.text[s.start : s.end] for b in document.blocks for s in b.spans if s.style == style]


def failure(path, **options):
    with pytest.raises(ImportFailure) as caught:
        load_in_process(path, options)
    return caught.value


# ----- Text und Kodierungen ---------------------------------------------------


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252", "utf-16-le"])
def test_text_encodings(tmp_path, encoding):
    path = tmp_path / "t.txt"
    source = "Schöne Grüße aus Köln.\n\nZweiter Absatz über Ärger – und „Zitate“."
    path.write_bytes(source.encode(encoding))
    document = load_in_process(path)
    assert full_text(document) == "Schöne Grüße aus Köln.\nZweiter Absatz über Ärger – und „Zitate“."


def test_text_manual_encoding_override(tmp_path):
    path = tmp_path / "t.txt"
    path.write_bytes("Grüße".encode("cp850"))
    assert full_text(load_in_process(path, {"encoding": "cp850"})) == "Grüße"
    assert failure(path, encoding="utf-8").code == "encoding"


def test_empty_and_blank_files(tmp_path):
    empty = tmp_path / "leer.txt"
    empty.write_bytes(b"")
    assert failure(empty).code == "empty"
    blank = tmp_path / "blank.txt"
    blank.write_text("   \n\n  ", encoding="utf-8")
    assert failure(blank).code == "no_text"


def test_binary_is_rejected(tmp_path):
    path = tmp_path / "bin.txt"
    path.write_bytes(bytes(range(256)) * 20)
    # Entweder abgelehnt oder ohne Steuerzeichen gelesen – nie ein Absturz.
    try:
        assert "\x00" not in full_text(load_in_process(path))
    except ImportFailure as error:
        assert error.code in ("binary", "no_text", "encoding")


def test_long_paragraph(tmp_path):
    path = tmp_path / "lang.txt"
    path.write_text("Wort " * 20000, encoding="utf-8")
    document = load_in_process(path)
    assert len(document.render().tokens) == 20000


def test_cue_conventions(tmp_path):
    path = tmp_path / "c.txt"
    path.write_text(
        "Hallo [kurz warten] zusammen.\n[Blick in die Kamera]\n>>> Teil 2\n"
        "//pause\n[Pause 4,5s]\nWeiter //pause im Satz.",
        encoding="utf-8",
    )
    document = load_in_process(path)
    assert kinds(document) == ["paragraph", "cue", "marker", "pause", "pause", "paragraph"]
    assert document.blocks[4].meta["seconds"] == 4.5
    assert styled(document, "cue") == ["[kurz warten]", "//pause"]
    spoken = [t.text for t in document.render().spoken_tokens()]
    assert spoken == ["Hallo", "zusammen.", "Weiter", "im", "Satz."]


# ----- Markdown ---------------------------------------------------------------


def test_markdown(tmp_path):
    path = tmp_path / "v.md"
    path.write_text(corpus.MARKDOWN, encoding="utf-8")
    document = load_in_process(path)
    assert document.blocks[0].kind == "heading"
    assert styled(document, "bold") == ["alle"]
    assert styled(document, "italic") == ["herzlich"]
    assert "• Erster Punkt" in full_text(document)
    assert "marker" in kinds(document) and "pause" in kinds(document)
    assert "<script>" in full_text(document)  # Text, nie ausgeführt
    assert "example.invalid" not in full_text(document)
    assert any("Bilder" in n for n in document.notices)


# ----- Word -------------------------------------------------------------------


def test_word_formatting_and_losses(tmp_path):
    document = load_in_process(corpus.word_file(tmp_path / "r.docx"))
    assert document.title == "Testrede"
    assert kinds(document)[:2] == ["heading", "paragraph"]
    assert styled(document, "bold") == ["fetten"]
    assert styled(document, "italic") == ["kursiven"]
    assert styled(document, "underline") == ["unterstrichenen"]
    assert styled(document, "color") == ["roten"]
    assert styled(document, "highlight") == ["markierten"]
    text = full_text(document)
    assert "• Erster Punkt" in text
    assert "Zelle links" in text and "Zelle rechts" in text
    assert "Neu eingefügt." in text and "Weg damit." not in text
    assert {"cue", "marker", "pause"} <= set(kinds(document))
    assert any("Änderungsverfolgung" in n for n in document.notices)
    assert any("Tabellen" in n for n in document.notices)


def test_word_external_relationship_and_macros_are_reported(tmp_path):
    source = corpus.word_file(tmp_path / "a.docx")
    with zipfile.ZipFile(source) as archive:
        rels = archive.read("word/_rels/document.xml.rels")
    rels = rels.replace(
        b"</Relationships>",
        b'<Relationship Id="rIdX" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        b'relationships/hyperlink" Target="http://example.invalid/" TargetMode="External"/>'
        b"</Relationships>",
    )
    target = corpus.rewrite_zip(
        source, tmp_path / "b.docx",
        {"word/_rels/document.xml.rels": rels, "word/vbaProject.bin": b"makro"},
    )
    document = load_in_process(target)
    assert any("Externe" in n for n in document.notices)
    assert any("Makros" in n for n in document.notices)


def test_xml_entities_are_rejected(tmp_path):
    source = corpus.word_file(tmp_path / "a.docx")
    evil = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a SYSTEM "file:///c:/windows/win.ini">]>'
        b"<x>&a;</x>"
    )
    target = corpus.rewrite_zip(source, tmp_path / "b.docx", {"word/document.xml": evil})
    assert failure(target).code == "xml_entities"


def test_zip_bomb(tmp_path):
    started = time.monotonic()
    assert failure(corpus.zip_bomb(tmp_path / "bombe.docx")).code == "zip_bomb"
    assert time.monotonic() - started < 5


def test_zip_traversal(tmp_path):
    path = tmp_path / "t.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../../boese.txt", "x")
    assert failure(path).code == "zip_traversal"


def test_too_many_zip_members(tmp_path):
    path = tmp_path / "v.pptx"
    with zipfile.ZipFile(path, "w") as archive:
        for i in range(3100):
            archive.writestr(f"x/{i}", "")
    assert failure(path).code == "zip_members"


def test_encrypted_office_and_corrupt(tmp_path):
    ole = tmp_path / "geheim.docx"
    ole.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 512)
    assert failure(ole).code == "encrypted"
    broken = tmp_path / "kaputt.pptx"
    broken.write_bytes(b"PK\x03\x04 nichts")
    assert failure(broken).code == "corrupt"


def test_unsupported_formats(tmp_path):
    for name in ("a.doc", "a.key", "a.xyz"):
        path = tmp_path / name
        path.write_bytes(b"x")
        assert failure(path).code == "unsupported"


# ----- PowerPoint -------------------------------------------------------------


def test_powerpoint_notes(tmp_path):
    path = corpus.powerpoint_file(tmp_path / "p.pptx")
    before = path.read_bytes()
    document = load_in_process(path)
    slides = [b for b in document.blocks if b.kind == "slide_break"]
    assert [b.meta["slide"] for b in slides] == [1, 2, 3, 4, 6]
    assert [b.meta["notes"] for b in slides] == [True, False, False, False, True]
    assert slides[0].text == "Folie 1: Einstieg"
    assert "keine Notizen" in slides[1].text
    assert "ausgeblendet" not in full_text(document).split("Folie 6")[1]
    assert "Diese Folie ist ausgeblendet." not in full_text(document)
    assert styled(document, "bold") == ["Wichtig ist die Farbe."]
    assert styled(document, "color") == ["Wichtig ist die Farbe."]
    assert "pause" in kinds(document)
    assert "Folien ohne Notizen: 2, 3, 4." in document.notices
    assert path.read_bytes() == before  # Import schreibt nie zurück


def test_powerpoint_hidden_slides_optional(tmp_path):
    path = corpus.powerpoint_file(tmp_path / "p.pptx")
    document = load_in_process(path, {"skip_hidden_slides": False})
    assert "Diese Folie ist ausgeblendet." in full_text(document)


def test_powerpoint_does_not_create_notes_slides(tmp_path, monkeypatch):
    from pptx.slide import Slide

    path = corpus.powerpoint_file(tmp_path / "p.pptx")
    original = Slide.notes_slide.fget

    def guarded(slide):
        assert slide.has_notes_slide, "Zugriff hätte eine Notizfolie erzeugt"
        return original(slide)

    monkeypatch.setattr(Slide, "notes_slide", property(guarded))
    load_in_process(path)


# ----- RTF, PDF, ODT ----------------------------------------------------------


def test_rtf(tmp_path):
    document = load_in_process(corpus.rtf_file(tmp_path / "r.rtf"))
    text = full_text(document)
    assert text.startswith("Grüße aus München mit fett")
    assert "Euro: € und Gedankenstrich — fertig." in text
    assert "Arial" not in text and "Test;" not in text
    assert styled(document, "bold") == ["fett"]
    assert styled(document, "italic") == ["kursiv"]
    assert styled(document, "underline") == ["unterstrichen"]
    assert styled(document, "color") == ["rot"]
    assert styled(document, "highlight") == ["gelb"]
    assert {"cue", "marker"} <= set(kinds(document))


@pytest.mark.parametrize("data", [b"kein rtf", b"{\\rtf1 " + b"{" * 5000, b"{\\rtf1 \\bin999 x}"])
def test_rtf_rejects_garbage(tmp_path, data):
    path = tmp_path / "r.rtf"
    path.write_bytes(data)
    assert failure(path).code == "corrupt"


def test_pdf_reflow(tmp_path):
    document = load_in_process(corpus.pdf_file(tmp_path / "r.pdf"))
    texts = [b.text for b in document.blocks]
    assert "zahlreich erschienen" in texts[0]
    assert "Ein neuer Absatz beginnt hier." in texts
    assert not any(t in ("1", "2") for t in texts)


def test_pdf_problem_cases(tmp_path):
    assert failure(corpus.encrypted_pdf(tmp_path / "e.pdf")).code == "encrypted"
    assert failure(corpus.image_pdf(tmp_path / "i.pdf")).code == "no_text"
    broken = tmp_path / "b.pdf"
    broken.write_bytes(b"%PDF-1.4\nMuell")
    assert failure(broken).code in ("corrupt", "no_text")


def test_odt(tmp_path):
    document = load_in_process(corpus.odt_file(tmp_path / "o.odt"))
    assert kinds(document) == ["heading", "paragraph", "paragraph", "cue"]
    assert document.blocks[1].text == "Hallo blaue Welt."
    assert styled(document, "bold") == ["blaue"]
    assert styled(document, "color") == ["blaue"]


# ----- Untertitel, Fountain, Zwischenablage -----------------------------------


def test_srt(tmp_path):
    path = tmp_path / "u.srt"
    path.write_text(corpus.SRT, encoding="utf-8")
    document = load_in_process(path)
    assert [b.meta["time"] for b in document.blocks if b.kind == "marker"] == [1.0, 12.5]
    assert "Heute geht es um Untertitel." in full_text(document)


def test_vtt_ignores_notes_and_keeps_speakers(tmp_path):
    path = tmp_path / "u.vtt"
    path.write_text(corpus.VTT, encoding="utf-8")
    document = load_in_process(path)
    text = full_text(document)
    assert "Notiz" not in text and "lime" not in text and "intro" not in text
    assert [b.text for b in document.blocks if b.kind == "cue"] == ["Anna", "Ben"]
    assert "Hallo Anna & alle anderen." in text


def test_fountain(tmp_path):
    path = tmp_path / "s.fountain"
    path.write_text(corpus.FOUNTAIN, encoding="utf-8")
    document = load_in_process(path)
    assert document.title == "Probeszene"
    spoken = " ".join(t.text for t in document.render().spoken_tokens())
    assert spoken == "Willkommen zu unserer Sendung. Schön, dass du da bist. Danke!"
    cues = [b.text for b in document.blocks if b.kind == "cue"]
    assert "freundlich" in cues and "ANNA" in cues and "CUT TO:" in cues
    assert "Notiz" not in full_text(document) and "gestrichen" not in full_text(document)


def test_clipboard_html():
    document = clipboard.from_clipboard(
        "egal", "<html><head><style>p{}</style></head><body><h2>Titel</h2>"
        "<p>Ein <b>fettes</b> Wort.<script>evil()</script></p><ul><li>Punkt</li></ul>"
        "<img src='http://example.invalid/x.png'></body></html>",
    )
    assert kinds(document) == ["heading", "paragraph", "paragraph"]
    assert document.blocks[1].text == "Ein fettes Wort."
    assert styled(document, "bold") == ["fettes"]
    assert document.blocks[2].text == "• Punkt"


def test_clipboard_plain_keeps_cues():
    document = clipboard.from_clipboard("Hallo\n[winken]\nTschüss")
    assert kinds(document) == ["paragraph", "cue", "paragraph"]


# ----- Projektdatei ------------------------------------------------------------


def test_project_roundtrip_and_export(tmp_path):
    original = load_in_process(corpus.word_file(tmp_path / "r.docx"))
    saved = tmp_path / f"r{project.SUFFIX}"
    project.save(original, saved)
    loaded = load_in_process(saved)
    assert project.to_dict(loaded)["blocks"] == project.to_dict(original)["blocks"]

    markdown = tmp_path / "e.md"
    markdown.write_text(project.export_markdown(original), encoding="utf-8")
    again = load_in_process(markdown)
    assert styled(again, "bold") == ["fetten"]
    assert {"cue", "pause", "heading"} <= set(kinds(again))

    plain = tmp_path / "e.txt"
    plain.write_text(project.export_text(original), encoding="utf-8")
    assert {"cue", "marker", "pause"} <= set(kinds(load_in_process(plain)))


@pytest.mark.parametrize(
    "content",
    ["nein", "[]", '{"schema":"tprompt","version":99,"blocks":[]}',
     '{"schema":"tprompt","version":1,"blocks":[{"kind":"x"}]}', "[" * 100000],
)
def test_project_rejects_invalid(tmp_path, content):
    path = tmp_path / f"x{project.SUFFIX}"
    path.write_text(content, encoding="utf-8")
    assert failure(path).code == "corrupt"


# ----- Fuzzing ------------------------------------------------------------------


@pytest.mark.parametrize("suffix", [".docx", ".pptx", ".pdf", ".rtf", ".odt", ".srt", ".fountain", ".md"])
def test_mutated_files_never_crash(tmp_path, suffix):
    import random

    builders = {
        ".docx": corpus.word_file, ".pptx": corpus.powerpoint_file, ".pdf": corpus.pdf_file,
        ".rtf": corpus.rtf_file, ".odt": corpus.odt_file,
    }
    source = tmp_path / f"s{suffix}"
    if suffix in builders:
        builders[suffix](source)
    else:
        text = {".srt": corpus.SRT, ".fountain": corpus.FOUNTAIN, ".md": corpus.MARKDOWN}[suffix]
        source.write_text(text, encoding="utf-8")
    data = source.read_bytes()
    rng = random.Random(1234)
    target = tmp_path / f"m{suffix}"
    for round_ in range(60):
        mutated = bytearray(data)
        for _ in range(rng.randint(1, 20)):
            position = rng.randrange(len(mutated))
            mutated[position] = rng.randrange(256)
        if round_ % 4 == 0:
            del mutated[rng.randrange(1, len(mutated)) :]
        target.write_bytes(bytes(mutated))
        try:
            load_in_process(target)
        except ImportFailure:
            pass
        except Exception as error:  # in der App fängt der Hilfsprozess auch das
            assert not isinstance(error, (MemoryError, SystemError)), error


# ----- Hilfsprozess ------------------------------------------------------------


def test_runner_imports_in_child_process(tmp_path):
    path = tmp_path / "t.txt"
    path.write_text("Hallo aus dem Hilfsprozess.", encoding="utf-8")
    document = runner.import_file(path)
    assert full_text(document) == "Hallo aus dem Hilfsprozess."


def test_runner_reports_errors(tmp_path):
    with pytest.raises(ImportFailure) as caught:
        runner.import_file(tmp_path / "fehlt.txt")
    assert caught.value.code == "not_found"


def _sleeping_worker(path, options, connection, memory):
    time.sleep(60)


def _crashing_worker(path, options, connection, memory):
    import os

    os._exit(3)


def test_runner_timeout_and_crash(tmp_path):
    started = time.monotonic()
    with pytest.raises(ImportFailure) as caught:
        runner.import_file(tmp_path, timeout=1.5, worker=_sleeping_worker)
    assert caught.value.code == "timeout"
    assert time.monotonic() - started < 15
    with pytest.raises(ImportFailure) as caught:
        runner.import_file(tmp_path, worker=_crashing_worker)
    assert caught.value.code == "crashed"
