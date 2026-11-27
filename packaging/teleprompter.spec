# PyInstaller „onedir“ (PLAN § 9). Aufruf über scripts/build.py.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
sys.path.insert(0, SPECPATH)
import bundle  # noqa: E402

SOURCE = ROOT / "src" / "teleprompter"
trim = os.environ.get("TELEPROMPTER_TRIM", "1") == "1"
languages = os.environ.get("TELEPROMPTER_MODELS", "de").split(",")

datas = [
    (str(SOURCE / "ui" / "qml"), "teleprompter/ui/qml"),
    (str(SOURCE / "director" / "web"), "teleprompter/director/web"),
    (str(SOURCE / "asr" / "model_catalog.json"), "teleprompter/asr"),
    (str(SOURCE / "assets" / "icon.ico"), "teleprompter/assets"),
    (str(SOURCE / "assets" / "icon.svg"), "teleprompter/assets"),
]
datas += copy_metadata("webrtcvad-wheels")

import json

for entry in json.loads((SOURCE / "asr" / "model_catalog.json").read_text(encoding="utf-8")):
    if entry["engine"] == "vosk" and entry["language"] in languages:
        model = ROOT / "models" / "vosk" / entry["name"]
        if not model.is_dir():
            raise SystemExit(f"Modell fehlt: {model}")
        datas.append((str(model), f"models/vosk/{entry['name']}"))

import importlib.util

vosk_dir = Path(importlib.util.find_spec("vosk").submodule_search_locations[0])
binaries = [(str(dll), "vosk") for dll in vosk_dir.glob("*.dll")]

# Die Importer werden erst zur Laufzeit geladen. ``collect_submodules`` findet sie
# nur, wenn das Paket schon hier importierbar ist – sonst liefert es still nichts.
sys.path.insert(0, str(ROOT / "src"))
hidden = collect_submodules("teleprompter") + collect_submodules("uvicorn")
if "teleprompter.importers.word" not in hidden:
    raise SystemExit("Untermodule von teleprompter wurden nicht gefunden.")

a = Analysis(
    [str(SOURCE / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=bundle.EXCLUDED_MODULES,
    noarchive=False,
)
if trim:
    a.binaries = [item for item in a.binaries if bundle.keep(item[0])]
    a.datas = [item for item in a.datas if bundle.keep(item[0])]

a.binaries = [item for item in a.binaries if bundle.allowed(item[0])]
a.datas = [item for item in a.datas if bundle.allowed(item[0])]

# Nur Dateien aus Projekt, Python und Windows – nie Zufallsfunde aus dem PATH.
trusted = [
    os.path.normcase(os.path.abspath(p))
    for p in (ROOT, sys.prefix, sys.base_prefix, os.environ.get("SystemRoot", r"C:\Windows"))
]
foreign = [
    f"{name} <- {source}"
    for name, source, _ in list(a.binaries) + list(a.datas)
    if source and not any(os.path.normcase(os.path.abspath(source)).startswith(t + os.sep) for t in trusted)
    and not name.lower().startswith(("api-ms-win-", "ucrtbase"))
]
if foreign:
    raise SystemExit("Fremde Dateien im Paket:\n" + "\n".join(foreign))

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="Teleprompter",
    icon=str(SOURCE / "assets" / "icon.ico"),
    console=False,
    upx=False,  # gepackte Dateien lösen häufiger Virenwarnungen aus
)
COLLECT(exe, a.binaries, a.datas, name="LokalerTeleprompter", upx=False)
