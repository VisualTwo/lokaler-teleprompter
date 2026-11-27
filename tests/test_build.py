"""Paketbau: Das fertige Paket ersetzt das alte, ohne den Zielordner zu löschen."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build  # noqa: E402


def package(folder, content):
    (folder / "_internal").mkdir(parents=True)
    (folder / "_internal" / "bibliothek.dll").write_text(content)
    (folder / "Teleprompter.exe").write_text(content)
    return folder


def test_publish_replaces_content_but_keeps_the_folder(tmp_path):
    target = package(tmp_path / "dist", "alt")
    (target / "veraltet.txt").write_text("weg")
    before = target.stat().st_ino
    build.publish(package(tmp_path / "neu", "neu"), target)
    assert target.stat().st_ino == before
    assert (target / "Teleprompter.exe").read_text() == "neu"
    assert (target / "_internal" / "bibliothek.dll").read_text() == "neu"
    assert not (target / "veraltet.txt").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Dateisperren verhalten sich nur unter Windows so")
def test_publish_leaves_running_program_untouched(tmp_path):
    target = package(tmp_path / "dist", "alt")
    staged = package(tmp_path / "neu", "neu")
    with open(target / "Teleprompter.exe", "rb"):  # wie ein laufendes Programm
        with pytest.raises(SystemExit, match="schließen"):
            build.publish(staged, target)
    assert (target / "_internal" / "bibliothek.dll").read_text() == "alt"


def test_publish_into_missing_folder(tmp_path):
    build.publish(package(tmp_path / "neu", "neu"), tmp_path / "dist" / "Programm")
    assert (tmp_path / "dist" / "Programm" / "Teleprompter.exe").exists()
