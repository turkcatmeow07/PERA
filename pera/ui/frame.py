"""Çerçevesiz pencere iskeleti: özel başlık çubuğu, kenar tutamaçları, açılır kutu tabanı.

Windows'un yerel başlık çubuğu hiç kullanılmaz; bu nedenle üstte beyaz şerit oluşamaz.
Yeniden boyutlandırma ve taşıma Qt içinde yapılır (kenar tutamaçları + startSystemMove).
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import icons
from .theme import tokens
from .widgets import label

GRIP = 6
CORNER = 12


def round_native_corners(widget: QWidget) -> None:
    """Windows 11'de pencere köşelerini yuvarlatır (en iyi çaba; hata olursa sessizce geçer)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(widget.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


class EdgeGrip(QWidget):
    def __init__(self, parent: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)
        self._start: QPoint | None = None
        self._geo: QRect | None = None

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._start = e.globalPosition().toPoint()
            self._geo = self.window().geometry()

    def mouseMoveEvent(self, e) -> None:
        if self._start is None or self._geo is None:
            return
        win = self.window()
        d = e.globalPosition().toPoint() - self._start
        g = QRect(self._geo)
        min_w, min_h = win.minimumWidth(), win.minimumHeight()
        if self.edges & Qt.Edge.LeftEdge:
            g.setLeft(min(g.left() + d.x(), g.right() - min_w + 1))
        if self.edges & Qt.Edge.RightEdge:
            g.setRight(max(g.right() + d.x(), g.left() + min_w - 1))
        if self.edges & Qt.Edge.TopEdge:
            g.setTop(min(g.top() + d.y(), g.bottom() - min_h + 1))
        if self.edges & Qt.Edge.BottomEdge:
            g.setBottom(max(g.bottom() + d.y(), g.top() + min_h - 1))
        win.setGeometry(g)

    def mouseReleaseEvent(self, _e) -> None:
        self._start = None


class TitleButton(QAbstractButton):
    def __init__(self, icon_name: str, danger: bool = False):
        super().__init__()
        self.icon_name, self.danger = icon_name, danger
        self.setFixedSize(44, 34)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def enterEvent(self, e) -> None:
        self.update()

    def leaveEvent(self, e) -> None:
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        t = tokens()
        hovered = self.underMouse()
        if hovered:
            p.fillRect(self.rect(), QColor("#C4443A" if self.danger else t["hover"]))
        col = QColor("#FFFFFF" if (hovered and self.danger) else t["muted"])
        icons.paint_icon(p, self.icon_name, QRectF(self.rect()).adjusted(14, 8, -14, -8), col, 1.6)


