"""Interactive preview: shows the frame, the crop box and lets you drag edges."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QImageReader, QPainter, QPainterPath,
                           QPen, QPixmap)
from PySide6.QtWidgets import QWidget

from ..core.models import CropRect, Trim
from . import theme

_MARGIN = 16
_GRAB = 9.0          # hit tolerance in pixels


class PreviewWidget(QWidget):
    """Canvas with a draggable crop rectangle."""

    trimChanged = Signal(int, int, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(360, 260)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        self._pix: QPixmap | None = None
        self._trim = Trim()
        self._ideal: CropRect | None = None      # what the user asked for
        self._show_result = False
        self._active: set[str] = set()
        self._hover: set[str] = set()
        self._press_pos = QPointF()
        self._press_trim = Trim()
        self._scale = 1.0
        self._placeholder = "把图片或文件夹拖进来"

    # ------------------------------------------------------------------ data
    def set_image(self, path: str) -> bool:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self._pix = None
            self.update()
            return False
        self._pix = QPixmap.fromImage(image)
        self.update()
        return True

    def clear(self):
        self._pix = None
        self._ideal = None
        self.update()

    def set_trim(self, trim: Trim):
        self._trim = trim
        self.update()

    def set_ideal(self, rect: CropRect | None):
        self._ideal = rect
        self.update()

    def set_result_mode(self, on: bool):
        self._show_result = bool(on)
        self.update()

    def set_placeholder(self, text: str):
        self._placeholder = text
        self.update()

    def has_image(self) -> bool:
        return self._pix is not None

    # --------------------------------------------------------------- helpers
    def _image_size(self) -> tuple[int, int]:
        if self._pix is None:
            return 0, 0
        return self._pix.width(), self._pix.height()

    def _fit(self) -> QRectF:
        if self._pix is None:
            return QRectF()
        iw, ih = self._image_size()
        avail_w = max(1.0, self.width() - 2 * _MARGIN)
        avail_h = max(1.0, self.height() - 2 * _MARGIN)
        scale = min(avail_w / iw, avail_h / ih)
        w, h = iw * scale, ih * scale
        x = _MARGIN + (avail_w - w) / 2
        y = _MARGIN + (avail_h - h) / 2
        self._scale = scale
        return QRectF(x, y, w, h)

    def _crop_in_image(self) -> tuple[float, float, float, float]:
        iw, ih = self._image_size()
        t = self._trim
        return (t.left, t.top, max(1, iw - t.left - t.right), max(1, ih - t.top - t.bottom))

    def _crop_in_screen(self, fit: QRectF) -> QRectF:
        x, y, w, h = self._crop_in_image()
        iw, ih = self._image_size()
        s = fit.width() / iw if iw else 1.0
        return QRectF(fit.x() + x * s, fit.y() + y * s, w * s, h * s)

    def _edges_at(self, pos: QPointF, fit: QRectF) -> set[str]:
        if self._pix is None:
            return set()
        r = self._crop_in_screen(fit)
        if not (r.adjusted(-_GRAB, -_GRAB, _GRAB, _GRAB).contains(pos)):
            return set()
        found: set[str] = set()
        if abs(pos.y() - r.top()) <= _GRAB:
            found.add("top")
        if abs(pos.y() - r.bottom()) <= _GRAB:
            found.add("bottom")
        if abs(pos.x() - r.left()) <= _GRAB:
            found.add("left")
        if abs(pos.x() - r.right()) <= _GRAB:
            found.add("right")
        return found

    # ---------------------------------------------------------------- events
    def mousePressEvent(self, event):
        if self._show_result or self._pix is None:
            return
        fit = self._fit()
        edges = self._edges_at(event.position(), fit)
        if edges:
            self._active = edges
            self._press_pos = event.position()
            self._press_trim = self._trim
            self.update()

    def mouseMoveEvent(self, event):
        if self._pix is None:
            return
        fit = self._fit()
        if self._active:
            self._drag(event.position(), fit)
            return
        hover = self._edges_at(event.position(), fit)
        if hover != self._hover:
            self._hover = hover
            self._apply_cursor(hover)

    def mouseReleaseEvent(self, event):
        if self._active:
            self._active = set()
            self._apply_cursor(self._hover)
            self.update()

    def leaveEvent(self, event):
        self._hover = set()
        self._apply_cursor(set())

    def _apply_cursor(self, edges: set[str]):
        if not edges:
            self.unsetCursor()
        elif edges == {"top"} or edges == {"bottom"}:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif edges == {"left"} or edges == {"right"}:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges == {"top", "left"} or edges == {"bottom", "right"}:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)

    def _drag(self, pos: QPointF, fit: QRectF):
        if self._scale <= 0:
            return
        dx = int(round((pos.x() - self._press_pos.x()) / self._scale))
        dy = int(round((pos.y() - self._press_pos.y()) / self._scale))
        iw, ih = self._image_size()
        base = self._press_trim
        # leave at least 16 px of picture on every axis
        left = max(0, min(base.left + dx if "left" in self._active else base.left, iw - base.right - 16))
        right = max(0, min(base.right - dx if "right" in self._active else base.right, iw - left - 16))
        top = max(0, min(base.top + dy if "top" in self._active else base.top, ih - base.bottom - 16))
        bottom = max(0, min(base.bottom - dy if "bottom" in self._active else base.bottom, ih - top - 16))
        new = Trim(left, top, right, bottom)
        if new != self._trim:
            self._trim = new
            self.trimChanged.emit(new.left, new.top, new.right, new.bottom)
            self.update()

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor(theme.CANVAS))

        if self._pix is None:
            self._paint_placeholder(p)
            p.end()
            return

        if self._show_result:
            self._paint_result(p)
            p.end()
            return

        fit = self._fit()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(fit, self._pix, QRectF(self._pix.rect()))

        crop = self._crop_in_screen(fit)
        shade = QColor(4, 6, 9, 190)
        p.fillRect(QRectF(fit.x(), fit.y(), fit.width(), crop.top() - fit.y()), shade)
        p.fillRect(QRectF(fit.x(), crop.bottom(), fit.width(), fit.bottom() - crop.bottom()), shade)
        p.fillRect(QRectF(fit.x(), crop.top(), crop.left() - fit.x(), crop.height()), shade)
        p.fillRect(QRectF(crop.right(), crop.top(), fit.right() - crop.right(), crop.height()), shade)

        # dashed guide = the pixel-exact target when lossless snapping differs
        if self._ideal is not None:
            iw, ih = self._image_size()
            s = fit.width() / iw if iw else 1.0
            ideal = QRectF(fit.x() + self._ideal.x * s, fit.y() + self._ideal.y * s,
                           self._ideal.w * s, self._ideal.h * s)
            if abs(ideal.top() - crop.top()) > 0.6 or abs(ideal.left() - crop.left()) > 0.6 \
                    or abs(ideal.bottom() - crop.bottom()) > 0.6 or abs(ideal.right() - crop.right()) > 0.6:
                pen = QPen(QColor(245, 181, 68, 210), 1.0, Qt.PenStyle.DashLine)
                pen.setDashPattern([4, 4])
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(ideal)

        active = bool(self._active)
        # dark halo first so the frame stays visible on bright content
        p.setPen(QPen(QColor(0, 0, 0, 130), 4.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(crop)
        p.setPen(QPen(QColor(theme.ACCENT), 2.2 if active else 1.8))
        p.drawRect(crop)

        # corner handles: black halo + white core reads on any picture
        corners = ((crop.left(), crop.top(), 1, 1),
                   (crop.right(), crop.top(), -1, 1),
                   (crop.right(), crop.bottom(), -1, -1),
                   (crop.left(), crop.bottom(), 1, -1))
        n = 18.0
        for width, color in ((5.4, QColor(0, 0, 0, 150)), (2.6, QColor("#FFFFFF"))):
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            for cx, cy, sx, sy in corners:
                p.drawLine(QPointF(cx, cy), QPointF(cx + sx * n, cy))
                p.drawLine(QPointF(cx, cy), QPointF(cx, cy + sy * n))

        self._paint_labels(p, fit, crop)
        p.end()

    def _paint_labels(self, p: QPainter, fit: QRectF, crop: QRectF):
        t = self._trim
        items = []
        if t.top:
            items.append((QPointF(crop.center().x(), crop.top() - 16), f"上 {t.top}"))
        if t.bottom:
            items.append((QPointF(crop.center().x(), crop.bottom() + 16), f"下 {t.bottom}"))
        if t.left:
            items.append((QPointF(crop.left() + 26, crop.center().y()), f"左 {t.left}"))
        if t.right:
            items.append((QPointF(crop.right() - 26, crop.center().y()), f"右 {t.right}"))
        if not items:
            items.append((QPointF(crop.center().x(), fit.top() + 16), "无需裁剪"))

        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        p.setFont(font)
        for pos, text in items:
            metrics = p.fontMetrics()
            w = metrics.horizontalAdvance(text) + 14
            h = 19
            rect = QRectF(pos.x() - w / 2, pos.y() - h / 2, w, h)
            path = QPainterPath()
            path.addRoundedRect(rect, 5, 5)
            p.fillPath(path, QColor(10, 13, 18, 225))
            p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
            p.drawPath(path)
            p.setPen(QColor(theme.ACCENT))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _paint_result(self, p: QPainter):
        if self._pix is None:
            return
        x, y, w, h = self._crop_in_image()
        src = QRectF(x, y, w, h)
        avail_w = max(1.0, self.width() - 2 * _MARGIN)
        avail_h = max(1.0, self.height() - 2 * _MARGIN)
        scale = min(avail_w / w, avail_h / h)
        dw, dh = w * scale, h * scale
        dst = QRectF(_MARGIN + (avail_w - dw) / 2, _MARGIN + (avail_h - dh) / 2, dw, dh)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(dst, self._pix, src)
        p.setPen(QPen(QColor(0, 0, 0, 130), 3.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(dst)
        p.setPen(QPen(QColor(theme.OK), 1.6))
        p.drawRect(dst)

    def _paint_placeholder(self, p: QPainter):
        rect = QRectF(_MARGIN, _MARGIN, self.width() - 2 * _MARGIN, self.height() - 2 * _MARGIN)
        pen = QPen(QColor(theme.BORDER_STRONG), 1.2, Qt.PenStyle.DashLine)
        pen.setDashPattern([6, 6])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 12, 12)

        font = QFont(self.font())
        font.setPixelSize(13)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT_FAINT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._placeholder)
