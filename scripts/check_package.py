"""Gebautes Paket prüfen: Selbsttest mit Importen und Erkennung, Netzbeobachtung.

    python scripts/check_package.py             # ohne sichtbare Fenster
    python scripts/check_package.py --visible   # echte Fenster (prüft auch das Ausblenden)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import corpus  # noqa: E402
from egress_check import monitor, static_package  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--visible", action="store_true")
    arguments = parser.parse_args()
    package = ROOT / "dist" / "LokalerTeleprompter"
    executable = package / "Teleprompter.exe"
    if not executable.is_file():
        raise SystemExit("Zuerst bauen: python scripts/build.py")

    name = "paket-sichtbar" if arguments.visible else "paket"
    folder = ROOT / "build" / name
    shutil.rmtree(folder, ignore_errors=True)
    inputs = folder / "eingaben"
    inputs.mkdir(parents=True)
    corpus.word_file(inputs / "a.docx")
    corpus.powerpoint_file(inputs / "b.pptx")
    corpus.pdf_file(inputs / "c.pdf")
    corpus.rtf_file(inputs / "d.rtf")
    corpus.odt_file(inputs / "e.odt")
    (inputs / "f.md").write_text(corpus.MARKDOWN, encoding="utf-8")
    (inputs / "g.vtt").write_text(corpus.VTT, encoding="utf-8")
    (inputs / "h.fountain").write_text(corpus.FOUNTAIN, encoding="utf-8")

    environment = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    environment["TELEPROMPTER_HOME"] = str(folder / "profil")
    # Nur Windows im Suchpfad: Das Paket muss ohne Entwicklungsumgebung laufen.
    windows = environment.get("SystemRoot", r"C:\Windows")
    environment["PATH"] = os.pathsep.join([str(Path(windows) / "System32"), windows])
    if not arguments.visible:
        environment["QT_QPA_PLATFORM"] = "offscreen"
        environment["QT_QPA_FONTDIR"] = str(Path(windows) / "Fonts")
    # netstat liegt in System32 und bleibt damit auffindbar.
    result = monitor([str(executable), "--smoke-test", str(folder)], environment, 180)
    report_file = folder / "bericht.json"
    result["selbsttest"] = (
        json.loads(report_file.read_text(encoding="utf-8")) if report_file.is_file() else None
    )
    result["statische_funde"] = static_package(package)
    (folder / "pruefung.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    passed = (
        result["rueckgabe"] == 0 and not result["verstoesse"] and not result["statische_funde"]
        and result["selbsttest"] and result["selbsttest"]["bestanden"]
    )
    print("BESTANDEN" if passed else "NICHT BESTANDEN")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
