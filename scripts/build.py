"""Windows-Paket bauen, Lizenzbericht beilegen, Größe protokollieren (Phase 5, § 9b).

    python scripts/build.py                  # schlankes Paket mit deutschem Modell
    python scripts/build.py --models de,en
    python scripts/build.py --no-trim        # Vergleichsmessung ohne Qt-Verschlankung
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
PACKAGE = "LokalerTeleprompter"


def sizes(folder: Path) -> dict:
    groups: dict[str, int] = defaultdict(int)
    total = 0
    for file in folder.rglob("*"):
        if not file.is_file():
            continue
        size = file.stat().st_size
        total += size
        relative = file.relative_to(folder).as_posix().lower()
        for key, mark in (
            ("Sprachmodelle", "models/"), ("Qt/PySide6", "pyside6/"), ("Qt/PySide6", "shiboken6/"),
            ("Vosk-Bibliothek", "_internal/vosk/"), ("PowerPoint/Word (lxml, Pillow)", "lxml/"),
            ("PowerPoint/Word (lxml, Pillow)", "pil/"), ("Lizenzen", "lizenzen/"),
        ):
            if mark in relative:
                groups[key] += size
                break
        else:
            groups["Python und übrige Pakete"] += size
    return {
        "installiert_mb": round(total / 1e6, 1),
        "bestandteile_mb": {k: round(v / 1e6, 1) for k, v in sorted(groups.items(), key=lambda i: -i[1])},
    }


def packed_size(folder: Path, archive: Path) -> float:
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                target.write(file, Path(PACKAGE) / file.relative_to(folder))
    return round(archive.stat().st_size / 1e6, 1)


def publish(staged: Path, target: Path) -> None:
    """Fertiges Paket an seinen Platz bringen, ohne den Zielordner selbst zu löschen.

    Ein Editor oder eine Konsole mit diesem Arbeitsverzeichnis sperrt den Ordner,
    nicht aber seinen Inhalt. Läuft das Programm noch, bleibt die alte Fassung
    unangetastet.
    """
    old = target / "Teleprompter.exe"
    try:
        old.unlink(missing_ok=True)
    except PermissionError as error:
        raise SystemExit(
            f"Bitte zuerst den Teleprompter schließen. Das neue Paket liegt in {staged}."
        ) from error
    target.mkdir(parents=True, exist_ok=True)
    for entry in target.iterdir():
        shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
    shutil.copytree(staged, target, dirs_exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="de", help="gebündelte Sprachmodelle, z. B. „de,en“")
    parser.add_argument("--no-trim", action="store_true")
    parser.add_argument("--name", default="", help="Name der Größentabelle")
    arguments = parser.parse_args()

    environment = dict(os.environ, TELEPROMPTER_MODELS=arguments.models,
                       TELEPROMPTER_TRIM="0" if arguments.no_trim else "1")
    if sys.platform == "win32":
        # Suchpfad bereinigen, sonst sammelt PyInstaller DLLs fremder Programme ein.
        windows = os.environ.get("SystemRoot", r"C:\Windows")
        environment["PATH"] = os.pathsep.join(
            [str(Path(sys.executable).parent), sys.base_prefix, str(Path(windows) / "System32"), windows]
        )
    # Erst in einen Zwischenordner bauen: Schlägt etwas fehl, bleibt das bisherige
    # Programm unter dist benutzbar.
    staging = ROOT / "build" / "staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
             "--distpath", str(staging), "--workpath", str(ROOT / "build"),
             str(ROOT / "packaging" / "teleprompter.spec")],
            cwd=ROOT, env=environment, check=True,
        )
    finally:
        # PyInstallers Zwischendatei hat kein „_internal“ neben sich. Wer sie startet,
        # erhält „Failed to load Python DLL“ – deshalb bleibt nur die exe unter dist.
        (ROOT / "build" / "teleprompter" / "Teleprompter.exe").unlink(missing_ok=True)
    folder = staging / PACKAGE
    licenses = folder / "lizenzen"
    subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "license_report.py"), str(licenses)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    for script in ("install.ps1", "uninstall.ps1", "LIESMICH.txt"):
        shutil.copy(ROOT / "packaging" / script, folder / script)

    import bundle

    present = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()]
    forbidden = [p for p in present if not bundle.allowed(p)]
    if forbidden:
        raise SystemExit("Unzulässige Dateien im Paket:\n" + "\n".join(forbidden))
    publish(folder, ROOT / "dist" / PACKAGE)
    shutil.rmtree(staging, ignore_errors=True)
    folder = ROOT / "dist" / PACKAGE
    name = arguments.name or f"{arguments.models.replace(',', '-')}{'-ungekuerzt' if arguments.no_trim else ''}"
    result = {"variante": name, **sizes(folder)}
    result["gepackt_mb"] = packed_size(folder, ROOT / "dist" / f"{PACKAGE}-{name}.zip")
    report = ROOT / "messdaten" / "paketgroessen"
    report.mkdir(parents=True, exist_ok=True)
    (report / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
