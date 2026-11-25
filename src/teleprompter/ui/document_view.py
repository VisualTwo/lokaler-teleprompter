"""Skripttext in ein ``QTextDocument`` setzen und Gelesenes abdunkeln.

Qt zählt in UTF-16-Einheiten, Python in Codepunkten; ``Utf16Map`` übersetzt,
damit Cursor und Anzeige auch mit Emojis deckungsgleich bleiben.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right

from PySide6.QtGui import QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument

from ..core.model import Document, RenderedDocument


class Utf16Map:
    def __init__(self, text: str) -> None:
        self._wide = [i for i, c in enumerate(text) if ord(c) > 0xFFFF]
        self._wide_utf16 = [i + n for n, i in enumerate(self._wide)]

    def to_qt(self, position: int) -> int:
        return position + bisect_left(self._wide, position)

    def from_qt(self, position: int) -> int:
        return position - bisect_right(self._wide_utf16, position - 1)


def _luminance(color: QColor) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.redF())
        + 0.7152 * channel(color.greenF())
        + 0.0722 * channel(color.blueF())
    )


def contrast(a: QColor, b: QColor) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable(color: QColor, background: QColor, minimum: float = 4.5) -> QColor:
    """Dokumentfarben so aufhellen oder abdunkeln, dass sie lesbar bleiben."""
    if contrast(color, background) >= minimum:
        return color
    toward = QColor("#ffffff" if _luminance(background) < 0.4 else "#000000")
    for step in range(1, 11):
        share = step / 10
        mixed = QColor(
            round(color.red() * (1 - share) + toward.red() * share),
            round(color.green() * (1 - share) + toward.green() * share),
            round(color.blue() * (1 - share) + toward.blue() * share),
        )
        if contrast(mixed, background) >= minimum:
            return mixed
    return toward


class DocumentView:
    def __init__(self, source) -> None:
        """``source``: ``QQuickTextDocument`` der Anzeige oder ein ``QTextDocument``.

        Das innere Dokument wird bei jedem Zugriff neu erfragt, weil Qt Quick es
        austauschen kann; die Python-Hülle der Quelle wird festgehalten.
        """
        self._source = source
        self.map = Utf16Map("")
        # Zusammenhängende Abschnitte mit gleicher Grundformatierung.
        self._segments: list[tuple[int, int, QTextCharFormat]] = []
        self._starts: list[int] = []
        self._dimmed = 0
        self._spoken_color = QColor("#6d6d6d")

    @property
    def target(self) -> QTextDocument:
        if isinstance(self._source, QTextDocument):
            return self._source
        return self._source.textDocument()

    def render(self, document: Document, rendered: RenderedDocument, colors: dict,
               line_spacing: float) -> None:
        text = rendered.text
        self.map = Utf16Map(text)
        background = QColor(colors["background"])
        base_color = QColor(colors["text"])
        marker_color = QColor(colors["marker"])
        self._spoken_color = QColor(colors["spoken"])

        cuts = {0, len(text)}
        layers: list[tuple[int, int, str, str | None]] = []
        for index, (start, end) in enumerate(rendered.block_ranges):
            block = document.blocks[index]
            cuts.update((start, end))
            layers.append((start, end, "block:" + block.kind, str(block.level)))
            for span in block.spans:
                s = start + block.display_prefix + span.start
                e = start + block.display_prefix + span.end
                cuts.update((s, e))
                layers.append((s, e, span.style, span.value))
        points = sorted(cuts)
        covering: list[list[tuple[str, str | None]]] = [[] for _ in points[:-1]]
        for start, end, style, value in layers:
            for i in range(bisect_left(points, start), bisect_left(points, end)):
                covering[i].append((style, value))

        self._segments = []
        for i, styles in enumerate(covering):
            fmt = QTextCharFormat()
            color = base_color
            for style, value in styles:
                if style == "bold":
                    fmt.setFontWeight(QFont.Weight.Bold)
                elif style == "italic":
                    fmt.setFontItalic(True)
                elif style == "underline":
                    fmt.setFontUnderline(True)
                elif style == "color" and QColor(value or "").isValid():
                    color = readable(QColor(value), background)
                elif style == "highlight" and QColor(value or "").isValid():
                    fmt.setBackground(QColor(value))
                    color = readable(base_color, QColor(value))
                elif style in ("cue", "block:cue", "block:pause"):
                    color = readable(marker_color, background)
                    fmt.setFontItalic(True)
                elif style in ("block:marker", "block:slide_break"):
                    color = readable(marker_color, background)
                    fmt.setFontWeight(QFont.Weight.DemiBold)
                elif style == "block:heading":
                    fmt.setFontWeight(QFont.Weight.Bold)
                    fmt.setFontUnderline(False)
            fmt.setForeground(color)
            self._segments.append((points[i], points[i + 1], fmt))
        self._starts = [s for s, _, _ in self._segments]

        target = self.target
        target.setUndoRedoEnabled(False)
        target.clear()
        cursor = QTextCursor(target)
        cursor.beginEditBlock()
        spacing = QTextBlockFormat()
        spacing.setLineHeight(
            line_spacing * 100.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        )
        cursor.setBlockFormat(spacing)
        for start, end, fmt in self._segments:
            cursor.insertText(text[start:end], fmt)
        cursor.endEditBlock()
        self._dimmed = 0

    def dim_until(self, position: int) -> None:
        """Alles vor ``position`` (Python-Offset) als gelesen darstellen."""
        if position == self._dimmed or not self._segments:
            return
        target = self.target
        cursor = QTextCursor(target)
        if position > self._dimmed:
            fmt = QTextCharFormat()
            fmt.setForeground(self._spoken_color)
            fmt.setBackground(QColor(0, 0, 0, 0))
            self._select(cursor, self._dimmed, position)
            cursor.mergeCharFormat(fmt)
        else:
            index = max(bisect_right(self._starts, position) - 1, 0)
            for start, end, fmt in self._segments[index:]:
                if start >= self._dimmed:
                    break
                self._select(cursor, max(start, position), min(end, self._dimmed))
                cursor.setCharFormat(fmt)
        self._dimmed = position

    def _select(self, cursor: QTextCursor, start: int, end: int) -> None:
        cursor.setPosition(self.map.to_qt(start))
        cursor.setPosition(self.map.to_qt(end), QTextCursor.MoveMode.KeepAnchor)
