"""SBOM (CycloneDX) und THIRD_PARTY_NOTICES für das ausgelieferte Paket.

    python scripts/license_report.py [Zielordner]

Bricht ab, wenn eine Komponente eine unbekannte oder ausgeschlossene Lizenz hat
(PLAN § 9a): AGPL, GPL ohne Ausnahme, nichtkommerzielle Lizenzen.
"""

from __future__ import annotations

import json
import re
import sys
import sysconfig
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import bundle  # noqa: E402

LICENSES = ROOT / "packaging" / "licenses"
# Wo die Paketangaben fehlen oder unbrauchbar sind: geprüfte SPDX-Kennung.
KNOWN = {
    "pyside6-essentials": "LGPL-3.0-only", "shiboken6": "LGPL-3.0-only",
    "python-docx": "MIT", "python-pptx": "MIT", "qrcode": "BSD-3-Clause",
    "defusedxml": "PSF-2.0", "lxml": "BSD-3-Clause", "pillow": "MIT-CMU",
    "cffi": "MIT-0", "pycparser": "BSD-3-Clause", "colorama": "BSD-3-Clause",
    "click": "BSD-3-Clause", "typing-extensions": "PSF-2.0", "mdurl": "MIT",
    "markdown-it-py": "MIT", "h11": "MIT", "anyio": "MIT", "webrtcvad-wheels": "MIT AND BSD-3-Clause",
}
DENIED = re.compile(r"AGPL|(?<!L)GPL(?!.*exception)|non-?commercial|CC-BY-NC|SSPL|BUSL", re.I)


def closure(requirement_file: Path) -> list[str]:
    queue = [
        Requirement(line)
        for line in requirement_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith(("#", "-"))
    ]
    seen: set[str] = set()
    while queue:
        requirement = queue.pop()
        name = canonicalize_name(requirement.name)
        if name in seen or name in bundle.EXCLUDED_DISTRIBUTIONS:
            continue
        seen.add(name)
        for raw in metadata.requires(name) or []:
            child = Requirement(raw)
            if child.marker is None or child.marker.evaluate({"extra": ""}):
                queue.append(child)
    return sorted(seen)


def license_of(distribution) -> str:
    name = canonicalize_name(distribution.metadata["Name"])
    if name in KNOWN:
        return KNOWN[name]
    data = distribution.metadata
    if data.get("License-Expression"):
        return data["License-Expression"]
    text = (data.get("License") or "").strip()
    if text and "\n" not in text and len(text) < 60 and text != "UNKNOWN":
        return text
    for classifier in data.get_all("Classifier") or []:
        if classifier.startswith("License ::"):
            return classifier.rsplit("::", 1)[-1].strip()
    return ""


def license_texts(distribution) -> list[tuple[str, str]]:
    texts = []
    for file in distribution.files or []:
        name = file.name.lower()
        if not (name.startswith(("licen", "copying", "notice", "authors")) or "licenses" in file.parts):
            continue
        if "qt-commercial" in name or file.suffix in (".py", ".pyc"):
            continue
        path = Path(file.locate())
        if path.is_file():
            texts.append((file.name, path.read_text(encoding="utf-8", errors="replace")))
    return texts


def read(name: str) -> str:
    return (LICENSES / name).read_text(encoding="utf-8", errors="replace")


