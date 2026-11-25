"""Modellpakete finden, prüfen und manuell einspielen (PLAN § 9, A3).

Modelle kommen nie aus dem Netz: Sie liegen im Installationsordner oder werden
von der Nutzerin bzw. dem Nutzer als Datei ausgewählt und hier gegen die
bekannte SHA-256-Prüfsumme geprüft.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..core import paths

CATALOG_FILE = Path(__file__).with_name("model_catalog.json")


class ModelError(Exception):
    pass


@dataclass(frozen=True)
class ModelInfo:
    key: str
    engine: str  # „vosk“ oder „whisper“
    language: str  # „de“, „en“ oder „multi“
    name: str  # Ordner- bzw. Dateiname nach der Installation
    package: str  # Dateiname des Pakets
    sha256: str
    size: int
    license: str
    source: str


def catalog() -> list[ModelInfo]:
    return [ModelInfo(**entry) for entry in json.loads(CATALOG_FILE.read_text(encoding="utf-8"))]


def find_model(engine: str, language: str, directories: list[Path] | None = None) -> Path | None:
    """Passendes installiertes Modell; bevorzugt die Katalogreihenfolge."""
    directories = directories or paths.model_dirs()
    for info in catalog():
        if info.engine != engine or info.language not in (language, "multi"):
            continue
        for base in directories:
            candidate = base / info.engine / info.name
            if (engine == "vosk" and candidate.is_dir()) or (engine == "whisper" and candidate.is_file()):
                return candidate
    if engine == "vosk":
        # Selbst abgelegte Modelle nach der Vosk-Namensregel.
        marks = ("-de-", "-de") if language == "de" else ("-en-", "-en")
        for base in directories:
            for candidate in sorted((base / "vosk").glob("vosk-model-*")):
                name = candidate.name + "-"
                if candidate.is_dir() and any(m in name for m in marks):
                    return candidate
    return None


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def identify(package: Path) -> ModelInfo:
    """Paket anhand seiner Prüfsumme erkennen; Unbekanntes wird abgelehnt."""
    checksum = sha256_of(package)
    for info in catalog():
        if info.sha256 == checksum:
            return info
    raise ModelError(
        "Das Modellpaket ist unbekannt oder beschädigt (Prüfsumme passt zu keinem Eintrag "
        f"im Katalog).\nSHA-256: {checksum}"
    )


def install(package: Path, target: Path | None = None) -> Path:
    """Geprüftes Paket in das Benutzerprofil entpacken."""
    package = Path(package)
    info = identify(package)
    base = (target or paths.data_dir() / "models") / info.engine
    base.mkdir(parents=True, exist_ok=True)
    destination = base / info.name
    if info.engine == "whisper":
        shutil.copyfile(package, destination)
        return destination
    with tempfile.TemporaryDirectory(dir=base, prefix=".neu-") as staging:
        with zipfile.ZipFile(package) as archive:
            for member in archive.infolist():
                parts = PurePosixPath(member.filename.replace("\\", "/")).parts
                if not parts or parts[0] != info.name or ".." in parts or ":" in member.filename:
                    raise ModelError("Das Modellpaket enthält unzulässige Pfade.")
            archive.extractall(staging)
        if destination.exists():
            shutil.rmtree(destination)
        (Path(staging) / info.name).replace(destination)
    return destination
