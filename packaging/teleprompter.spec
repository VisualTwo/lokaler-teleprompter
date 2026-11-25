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

hidden = collect_submodules("teleprompter") + collect_submodules("uvicorn")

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
else:
    a.binaries = [item for item in a.binaries if "-asio.dll" not in item[0].lower()]
    a.datas = [item for item in a.datas if "-asio.dll" not in item[0].lower()]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="Teleprompter",
    console=False,
    upx=False,  # gepackte Dateien lösen häufiger Virenwarnungen aus
)
COLLECT(exe, a.binaries, a.datas, name="LokalerTeleprompter", upx=False)
