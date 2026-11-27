"""Erzeugt ``icon.ico`` aus den SVG-Vorlagen in ``src/teleprompter/assets``.

    python scripts/make_icon.py [Vorschaubild.png]

Je nach Größe wird eine eigene Vorlage gerendert, damit das Zeichen auch in der
Taskleiste lesbar bleibt. Die ICO-Datei wird selbst geschrieben: kleine Größen
als 32-Bit-Bitmap, 256 Pixel als PNG (so erwartet es Windows).
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parents[1] / "src" / "teleprompter" / "assets"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def source_for(size: int) -> Path:
    if size <= 16:
        return ASSETS / "icon-16.svg"
    return ASSETS / ("icon-klein.svg" if size <= 40 else "icon.svg")


def render(size: int) -> QImage:
    renderer = QSvgRenderer(str(source_for(size)))
    if not renderer.isValid():
        raise SystemExit(f"Ungültige Vorlage: {source_for(size)}")
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return image.convertToFormat(QImage.Format.Format_ARGB32)


def png_entry(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def bitmap_entry(image: QImage) -> bytes:
    """BITMAPINFOHEADER, BGRA von unten nach oben, dazu die 1-Bit-Maske."""
    size = image.width()
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    stride = image.bytesPerLine()
    raw = bytes(image.constBits())
    pixels = b"".join(raw[y * stride : y * stride + size * 4] for y in reversed(range(size)))
    mask_stride = (size + 31) // 32 * 4
    mask = bytearray()
    for y in reversed(range(size)):
        row = bytearray(mask_stride)
        for x in range(size):
            if image.pixelColor(x, y).alpha() == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        mask += row
    return header + pixels + bytes(mask)


def build_ico() -> bytes:
    images = [png_entry(render(s)) if s >= 256 else bitmap_entry(render(s)) for s in SIZES]
    offset = 6 + 16 * len(images)
    directory = struct.pack("<HHH", 0, 1, len(images))
    for size, data in zip(SIZES, images):
        directory += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
    return directory + b"".join(images)


def preview(path: Path) -> None:
    sheet = QImage(900, 300, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#dfe3e7"))
    painter = QPainter(sheet)
    painter.drawImage(22, 22, render(256))
    for row, background in enumerate(("#1f1f1f", "#f3f3f3")):
        top = 30 + row * 126
        painter.fillRect(310, top, 570, 114, QColor(background))
        left = 330
        for size in (64, 48, 40, 32, 24, 20, 16):
            painter.drawImage(left, top + (114 - size) // 2, render(size))
            left += size + 38
    painter.end()
    sheet.save(str(path))


def main() -> None:
    application = QGuiApplication.instance() or QGuiApplication([])
    target = ASSETS / "icon.ico"
    target.write_bytes(build_ico())
    print(f"{target.name}: {target.stat().st_size} Byte, Größen {', '.join(map(str, SIZES))}")
    if len(sys.argv) > 1:
        preview(Path(sys.argv[1]))
    del application


if __name__ == "__main__":
    main()
