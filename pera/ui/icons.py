"""Kod ile çizilen çizgi simgeleri ve logo. Emoji ya da hazır simge paketi yoktur."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .. import brandshapes

# 24x24 ızgarasında yol tanımları: M, L, C (bezier), Z ve A (cx, cy, r: tam daire)
_ICONS: dict[str, list[tuple]] = {
    "overview": [("M", 4, 11), ("L", 12, 4), ("L", 20, 11), ("M", 6.5, 9.5), ("L", 6.5, 20), ("L", 17.5, 20), ("L", 17.5, 9.5)],
    "usage": [("M", 5, 19), ("L", 5, 12), ("M", 10, 19), ("L", 10, 6), ("M", 15, 19), ("L", 15, 10), ("M", 20, 19), ("L", 20, 14)],
    "pet": [("M", 12, 6), ("C", 9, 6, 7, 9, 6, 13), ("C", 4, 19, 8, 22, 12, 22),
            ("C", 17, 22, 20, 18, 18, 13), ("C", 17, 9, 15, 6, 12, 6), ("Z",),
            ("M", 12, 6), ("C", 11, 4, 12, 2, 15, 2), ("C", 15, 4, 14, 5, 12, 6), ("Z",),
            ("M", 14, 5), ("C", 17, 2, 20, 3, 21, 5), ("C", 18, 7, 16, 7, 14, 5)],
    "daily": [("M", 5, 5), ("L", 19, 5), ("L", 19, 20), ("L", 5, 20), ("Z",),
              ("M", 8, 3), ("L", 8, 7), ("M", 16, 3), ("L", 16, 7),
              ("M", 8, 11), ("L", 10, 11), ("M", 14, 11), ("L", 16, 11),
              ("M", 8, 15), ("L", 10, 15), ("M", 14, 15), ("L", 16, 15)],
    "focus": [("A", 12, 13, 7), ("M", 12, 13), ("L", 12, 9), ("M", 9.5, 3.5), ("L", 14.5, 3.5)],
    "night": [("M", 18, 15), ("C", 13.5, 17.5, 7.5, 14, 8, 7.5), ("C", 8.1, 6.2, 8.5, 5, 9, 4), ("C", 5, 5.5, 3, 10, 5, 14.5), ("C", 7, 19, 13, 21, 18, 15), ("Z",)],
    "settings": [("M", 4, 7), ("L", 20, 7), ("M", 4, 12), ("L", 20, 12), ("M", 4, 17), ("L", 20, 17), ("A", 9, 7, 1.8), ("A", 15, 12, 1.8), ("A", 8, 17, 1.8)],
    "check": [("M", 5, 12.5), ("L", 10, 17.5), ("L", 19, 7)],
    "bell": [("M", 6, 17), ("L", 18, 17), ("M", 7, 17), ("C", 7, 14, 7, 12, 7.5, 10), ("C", 8.5, 6.5, 10, 5, 12, 5), ("C", 14, 5, 15.5, 6.5, 16.5, 10), ("C", 17, 12, 17, 14, 17, 17), ("M", 10.5, 20), ("L", 13.5, 20)],
    "min": [("M", 6, 12), ("L", 18, 12)],
    "max": [("M", 7, 7), ("L", 17, 7), ("L", 17, 17), ("L", 7, 17), ("L", 7, 7)],
    "restore": [("M", 9, 7), ("L", 17, 7), ("L", 17, 15), ("M", 7, 9), ("L", 15, 9), ("L", 15, 17), ("L", 7, 17), ("L", 7, 9)],
    "close": [("M", 7, 7), ("L", 17, 17), ("M", 17, 7), ("L", 7, 17)],
    "plus": [("M", 12, 6), ("L", 12, 18), ("M", 6, 12), ("L", 18, 12)],
    "check": [("M", 6, 12.5), ("L", 10.5, 17), ("L", 18, 8)],
    "trash": [("M", 6, 8), ("L", 18, 8), ("M", 9, 8), ("L", 9, 5), ("L", 15, 5), ("L", 15, 8), ("M", 7.5, 8), ("L", 8.5, 19), ("L", 15.5, 19), ("L", 16.5, 8)],
}


def paint_icon(painter: QPainter, name: str, rect: QRectF, col: QColor, width: float = 1.7) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = min(rect.width(), rect.height()) / 24.0
    painter.translate(rect.center().x() - 12 * scale, rect.center().y() - 12 * scale)
    painter.scale(scale, scale)
    pen = QPen(col, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    for cmd in _ICONS.get(name, []):
        if cmd[0] == "M":
            path.moveTo(cmd[1], cmd[2])
        elif cmd[0] == "L":
            path.lineTo(cmd[1], cmd[2])
        elif cmd[0] == "C":
            path.cubicTo(cmd[1], cmd[2], cmd[3], cmd[4], cmd[5], cmd[6])
        elif cmd[0] == "Z":
            path.closeSubpath()
        elif cmd[0] == "A":
            path.addEllipse(QPointF(cmd[1], cmd[2]), cmd[3], cmd[3])
    painter.drawPath(path)
    painter.restore()


def line_icon(name: str, col: QColor, size: int = 20) -> QIcon:
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    paint_icon(p, name, QRectF(0, 0, size * 2, size * 2), col, 1.7)
    p.end()
    return QIcon(pix)


def logo_pixmap(variant: str, size: int) -> QPixmap:
    """Marka geometrisini (pera.brandshapes) çizer; .ico ile aynı şekildir."""
    bg, body_c, stem_c, leaf_c = brandshapes.PALETTES[variant]
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = size / 256.0
    clip = QPainterPath()
    if bg:
        clip.addRoundedRect(QRectF(0, 0, size, size), 58 * scale, 58 * scale)
        p.setClipPath(clip)
        p.fillPath(clip, QColor(bg))
    else:
        clip.addRect(QRectF(0, 0, size, 238 * scale))
        p.setClipPath(clip)
    p.scale(scale, scale)
    polys = brandshapes.polygons()
    p.setPen(Qt.PenStyle.NoPen)
    for key, col in (("body", body_c), ("stem", stem_c), ("leaf", leaf_c)):
        p.setBrush(QBrush(QColor(col)))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in polys[key]]))
    p.end()
    return pix


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap("app", size))
    return icon


def tray_icon(taskbar_light: bool) -> QIcon:
    variant = "tray_light" if taskbar_light else "tray_dark"
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        icon.addPixmap(logo_pixmap(variant, size))
    return icon
