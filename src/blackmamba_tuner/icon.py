from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def guitar_icon(*, template: bool = False) -> QIcon:
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    if not template:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#24150F"))
        painter.drawRoundedRect(1, 1, 62, 62, 14, 14)
    painter.translate(32, 32)
    painter.rotate(37)
    ink = QColor("#000000" if template else "#EAB879")
    painter.setPen(Qt.NoPen)
    painter.setBrush(ink)
    painter.drawEllipse(QPointF(0, 8), 9, 9)
    painter.drawEllipse(QPointF(0, 18), 12, 10)
    painter.drawRoundedRect(-2, -21, 4, 31, 1, 1)
    painter.drawRoundedRect(-4, -28, 8, 12, 2, 2)
    painter.setCompositionMode(QPainter.CompositionMode_Clear if template
                               else QPainter.CompositionMode_SourceOver)
    painter.setBrush(QColor("#24150F"))
    painter.drawEllipse(QPointF(0, 10), 3, 3)
    painter.setPen(QPen(QColor("#24150F"), 2))
    painter.drawLine(-5, 19, 5, 19)
    painter.end()
    icon = QIcon(image)
    icon.setIsMask(template)
    return icon