def native_components() -> list[dict]:
    """Bestandteile, die nicht als eigenes Python-Paket auftauchen."""
    python_license = Path(sysconfig.get_paths()["data"]) / "LICENSE.txt"
    if not python_license.is_file():
        python_license = Path(sys.base_prefix) / "LICENSE.txt"
    models = json.loads((ROOT / "src/teleprompter/asr/model_catalog.json").read_text(encoding="utf-8"))
    entries = [
        {"name": "CPython", "version": sys.version.split()[0], "license": "PSF-2.0",
         "texts": [("LICENSE.txt", python_license.read_text(encoding="utf-8", errors="replace"))]},
        {"name": "Qt 6 (Bibliotheken in PySide6-Essentials)",
         "version": metadata.version("PySide6-Essentials"), "license": "LGPL-3.0-only",
         "note": "Dynamisch gelinkt; die DLLs im Ordner _internal/PySide6 dürfen durch eigene "
                 "Fassungen ersetzt werden. Quellcode: https://download.qt.io/official_releases/qt/ "
                 "und https://code.qt.io/cgit/pyside/pyside-setup.git/ (Stand der genannten Version).",
         "texts": [("LGPL-3.0.txt", read("LGPL-3.0.txt")), ("GPL-3.0.txt", read("GPL-3.0.txt"))]},
        {"name": "libvosk (mit Kaldi und OpenFst)", "version": metadata.version("vosk"),
         "license": "Apache-2.0", "texts": [("Apache-2.0.txt", read("Apache-2.0.txt"))]},
        {"name": "libstdc++ und libgcc (mit libvosk geliefert)", "version": "GCC",
         "license": "GPL-3.0-or-later WITH GCC-exception-3.1",
         "texts": [("GCC-RUNTIME-EXCEPTION-3.1.txt", read("GCC-RUNTIME-EXCEPTION-3.1.txt"))]},
        {"name": "winpthreads", "version": "mingw-w64", "license": "MIT AND BSD-3-Clause",
         "texts": [("winpthreads.txt", read("winpthreads.txt"))]},
        {"name": "PortAudio", "version": "mit sounddevice geliefert", "license": "MIT",
         "note": "Ausgeliefert wird nur die Fassung ohne ASIO.",
         "texts": [("PortAudio.txt", read("PortAudio.txt"))]},
        {"name": "PyInstaller-Bootloader", "version": metadata.version("pyinstaller"),
         "license": "GPL-2.0-or-later WITH Bootloader-exception", "texts": []},
    ]
    for model in models:
        if model["engine"] == "vosk" and model["language"] == "de":
            entries.append({"name": model["name"], "version": model["sha256"][:12],
                            "license": model["license"],
                            "note": f"Sprachmodell, © Alpha Cephei Inc. Quelle: {model['source']}",
                            "texts": [("Apache-2.0.txt", read("Apache-2.0.txt"))]})
    return entries


def collect() -> list[dict]:
    components = native_components()
    for name in closure(ROOT / "requirements.in"):
        distribution = metadata.distribution(name)
        components.append({
            "name": distribution.metadata["Name"], "version": distribution.version,
            "license": license_of(distribution), "texts": license_texts(distribution), "purl": name,
        })
    return components


def problems(components: list[dict]) -> list[str]:
    found = []
    for item in components:
        if not item["license"]:
            found.append(f"{item['name']}: Lizenz unbekannt")
        elif DENIED.search(item["license"]) and "exception" not in item["license"].lower():
            if not item["license"].startswith("LGPL"):
                found.append(f"{item['name']}: ausgeschlossene Lizenz {item['license']}")
    return found


def write(components: list[dict], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    notices = ["THIRD PARTY NOTICES – Lokaler Teleprompter", "=" * 60, ""]
    for item in components:
        notices += ["-" * 60, f"{item['name']} {item['version']}", f"Lizenz: {item['license']}"]
        if item.get("note"):
            notices.append(item["note"])
        for filename, text in item["texts"]:
            notices += ["", f"--- {filename} ---", text.rstrip()]
        notices.append("")
    (folder / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(notices), encoding="utf-8")
    sbom = {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "component": {"type": "application", "name": "lokaler-teleprompter", "version": "0.1.0"},
        },
        "components": [
            {
                "type": "library", "name": item["name"], "version": item["version"],
                "licenses": [{"expression": item["license"]}],
                **({"purl": f"pkg:pypi/{item['purl']}@{item['version']}"} if item.get("purl") else {}),
            }
            for item in components
        ],
    }
    (folder / "sbom.cdx.json").write_text(json.dumps(sbom, indent=1, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "lizenzen"
    components = collect()
    write(components, folder)
    for item in components:
        print(f"{item['name']:50} {item['version']:16} {item['license']}")
    without_text = [i["name"] for i in components if not i["texts"]]
    if without_text:
        print("Ohne beigelegten Lizenztext:", ", ".join(without_text))
    found = problems(components)
    for line in found:
        print("FEHLER:", line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