class TitleBar(QWidget):
    double_clicked = Signal()

    def __init__(self, title: str, with_max: bool = True):
        super().__init__()
        self.setFixedHeight(34)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(0)
        self.logo = QLabel()
        self.logo.setFixedSize(18, 18)
        self.logo.setPixmap(icons.logo_pixmap("app", 36).scaled(18, 18, Qt.AspectRatioMode.KeepAspectRatio,
                                                                  Qt.TransformationMode.SmoothTransformation))
        lay.addWidget(self.logo)
        lay.addSpacing(8)
        self.title = label(title, "muted")
        lay.addWidget(self.title)
        lay.addStretch(1)
        self.btn_min = TitleButton("min")
        self.btn_max = TitleButton("max")
        self.btn_close = TitleButton("close", danger=True)
        for b in ((self.btn_min, self.btn_max, self.btn_close) if with_max else (self.btn_min, self.btn_close)):
            lay.addWidget(b)
        if not with_max:
            self.btn_max.hide()
        self._offset: QPoint | None = None

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            return
        handle = self.window().windowHandle()
        try:
            if handle is not None and handle.startSystemMove():
                return
        except Exception:
            pass
        self._offset = e.globalPosition().toPoint() - self.window().frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:
        if self._offset is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(e.globalPosition().toPoint() - self._offset)

    def mouseReleaseEvent(self, _e) -> None:
        self._offset = None

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.btn_max.isVisible():
            self.double_clicked.emit()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setPen(QPen(QColor(tokens()["line"]), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


class FramelessWindow(QWidget):
    close_requested = Signal()

    def __init__(self, title: str, min_size: tuple[int, int] = (860, 600)):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setMinimumSize(*min_size)
        self._normal_geo: QRect | None = None
        self._maximized = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        self.titlebar = TitleBar(title)
        outer.addWidget(self.titlebar)
        self.content = QWidget()
        outer.addWidget(self.content, 1)
        self.titlebar.btn_min.clicked.connect(self.showMinimized)
        self.titlebar.btn_max.clicked.connect(self.toggle_maximize)
        self.titlebar.btn_close.clicked.connect(self.close_requested.emit)
        self.titlebar.double_clicked.connect(self.toggle_maximize)
        self._grips: list[EdgeGrip] = []
        for edges, cursor in (
            (Qt.Edge.LeftEdge, Qt.CursorShape.SizeHorCursor), (Qt.Edge.RightEdge, Qt.CursorShape.SizeHorCursor),
            (Qt.Edge.TopEdge, Qt.CursorShape.SizeVerCursor), (Qt.Edge.BottomEdge, Qt.CursorShape.SizeVerCursor),
            (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.CursorShape.SizeFDiagCursor),
            (Qt.Edge.RightEdge | Qt.Edge.BottomEdge, Qt.CursorShape.SizeFDiagCursor),
            (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.CursorShape.SizeBDiagCursor),
            (Qt.Edge.LeftEdge | Qt.Edge.BottomEdge, Qt.CursorShape.SizeBDiagCursor),
        ):
            self._grips.append(EdgeGrip(self, edges, cursor))

    def showEvent(self, e) -> None:
        super().showEvent(e)
        round_native_corners(self)
        self._layout_grips()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._layout_grips()

    def _layout_grips(self) -> None:
        w, h = self.width(), self.height()
        rects = [QRect(0, CORNER, GRIP, h - 2 * CORNER), QRect(w - GRIP, CORNER, GRIP, h - 2 * CORNER),
                 QRect(CORNER, 0, w - 2 * CORNER, GRIP), QRect(CORNER, h - GRIP, w - 2 * CORNER, GRIP),
                 QRect(0, 0, CORNER, CORNER), QRect(w - CORNER, h - CORNER, CORNER, CORNER),
                 QRect(w - CORNER, 0, CORNER, CORNER), QRect(0, h - CORNER, CORNER, CORNER)]
        for grip, rect in zip(self._grips, rects):
            grip.setGeometry(rect)
            grip.setVisible(not self._maximized)
            grip.raise_()

    def toggle_maximize(self) -> None:
        if self._maximized:
            if self._normal_geo:
                self.setGeometry(self._normal_geo)
            self._maximized = False
            self.titlebar.btn_max.icon_name = "max"
        else:
            self._normal_geo = self.geometry()
            screen = self.screen() or QGuiApplication.primaryScreen()
            self.setGeometry(screen.availableGeometry())
            self._maximized = True
            self.titlebar.btn_max.icon_name = "restore"
        self.titlebar.btn_max.update()
        self._layout_grips()

    def closeEvent(self, e) -> None:
        e.ignore()
        self.close_requested.emit()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        t = tokens()
        p.fillRect(self.rect(), QColor(t["bg"]))
        p.setPen(QPen(QColor(t["line_strong"]), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))


class Sheet(QDialog):
    """Çerçevesiz, yuvarlak köşeli açılır kutu."""

    def __init__(self, title: str = "", width: int = 460, on_top: bool = True, parent: QWidget | None = None):
        flags = Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(parent, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedWidth(width)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(26, 24, 26, 22)
        self.root.setSpacing(12)
        if title:
            self.root.addWidget(label(title, "h1"))

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        p.fillPath(path, QColor(t["raised"]))
        p.setPen(QPen(QColor(t["line_strong"]), 1))
        p.drawPath(path)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(e)

    def center(self, anchor: QWidget | None = None) -> None:
        self.adjustSize()
        screen = (anchor.screen() if anchor is not None and anchor.isVisible() else None) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

    def run(self, anchor: QWidget | None = None) -> bool:
        self.center(anchor)
        self.show()
        self.raise_()
        self.activateWindow()
        return bool(self.exec())  # 1 = kabul, 0 = ret
