"""Prüft das Ausblenden aus Bildschirmaufnahmen (Phase 0 c, Phase 4).

Zeigt für wenige Sekunden ein einfarbiges Fenster, liest dessen Bildpunkte über
die GDI-Bildschirmaufnahme (``BitBlt``) – einmal ohne, einmal mit
``WDA_EXCLUDEFROMCAPTURE``. Gespeichert wird kein Bild, nur die Farbwerte der
eigenen Fensterfläche.

Teams, Zoom, OBS und das Snipping Tool nutzen andere Aufnahmewege und müssen
von Hand geprüft werden (docs/MESSBERICHT_PHASE0.md).
"""

from __future__ import annotations

import ctypes
import json
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QRasterWindow  # noqa: E402

from teleprompter.platforms.windows import WindowsAdapter, windows_build  # noqa: E402

COLOR = QColor(255, 0, 200)


class Marker(QRasterWindow):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(0, 0, self.width(), self.height(), COLOR)
        painter.end()


def capture_pixel(x: int, y: int) -> tuple[int, int, int]:
    """Ein Bildpunkt aus einer GDI-Aufnahme des Bildschirms (physische Koordinaten)."""
    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.BitBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.HDC] + [ctypes.c_int] * 2 + [wintypes.DWORD]
    gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.GetPixel.restype = wintypes.DWORD
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, 1, 1)
    previous = gdi32.SelectObject(memory, bitmap)
    gdi32.BitBlt(memory, 0, 0, 1, 1, screen, x, y, 0x00CC0020 | 0x40000000)  # SRCCOPY | CAPTUREBLT
    value = gdi32.GetPixel(memory, 0, 0)
    gdi32.SelectObject(memory, previous)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory)
    user32.ReleaseDC(None, screen)
    return value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF


def window_center(window_id: int) -> tuple[int, int]:
    rect = wintypes.RECT()
    ctypes.WinDLL("user32").GetWindowRect(wintypes.HWND(window_id), ctypes.byref(rect))
    return (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2


def matches(pixel) -> bool:
    return all(abs(a - b) < 24 for a, b in zip(pixel, (COLOR.red(), COLOR.green(), COLOR.blue())))


def main() -> int:
    application = QGuiApplication(sys.argv)
    adapter = WindowsAdapter()
    window = Marker()
    window.setFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowStaysOnTopHint)
    window.setGeometry(80, 80, 240, 120)
    window.show()
    result: dict = {"windows_build": windows_build(), "verfahren": "GDI BitBlt mit CAPTUREBLT"}

    def measure(label: str) -> None:
        pixel = capture_pixel(*window_center(int(window.winId())))
        result[label] = {"farbe": pixel, "fenster_in_aufnahme": matches(pixel)}

    def exclude() -> None:
        status = adapter.set_capture_exclusion(int(window.winId()), True)
        result["status"] = status.state

    def include() -> None:
        adapter.set_capture_exclusion(int(window.winId()), False)

    for delay, step in (
        (900, lambda: measure("ohne_ausblendung")),
        (1000, exclude),
        (1700, lambda: measure("mit_ausblendung")),
        (1800, include),
        (2500, lambda: measure("wieder_ohne")),
        (2700, application.quit),
    ):
        QTimer.singleShot(delay, step)
    application.exec()
    result["bestanden"] = bool(
        result.get("ohne_ausblendung", {}).get("fenster_in_aufnahme")
        and not result.get("mit_ausblendung", {}).get("fenster_in_aufnahme", True)
        and result.get("status") == "confirmed"
    )
    print(json.dumps(result, ensure_ascii=False, indent=1))
    folder = ROOT / "messdaten"
    folder.mkdir(exist_ok=True)
    (folder / "wda_check.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0 if result["bestanden"] else 1


if __name__ == "__main__":
    sys.exit(main())
