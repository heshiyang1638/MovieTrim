"""Small custom widgets."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import theme


class ProgressLine(QWidget):
    """Thin rounded progress bar; QProgressBar never matched the theme exactly."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(6)
        self.setMinimumWidth(120)
        self._max = 1
        self._value = 0

    def setMaximum(self, value: int):
        self._max = max(1, int(value))
        self.update()

    def setRange(self, _low: int, high: int):
        self.setMaximum(high)

    def maximum(self) -> int:
        return self._max

    def setValue(self, value: int):
        self._value = max(0, min(int(value), self._max))
        self.update()

    def value(self) -> int:
        return self._value

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(0, 0, self.width(), self.height())
        p.setBrush(QColor(theme.SURFACE_3))
        p.drawRoundedRect(rect, 3, 3)
        ratio = self._value / self._max if self._max else 0.0
        if ratio > 0:
            width = max(6.0, rect.width() * ratio)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 0, min(width, rect.width()), rect.height()), 3, 3)
        p.end()
