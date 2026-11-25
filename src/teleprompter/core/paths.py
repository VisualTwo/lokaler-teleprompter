"""Speicherorte: ausschließlich im Benutzerprofil (PLAN § 8 Nr. 6)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "LokalerTeleprompter"


def data_dir() -> Path:
    override = os.environ.get("TELEPROMPTER_HOME")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_DIR_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def bundle_root() -> Path:
    """Wurzel der mitgelieferten Dateien (PyInstaller oder Quellbaum)."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parents[3]


def model_dirs() -> list[Path]:
    """Suchorte für Modellpakete: mitgeliefert und manuell eingespielt (A3)."""
    return [bundle_root() / "models", data_dir() / "models"]
