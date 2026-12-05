from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from .reference import ASSETS, STRINGS

# Nut and saddle measured on the original 2172 × 724 artwork.
ART_SIZE = (2172, 724)
NUT = (354, (322, 339, 356, 373, 390, 407))
SADDLE = (1822, (295, 322, 349, 376, 403, 430))


class GuitarView(QWidget):
    plucked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.art = QPixmap(str(ASSETS / "guitar.png"))
        self.highlighted: int | None = None
        self.hovered: int | None = None
        self.setMouseTracking(True)
        self.setAccessibleName("Guitarra de seis cuerdas")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumHeight(207)
        self.setMaximumHeight(290)

    def _art_rect(self) -> QRectF:
        area = self.rect().adjusted(8, 2, -8, -2)
        width, height = ART_SIZE
        scale = min(area.width() / width, area.height() / height)
        return QRectF(
            area.center().x() - width * scale / 2,
            area.center().y() - height * scale / 2,
            width * scale, height * scale,
        )

    def string_path(self, index: int) -> tuple[QPointF, QPointF]:
        area = self._art_rect()
        width, height = ART_SIZE
        return tuple(
            QPointF(area.left() + x / width * area.width(),
                    area.top() + positions[index] / height * area.height())
            for x, positions in (NUT, SADDLE)
        )

    def _hit(self, point: QPointF) -> int | None:
        start, end = self.string_path(0)
        if not start.x() <= point.x() <= end.x():
            return None
        position = (point.x() - start.x()) / (end.x() - start.x())
        distances = [
            abs(point.y() - (left.y() + position * (right.y() - left.y())))
            for left, right in (self.string_path(i) for i in range(len(STRINGS)))
        ]
        closest = min(range(len(distances)), key=distances.__getitem__)
        return STRINGS[closest].midi if distances[closest] <= 8 else None

    def mouseMoveEvent(self, event) -> None:
        midi = self._hit(event.position())
        if midi != self.hovered:
            self.hovered = midi
            self.setCursor(Qt.PointingHandCursor if midi is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:
        self.hovered = None
        self.unsetCursor()
        self.update()

    def mousePressEvent(self, event) -> None:
        midi = self._hit(event.position())
        if event.button() == Qt.LeftButton and midi is not None:
            self.plucked.emit(midi)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.drawPixmap(self._art_rect(), self.art, QRectF(self.art.rect()))
        for index, string in enumerate(STRINGS):
            start, end = self.string_path(index)
            selected = string.midi == self.highlighted
            color = QColor(string.color if selected or string.midi == self.hovered else "#A8ABAD")
            diameter = 0.85 + 0.20 * string.number
            if selected:
                glow = QColor(color)
                glow.setAlpha(68)
                painter.setPen(QPen(glow, diameter + 5, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(start, end)
            painter.setPen(QPen(color, diameter, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(start, end)
